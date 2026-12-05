"""Search inside files: "find the file that mentions invoice 4471", "which document talks about the
budget". Looks through Documents, Desktop and Downloads (plus folders you add in Settings) with
limits on time, file count and size, so it never hangs the PC. Everything stays on this PC.
"""
from __future__ import annotations

import os
import re
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".log", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".ini",
                 ".cfg", ".toml", ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".h", ".cs", ".go",
                 ".rs", ".rb", ".php", ".html", ".htm", ".css", ".sql", ".sh", ".ps1", ".bat", ".tex", ".rtf"}
OFFICE_SUFFIXES = {".docx", ".pptx", ".xlsx", ".odt"}
PDF_SUFFIX = ".pdf"
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "site-packages", "AppData", "$RECYCLE.BIN",
             ".cache", "dist", "build", ".idea", ".vscode"}

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_FILES = 6000
TIME_LIMIT = 8.0


@dataclass
class Hit:
    path: Path
    score: float
    snippet: str
    modified: float = 0.0


@dataclass
class SearchResult:
    hits: List[Hit] = field(default_factory=list)
    scanned: int = 0
    timed_out: bool = False


def default_roots() -> List[Path]:
    home = Path.home()
    roots = [home / "Documents", home / "Desktop", home / "Downloads"]
    try:
        from settings.settings_manager import settings_manager
        for extra in settings_manager.get("productivity.search_folders", []) or []:
            roots.append(Path(extra))
    except Exception:
        pass
    seen, out = set(), []
    for r in roots:
        key = str(r).lower()
        if key not in seen and r.exists():
            seen.add(key)
            out.append(r)
    return out


def _office_text(path: Path, limit: int) -> str:
    parts = []
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.endswith(".xml") and (
                n.startswith("word/document") or n.startswith("ppt/slides/slide") or n == "xl/sharedStrings.xml"
                or n == "content.xml")]
            for n in names:
                xml = z.read(n)[: limit * 4].decode("utf-8", errors="ignore")
                parts.append(re.sub(r"<[^>]+>", " ", xml))
                if sum(len(p) for p in parts) > limit:
                    break
    except Exception:
        return ""
    return " ".join(" ".join(parts).split())[:limit]


def _pdf_text(path: Path, limit: int) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        out = []
        for page in reader.pages[:40]:
            out.append(page.extract_text() or "")
            if sum(len(o) for o in out) > limit:
                break
        return " ".join(" ".join(out).split())[:limit]
    except Exception:
        return ""


def read_text(path: Path, limit: int = 400_000) -> str:
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        try:
            with open(path, "rb") as f:
                raw = f.read(limit)
            for enc in ("utf-8", "utf-16", "cp1252"):
                try:
                    return raw.decode(enc)
                except Exception:
                    continue
        except Exception:
            return ""
    if suffix in OFFICE_SUFFIXES:
        return _office_text(path, limit)
    if suffix == PDF_SUFFIX:
        return _pdf_text(path, limit)
    return ""


def _walk(roots: Iterable[Path]):
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for name in filenames:
                yield Path(dirpath) / name


def _terms(query: str) -> List[str]:
    stop = {"the", "a", "an", "file", "files", "document", "documents", "that", "which", "mentions", "mention",
            "about", "talks", "with", "has", "says", "containing", "contains", "word", "words", "my", "in", "of"}
    phrase = re.findall(r'"([^"]+)"', query)
    words = [w for w in re.findall(r"[\w@.#-]+", query.lower()) if w not in stop and len(w) > 1]
    return phrase + words


def search_contents(query: str, roots: Optional[List[Path]] = None, max_results: int = 8,
                    time_limit: float = TIME_LIMIT, max_files: int = MAX_FILES) -> SearchResult:
    terms = _terms(query)
    result = SearchResult()
    if not terms:
        return result
    deadline = time.monotonic() + time_limit
    allowed = TEXT_SUFFIXES | OFFICE_SUFFIXES | {PDF_SUFFIX}
    for path in _walk(roots if roots is not None else default_roots()):
        if time.monotonic() > deadline or result.scanned >= max_files:
            result.timed_out = True
            break
        if path.suffix.lower() not in allowed:
            continue
        try:
            st = path.stat()
        except OSError:
            continue
        if st.st_size > MAX_FILE_BYTES or st.st_size == 0:
            continue
        result.scanned += 1
        text = read_text(path)
        if not text:
            continue
        low = text.lower()
        found = [t for t in terms if t.lower() in low]
        name_hits = sum(1 for t in terms if t.lower() in path.name.lower())
        if len(found) < max(1, (len(terms) + 1) // 2) and not name_hits:
            continue
        score = len(found) / len(terms) + 0.3 * name_hits + sum(min(low.count(t.lower()), 5) for t in found) * 0.02
        first = min((low.find(t.lower()) for t in found), default=0)
        start = max(0, first - 60)
        snippet = " ".join(text[start:start + 180].split())
        result.hits.append(Hit(path, score, snippet, st.st_mtime))
    result.hits.sort(key=lambda h: (-h.score, -h.modified))
    del result.hits[max_results:]
    return result


_FIND_RX = re.compile(
    r"^(?:please\s+)?(?:find|search\s+for|search|look\s+for|which|what)\s+"
    r"(?:the\s+|a\s+|my\s+)?(?:files?|documents?|docs?|notes?|pdfs?)\s+"
    r"(?:that\s+|which\s+)?(?:mentions?|mentioning|contains?|containing|talks?\s+about|talking\s+about|about|with|says?|has)\s+(.+)$")
_IN_FILES_RX = re.compile(r"^(?:please\s+)?(?:search|look)\s+(?:inside\s+|in\s+|through\s+)?(?:my\s+)?files\s+for\s+(.+)$")


def parse_search_command(text: str) -> Optional[str]:
    clean = " ".join(re.sub(r"[?!.]+$", "", (text or "").strip().lower()).split())
    clean = re.sub(r"^(?:hey\s+)?(?:aura[\s,]+)?(?:can you\s+|could you\s+)?", "", clean)
    m = _FIND_RX.match(clean) or _IN_FILES_RX.match(clean)
    return m.group(1).strip() if m else None


def describe_result(query: str, res: SearchResult) -> str:
    if not res.hits:
        more = " (I stopped early to keep things fast)" if res.timed_out else ""
        return f"I didn't find a file mentioning “{query}” in Documents, Desktop or Downloads{more}."
    top = res.hits[0]
    others = len(res.hits) - 1
    tail = f" I found {others} more on the Workspace page." if others else ""
    return f"“{top.path.name}” mentions it: …{top.snippet}…{tail}"
