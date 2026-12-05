"""Voice phrases and AI tools for the productivity features.

`handle_utterance(text)` runs from SystemActionDispatcher.parse_and_execute (after macros, before
the general command rules) and returns what to say, or None to let the AI answer.
`execute_tool(name, args)` runs the same features for Gemini / offline function calling.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from productivity.hub import get_hub

TOOL_NAMES = (
    "add_reminder", "add_todo", "list_tasks", "complete_todo", "paste_from_clipboard_history",
    "window_layout", "save_answer_to_notes", "daily_digest", "calendar", "search_file_contents",
    "meeting_notes", "rewrite_selection", "undo_last_action", "confirm_pending_action", "set_answer_length",
    "forget_memory",
)
ROUTINE_ONLY_TOOLS = ("apply_layout", "say")


def _clean(text: str) -> str:
    return " ".join(re.sub(r"[.!?]+$", "", (text or "").strip().lower()).split())


def handle_utterance(text: str) -> Optional[str]:
    if not text or not text.strip():
        return None
    hub = get_hub()
    clean = _clean(text)

    # 1. A yes / cancel for a pending risky action, or "undo"
    from productivity.undo import classify_reply
    reply = classify_reply(clean)
    if reply == "undo":
        return hub.undo_last()
    if reply in ("yes", "no") and hub.gate.pending() is not None:
        return hub.confirm() if reply == "yes" else hub.cancel()

    # 2. Answer length ("shorter", "be more detailed")
    from productivity.answer_style import parse_length_command
    length = parse_length_command(clean)
    if length == "shorten":
        return hub.shorten_last_answer()
    if length:
        return hub.set_answer_length(length)

    # 3. Reminders and to-dos
    from productivity.tasks import parse_reminder, parse_task_command
    rem = parse_reminder(text)
    if rem:
        return hub.add_reminder(rem[1], rem[0])
    if re.match(r"^(?:please\s+)?(?:remind\s+me|set\s+a\s+reminder)\b", clean) and not re.search(
            r"\b\d+\s*(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)\b", clean):
        return "When should I remind you? For example: “remind me to call Sam at 5 pm”."
    task = parse_task_command(text)
    if task:
        kind, arg = task
        if kind == "todo_add":
            return hub.add_todo(arg)
        if kind == "todo_done":
            return hub.complete_todo(arg)
        if kind == "todo_list":
            hub.ui.show_page("tasks")
            return hub.describe_todos()
        if kind == "reminder_list":
            hub.ui.show_page("tasks")
            return hub.describe_reminders()

    # 4. Clipboard history
    from productivity.clipboard_history import parse_clipboard_command
    clip = parse_clipboard_command(clean)
    if clip:
        kind, idx = clip
        if kind == "show":
            hub.ui.show_page("workspace")
            return f"Here's your clipboard history: {len(hub.clipboard.items())} items, kept only until AURA closes."
        if kind == "clear":
            hub.clipboard.clear()
            return "Cleared your clipboard history."
        return hub.paste_history(idx)

    # 5. Window layouts
    from productivity.window_layouts import parse_layout_command
    lay = parse_layout_command(clean)
    if lay and (lay[0] == "save" or lay[1] in hub.layouts.names()):
        return hub.save_layout(lay[1]) if lay[0] == "save" else hub.apply_layout(lay[1])

    # 6. Notes and the daily digest
    from productivity.notes_export import parse_notes_command
    note = parse_notes_command(clean)
    if note == "save_answer":
        return hub.save_answer_to_notes()
    if note == "digest":
        return hub.digest()

    # 7. Calendar and mail
    from productivity.calendar_mail import parse_calendar_command
    cal = parse_calendar_command(clean)
    if cal:
        return hub.calendar_reply(*cal)

    # 8. Search inside files
    from productivity.file_search import parse_search_command
    query = parse_search_command(text)
    if query:
        msg, _hits = hub.search_files(query)
        hub.ui.show_page("search")
        return msg

    # 9. Meeting notes
    from productivity.meeting_notes import parse_meeting_command
    meet = parse_meeting_command(clean)
    if meet == "start":
        return hub.start_meeting("Lecture" if "lecture" in clean or "class" in clean else "Meeting")
    if meet == "stop":
        return hub.stop_meeting()

    # 10. Rewrite the selected text
    from productivity.text_tools import parse_rewrite_command
    rw = parse_rewrite_command(text)
    if rw:
        ok, msg = hub.rewrite_selection(rw[0], rw[1])
        return msg

    # 11. Explain an area of the screen / voice typing
    if re.search(r"\b(?:explain|capture|select|what(?:'s| is))\s+(?:this|an?|the)\s+(?:area|region|part\s+of\s+(?:the|my)\s+screen)\b", clean):
        hub.ui.request_region("")
        return "Drag over the part of the screen you mean."
    if re.fullmatch(r"(?:start\s+)?(?:voice\s+typing|dictation|dictate)(?:\s+mode)?|start\s+dictating|type\s+what\s+i\s+say", clean):
        return hub.toggle_dictation() or "Voice typing is on."

    # 12. Memory
    m = re.match(r"^(?:please\s+)?forget\s+(?:that\s+|about\s+)?(.+)$", clean)
    if m and m.group(1) not in ("it", "that", "everything"):
        from history.memory_store import memory_store
        n = memory_store.forget_matching(m.group(1))
        return f"Forgot {n} saved fact{'s' if n != 1 else ''}." if n else "I didn't have anything saved about that."
    if re.search(r"\bwhat\s+do\s+you\s+(?:remember|know)\s+about\s+me\b", clean):
        from history.memory_store import memory_store
        facts = memory_store.list_entries(kind="fact", limit=6)
        hub.ui.show_page("memory")
        if not facts:
            return "I haven't saved anything about you yet. Say “remember that …” to teach me."
        return "I remember: " + "; ".join(f["answer"] for f in facts) + "."
    return None


# ---------------------------------------------------------------------- AI tools
def execute_tool(name: str, args: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Returns None for a tool this module doesn't own."""
    if name not in TOOL_NAMES and name not in ROUTINE_ONLY_TOOLS:
        return None
    a = args or {}
    hub = get_hub()

    def ok(msg, success=True, **extra):
        return {"success": success, "message": msg, **extra}

    # Steps only routines use (the AI is not offered these)
    if name == "apply_layout":
        return ok(hub.apply_layout(str(a.get("name", ""))))
    if name == "say":
        text = str(a.get("text", "")).strip()
        if text:
            hub.ui.notify("AURA", text, "info")
            hub.ui.speak(text)
        return ok(text or "Nothing to say.", bool(text))

    if name == "add_reminder":
        from productivity.tasks import parse_when
        when, _ = parse_when(str(a.get("when", "")))
        if when is None:
            return ok("Ask the user when to remind them.", False)
        return ok(hub.add_reminder(str(a.get("text", "Reminder")), when))
    if name == "add_todo":
        return ok(hub.add_todo(str(a.get("text", ""))))
    if name == "list_tasks":
        return ok(hub.describe_todos() + " " + hub.describe_reminders())
    if name == "complete_todo":
        return ok(hub.complete_todo(str(a.get("text", ""))))
    if name == "paste_from_clipboard_history":
        return ok(hub.paste_history(int(a.get("index", 0) or 0)))
    if name == "window_layout":
        action, layout = str(a.get("action", "apply")), str(a.get("name", ""))
        return ok(hub.save_layout(layout) if action == "save" else hub.apply_layout(layout))
    if name == "save_answer_to_notes":
        return ok(hub.save_answer_to_notes())
    if name == "daily_digest":
        return ok(hub.digest())
    if name == "calendar":
        return ok(hub.calendar_reply(str(a.get("what", "next")), str(a.get("day", "today"))))
    if name == "search_file_contents":
        msg, hits = hub.search_files(str(a.get("query", "")))
        return ok(msg, files=[str(h.path) for h in hits[:5]])
    if name == "meeting_notes":
        return ok(hub.start_meeting(str(a.get("title", "Meeting"))) if a.get("action") != "stop" else hub.stop_meeting())
    if name == "rewrite_selection":
        success, msg = hub.rewrite_selection(str(a.get("mode", "grammar")), str(a.get("language", "English")))
        return ok(msg, success)
    if name == "undo_last_action":
        return ok(hub.undo_last())
    if name == "confirm_pending_action":
        return ok(hub.confirm() if a.get("confirm", True) else hub.cancel())
    if name == "set_answer_length":
        return ok(hub.set_answer_length(str(a.get("length", "normal"))))
    if name == "forget_memory":
        from history.memory_store import memory_store
        n = memory_store.forget_matching(str(a.get("text", "")))
        return ok(f"Forgot {n} saved facts.")
    return None


_SPECS: List[Dict[str, Any]] = [
    {"name": "add_reminder", "description": "Set a reminder that survives restarts. Use for 'remind me to X at/in/tomorrow...'.",
     "props": {"text": ("STRING", "What to remind about."), "when": ("STRING", "When, as spoken: 'at 5 pm', 'in 10 minutes', 'tomorrow at 9'.")},
     "required": ["text", "when"]},
    {"name": "add_todo", "description": "Add an item to the user's to-do list.",
     "props": {"text": ("STRING", "The to-do item.")}, "required": ["text"]},
    {"name": "list_tasks", "description": "Read the user's open to-dos and upcoming reminders.", "props": {}, "required": []},
    {"name": "complete_todo", "description": "Mark a to-do as done.",
     "props": {"text": ("STRING", "Words from the to-do.")}, "required": ["text"]},
    {"name": "paste_from_clipboard_history", "description": "Paste an earlier clipboard item. index 0 = latest, 1 = the one before.",
     "props": {"index": ("INTEGER", "0 for the latest copy, 1 for the one before that, ...")}, "required": ["index"]},
    {"name": "window_layout", "description": "Save the current window arrangement under a name, or restore a saved one.",
     "props": {"action": ("STRING", "'save' or 'apply'."), "name": ("STRING", "Layout name, e.g. 'coding'.")},
     "required": ["action", "name"]},
    {"name": "save_answer_to_notes", "description": "Save the last answer to the user's notes (Markdown, Obsidian or Notion).",
     "props": {}, "required": []},
    {"name": "daily_digest", "description": "Summarise the user's day: calendar, reminders, to-dos; saves a digest note.",
     "props": {}, "required": []},
    {"name": "calendar", "description": "Read the calendar or mail: what='next' (next event), 'day' (events for day), 'unread' (unread email), 'draft_reply' (draft a reply, never sends).",
     "props": {"what": ("STRING", "next, day, unread or draft_reply."), "day": ("STRING", "today or tomorrow.")},
     "required": ["what"]},
    {"name": "search_file_contents", "description": "Find files in Documents, Desktop and Downloads whose CONTENT mentions the words.",
     "props": {"query": ("STRING", "Words or a phrase to look for inside files.")}, "required": ["query"]},
    {"name": "meeting_notes", "description": "Start or stop recording meeting/lecture notes (transcript, summary, action items).",
     "props": {"action": ("STRING", "'start' or 'stop'."), "title": ("STRING", "Optional title.")}, "required": ["action"]},
    {"name": "rewrite_selection", "description": "Rewrite the text the user has selected and paste it back: grammar, improve, shorter, formal, friendly, translate; or reply/explain (shown, not pasted).",
     "props": {"mode": ("STRING", "grammar, improve, shorter, formal, friendly, translate, reply or explain."),
               "language": ("STRING", "Target language for translate.")}, "required": ["mode"]},
    {"name": "undo_last_action", "description": "Undo AURA's last action (theme, volume, window move, paste, rewrite, note, to-do).",
     "props": {}, "required": []},
    {"name": "confirm_pending_action", "description": "Only after the user clearly said yes (or no) to a question AURA asked about a risky action.",
     "props": {"confirm": ("BOOLEAN", "true if the user said yes, false to cancel.")}, "required": ["confirm"]},
    {"name": "set_answer_length", "description": "Change how long answers are from now on.",
     "props": {"length": ("STRING", "brief, normal or detailed.")}, "required": ["length"]},
    {"name": "forget_memory", "description": "Delete saved facts about the user that contain these words.",
     "props": {"text": ("STRING", "Words of the fact to forget.")}, "required": ["text"]},
]


def gemini_declarations():
    from google.genai import types
    out = []
    for spec in _SPECS:
        props = {k: types.Schema(type=t, description=d) for k, (t, d) in spec["props"].items()}
        params = types.Schema(type="OBJECT", properties=props, required=spec["required"]) if props else None
        kw = {"name": spec["name"], "description": spec["description"]}
        if params is not None:
            kw["parameters"] = params
        out.append(types.FunctionDeclaration(**kw))
    return out


def openai_schemas(names=None) -> List[Dict[str, Any]]:
    out = []
    for spec in _SPECS:
        if names is not None and spec["name"] not in names:
            continue
        out.append({"type": "function", "function": {
            "name": spec["name"], "description": spec["description"],
            "parameters": {"type": "object",
                           "properties": {k: {"type": t.lower(), "description": d} for k, (t, d) in spec["props"].items()},
                           "required": spec["required"]}}})
    return out
