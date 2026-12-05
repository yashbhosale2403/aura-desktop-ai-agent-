"""The productivity hub: one object that owns the new features and does the work for voice
commands, Gemini tool calls, Spotlight commands and dashboard buttons alike.

It is Qt-free. The app gives it a `ui` bridge (see NullUI) whose methods may be called from any
thread; the Qt side turns them into signals.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from productivity.answer_style import LABELS as LENGTH_LABELS, current_length, set_length
from productivity.brain import Brain
from productivity.clipboard_history import clipboard_history
from productivity.routines import RoutineRunner, routine_store
from productivity.tasks import describe_due, describe_from_now, seconds_until_next, task_store
from productivity.undo import confirmation_gate, undo_journal, undo_paste
from productivity.window_layouts import layout_store

logger = logging.getLogger("AURA.Productivity")


class NullUI:
    """What the hub calls on the interface. The app replaces it; tests can record calls."""

    def notify(self, title: str, message: str, kind: str = "info"): pass
    def show_page(self, name: str): pass
    def request_region(self, prompt: str = ""): pass
    def show_rewrite_menu(self): pass
    def dictation_state(self, state: str, message: str): pass
    def reminder_due(self, item: Dict): pass
    def confirm_prompt(self, question: str): pass
    def show_answer(self, question: str, answer: str, source: str = ""): pass
    def speak(self, text: str): pass
    def meeting_state(self, state: str, message: str): pass


class ProductivityHub:
    def __init__(self, brain: Optional[Brain] = None, ui=None, microphone=None, controller=None):
        self.brain = brain or Brain()
        self.ui = ui or NullUI()
        self.microphone = microphone
        self.controller = controller
        self.tasks = task_store
        self.clipboard = clipboard_history
        self.routines = routine_store
        self.layouts = layout_store
        self.undo = undo_journal
        self.gate = confirmation_gate
        self.last_question = ""
        self.last_answer = ""
        self.meeting = None
        self.dictation = None
        self._routine_runner = RoutineRunner(self.routines, self._run_routine_scheduled)
        self._reminder_thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._wake = threading.Event()  # a reminder was added or changed: re-check when the next one is due
        self.tasks.add_listener(self._wake.set)
        self.gate.add_listener(lambda p: p and self.ui.confirm_prompt(p.question))

    # ------------------------------------------------------------------ lifecycle
    def start(self, run_startup_routines: bool = True):
        self._stop.clear()
        if self._reminder_thread is None or not self._reminder_thread.is_alive():
            self._reminder_thread = threading.Thread(target=self._reminder_loop, daemon=True, name="AURA_Reminders")
            self._reminder_thread.start()
        self._routine_runner.start()
        if run_startup_routines:
            threading.Timer(4.0, self._routine_runner.run_startup).start()

    def shutdown(self):
        self._stop.set()
        self._wake.set()
        self._routine_runner.stop()
        if self.meeting is not None and self.meeting.recording:
            try:
                self.meeting.stop()
            except Exception:
                pass

    def _reminder_loop(self):
        """Sleeps until the next reminder is due (at most 10 s), so "remind me in 10 seconds" is on time."""
        while not self._stop.is_set():
            self.check_reminders()
            self._wake.wait(seconds_until_next(self.tasks))
            self._wake.clear()

    def check_reminders(self, now: Optional[datetime] = None) -> List[Dict]:
        due = self.tasks.pop_due(now)
        for item in due:
            self.ui.reminder_due(item)
        return due

    def remember_turn(self, question: str, answer: str):
        if answer and answer.strip():
            self.last_question, self.last_answer = question or "", answer

    # ------------------------------------------------------------------ reminders & to-dos
    def add_reminder(self, text: str, when: datetime) -> str:
        item = self.tasks.add_reminder(text, when)
        self.undo.record(f"the reminder to {item['text']}", lambda: self._undo_delete(item["id"], "reminder"))
        return f"Okay, I'll remind you to {item['text']} {describe_from_now(item['due'])}."

    def add_todo(self, text: str) -> str:
        item = self.tasks.add_todo(text)
        if not item:
            return "What should I add to your to-do list?"
        self.undo.record(f"adding {item['text']}", lambda: self._undo_delete(item["id"], "to-do"))
        n = len(self.tasks.list_todos(include_done=False))
        return f"Added “{item['text']}” to your to-do list. You have {n} open."

    def _undo_delete(self, item_id: str, what: str) -> Tuple[bool, str]:
        removed = self.tasks.delete(item_id)
        return (True, f"Removed that {what}.") if removed else (False, f"That {what} is already gone.")

    def complete_todo(self, words: str) -> str:
        item = self.tasks.find_open(words)
        if not item:
            return f"I couldn't find an open to-do matching “{words}”."
        self.tasks.set_done(item["id"], True)

        def _reopen():
            self.tasks.set_done(item["id"], False)
            return True, f"“{item['text']}” is open again."
        self.undo.record(f"ticking off {item['text']}", _reopen)
        left = len(self.tasks.list_todos(include_done=False))
        return f"Ticked off “{item['text']}”. {left} to go." if left else f"Ticked off “{item['text']}”. All done!"

    def describe_todos(self) -> str:
        items = self.tasks.list_todos(include_done=False)
        if not items:
            return "Your to-do list is empty."
        names = "; ".join(t["text"] for t in items[:6])
        more = f", and {len(items) - 6} more" if len(items) > 6 else ""
        return f"You have {len(items)} to-do{'s' if len(items) != 1 else ''}: {names}{more}."

    def describe_reminders(self) -> str:
        items = self.tasks.list_reminders()
        if not items:
            return "You have no reminders set."
        parts = [f"{r['text']} {describe_due(r['due'])}" for r in items[:5]]
        return "Your reminders: " + "; ".join(parts) + "."

    # ------------------------------------------------------------------ answer length
    def set_answer_length(self, length: str) -> str:
        set_length(length)
        return f"Okay, {LENGTH_LABELS.get(length, length).lower()} answers from now on."

    def shorten_last_answer(self) -> str:
        if not self.last_answer.strip():
            return "There's no answer to shorten yet."
        res = self.brain.ask("Say the same thing in one or two short sentences.", self.last_answer,
                             private=True, max_tokens=120)
        return res.text if res.ok else res.error

    # ------------------------------------------------------------------ rewrite selected text
    def rewrite_selection(self, mode: str, language: str = "English", selection: Optional[Dict] = None) -> Tuple[bool, str]:
        from ai.system_actions import SystemActionDispatcher as D
        from productivity.text_tools import MODE_BY_KEY, instruction_for, tidy_result
        rm = MODE_BY_KEY.get(mode)
        if rm is None:
            return False, f"I don't know how to '{mode}' text."
        sel = selection if selection is not None else D.capture_selection()
        text = (sel or {}).get("text", "")
        if not text.strip():
            return False, "Highlight some text first, then ask again."
        self.ui.notify("Rewrite", f"{rm.label}…", "progress")
        res = self.brain.ask(instruction_for(mode, language), text, private=True,
                             max_tokens=min(900, max(200, len(text) // 2)))
        if not res.ok:
            return False, res.error or "I couldn't rewrite that just now."
        result = tidy_result(text, res.text)
        if rm.replaces:
            hwnd = sel.get("hwnd")
            if D.replace_selection_with_text(result, hwnd=hwnd):
                self.undo.record(f"the {rm.label.lower()}", lambda: undo_paste(hwnd, f"the {rm.label.lower()}"))
                self.remember_turn(f"{rm.label}: {text[:80]}", result)
                return True, f"{rm.label}: done. Say “undo” to put the original back."
            D.copy_to_clipboard(result)
            return False, "I couldn't paste into that window, so the new text is on your clipboard."
        # reply / explain: shown, and copied for a reply
        if mode == "reply":
            D.copy_to_clipboard(result)
        self.ui.show_answer(f"{rm.label}: {text[:80]}", result, res.source)
        self.remember_turn(f"{rm.label}: {text[:80]}", result)
        return True, result

    # ------------------------------------------------------------------ explain a region / window
    def explain_image(self, image_bytes: bytes, ocr_text: str = "", prompt: str = "") -> Tuple[bool, str, str]:
        question = prompt.strip() or "Explain what this shows. If it's an error, say what it means and how to fix it."
        context = f"Text found in the image:\n{ocr_text[:3000]}" if ocr_text.strip() else "(no readable text)"
        res = self.brain.ask(question, context, private=True, max_tokens=500, image_bytes=image_bytes)
        if res.ok:
            self.remember_turn(question, res.text)
            return True, res.text, res.source
        if ocr_text.strip():  # no model could look at it, but the words are still useful
            return False, f"I couldn't analyse the picture, but here's the text in it:\n{ocr_text[:800]}", ""
        return False, res.error or "I couldn't read that area.", ""

    # ------------------------------------------------------------------ clipboard
    def paste_history(self, index: int) -> str:
        ok, msg = self.clipboard.paste(index)
        if ok:
            self.undo.record("the paste", lambda: undo_paste(None, "the paste"))
        return msg

    # ------------------------------------------------------------------ layouts
    def save_layout(self, name: str) -> str:
        return self.layouts.save_current(name)[1]

    def apply_layout(self, name: str) -> str:
        from productivity.window_layouts import list_windows
        try:
            before = [w for w in list_windows() if w["state"] != "min"]
        except Exception:
            before = []
        ok, msg = self.layouts.apply(name)
        if ok and before:
            def _restore():
                import ctypes
                u = ctypes.windll.user32
                for w in before:
                    if u.IsWindow(w["hwnd"]):
                        l, t, r, b = w["rect"]
                        u.ShowWindow(w["hwnd"], 9)
                        u.SetWindowPos(w["hwnd"], 0, l, t, r - l, b - t, 0x0014)
                        if w["state"] == "max":
                            u.ShowWindow(w["hwnd"], 3)
                return True, "Put your windows back where they were."
            self.undo.record(f"the {name} layout", _restore)
        if ok:
            self.routines.log_action("apply_layout", {"name": name.strip().lower()})
        return msg

    # ------------------------------------------------------------------ notes & digest
    def save_answer_to_notes(self) -> str:
        from productivity.notes_export import send_to_notes
        ok, msg, path = send_to_notes(self.last_question, self.last_answer)
        if ok and path is not None:
            def _undo():
                try:
                    path.unlink()
                    return True, "Removed that note."
                except Exception:
                    return False, "That note is already gone."
            self.undo.record("saving the note", _undo)
        return msg

    def today_events(self):
        from productivity.calendar_mail import events_for
        try:
            from settings.settings_manager import settings_manager
            if not settings_manager.get("productivity.calendar_enabled", False):
                return [], ""
        except Exception:
            return [], ""
        return events_for(datetime.now().date())

    def digest(self, save: bool = True) -> str:
        from productivity.notes_export import build_digest, digest_spoken, save_digest
        events, _ = self.today_events()
        ev = [e.as_dict() for e in events]
        todos = self.tasks.list_todos()
        reminders = [{"text": r["text"], "when": describe_due(r["due"])} for r in self.tasks.list_reminders()]
        turns = []
        try:
            from history.history_manager import history_manager
            turns = list(reversed(history_manager.get_entries(date_filter="today", limit=60)))
        except Exception:
            pass
        if save:
            try:
                save_digest(build_digest(turns=turns, todos=todos, reminders=reminders, events=ev))
            except Exception as e:
                logger.debug("Digest save failed: %s", e)
        return digest_spoken(todos, reminders, ev)

    # ------------------------------------------------------------------ calendar & mail
    def calendar_reply(self, kind: str, day_word: str = "today") -> str:
        from productivity import calendar_mail as cm
        try:
            from settings.settings_manager import settings_manager
            enabled = settings_manager.get("productivity.calendar_enabled", False)
        except Exception:
            enabled = False
        if not enabled:
            return ("Calendar and mail are off. Turn them on in Settings › Calendar & mail, "
                    "and pick Outlook or Google Calendar.")
        if kind == "next":
            ev, err = cm.next_event()
            if err:
                return err
            if ev is None:
                return "Nothing else on your calendar today."
            mins = int((ev.start - datetime.now()).total_seconds() // 60)
            when = f"in {mins} minutes" if 0 < mins < 90 else f"at {cm._clock(ev.start)}"
            if mins <= 0:
                when = "right now"
            loc = f" in {ev.location}" if ev.location else ""
            return f"Next: {ev.title} {when}{loc}."
        if kind == "day":
            day = datetime.now().date() + (timedelta(days=1) if day_word == "tomorrow" else timedelta())
            events, err = cm.events_for(day)
            return err or cm.describe_day(events, day_word)
        if kind == "unread":
            try:
                count, top = cm.outlook_unread()
            except Exception:
                return "I can read unread mail from the Outlook desktop app only. Gmail isn't supported for reading."
            if not count:
                return "No unread email."
            who = "; ".join(f"{s}: {subj}" for s, subj in top[:3])
            return f"You have {count} unread. Latest: {who}."
        if kind == "draft_reply":
            def make(sender, subject, body):
                res = self.brain.ask(
                    f"Write a short, polite reply to this email from {sender} about “{subject}”. "
                    "Output only the reply body, no subject line.", body, private=True, max_tokens=400)
                return res.text if res.ok else ""
            try:
                return cm.outlook_draft_reply(make)[1]
            except Exception:
                # No Outlook: reply to whatever email text is selected instead
                ok, msg = self.rewrite_selection("reply")
                return ("I drafted a reply to the selected text and copied it." if ok else
                        "Open the email in Outlook, or select its text in your browser, then ask again.")
        return "I'm not sure what to check on your calendar."

    # ------------------------------------------------------------------ file search
    def search_files(self, query: str) -> Tuple[str, list]:
        from productivity.file_search import describe_result, search_contents
        res = search_contents(query)
        self.last_search = (query, res)
        return describe_result(query, res), res.hits

    # ------------------------------------------------------------------ meetings
    def start_meeting(self, title: str = "Meeting") -> str:
        from productivity.meeting_notes import MeetingRecorder, summarize_with
        if self.meeting is not None and self.meeting.recording:
            return "I'm already taking notes. Say “stop the meeting” when it's over."
        try:
            from settings.settings_manager import settings_manager
            private = not settings_manager.get("productivity.meeting_cloud_summary", False)
        except Exception:
            private = True

        self.meeting = MeetingRecorder(transcribe=lambda pcm: self.brain.transcribe(pcm).text, summarize=summarize_with(self.brain, private),
                                       on_status=lambda s: self.ui.meeting_state("recording" if s == "Recording" else "status", s))
        try:
            self.meeting.start(title)
        except Exception as e:
            self.meeting = None
            return f"I couldn't start recording: {e}"
        self.ui.meeting_state("recording", "Recording")
        return "Taking notes. Say “stop the meeting” when it's over, and I'll write the summary."

    def stop_meeting(self, wait: bool = False) -> str:
        if self.meeting is None or not self.meeting.recording:
            return "I'm not recording a meeting."
        rec = self.meeting

        def _finish():
            path = rec.stop()
            self.ui.meeting_state("done", str(path) if path else "")
            if path:
                self.ui.notify("Meeting notes ready", path.name, "success")
        if wait:
            _finish()
        else:
            threading.Thread(target=_finish, daemon=True, name="AURA_MeetingFinish").start()
        return "Stopped. I'm writing the summary and action items now; I'll let you know when the note is ready."

    # ------------------------------------------------------------------ routines
    def _run_routine_scheduled(self, name: str):
        from ai.macros import macro_manager
        from ai.system_actions import SystemActionDispatcher as D
        ok, msg = macro_manager.run_macro_by_name(name, D)
        self.ui.notify(f"Routine: {name.title()}", msg if ok else msg, "success" if ok else "error")

    # ------------------------------------------------------------------ undo / confirm
    def undo_last(self) -> str:
        return self.undo.undo_last()[1]

    def confirm(self) -> str:
        return self.gate.confirm()[1]

    def cancel(self) -> str:
        return self.gate.cancel()[1]

    # ------------------------------------------------------------------ dictation
    def toggle_dictation(self) -> str:
        if self.dictation is None:
            return "Voice typing isn't available."
        if self.dictation.active:
            self.dictation.stop()
            return ""
        return "Voice typing on: speak, then press the key again." if self.dictation.start() else ""


_hub: Optional[ProductivityHub] = None


def get_hub() -> ProductivityHub:
    global _hub
    if _hub is None:
        _hub = ProductivityHub()
    return _hub


def set_hub(hub: ProductivityHub):
    global _hub
    _hub = hub
