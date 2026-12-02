"""
Stateless Linux-Compatible Document Extractor for AURA Cloud Run.
Extracts text cleanly in-memory from PDF, DOCX, TXT, and Markdown uploads
without persisting private user files or using Windows-specific COM APIs.
"""

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Dict

from fastapi import HTTPException, status


@dataclass
class ExtractedDocument:
    filename: str
    extension: str
    char_count: int
    page_or_section_count: int
    text: str


def extract_document_text(filename: str, ext: str, raw_bytes: bytes, max_chars: int = 36000) -> ExtractedDocument:
    """Parse PDF, DOCX, TXT, or MD bytes safely in memory."""
    extracted = ""
    unit_count = 1

    if ext == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw_bytes))
            unit_count = len(reader.pages)
            parts = []
            total = 0
            for idx, page in enumerate(reader.pages[:40], start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    block = f"[Page {idx}]\n{txt}"
                    parts.append(block)
                    total += len(block)
                if total >= max_chars:
                    break
            extracted = "\n\n".join(parts)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not extract text from PDF '{filename}': {exc}",
            ) from exc

    elif ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ValueError("Missing word/document.xml in DOCX package.")
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            paras = []
            for p in root.iter():
                if p.tag.endswith("}p"):
                    runs = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                    if runs:
                        paras.append("".join(runs))
            unit_count = max(1, len(paras))
            extracted = "\n".join(paras)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not parse DOCX '{filename}': {exc}",
            ) from exc

    else:
        # .txt / .md
        try:
            extracted = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            extracted = raw_bytes.decode("latin-1", errors="replace")
        unit_count = max(1, len(extracted.splitlines()))

    clean = re.sub(r"\n{3,}", "\n\n", (extracted or "").strip())
    if not clean:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No readable text found inside '{filename}'. If this is a scanned PDF, upload a screenshot.",
        )

    if len(clean) > max_chars:
        clean = clean[:max_chars] + "\n\n...[truncated to fit context limit]..."

    return ExtractedDocument(
        filename=filename,
        extension=ext,
        char_count=len(clean),
        page_or_section_count=unit_count,
        text=clean,
    )


def document_metadata_summary(doc: ExtractedDocument) -> Dict[str, object]:
    return {
        "filename": doc.filename,
        "format": doc.extension.lstrip(".").upper(),
        "chars_extracted": doc.char_count,
        "units": doc.page_or_section_count,
    }
