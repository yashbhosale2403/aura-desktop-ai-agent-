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


# document.xml of a normal 10 MB .docx is a few MB; a zip bomb inflates far past this, so reading stops here.
MAX_DOCX_XML_BYTES = 25 * 1024 * 1024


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
                # Read through the decompressor with a hard cap instead of trusting the zip header
                with zf.open("word/document.xml") as member:
                    xml_bytes = member.read(MAX_DOCX_XML_BYTES + 1)
            if len(xml_bytes) > MAX_DOCX_XML_BYTES:
                raise HTTPException(
                    status_code=getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413),
                    detail=f"'{filename}' expands to more than {MAX_DOCX_XML_BYTES // (1024 * 1024)} MB when unzipped.",
                )
            # Stream the XML and stop once there is enough text, so memory stays small
            paras = []
            total = 0
            for _event, elem in ET.iterparse(io.BytesIO(xml_bytes), events=("end",)):
                if elem.tag.endswith("}p"):
                    runs = [t.text for t in elem.iter() if t.tag.endswith("}t") and t.text]
                    if runs:
                        para = "".join(runs)
                        paras.append(para)
                        total += len(para) + 1
                    elem.clear()
                    if total > max_chars:
                        break
            del xml_bytes
            unit_count = max(1, len(paras))
            extracted = "\n".join(paras)
        except HTTPException:
            raise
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
