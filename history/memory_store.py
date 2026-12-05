"""
Lightweight SQLite FTS5 Long-Term Memory Store for AURA.
Stores past conversation Q&As and user facts in %APPDATA%\\AURA\\aura_memory.db
for fast offline & hybrid contextual recall across app restarts.
"""

import re
import sqlite3
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict

from settings.database import get_config_dir

logger = logging.getLogger("AURA.MemoryStore")

_STOPWORDS = frozenset({
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "the", "and", "for", "with", "that", "this", "from", "have", "has", "had",
    "was", "were", "are", "been", "being", "will", "would", "could", "should",
    "can", "did", "does", "you", "your", "mine", "about", "into", "please",
    "tell", "aura", "remember", "earlier", "before", "last", "time", "said",
})


def get_memory_db_path() -> Path:
    """Return default SQLite memory database path inside config directory."""
    return get_config_dir() / "aura_memory.db"


class MemoryStore:
    """Thread-safe SQLite FTS5 store for persistent conversational recall and user facts."""

    def __init__(self, db_path: Optional[Path] = None, max_rows: int = 2000):
        self.db_path = Path(db_path) if db_path else get_memory_db_path()
        self.max_rows = max_rows
        self._lock = threading.Lock()
        self._last_pair: Optional[tuple] = None
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            try:
                with self._connect() as conn:
                    conn.execute(
                        """
                        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                            kind UNINDEXED,
                            question,
                            answer,
                            created_at UNINDEXED,
                            tokenize='porter unicode61'
                        )
                        """
                    )
                    conn.commit()
            except Exception as e:
                logger.error("Failed to initialize FTS5 memory store (%s): %s", self.db_path, e)

    def index_turn(self, question: str, answer: str, kind: str = "turn") -> bool:
        """Persist a meaningful Q&A turn into the FTS5 index."""
        q = (question or "").strip()
        a = (answer or "").strip()
        if not q or not a:
            return False
        if q in ("[Voice Query]", "Hold your shortcut button and ask a question...", "Listening..."):
            return False
        if len(a) < 4:
            return False

        pair = (q, a)
        with self._lock:
            if self._last_pair == pair:
                return False
            self._last_pair = pair
            ts = datetime.now().isoformat(timespec="seconds")
            try:
                with self._connect() as conn:
                    conn.execute(
                        "INSERT INTO memories_fts(kind, question, answer, created_at) VALUES (?, ?, ?, ?)",
                        (kind, q[:600], a[:1200], ts),
                    )
                    # Cap total rows smoothly to keep disk and FTS lookups tiny
                    cur = conn.execute("SELECT COUNT(*) FROM memories_fts")
                    total = cur.fetchone()[0]
                    if total > self.max_rows:
                        excess = total - self.max_rows
                        conn.execute(
                            "DELETE FROM memories_fts WHERE rowid IN (SELECT rowid FROM memories_fts ORDER BY rowid ASC LIMIT ?)",
                            (excess,),
                        )
                    conn.commit()
                return True
            except Exception as e:
                logger.debug("Memory index insert failed: %s", e)
                return False

    def save_fact(self, fact: str) -> bool:
        """Persist an explicit user fact or preference for priority recall."""
        clean = (fact or "").strip()
        if len(clean) < 3:
            return False
        return self.index_turn(question="User remembered preference/fact", answer=clean, kind="fact")

    @staticmethod
    def _extract_fts_terms(query: str) -> List[str]:
        tokens = re.findall(r"[a-zA-Z0-9_]{3,}", (query or "").lower())
        filtered: List[str] = []
        seen = set()
        for tok in tokens:
            if tok in _STOPWORDS or tok in seen:
                continue
            seen.add(tok)
            filtered.append(tok)
            if len(filtered) >= 6:
                break
        return filtered

    def recall(self, query: str, limit: int = 2) -> List[Dict[str, str]]:
        """Retrieve top relevant past Q&A turns or facts matching the user's query."""
        terms = self._extract_fts_terms(query)
        if not terms:
            return []

        match_expr = " OR ".join(f'"{t}"' for t in terms)
        with self._lock:
            try:
                with self._connect() as conn:
                    rows = conn.execute(
                        """
                        SELECT kind, question, answer, created_at
                        FROM memories_fts
                        WHERE memories_fts MATCH ?
                        ORDER BY (CASE WHEN kind = 'fact' THEN -2.0 ELSE 0.0 END) + bm25(memories_fts) ASC
                        LIMIT ?
                        """,
                        (match_expr, max(1, int(limit))),
                    ).fetchall()
                    return [
                        {
                            "kind": str(r["kind"]),
                            "question": str(r["question"]),
                            "answer": str(r["answer"]),
                            "created_at": str(r["created_at"]),
                        }
                        for r in rows
                    ]
            except Exception as e:
                logger.debug("Memory recall error: %s", e)
                return []

    # ------------------------------------------------------------------ Memory page
    def list_entries(self, kind: Optional[str] = None, search: str = "", limit: int = 300) -> List[Dict[str, str]]:
        """Newest first, for the Memory page. kind: 'fact', 'turn' or None for both."""
        clauses, params = [], []
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if search.strip():
            clauses.append("(question LIKE ? OR answer LIKE ?)")
            like = f"%{search.strip()}%"
            params += [like, like]
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._lock:
            try:
                with self._connect() as conn:
                    rows = conn.execute(
                        f"SELECT rowid, kind, question, answer, created_at FROM memories_fts {where} "
                        "ORDER BY rowid DESC LIMIT ?", (*params, max(1, int(limit)))).fetchall()
                    return [{"id": int(r["rowid"]), "kind": str(r["kind"]), "question": str(r["question"]),
                             "answer": str(r["answer"]), "created_at": str(r["created_at"])} for r in rows]
            except Exception as e:
                logger.debug("Memory list failed: %s", e)
                return []

    def update_entry(self, entry_id: int, answer: str, question: Optional[str] = None) -> bool:
        text = (answer or "").strip()
        if not text:
            return self.delete_entry(entry_id)
        with self._lock:
            self._last_pair = None
            try:
                with self._connect() as conn:
                    if question is None:
                        cur = conn.execute("UPDATE memories_fts SET answer = ? WHERE rowid = ?",
                                           (text[:1200], int(entry_id)))
                    else:
                        cur = conn.execute("UPDATE memories_fts SET question = ?, answer = ? WHERE rowid = ?",
                                           (question.strip()[:600], text[:1200], int(entry_id)))
                    conn.commit()
                    return cur.rowcount > 0
            except Exception as e:
                logger.debug("Memory update failed: %s", e)
                return False

    def delete_entry(self, entry_id: int) -> bool:
        with self._lock:
            self._last_pair = None
            try:
                with self._connect() as conn:
                    cur = conn.execute("DELETE FROM memories_fts WHERE rowid = ?", (int(entry_id),))
                    conn.commit()
                    return cur.rowcount > 0
            except Exception as e:
                logger.debug("Memory delete failed: %s", e)
                return False

    def forget_matching(self, text: str) -> int:
        """'Forget that I like tea': delete saved facts that contain these words."""
        words = [w for w in self._extract_fts_terms(text)]
        if not words:
            return 0
        removed = 0
        for entry in self.list_entries(kind="fact", limit=2000):
            body = entry["answer"].lower()
            if all(w in body for w in words):
                removed += int(self.delete_entry(entry["id"]))
        return removed

    def count(self) -> int:
        with self._lock:
            try:
                with self._connect() as conn:
                    return int(conn.execute("SELECT COUNT(*) FROM memories_fts").fetchone()[0])
            except Exception:
                return 0

    def clear(self) -> None:
        with self._lock:
            self._last_pair = None
            try:
                with self._connect() as conn:
                    conn.execute("DELETE FROM memories_fts")
                    conn.commit()
            except Exception as e:
                logger.debug("Memory clear failed: %s", e)


memory_store = MemoryStore()
