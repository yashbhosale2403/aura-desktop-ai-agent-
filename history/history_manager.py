"""
Conversation History Manager for AURA.
Persists questions and answers to %APPDATA%\\AURA\\history.json.
Provides thread-safe atomic reading, writing, searching, deletion,
conversation/topic grouping, and clean export.
"""

import os
import json
import uuid
import logging
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable, Tuple
from settings.database import get_config_dir

logger = logging.getLogger("AURA.History")


def get_history_file_path() -> Path:
    """Return default history file location in %APPDATA%\\AURA\\history.json."""
    return get_config_dir() / "history.json"


def _extract_turn_datetime_info(turn: Dict[str, Any]) -> tuple:
    """
    Extract (date_str, time_str, full_str) from a turn dictionary.
    Example: ('2026-11-25', '05:07:15 PM', 'Nov 25, 2026 at 05:07:15 PM')
    """
    iso_ts = turn.get("timestamp")
    if iso_ts:
        try:
            dt = datetime.fromisoformat(iso_ts)
            return (
                dt.strftime("%Y-%m-%d"),
                dt.strftime("%I:%M:%S %p"),
                dt.strftime("%b %d, %Y at %I:%M:%S %p")
            )
        except Exception:
            pass

    fmt = turn.get("formatted_time", "")
    short = turn.get("time_short", "")
    return (fmt or "N/A", short or fmt or "N/A", fmt or short or "N/A")


class HistoryManager:
    """Manages persistent conversation history grouped by conversation/topic sessions."""

    def __init__(self, file_path: Optional[Path] = None, max_entries: int = 500,
                 retain_check: Optional[Callable[[], bool]] = None):
        self._use_global_memory = file_path is None
        # Decides whether turns are written to disk and the memory index. The app's own
        # instance follows Settings > Privacy > "Save conversation transcripts".
        self._retain_check = retain_check
        self.file_path = file_path or get_history_file_path()
        self.max_entries = max_entries
        self._lock = threading.Lock()
        self._entries: List[Dict[str, Any]] = []
        self._listeners: List[Callable[[], None]] = []

        # Current active conversation / topic session
        self._current_conversation_id = str(uuid.uuid4())
        self._current_conversation_title: Optional[str] = None

        self.load()

    def load(self) -> List[Dict[str, Any]]:
        """Load conversation entries from JSON file."""
        with self._lock:
            if not self.file_path.exists():
                self._entries = []
                return []

            try:
                with open(self.file_path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        self._entries = data
                    else:
                        self._entries = []
            except Exception as e:
                logger.error("Failed to read history file (%s): %s", self.file_path, e)
                self._entries = []

            return list(self._entries)

    def _save_atomic(self) -> bool:
        """Write current entries atomically to disk (caller must hold _lock)."""
        temp_file = self.file_path.with_suffix(".tmp")
        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            saved = [e for e in self._entries if not e.get("session_only")]
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(saved, f, indent=2, ensure_ascii=False)
            temp_file.replace(self.file_path)
            return True
        except Exception as e:
            logger.error("Failed to write history file atomically: %s", e)
            if temp_file.exists():
                try:
                    temp_file.unlink()
                except Exception:
                    pass
            return False

    def start_new_conversation(self, initial_title: Optional[str] = None) -> str:
        """Start a new distinct conversation topic."""
        with self._lock:
            self._current_conversation_id = str(uuid.uuid4())
            self._current_conversation_title = initial_title

        logger.info("Started new conversation session: %s", self._current_conversation_id)
        self._notify_listeners()
        return self._current_conversation_id

    @property
    def current_conversation_id(self) -> str:
        with self._lock:
            return self._current_conversation_id

    @property
    def current_conversation_title(self) -> str:
        with self._lock:
            return self._current_conversation_title or "Current Topic"

    def add_turn(self, user_text: str, assistant_text: str, audio_chunks: Optional[list] = None) -> Optional[Dict[str, Any]]:
        """Convenience alias for recording conversation turn."""
        return self.add_entry(question=user_text, answer=assistant_text)

    def _retain_transcripts(self) -> bool:
        if self._retain_check is not None:
            try:
                return bool(self._retain_check())
            except Exception:
                return False
        if not self._use_global_memory:
            return True
        try:
            from settings.settings_manager import settings_manager
            return bool(settings_manager.get("privacy.retain_transcripts", True))
        except Exception:
            return False

    def add_entry(self, question: str, answer: str) -> Optional[Dict[str, Any]]:
        """
        Record a completed conversation turn.
        Returns the created entry dictionary, or None if skipped.
        """
        q = (question or "").strip()
        a = (answer or "").strip()

        # A turn with no answer (cancelled, failed or silent) is not worth keeping
        if not a:
            return None
        if a in ("...", "Thinking...", "Listening..."):
            return None

        # Filter out common UI placeholder strings for questions
        if q in ("Hold your shortcut button and ask a question...", "Listening..."):
            q = "[Voice Query]"

        if not q:
            q = "[Voice Query]"

        retain = self._retain_transcripts()
        now = datetime.now()
        entry_id = str(uuid.uuid4())

        with self._lock:
            # Set topic title from first turn if not already set
            if not self._current_conversation_title:
                clean_q = q if q != "[Voice Query]" else (a[:50] or "Voice Query")
                self._current_conversation_title = clean_q[:50] + ("..." if len(clean_q) > 50 else "")

            entry = {
                "id": entry_id,
                "conversation_id": self._current_conversation_id,
                "conversation_title": self._current_conversation_title,
                "timestamp": now.isoformat(),
                "formatted_time": now.strftime("%b %d, %Y, %I:%M %p"),
                "time_short": now.strftime("%I:%M %p"),
                "question": q,
                "answer": a
            }
            if not retain:
                # Shown in this session's dashboard only; never written to disk or the memory index
                entry["session_only"] = True

            # Prevent duplicate identical consecutive entries
            if self._entries:
                last = self._entries[0]
                if last.get("question") == q and last.get("answer") == a:
                    logger.debug("Duplicate consecutive history entry ignored.")
                    return None

            # Insert at beginning so newest is first
            self._entries.insert(0, entry)

            # Cap at max entries to prevent unbounded growth
            if len(self._entries) > self.max_entries:
                self._entries = self._entries[:self.max_entries]

            if retain:
                self._save_atomic()

        if not retain:
            logger.info("Transcript saving is off: turn kept for this session only.")
            self._notify_listeners()
            return entry

        logger.info("Recorded conversation history: Q='%s' | A='%s'", q[:40], a[:40])
        if self._use_global_memory:
            try:
                from history.memory_store import memory_store
                memory_store.index_turn(q, a)
            except Exception:
                pass
        self._notify_listeners()
        return entry

    @staticmethod
    def _matches_date(iso_or_str: Optional[str], date_filter: str) -> bool:
        """Check if an ISO timestamp or formatted date string matches the date filter."""
        if not date_filter or date_filter.lower() == "all":
            return True

        filter_clean = date_filter.lower().strip()
        dt: Optional[datetime] = None
        if iso_or_str:
            try:
                dt = datetime.fromisoformat(iso_or_str)
            except Exception:
                pass
            if dt is None:
                try:
                    dt = datetime.strptime(iso_or_str.strip(), "%b %d, %Y, %I:%M %p")
                except Exception:
                    pass

        if dt is None:
            return True

        now = datetime.now()
        entry_date = dt.date()
        today = now.date()
        yesterday = today - timedelta(days=1)

        if filter_clean == "today":
            return entry_date == today
        elif filter_clean == "yesterday":
            return entry_date == yesterday
        elif filter_clean in ("this_week", "this week", "week"):
            delta_days = (today - entry_date).days
            return 0 <= delta_days <= 7
        return True

    def get_entries(self, search_query: str = "", date_filter: str = "all", limit: int = 500) -> List[Dict[str, Any]]:
        """Return raw conversation entries, newest first, optionally filtered by search text and date."""
        with self._lock:
            entries = list(self._entries)

        if date_filter and date_filter.lower() != "all":
            entries = [
                e for e in entries
                if self._matches_date(e.get("timestamp") or e.get("formatted_time"), date_filter)
            ]

        if search_query:
            q_lower = search_query.lower()
            entries = [
                e for e in entries
                if q_lower in e.get("question", "").lower() or q_lower in e.get("answer", "").lower()
            ]

        return entries[:limit]

    def get_conversations(self, search_query: str = "", date_filter: str = "all") -> List[Dict[str, Any]]:
        """
        Return conversation sessions grouped with their turns, newest conversation first.
        Each conversation dictionary contains:
            - id: str
            - title: str
            - started_at: str
            - time_short: str
            - turns_count: int
            - turns: List[Dict[str, Any]] (chronological turns within the conversation)
        """
        with self._lock:
            entries = list(self._entries)

        # Group turns by conversation_id preserving newest-first order of conversations
        conv_dict: Dict[str, Dict[str, Any]] = {}
        for entry in entries:
            c_id = entry.get("conversation_id")
            if not c_id:
                # Backwards compatibility: assign legacy bucket if entry lacks conversation_id
                c_id = f"legacy_{entry.get('formatted_time', '')[:12].strip()}"
                entry["conversation_id"] = c_id

            c_title = entry.get("conversation_title")
            if not c_title:
                q_text = entry.get("question", "")
                c_title = q_text[:50] + ("..." if len(q_text) > 50 else "") if q_text else "Conversation"

            if c_id not in conv_dict:
                conv_dict[c_id] = {
                    "id": c_id,
                    "title": c_title,
                    "started_at": entry.get("formatted_time", ""),
                    "time_short": entry.get("time_short", ""),
                    "timestamp": entry.get("timestamp", ""),
                    "turns": []
                }
            conv_dict[c_id]["turns"].append(entry)

        conv_list = []
        for c in conv_dict.values():
            # Turns are currently in newest-first order; reverse to chronological for reading flow
            c["turns"] = list(reversed(c["turns"]))
            c["turns_count"] = len(c["turns"])
            # Only set title from first turn if not already explicitly titled
            if not c.get("title") or c.get("title") in ("Conversation", "Current Topic", "Topic"):
                if c["turns"]:
                    first_q = c["turns"][0].get("question", "")
                    if first_q and first_q != "[Voice Query]":
                        c["title"] = first_q[:50] + ("..." if len(first_q) > 50 else "")
            conv_list.append(c)

        if date_filter and date_filter.lower() != "all":
            conv_list = [
                c for c in conv_list
                if self._matches_date(c.get("timestamp") or c.get("started_at"), date_filter)
            ]

        if search_query:
            q_lower = search_query.lower().strip()
            filtered = []
            for c in conv_list:
                matching_turns = [
                    t for t in c["turns"]
                    if q_lower in t.get("question", "").lower() or q_lower in t.get("answer", "").lower()
                ]
                if matching_turns or q_lower in c.get("title", "").lower():
                    c_copy = dict(c)
                    c_copy["turns"] = matching_turns if matching_turns else c["turns"]
                    c_copy["turns_count"] = len(c_copy["turns"])
                    filtered.append(c_copy)
            return filtered

        return conv_list

    def remove_entries(self, entry_id: Optional[str] = None, conversation_id: Optional[str] = None) -> List[Tuple[int, Dict[str, Any]]]:
        """Remove one turn (entry_id) or a whole topic (conversation_id).

        Returns what was removed, with each entry's old position, so restore_entries()
        can put it back (the History window's Undo).
        """
        if not entry_id and not conversation_id:
            return []
        with self._lock:
            removed: List[Tuple[int, Dict[str, Any]]] = []
            kept: List[Dict[str, Any]] = []
            for idx, e in enumerate(self._entries):
                hit = (entry_id and e.get("id") == entry_id) or (
                    conversation_id and e.get("conversation_id") == conversation_id
                )
                if hit:
                    removed.append((idx, e))
                else:
                    kept.append(e)
            if removed:
                self._entries = kept
                self._save_atomic()

        if removed:
            logger.info("Deleted %d history entr%s", len(removed), "y" if len(removed) == 1 else "ies")
            self._notify_listeners()
        return removed

    def restore_entries(self, removed: List[Tuple[int, Dict[str, Any]]]) -> bool:
        """Put back entries returned by remove_entries(), at their old positions."""
        if not removed:
            return False
        with self._lock:
            present = {e.get("id") for e in self._entries}
            restored = 0
            for idx, entry in sorted(removed, key=lambda pair: pair[0]):
                if entry.get("id") in present:
                    continue
                self._entries.insert(min(idx, len(self._entries)), entry)
                present.add(entry.get("id"))
                restored += 1
            if restored:
                self._save_atomic()
        if restored:
            logger.info("Restored %d history entr%s", restored, "y" if restored == 1 else "ies")
            self._notify_listeners()
        return restored > 0

    def delete_entry(self, entry_id: str) -> bool:
        """Remove a specific turn entry by its unique ID."""
        return bool(self.remove_entries(entry_id=entry_id))

    def delete_conversation(self, conversation_id: str) -> bool:
        """Remove all turns associated with a given conversation session."""
        return bool(self.remove_entries(conversation_id=conversation_id))

    def rename_conversation(self, conversation_id: str, new_title: str) -> bool:
        """Rename a conversation topic session and persist atomically to disk."""
        clean_title = (new_title or "").strip()
        if not clean_title:
            return False

        with self._lock:
            modified = False
            for entry in self._entries:
                if entry.get("conversation_id") == conversation_id:
                    entry["conversation_title"] = clean_title
                    modified = True

            if self._current_conversation_id == conversation_id:
                self._current_conversation_title = clean_title

            if modified:
                self._save_atomic()

        if modified:
            logger.info("Renamed conversation %s to '%s'", conversation_id, clean_title)
            self._notify_listeners()
            return True
        return False

    def clear_history(self) -> bool:
        """Clear all stored conversation history."""
        with self._lock:
            self._entries = []
            self._current_conversation_id = str(uuid.uuid4())
            self._current_conversation_title = None
            success = self._save_atomic()

        logger.info("Cleared all conversation history.")
        if self._use_global_memory:
            try:
                from history.memory_store import memory_store
                memory_store.clear()
            except Exception:
                pass
        self._notify_listeners()
        return success

    def export_as_markdown(self) -> str:
        """
        Export conversations formatted in Notion and Obsidian-ready Markdown.
        Includes YAML frontmatter, table of contents, topic metadata, and formatted turns with timestamps.
        """
        with self._lock:
            entries = list(self._entries)

        conversations = self.get_conversations()
        now_dt = datetime.now()
        date_iso = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        date_pretty = now_dt.strftime("%B %d, %Y at %I:%M %p")

        lines = [
            "---",
            "title: AURA Voice Intelligence — Conversation History",
            f"exported_at: {date_iso}",
            "source: AURA",
            "tags:",
            "  - aura",
            "  - voice-notes",
            "  - ai-transcripts",
            "  - gemini-live",
            f"total_topics: {len(conversations)}",
            f"total_turns: {len(entries)}",
            "---",
            "",
            "# ✦ AURA Voice Intelligence — Conversation History",
            f"> *Exported on {date_pretty} • {len(conversations)} Topics • {len(entries)} Turns*",
            "",
            "---",
            "",
        ]

        if not conversations:
            lines.append("*(No conversation history recorded)*\n")
            return "\n".join(lines)

        # Table of Contents
        lines.append("## Table of Contents")
        for idx, conv in enumerate(reversed(conversations), 1):
            title = conv.get("title", "Topic").replace("\n", " ").strip()
            anchor = f"topic-{idx}"
            lines.append(f"- [✦ Topic {idx}: {title}](#{anchor})")
        lines.append("")
        lines.append("---")
        lines.append("")

        # Conversations (chronological order)
        for idx, conv in enumerate(reversed(conversations), 1):
            title = conv.get("title", "Topic").replace("\n", " ").strip()
            anchor = f"topic-{idx}"
            lines.append(f'<a id="{anchor}"></a>')
            lines.append(f"## ✦ Topic {idx}: {title}")
            lines.append(f"- **Topic / Name:** `{title}`")
            lines.append(f"- **Session Started:** `{conv.get('started_at', 'N/A')}`")
            lines.append(f"- **Total Turns:** {conv.get('turns_count', 0)}")
            lines.append(f"- **Session ID:** `{conv.get('id', 'N/A')}`")
            lines.append("")

            for turn_idx, turn in enumerate(conv.get("turns", []), 1):
                date_str, time_str, full_str = _extract_turn_datetime_info(turn)
                q = turn.get("question", "").strip()
                a = turn.get("answer", "").strip()

                lines.append(f"### Turn {turn_idx} • {full_str}")
                lines.append(f"- **Topic / Name:** `{title}`")
                lines.append(f"- **Date:** `{date_str}` • **Time:** `{time_str}`")
                lines.append(f"- **Speaker Names:** User & AURA Voice Intelligence")
                lines.append("")
                lines.append("**You Asked:**")
                for ql in q.split("\n"):
                    lines.append(f"> {ql}")
                lines.append("")
                lines.append("**AURA Answer:**")
                for al in a.split("\n"):
                    lines.append(f"> {al}")
                lines.append("")
                lines.append("---")
                lines.append("")

        return "\n".join(lines).strip() + "\n"

    def export_as_json(self) -> str:
        """Export all conversation history as structured, indented JSON with name, content, date, and time."""
        with self._lock:
            entries = list(self._entries)

        conversations = self.get_conversations()
        now_dt = datetime.now()
        now_iso = now_dt.isoformat()

        augmented_convs = []
        for conv in reversed(conversations):
            conv_copy = dict(conv)
            augmented_turns = []
            for idx, turn in enumerate(conv.get("turns", []), 1):
                t_copy = dict(turn)
                date_str, time_str, full_str = _extract_turn_datetime_info(turn)
                t_copy["turn_number"] = idx
                t_copy["user_name"] = "User"
                t_copy["assistant_name"] = "AURA"
                t_copy["date"] = date_str
                t_copy["time"] = time_str
                t_copy["full_datetime"] = full_str
                t_copy["question_content"] = turn.get("question", "")
                t_copy["answer_content"] = turn.get("answer", "")
                augmented_turns.append(t_copy)
            conv_copy["turns"] = augmented_turns
            augmented_convs.append(conv_copy)

        payload = {
            "metadata": {
                "application": "AURA Voice Intelligence",
                "export_date": now_dt.strftime("%Y-%m-%d"),
                "export_time": now_dt.strftime("%I:%M:%S %p"),
                "exported_at": now_iso,
                "total_conversations": len(conversations),
                "total_turns": len(entries)
            },
            "conversations": augmented_convs
        }
        return json.dumps(payload, indent=2, ensure_ascii=False)

    def export_topic_as_markdown(self, conversation_id: str) -> str:
        """Export a single conversation topic in Notion/Obsidian-ready Markdown with name, content, date, and time."""
        conversations = self.get_conversations()
        target = next((c for c in conversations if c.get("id") == conversation_id), None)
        if not target:
            return ""

        now_dt = datetime.now()
        date_iso = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        title = target.get("title", "Topic").replace("\n", " ").strip()

        lines = [
            "---",
            f"title: 'Topic: {title}'",
            f"exported_at: {date_iso}",
            "source: AURA",
            "tags:",
            "  - aura",
            "  - voice-notes",
            f"turns: {target.get('turns_count', 0)}",
            "---",
            "",
            f"# ✦ Topic: {title}",
            f"> *Started: {target.get('started_at', 'N/A')} • {target.get('turns_count', 0)} turns*",
            "",
            "---",
            ""
        ]

        for turn_idx, turn in enumerate(target.get("turns", []), 1):
            date_str, time_str, full_str = _extract_turn_datetime_info(turn)
            q = turn.get("question", "").strip()
            a = turn.get("answer", "").strip()

            lines.append(f"### Turn {turn_idx} • {full_str}")
            lines.append(f"- **Topic / Name:** `{title}`")
            lines.append(f"- **Date:** `{date_str}` • **Time:** `{time_str}`")
            lines.append(f"- **Speaker Names:** User & AURA Voice Intelligence")
            lines.append("")
            lines.append("**You Asked:**")
            for ql in q.split("\n"):
                lines.append(f"> {ql}")
            lines.append("")
            lines.append("**AURA Answer:**")
            for al in a.split("\n"):
                lines.append(f"> {al}")
            lines.append("")
            lines.append("---")
            lines.append("")

        return "\n".join(lines).strip() + "\n"

    def export_topic_as_json(self, conversation_id: str) -> str:
        """Export a single conversation topic as formatted JSON with name, content, date, and time."""
        conversations = self.get_conversations()
        target = next((c for c in conversations if c.get("id") == conversation_id), None)
        if not target:
            return "{}"

        now_dt = datetime.now()
        now_iso = now_dt.isoformat()

        conv_copy = dict(target)
        augmented_turns = []
        for idx, turn in enumerate(target.get("turns", []), 1):
            t_copy = dict(turn)
            date_str, time_str, full_str = _extract_turn_datetime_info(turn)
            t_copy["turn_number"] = idx
            t_copy["user_name"] = "User"
            t_copy["assistant_name"] = "AURA"
            t_copy["date"] = date_str
            t_copy["time"] = time_str
            t_copy["full_datetime"] = full_str
            t_copy["question_content"] = turn.get("question", "")
            t_copy["answer_content"] = turn.get("answer", "")
            augmented_turns.append(t_copy)
        conv_copy["turns"] = augmented_turns

        payload = {
            "metadata": {
                "application": "AURA Voice Intelligence",
                "export_date": now_dt.strftime("%Y-%m-%d"),
                "export_time": now_dt.strftime("%I:%M:%S %p"),
                "exported_at": now_iso,
                "topic_id": conversation_id,
                "title": target.get("title", "Topic"),
                "turns_count": target.get("turns_count", 0)
            },
            "conversation": conv_copy
        }
        return json.dumps(payload, indent=2, ensure_ascii=False)

    def export_topic_as_text(self, conversation_id: str) -> str:
        """Export a single conversation topic as clean, human-readable plain text with name, content, date, and time."""
        conversations = self.get_conversations()
        target = next((c for c in conversations if c.get("id") == conversation_id), None)
        if not target:
            return ""

        now_dt = datetime.now()
        title = target.get("title", "Topic").replace("\n", " ").strip()
        lines = [
            "=" * 60,
            f" AURA Voice Intelligence — Topic: {title}",
            f" Export Date: {now_dt.strftime('%Y-%m-%d')} | Export Time: {now_dt.strftime('%I:%M:%S %p')}",
            f" Session Started: {target.get('started_at', 'N/A')}",
            f" Total Turns: {target.get('turns_count', 0)}",
            "=" * 60,
            ""
        ]
        for turn_idx, turn in enumerate(target.get("turns", []), 1):
            date_str, time_str, full_str = _extract_turn_datetime_info(turn)
            lines.append(f"Turn #{turn_idx} • Date: {date_str} • Time: {time_str}")
            lines.append(f"NAME: User")
            lines.append(f"YOU ASKED:\n{turn.get('question', '').strip()}")
            lines.append("")
            lines.append(f"NAME: AURA")
            lines.append(f"AURA ANSWER:\n{turn.get('answer', '').strip()}")
            lines.append("-" * 60)
            lines.append("")

        return "\n".join(lines).strip() + "\n"

    def export_as_text(self) -> str:
        """Export all entries organized per conversation session as readable text with name, content, date, and time."""
        with self._lock:
            entries = list(self._entries)

        conversations = self.get_conversations()
        now_dt = datetime.now()
        now_str = now_dt.strftime("%Y-%m-%d %I:%M:%S %p")
        lines = [
            "=" * 60,
            " AURA - Conversation History",
            f" Export Date: {now_dt.strftime('%Y-%m-%d')} | Export Time: {now_dt.strftime('%I:%M:%S %p')}",
            f" Total Conversations: {len(conversations)} | Total Turns: {len(entries)}",
            "=" * 60,
            ""
        ]

        if not conversations:
            lines.append("No conversation history recorded.")
            return "\n".join(lines)

        # Export in chronological order (oldest to newest conversation)
        for idx, conv in enumerate(reversed(conversations), 1):
            lines.append(f"CONVERSATION #{idx}: {conv.get('title', 'Topic')}")
            lines.append(f"Started: {conv.get('started_at', '')} ({conv.get('turns_count', 0)} turns)")
            lines.append("-" * 60)
            for turn_idx, turn in enumerate(conv.get("turns", []), 1):
                date_str, time_str, full_str = _extract_turn_datetime_info(turn)
                lines.append(f"Turn #{turn_idx} • Date: {date_str} • Time: {time_str}")
                lines.append(f"NAME: User")
                lines.append(f"YOU ASKED:\n{turn.get('question', '')}")
                lines.append("")
                lines.append(f"NAME: AURA")
                lines.append(f"GEMINI ANSWER:\n{turn.get('answer', '')}")
                lines.append("-" * 60)
                lines.append("")
            lines.append("=" * 60)
            lines.append("")

        return "\n".join(lines)

    def add_listener(self, callback: Callable[[], None]):
        """Register a callback for history modifications."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[], None]):
        """Unregister a history modification callback."""
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify_listeners(self):
        """Invoke all change callbacks."""
        for callback in list(self._listeners):
            try:
                callback()
            except Exception as e:
                logger.error("Error invoking history listener: %s", e)


# Global singleton instance
history_manager = HistoryManager()
