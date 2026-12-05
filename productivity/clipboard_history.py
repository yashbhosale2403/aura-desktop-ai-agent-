"""Clipboard history, kept in memory only (never written to disk).

"paste what I copied before that" pastes the second-newest item; "show my clipboard history"
opens the Workspace page. Text that password managers mark as private
(ExcludeClipboardContentFromMonitorProcessing) and AURA's own clipboard writes are skipped.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Callable, Dict, List, Optional

MAX_ITEMS = 25
MAX_CHARS = 20000

_ORDINALS = {"last": 0, "latest": 0, "first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4,
             "2nd": 1, "3rd": 2, "4th": 3, "5th": 4}


def _private_format_on_clipboard() -> bool:
    """True when the app that copied asked clipboard monitors to ignore it (password managers do)."""
    try:
        import win32clipboard
        fmt = win32clipboard.RegisterClipboardFormat("ExcludeClipboardContentFromMonitorProcessing")
        win32clipboard.OpenClipboard()
        try:
            return bool(win32clipboard.IsClipboardFormatAvailable(fmt))
        finally:
            win32clipboard.CloseClipboard()
    except Exception:
        return False


class ClipboardHistory:
    def __init__(self, max_items: int = MAX_ITEMS):
        self.max_items = max_items
        self._items: List[Dict] = []
        self._lock = threading.Lock()
        self._listeners: List[Callable[[], None]] = []
        self.enabled = True

    def add_listener(self, cb):
        if cb not in self._listeners:
            self._listeners.append(cb)

    def _changed(self):
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:
                pass

    def record(self, text: str, source: str = "") -> bool:
        """Remember a copied text. Returns False when it was skipped."""
        if not self.enabled:
            return False
        clean = (text or "").strip("\r\n")
        if not clean.strip() or len(clean) > MAX_CHARS:
            return False
        with self._lock:
            # The same text again moves to the top instead of repeating
            self._items = [i for i in self._items if i["text"] != clean]
            self._items.insert(0, {"text": clean, "time": time.time(), "source": source})
            del self._items[self.max_items:]
        self._changed()
        return True

    def capture_now(self) -> bool:
        """Read the system clipboard after a change notification and remember it if allowed."""
        from ai.system_actions import SystemActionDispatcher as D
        if D.is_own_clipboard_change() or _private_format_on_clipboard():
            return False
        return self.record(D.get_clipboard_text_raw(max_chars=MAX_CHARS + 1))

    def items(self) -> List[Dict]:
        with self._lock:
            return [dict(i) for i in self._items]

    def get(self, index: int) -> Optional[str]:
        with self._lock:
            if 0 <= index < len(self._items):
                return self._items[index]["text"]
        return None

    def remove(self, index: int) -> bool:
        with self._lock:
            if 0 <= index < len(self._items):
                self._items.pop(index)
                ok = True
            else:
                ok = False
        if ok:
            self._changed()
        return ok

    def clear(self):
        with self._lock:
            self._items.clear()
        self._changed()

    def paste(self, index: int) -> tuple:
        """Put item `index` on the clipboard and paste it into the window behind AURA."""
        text = self.get(index)
        if text is None:
            return False, "There isn't anything that far back in your clipboard history."
        from ai.system_actions import SystemActionDispatcher as D
        ok = D.replace_selection_with_text(text)
        preview = text if len(text) <= 60 else text[:57] + "..."
        return ok, (f"Pasted: {preview}" if ok else "I couldn't paste into the window behind AURA.")


_PASTE_RX = re.compile(
    r"^(?:please\s+)?paste\s+(?:what\s+i\s+copied\s+|the\s+(?:thing|text)\s+i\s+copied\s+)?"
    r"(?P<rest>.*)$")


def parse_clipboard_command(text: str) -> Optional[tuple]:
    """('paste', index) / ('show', 0) / ('clear', 0) or None."""
    clean = " ".join(re.sub(r"[.!?,]+", " ", (text or "").lower()).split())
    clean = re.sub(r"^(?:hey\s+)?(?:aura\s+)?(?:please\s+)?(?:can you\s+)?", "", clean)
    if re.search(r"\b(?:show|open|list)\b.*\bclipboard\s+history\b", clean):
        return "show", 0
    if re.search(r"\bclear\b.*\bclipboard\s+history\b", clean):
        return "clear", 0
    if not clean.startswith("paste"):
        return None
    if re.search(r"before\s+(?:that|the\s+last\s+one|last)|previous|one\s+before|earlier\s+one", clean):
        return "paste", 1
    m = re.search(r"\b(last|latest|first|second|third|fourth|fifth|2nd|3rd|4th|5th)\b", clean)
    if m and ("copied" in clean or "clipboard" in clean or "item" in clean or "thing" in clean):
        return "paste", _ORDINALS[m.group(1)]
    m = re.search(r"\b(?:item|number|entry)\s+(\d+)\b", clean)
    if m and "clipboard" in clean and int(m.group(1)) >= 1:
        return "paste", int(m.group(1)) - 1
    m = re.search(r"\b(\d+)\s+(?:items?|things?|copies)\s+(?:ago|back)\b", clean)
    if m:
        return "paste", int(m.group(1))
    return None


clipboard_history = ClipboardHistory()
