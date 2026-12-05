"""Reminders and to-dos that survive a restart (%APPDATA%\\AURA\\tasks.json).

Reminders have a due time and pop up once; to-dos are a simple checklist. Voice phrases:
"remind me to call mum at 5 pm", "remind me in 10 minutes to stretch", "remind me tomorrow
at 9 to send the report", "add milk to my to-do list", "what's on my to-do list",
"mark milk as done", "what are my reminders".
"""
from __future__ import annotations

import re
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from productivity.jsonstore import JsonStore, config_path

_WORD_NUMS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50, "sixty": 60, "half an": 0.5,
}
_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _new_id() -> str:
    return uuid.uuid4().hex[:10]


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


class TaskStore:
    """Reminders and to-dos on disk. Every method is safe to call from any thread."""

    def __init__(self, path: Optional[Path] = None):
        self._store = JsonStore(path or config_path("tasks.json"), lambda: {"reminders": [], "todos": []})
        self._lock = threading.RLock()
        self._listeners = []

    # ------------------------------------------------------------------ plumbing
    def add_listener(self, callback):
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback):
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _changed(self):
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:
                pass

    def _data(self) -> Dict[str, list]:
        data = self._store.load()
        if not isinstance(data, dict):
            data = {}
        data.setdefault("reminders", [])
        data.setdefault("todos", [])
        return data

    def _save(self, data) -> bool:
        ok = self._store.save(data)
        self._changed()
        return ok

    # ------------------------------------------------------------------ reminders
    def add_reminder(self, text: str, due: datetime) -> Dict:
        due = (due + timedelta(microseconds=500_000)).replace(microsecond=0)  # nearest second, not a second early
        item = {"id": _new_id(), "text": text.strip() or "Reminder", "due": due.isoformat(),
                "created": _now().isoformat(), "done": False, "notified": False}
        with self._lock:
            data = self._data()
            data["reminders"].append(item)
            self._save(data)
        return item

    def list_reminders(self, include_done: bool = False) -> List[Dict]:
        with self._lock:
            items = [r for r in self._data()["reminders"] if include_done or not r.get("done")]
        return sorted(items, key=lambda r: r.get("due", ""))

    def pop_due(self, now: Optional[datetime] = None) -> List[Dict]:
        """Reminders that are due and not yet shown; marks them shown (and done)."""
        now = now or _now()
        due: List[Dict] = []
        with self._lock:
            data = self._data()
            for r in data["reminders"]:
                if r.get("notified") or r.get("done"):
                    continue
                try:
                    when = datetime.fromisoformat(r["due"])
                except Exception:
                    when = now
                if when <= now:
                    r["notified"] = True
                    r["done"] = True
                    r["late"] = (now - when).total_seconds() > 120  # missed while AURA was closed
                    due.append(dict(r))
            if due:
                self._save(data)
        return due

    def snooze(self, item_id: str, minutes: int = 10) -> bool:
        with self._lock:
            data = self._data()
            for r in data["reminders"]:
                if r["id"] == item_id:
                    r["due"] = (_now() + timedelta(minutes=minutes)).isoformat()
                    r["done"] = False
                    r["notified"] = False
                    return self._save(data)
        return False

    def next_reminder(self) -> Optional[Dict]:
        items = self.list_reminders()
        return items[0] if items else None

    # ------------------------------------------------------------------ to-dos
    def add_todo(self, text: str) -> Optional[Dict]:
        clean = (text or "").strip().rstrip(".")
        if not clean:
            return None
        item = {"id": _new_id(), "text": clean[:1].upper() + clean[1:], "done": False,
                "created": _now().isoformat()}
        with self._lock:
            data = self._data()
            data["todos"].append(item)
            self._save(data)
        return item

    def list_todos(self, include_done: bool = True) -> List[Dict]:
        with self._lock:
            items = [t for t in self._data()["todos"] if include_done or not t.get("done")]
        # Open items first, then finished, each oldest first
        return sorted(items, key=lambda t: (bool(t.get("done")), t.get("created", "")))

    def set_done(self, item_id: str, done: bool = True) -> bool:
        with self._lock:
            data = self._data()
            for kind in ("todos", "reminders"):
                for item in data[kind]:
                    if item["id"] == item_id:
                        item["done"] = bool(done)
                        item["done_at"] = _now().isoformat() if done else None
                        return self._save(data)
        return False

    def rename(self, item_id: str, text: str) -> bool:
        clean = (text or "").strip()
        if not clean:
            return False
        with self._lock:
            data = self._data()
            for kind in ("todos", "reminders"):
                for item in data[kind]:
                    if item["id"] == item_id:
                        item["text"] = clean
                        return self._save(data)
        return False

    def delete(self, item_id: str) -> Optional[Dict]:
        """Removes an item and returns it (so Undo can put it back)."""
        with self._lock:
            data = self._data()
            for kind in ("todos", "reminders"):
                for i, item in enumerate(data[kind]):
                    if item["id"] == item_id:
                        removed = data[kind].pop(i)
                        removed["_kind"] = kind
                        self._save(data)
                        return removed
        return None

    def restore(self, item: Dict) -> bool:
        kind = item.pop("_kind", "todos")
        with self._lock:
            data = self._data()
            data.setdefault(kind, []).append(item)
            return self._save(data)

    def clear_done(self) -> int:
        with self._lock:
            data = self._data()
            before = len(data["todos"])
            data["todos"] = [t for t in data["todos"] if not t.get("done")]
            removed = before - len(data["todos"])
            if removed:
                self._save(data)
        return removed

    def find_open(self, words: str) -> Optional[Dict]:
        """The open to-do or reminder whose text best matches the spoken words."""
        target = set(re.findall(r"[a-z0-9]+", (words or "").lower())) - {"the", "a", "an", "my", "to", "do"}
        if not target:
            return None
        best, best_score = None, 0.0
        for item in self.list_todos(include_done=False) + self.list_reminders():
            have = set(re.findall(r"[a-z0-9]+", item["text"].lower()))
            score = len(target & have) / max(1, len(target))
            if score > best_score:
                best, best_score = item, score
        return best if best_score >= 0.5 else None


# ---------------------------------------------------------------------- parsing
def _norm_numbers(text: str) -> str:
    for w, n in sorted(_WORD_NUMS.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf"\b{w}\b", str(n), text)
    return text


def _parse_clock(hour: str, minute: Optional[str], ampm: Optional[str]) -> Optional[Tuple[int, int]]:
    h = int(hour)
    m = int(minute) if minute else 0
    ap = (ampm or "").replace(".", "").lower()
    if ap.startswith("p") and h < 12:
        h += 12
    elif ap.startswith("a") and h == 12:
        h = 0
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return h, m


_CLOCK = r"(?:at\s+)?(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?|am|pm)?"


def parse_when(text: str, now: Optional[datetime] = None) -> Tuple[Optional[datetime], str]:
    """Find a time in the text. Returns (when, text with the time words removed)."""
    now = now or _now()
    t = _norm_numbers(" " + text.lower() + " ")

    m = re.search(r"\bin\s+(\d+(?:\.\d+)?)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)\b", t)
    if m:
        val, unit = float(m.group(1)), m.group(2)
        delta = (timedelta(seconds=val) if unit.startswith("s") else timedelta(minutes=val) if unit.startswith("m")
                 else timedelta(hours=val) if unit.startswith("h") else timedelta(days=val))
        return now + delta, (t[:m.start()] + " " + t[m.end():]).strip()

    day_offset = None
    rest = t
    dm = re.search(r"\b(today|tonight|tomorrow|day after tomorrow|(?:on\s+)?(?:next\s+)?(" + "|".join(_DAYS) + r"))\b", t)
    if dm:
        word = dm.group(1)
        if "day after" in word:
            day_offset = 2
        elif "tomorrow" in word:
            day_offset = 1
        elif word in ("today", "tonight"):
            day_offset = 0
        elif dm.group(2):
            target = _DAYS.index(dm.group(2))
            day_offset = (target - now.weekday()) % 7 or 7
        rest = rest[:dm.start()] + " " + rest[dm.end():]

    clock = None
    # Only treat a number as a time when "at", a colon or am/pm makes it clear ("buy 2 apples" isn't a time)
    cm = next((c for c in re.finditer(r"\b" + _CLOCK + r"(?=\s|$)", rest)
               if c.group(0).startswith("at") or c.group(2) or c.group(3)), None)
    if cm:
        clock = _parse_clock(cm.group(1), cm.group(2), cm.group(3))
        if clock:
            rest = rest[:cm.start()] + " " + rest[cm.end():]
    if "noon" in rest:
        clock, rest = (12, 0), rest.replace("noon", " ")
    elif "midnight" in rest:
        clock, rest = (0, 0), rest.replace("midnight", " ")
    elif clock is None and dm and "tonight" in dm.group(1):
        clock = (20, 0)
    elif clock is None and re.search(r"\bthis evening\b", rest):
        clock, rest = (18, 0), rest.replace("this evening", " ")
    elif clock is None and re.search(r"\bthis afternoon\b", rest):
        clock, rest = (15, 0), rest.replace("this afternoon", " ")

    if clock is None and day_offset is None:
        return None, text
    if clock is None:
        clock = (9, 0)  # "tomorrow" alone means the morning
    when = now.replace(hour=clock[0], minute=clock[1], second=0)
    if day_offset is not None:
        when = (now + timedelta(days=day_offset)).replace(hour=clock[0], minute=clock[1], second=0)
    elif when <= now:
        # "at 9" said at 10 am means 9 pm if am/pm wasn't said, otherwise tomorrow
        if cm and not cm.group(3) and clock[0] < 12 and when + timedelta(hours=12) > now:
            when += timedelta(hours=12)
        else:
            when += timedelta(days=1)
    return when, " ".join(rest.split())


def _clean_label(text: str) -> str:
    text = text.strip()
    while True:  # "for to lock the door" -> "lock the door"
        stripped = re.sub(r"^(?:to|about|that|for)\s+", "", text)
        if stripped == text:
            break
        text = stripped
    text = re.sub(r"\s+(?:to|at|on|for)$", "", text)
    text = re.sub(r"\bmy\b", "your", text)
    return text.strip(" .,") or "Reminder"


def parse_reminder(text: str, now: Optional[datetime] = None) -> Optional[Tuple[datetime, str]]:
    """'remind me to X at 5pm' -> (when, 'X'). None when it isn't a dated reminder."""
    clean = re.sub(r"[!?]+", " ", (text or "").strip())
    m = re.search(r"\b(?:remind\s+me|set\s+(?:a\s+)?reminder|add\s+(?:a\s+)?reminder|reminder)\b(.*)$", clean, re.I)
    if not m:
        return None
    body = m.group(1)
    when, rest = parse_when(body, now)
    if when is None:
        return None
    return when, _keep_case(_clean_label(rest), body)


def parse_quick_add(text: str, now: Optional[datetime] = None) -> Optional[Tuple[datetime, str]]:
    """The dashboard's quick-add box: "remind me to X at 5", or just "call Sam at 5 pm" / "stretch in 20
    minutes". Returns (when, label), or None for a plain to-do."""
    parsed = parse_reminder(text, now)
    if parsed is not None:
        return parsed
    when, rest = parse_when(text or "", now)
    if when is None:
        return None
    return when, _keep_case(_clean_label(rest), text)


def _keep_case(label: str, original: str) -> str:
    """parse_when works in lower case; put back the capitals the user typed ("call Sam", "PR review")."""
    cased = {}
    for word in (original or "").split():
        bare = word.strip(".,!?")
        cased.setdefault(bare.lower(), bare)
    return " ".join(w if w == "your" else cased.get(w, w) for w in label.split())


_TODO_ADD = [
    re.compile(r"^(?:please\s+)?add\s+(.+?)\s+to\s+(?:my\s+|the\s+)?(?:to[\s-]?do|todo|task|shopping)(?:\s+list)?$"),
    re.compile(r"^(?:please\s+)?(?:add|create|new)\s+(?:a\s+)?(?:to[\s-]?do|todo|task)(?:\s+item)?\s*(?:to|for|:)?\s+(.+)$"),
    re.compile(r"^(?:to[\s-]?do|todo)\s*:?\s+(.+)$"),
    re.compile(r"^put\s+(.+?)\s+on\s+(?:my\s+|the\s+)?(?:to[\s-]?do\s+)?list$"),
]
_TODO_DONE = re.compile(r"^(?:mark|tick|check)\s+(?:off\s+)?(.+?)\s+(?:as\s+)?(?:done|complete|completed|finished)$|"
                        r"^(?:i\s+(?:have\s+)?(?:finished|completed|done)|complete|finish|tick\s+off|check\s+off)\s+(.+)$")
_TODO_LIST = re.compile(r"\b(?:what(?:'s| is| are)?|show|read|list|tell me)\b.*\b(?:to[\s-]?do|todo|tasks?|my list)\b")
_REMINDER_LIST = re.compile(r"\b(?:what(?:'s| is| are)?|show|read|list|any)\b.*\breminders?\b")


def parse_task_command(text: str) -> Optional[Tuple[str, str]]:
    """('todo_add', text) / ('todo_done', words) / ('todo_list', '') / ('reminder_list', '') or None."""
    clean = " ".join(re.sub(r"[.!?]+$", "", (text or "").strip().lower()).split())
    clean = re.sub(r"^(?:hey\s+)?(?:aura[\s,]+)?(?:please\s+)?(?:can you\s+|could you\s+)?", "", clean)
    for rx in _TODO_ADD:
        m = rx.match(clean)
        if m:
            return "todo_add", m.group(1).strip()
    m = _TODO_DONE.match(clean)
    if m:
        words = (m.group(1) or m.group(2) or "").strip()
        if words and not words.startswith(("the timer", "work", "talking")):
            return "todo_done", words
    if _REMINDER_LIST.search(clean):
        return "reminder_list", ""
    if _TODO_LIST.search(clean) and not clean.startswith(("how", "why")):
        return "todo_list", ""
    return None


def describe_due(due_iso: str, now: Optional[datetime] = None) -> str:
    now = now or _now()
    try:
        when = datetime.fromisoformat(due_iso)
    except Exception:
        return due_iso
    clock = when.strftime("%I:%M %p").lstrip("0")
    if when.date() == now.date():
        return f"today at {clock}"
    if when.date() == (now + timedelta(days=1)).date():
        return f"tomorrow at {clock}"
    if 0 < (when.date() - now.date()).days < 7:
        return f"{when.strftime('%A')} at {clock}"
    return f"{when.strftime('%d %b').lstrip('0')} at {clock}"


def describe_from_now(due_iso: str, now: Optional[datetime] = None) -> str:
    """For the reply when a reminder is set: 'in 10 seconds', 'in 20 minutes, at 3:15 PM', else describe_due.
    (Lists use describe_due, which doesn't go stale while it's on screen.)"""
    now = now or datetime.now()
    try:
        when = datetime.fromisoformat(due_iso)
    except Exception:
        return describe_due(due_iso, now)
    secs = round((when - now).total_seconds())
    if 0 <= secs < 60:
        nice = 5 * round(secs / 5)
        if secs >= 8 and abs(secs - nice) <= 1:  # "in 10 seconds" said a moment ago is still "10", not "9"
            secs = nice
        return f"in {secs} second{'s' if secs != 1 else ''}"
    if 0 < secs < 3600:
        mins = round(secs / 60)
        return f"in {mins} minute{'s' if mins != 1 else ''}, at {when.strftime('%I:%M %p').lstrip('0')}"
    return describe_due(due_iso, now)


def seconds_until_next(store: "TaskStore", now: Optional[datetime] = None, longest: float = 10.0) -> float:
    """How long the reminder loop can sleep: until the next reminder is due, at most `longest` seconds."""
    now = now or _now()
    nxt = store.next_reminder()
    if not nxt:
        return longest
    try:
        wait = (datetime.fromisoformat(nxt["due"]) - now).total_seconds()
    except Exception:
        return longest
    return max(0.2, min(longest, wait))


task_store = TaskStore()
