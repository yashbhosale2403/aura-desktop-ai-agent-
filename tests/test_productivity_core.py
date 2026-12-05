"""The productivity features without the UI: reminders and to-dos, the voice phrases, answer length,
undo and confirmations, clipboard history, rewriting, notes and the digest, file search, layouts,
routines, calendar parsing, meeting notes, voice typing, app suggestions, power and the Brain.

Every store lives in a temp folder, nothing opens the microphone, pastes, moves windows, reads the
real clipboard or touches Windows Credential Manager.
"""
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import productivity.hub as hub_mod
import productivity.tasks as tasks_mod
import productivity.undo as undo_mod
from productivity.brain import Brain, BrainResult
from productivity.clipboard_history import ClipboardHistory, parse_clipboard_command
from productivity.hub import NullUI, ProductivityHub, set_hub
from productivity.routines import RoutineStore, describe_step
from productivity.tasks import (TaskStore, describe_due, describe_from_now, parse_quick_add, parse_reminder,
                                parse_task_command, parse_when, seconds_until_next)
from productivity.undo import ConfirmationGate, UndoJournal, classify_reply
from productivity.window_layouts import LayoutStore
from settings.settings_manager import settings_manager

NOW = datetime(2026, 12, 4, 10, 0)  # a Friday morning


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def saved_settings():
    original = {}

    def change(key, value):
        if key not in original:
            original[key] = settings_manager.get(key, None)
        settings_manager.set(key, value, auto_save=False)

    yield change
    for key, value in original.items():
        settings_manager.set(key, value, auto_save=False)


@pytest.fixture(autouse=True)
def keep_answer_length():
    before = (settings_manager.get("ai.answer_length", None), settings_manager.get("ai.short_answer_strict", True))
    yield
    settings_manager.set("ai.answer_length", before[0], auto_save=False)
    settings_manager.set("ai.short_answer_strict", before[1], auto_save=False)


class RecordingUI(NullUI):
    def __init__(self):
        self.calls = []

    def __getattribute__(self, name):
        attr = object.__getattribute__(self, name)
        if name in ("notify", "show_page", "request_region", "show_rewrite_menu", "dictation_state", "reminder_due",
                    "confirm_prompt", "show_answer", "speak", "meeting_state"):
            calls = object.__getattribute__(self, "calls")

            def _record(*args, **kwargs):
                calls.append((name, args))
                return attr(*args, **kwargs)
            return _record
        return attr

    def named(self, name):
        return [args for n, args in self.calls if n == name]


class StubBrain:
    """Answers every job with a predictable text; records what it was asked."""

    def __init__(self, ok=True, text=None):
        self.asked = []
        self.ok = ok
        self.text = text

    def ask(self, instruction, text="", *, private=True, max_tokens=500, image_bytes=None):
        self.asked.append({"instruction": instruction, "text": text, "private": private, "image": image_bytes})
        if not self.ok:
            return BrainResult("", "", "no engine")
        return BrainResult(self.text if self.text is not None else f"NEW {text}".strip(), "offline")

    def transcribe(self, pcm):
        return BrainResult("hello there", "offline")


@pytest.fixture
def stores(tmp_path, monkeypatch):
    """Fresh stores in a temp folder, swapped in wherever the features look them up."""
    s = {
        "tasks": TaskStore(tmp_path / "tasks.json"),
        "clipboard": ClipboardHistory(),
        "routines": RoutineStore(tmp_path / "routines.json"),
        "layouts": LayoutStore(tmp_path / "layouts.json"),
        "undo": UndoJournal(),
        "gate": ConfirmationGate(),
    }
    monkeypatch.setattr(tasks_mod, "task_store", s["tasks"])
    monkeypatch.setattr(hub_mod, "task_store", s["tasks"])
    monkeypatch.setattr(hub_mod, "clipboard_history", s["clipboard"])
    monkeypatch.setattr(hub_mod, "routine_store", s["routines"])
    monkeypatch.setattr(hub_mod, "layout_store", s["layouts"])
    monkeypatch.setattr(hub_mod, "undo_journal", s["undo"])
    monkeypatch.setattr(hub_mod, "confirmation_gate", s["gate"])
    monkeypatch.setattr(undo_mod, "undo_journal", s["undo"])
    monkeypatch.setattr(undo_mod, "confirmation_gate", s["gate"])
    import productivity.routines as routines_mod
    monkeypatch.setattr(routines_mod, "routine_store", s["routines"])
    return s


@pytest.fixture
def hub(stores, saved_settings, tmp_path):
    saved_settings("productivity.notes_folder", str(tmp_path / "notes"))
    saved_settings("productivity.notes_destination", "markdown")
    h = ProductivityHub(brain=StubBrain(), ui=RecordingUI())
    previous = hub_mod._hub
    set_hub(h)
    yield h
    set_hub(previous)


@pytest.fixture
def no_desktop(monkeypatch):
    """Stand-ins for everything that would paste, copy or read the selection on the real desktop."""
    from ai.system_actions import SystemActionDispatcher as D
    log = {"pasted": [], "copied": [], "ctrl": []}
    monkeypatch.setattr(D, "replace_selection_with_text",
                        classmethod(lambda cls, text, hwnd=None: log["pasted"].append((text, hwnd)) or True))
    monkeypatch.setattr(D, "copy_to_clipboard", classmethod(lambda cls, text: log["copied"].append(text) or True))
    monkeypatch.setattr(D, "capture_selection", classmethod(lambda cls, *a, **k: {"text": "", "hwnd": None}))
    monkeypatch.setattr(D, "_send_ctrl_combo", classmethod(lambda cls, key: log["ctrl"].append(key)))

    class _NoWindows:  # undo_paste must never focus a real window
        class windll:
            class user32:
                IsWindow = staticmethod(lambda hwnd: False)
                SetForegroundWindow = staticmethod(lambda hwnd: None)
    monkeypatch.setattr(undo_mod, "ctypes", _NoWindows)
    return log


# ---------------------------------------------------------------- reminders: parsing
@pytest.mark.parametrize("text,when,label", [
    ("remind me to call Sam at 5 pm", datetime(2026, 12, 4, 17, 0), "call Sam"),
    ("remind me in 10 minutes to stretch", datetime(2026, 12, 4, 10, 10), "stretch"),
    ("remind me tomorrow to pay rent", datetime(2026, 12, 5, 9, 0), "pay rent"),
    ("remind me to lock the door tonight", datetime(2026, 12, 4, 20, 0), "lock the door"),
    ("set a reminder for friday at 9am to submit the PR review", datetime(2026, 12, 11, 9, 0), "submit the PR review"),
    ("Remind me to email my manager at noon!", datetime(2026, 12, 4, 12, 0), "email your manager"),
])
def test_parse_reminder(text, when, label):
    assert parse_reminder(text, NOW) == (when, label)


def test_parse_reminder_needs_a_time():
    assert parse_reminder("remind me to buy 2 apples", NOW) is None  # "2" isn't a time
    assert parse_reminder("what time is it", NOW) is None


def test_parse_when_guesses_am_pm_like_a_person():
    assert parse_when("at 9", NOW)[0] == datetime(2026, 12, 4, 21, 0)       # 9 said at 10 am: tonight
    assert parse_when("at 9 am", NOW)[0] == datetime(2026, 12, 5, 9, 0)     # already past: tomorrow
    assert parse_when("in 2 hours", NOW)[0] == datetime(2026, 12, 4, 12, 0)
    assert parse_when("in ten minutes", NOW)[0] == datetime(2026, 12, 4, 10, 10)
    assert parse_when("buy milk", NOW) == (None, "buy milk")


def test_quick_add_reads_times_without_remind_me():
    assert parse_quick_add("call Sam at 5 pm", NOW) == (datetime(2026, 12, 4, 17, 0), "call Sam")
    assert parse_quick_add("Stretch in 20 minutes", NOW) == (datetime(2026, 12, 4, 10, 20), "Stretch")
    assert parse_quick_add("buy 2 apples", NOW) is None


@pytest.mark.parametrize("text,expected", [
    ("add milk to my shopping list", ("todo_add", "milk")),
    ("Add buy eggs to my to-do list.", ("todo_add", "buy eggs")),
    ("todo call mom", ("todo_add", "call mom")),
    ("mark milk as done", ("todo_done", "milk")),
    ("I finished the report", ("todo_done", "the report")),
    ("what's on my to-do list", ("todo_list", "")),
    ("show my reminders", ("reminder_list", "")),
    ("finish work", None),            # not a to-do: the timer / talk commands own these
    ("how do I write a todo app", None),
])
def test_parse_task_command(text, expected):
    assert parse_task_command(text) == expected


def test_describe_due_words():
    assert describe_due("2026-12-04T17:00:00", NOW) == "today at 5:00 PM"
    assert describe_due("2026-12-05T09:30:00", NOW) == "tomorrow at 9:30 AM"
    assert describe_due("2026-12-08T09:00:00", NOW) == "Tuesday at 9:00 AM"


def test_reply_says_how_soon_a_reminder_is():
    assert describe_from_now("2026-12-04T10:00:10", NOW) == "in 10 seconds"
    assert describe_from_now("2026-12-04T10:00:01", NOW) == "in 1 second"
    assert describe_from_now("2026-12-04T10:00:09", NOW) == "in 10 seconds"  # a second went by since it was said
    assert describe_from_now("2026-12-04T10:00:29", NOW) == "in 30 seconds"
    assert describe_from_now("2026-12-04T10:00:07", NOW) == "in 7 seconds"
    assert describe_from_now("2026-12-04T10:20:00", NOW) == "in 20 minutes, at 10:20 AM"
    assert describe_from_now("2026-12-04T10:01:00", NOW) == "in 1 minute, at 10:01 AM"
    assert describe_from_now("2026-12-04T17:00:00", NOW) == "today at 5:00 PM"
    assert describe_from_now("2026-12-05T09:30:00", NOW) == "tomorrow at 9:30 AM"


def test_reminder_loop_sleeps_only_until_the_next_one(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    assert seconds_until_next(store, NOW) == 10.0
    store.add_reminder("Soon", NOW + timedelta(seconds=3))
    assert seconds_until_next(store, NOW) == 3.0
    assert seconds_until_next(store, NOW + timedelta(seconds=5)) == 0.2  # overdue: check again right away
    store.add_reminder("Later", NOW + timedelta(hours=2))
    assert seconds_until_next(store, NOW) == 3.0


def test_a_reminder_seconds_away_goes_off_on_time(hub, stores):
    loop = threading.Thread(target=hub._reminder_loop, daemon=True)
    loop.start()
    try:
        time.sleep(0.2)  # the loop is now asleep for up to 10 s
        reply = hub.add_reminder("check the build", datetime.now() + timedelta(seconds=1))
        assert re.fullmatch(r"Okay, I'll remind you to check the build in [012] seconds?\.", reply)
        end = time.monotonic() + 3
        while time.monotonic() < end and not any(c[0] == "reminder_due" for c in hub.ui.calls):
            time.sleep(0.05)
        assert [c[1][0]["text"] for c in hub.ui.calls if c[0] == "reminder_due"] == ["check the build"]
    finally:
        hub._stop.set()
        hub._wake.set()
        loop.join(2)
    assert not loop.is_alive()


# ---------------------------------------------------------------- reminders and to-dos: the store
def test_task_store_reminders_fire_once_and_survive_restart(tmp_path):
    store = TaskStore(tmp_path / "t.json")
    store.add_reminder("stand up", NOW + timedelta(minutes=5))
    store.add_reminder("old one", NOW - timedelta(hours=1))
    assert [r["text"] for r in store.list_reminders()] == ["old one", "stand up"]

    due = store.pop_due(NOW)
    assert [r["text"] for r in due] == ["old one"] and due[0]["late"] is True  # missed while AURA was closed
    assert store.pop_due(NOW) == []                                             # never twice

    again = TaskStore(tmp_path / "t.json")                                     # after a restart
    assert [r["text"] for r in again.list_reminders()] == ["stand up"]
    assert [r["text"] for r in again.pop_due(NOW + timedelta(minutes=6))] == ["stand up"]


def test_task_store_snooze_todos_and_undo_helpers(tmp_path):
    store = TaskStore(tmp_path / "t.json")
    changes = []
    store.add_listener(lambda: changes.append(1))
    rem = store.add_reminder("drink water", NOW - timedelta(minutes=1))
    store.pop_due(NOW + timedelta(minutes=1))
    assert store.snooze(rem["id"], 10) is True
    assert store.list_reminders()[0]["notified"] is False

    a = store.add_todo("buy milk.")
    b = store.add_todo("write report")
    assert a["text"] == "Buy milk" and store.add_todo("   ") is None
    assert store.find_open("the milk")["id"] == a["id"]
    assert store.find_open("taxes") is None
    store.set_done(a["id"], True)
    assert [t["text"] for t in store.list_todos()] == ["Write report", "Buy milk"]  # open first
    removed = store.delete(b["id"])
    assert store.restore(removed) is True
    assert {t["id"] for t in store.list_todos()} == {a["id"], b["id"]}
    assert store.clear_done() == 1
    assert changes, "listeners hear about every change (the dashboard badge relies on it)"


# ---------------------------------------------------------------- the hub
def test_hub_reminder_and_todo_with_undo(hub, stores):
    msg = hub.add_reminder("call Sam", NOW + timedelta(days=1))
    assert "call Sam" in msg and len(stores["tasks"].list_reminders()) == 1
    assert hub.undo_last() == "Removed that reminder."
    assert stores["tasks"].list_reminders() == []

    assert "You have 1 open" in hub.add_todo("buy milk")
    assert hub.complete_todo("milk").startswith("Ticked off “Buy milk”")
    assert stores["tasks"].list_todos(include_done=False) == []
    assert "open again" in hub.undo_last()
    assert hub.describe_todos() == "You have 1 to-do: Buy milk."
    assert hub.complete_todo("taxes").startswith("I couldn't find")


def test_hub_check_reminders_tells_the_ui(hub, stores):
    stores["tasks"].add_reminder("stretch", NOW - timedelta(minutes=1))
    due = hub.check_reminders(NOW)
    assert [d["text"] for d in due] == ["stretch"]
    assert hub.ui.named("reminder_due")[0][0]["text"] == "stretch"


def test_hub_answer_length_and_shorten(hub):
    assert hub.set_answer_length("detailed") == "Okay, detailed answers from now on."
    assert settings_manager.get("ai.answer_length") == "detailed"
    assert settings_manager.get("ai.short_answer_strict") is False
    assert hub.shorten_last_answer() == "There's no answer to shorten yet."
    hub.remember_turn("q", "   ")  # an empty answer doesn't replace the last one
    hub.remember_turn("What is DNA?", "A long answer about DNA.")
    assert hub.shorten_last_answer() == "NEW A long answer about DNA."
    assert hub.brain.asked[-1]["private"] is True


def test_hub_rewrite_replaces_selection_and_can_undo(hub, stores, no_desktop):
    ok, msg = hub.rewrite_selection("grammar", selection={"text": "me and him goes", "hwnd": 42})
    assert ok and msg.startswith("Fix grammar and spelling: done")
    assert no_desktop["pasted"] == [("NEW me and him goes", 42)]
    assert hub.brain.asked[0]["private"] is True  # selected text is private: this PC in Hybrid
    assert stores["undo"].can_undo()
    assert hub.undo_last().startswith("Undid")
    assert no_desktop["ctrl"] == [0x5A]  # Ctrl+Z in the same window


def test_hub_rewrite_reply_is_shown_and_copied(hub, no_desktop):
    ok, text = hub.rewrite_selection("reply", selection={"text": "Can we meet Monday?", "hwnd": 7})
    assert ok and text == "NEW Can we meet Monday?"
    assert no_desktop["pasted"] == [] and no_desktop["copied"] == [text]
    assert hub.ui.named("show_answer")[0][1] == text


def test_hub_rewrite_needs_a_selection(hub, no_desktop):
    assert hub.rewrite_selection("grammar", selection={"text": "  "}) == (False, "Highlight some text first, then ask again.")
    assert hub.rewrite_selection("sing", selection={"text": "x"})[0] is False


def test_hub_explain_image_falls_back_to_ocr(hub):
    ok, text, source = hub.explain_image(b"jpg", "Error 404", "What is this?")
    assert ok and source == "offline" and hub.brain.asked[-1]["image"] == b"jpg"
    hub.brain.ok = False
    ok, text, _ = hub.explain_image(b"jpg", "Error 404")
    assert not ok and "Error 404" in text


def test_hub_notes_and_digest_go_to_the_notes_folder(hub, tmp_path):
    assert hub.save_answer_to_notes() == "There's no answer to save yet."
    hub.remember_turn("What is DNA?", "Genetic code.")
    msg = hub.save_answer_to_notes()
    notes = list((tmp_path / "notes").glob("*.md"))
    assert msg.startswith("Saved to notes:") and len(notes) == 1
    assert "**Question:** What is DNA?" in notes[0].read_text(encoding="utf-8")
    assert hub.undo_last() == "Removed that note."
    assert not notes[0].exists()

    hub.add_todo("buy milk")
    spoken = hub.digest(save=True)
    assert "1 to-do open, starting with Buy milk." in spoken
    digest = tmp_path / "notes" / f"{datetime.now():%Y-%m-%d}_daily_digest.md"
    assert digest.exists() and "- [ ] Buy milk" in digest.read_text(encoding="utf-8")


def test_hub_calendar_off_says_how_to_turn_it_on(hub, saved_settings):
    saved_settings("productivity.calendar_enabled", False)
    assert "Calendar and mail are off" in hub.calendar_reply("next")


def test_hub_meeting_records_and_writes_a_note(hub, monkeypatch, tmp_path, saved_settings):
    import productivity.meeting_notes as mn
    saved_settings("productivity.keep_meeting_audio", False)

    class FakeStream:
        def stop(self): pass
        def close(self): pass

    fed = {}

    def fake_stream(callback):
        fed["cb"] = callback
        return FakeStream()
    monkeypatch.setattr(mn, "_sounddevice_stream", fake_stream)
    monkeypatch.setattr(mn, "CHUNK_SECONDS", 1)

    assert hub.start_meeting("Standup").startswith("Taking notes")
    assert hub.start_meeting().startswith("I'm already taking notes")
    fed["cb"](b"\x01\x00" * 16000)  # one second of "audio"
    assert hub.stop_meeting(wait=True).startswith("Stopped")
    states = [a[0] for a in hub.ui.named("meeting_state")]
    assert states[0] == "recording" and states[-1] == "done"
    note = Path(hub.ui.named("meeting_state")[-1][1])
    text = note.read_text(encoding="utf-8")
    assert note.parent == tmp_path / "notes" and "# Standup" in text and "hello there" in text
    assert not list(mn.meetings_dir().glob("*.wav")), "audio is deleted unless you choose to keep it"
    assert hub.stop_meeting() == "I'm not recording a meeting."


# ---------------------------------------------------------------- the voice phrases (intents)
def test_voice_phrases_reach_the_right_feature(hub, stores, monkeypatch):
    from productivity.intents import handle_utterance
    import productivity.window_layouts as wl
    monkeypatch.setattr(wl, "list_windows", lambda: [
        {"hwnd": 1, "exe": "C:/code.exe", "title": "main.py - VS Code", "rect": [0, 0, 960, 1040], "state": "normal"}])

    assert "call Sam" in handle_utterance("Remind me to call Sam in 2 hours")
    assert stores["tasks"].list_reminders()[0]["text"] == "call Sam"
    assert handle_utterance("remind me to buy apples").startswith("When should I remind you?")
    assert "to your to-do list" in handle_utterance("add milk to my shopping list")
    assert handle_utterance("what's on my to-do list") == "You have 1 to-do: Milk."
    assert hub.ui.named("show_page")[-1] == ("tasks",)
    assert handle_utterance("be more detailed") == "Okay, detailed answers from now on."
    assert handle_utterance("shorter") == "There's no answer to shorten yet."
    assert handle_utterance("show my clipboard history").startswith("Here's your clipboard history")
    assert hub.ui.named("show_page")[-1] == ("workspace",)
    assert handle_utterance("explain this area") == "Drag over the part of the screen you mean."
    assert hub.ui.named("request_region")
    assert handle_utterance("save this layout as coding") == "Saved the coding layout with 1 window."
    assert handle_utterance("undo") == "Removed that to-do."
    assert handle_utterance("what is the capital of France") is None
    assert handle_utterance("") is None


def test_yes_and_cancel_answer_a_pending_question(hub, stores):
    from productivity.intents import handle_utterance
    ran = []
    stores["gate"].ask("close_window", "Close “Notes”?", lambda: (ran.append(1), (True, "Closed it."))[1])
    assert hub.ui.named("confirm_prompt")[-1] == ("Close “Notes”?",)
    assert handle_utterance("Yes please.") == "Closed it." and ran == [1]
    stores["gate"].ask("lock", "Lock the PC now?", lambda: (True, "Locked."))
    assert handle_utterance("cancel") == "Okay, I won't."
    assert handle_utterance("yes") is None  # nothing waiting: "yes" is just a question for the AI


def test_ai_tools(hub, stores, monkeypatch):
    from productivity.intents import TOOL_NAMES, execute_tool, openai_schemas
    assert execute_tool("open_application", {}) is None
    assert execute_tool("add_todo", {"text": "file taxes"})["success"]
    res = execute_tool("add_reminder", {"text": "stand up", "when": "in 30 minutes"})
    assert res["success"] and stores["tasks"].list_reminders()[0]["text"] == "stand up"
    assert execute_tool("add_reminder", {"text": "x", "when": "sometime"})["success"] is False

    picked = []
    monkeypatch.setattr(stores["clipboard"], "paste", lambda i: (picked.append(i), (True, "Pasted"))[1])
    execute_tool("paste_from_clipboard_history", {})
    assert picked == [0], "no index means the latest copy"
    assert execute_tool("set_answer_length", {"length": "brief"})["message"] == "Okay, brief answers from now on."
    assert {s["function"]["name"] for s in openai_schemas()} == set(TOOL_NAMES)


# ---------------------------------------------------------------- answer length
@pytest.mark.parametrize("text,expected", [
    ("shorter", "shorten"), ("make that shorter", "shorten"), ("Shorter please.", "shorten"), ("tl;dr", "shorten"),
    ("be more detailed", "detailed"), ("give me detailed answers", "detailed"), ("longer answers from now on", "detailed"),
    ("keep it brief", "brief"), ("give me short answers", "brief"), ("Hey Aura, brief answers please", "brief"),
    ("normal answers please", "normal"), ("set answer length to normal", "normal"),
    ("what is a short circuit", None), ("tell me a detailed story", None),
])
def test_parse_length_command(text, expected):
    from productivity.answer_style import parse_length_command
    assert parse_length_command(text) == expected


def test_length_setting_and_budgets(saved_settings):
    from productivity.answer_style import current_length, offline_instruction, set_length, token_budget
    saved_settings("ai.answer_length", None)
    saved_settings("ai.short_answer_strict", True)
    assert current_length(for_cloud=True) == "brief" and current_length() == "normal"  # what each did before
    assert set_length("detailed") and current_length(for_cloud=True) == "detailed"
    assert set_length("huge") is False
    assert token_budget(500, "brief") == 300 and token_budget(500, "detailed") == 700 and token_budget(500, "normal") == 500
    assert offline_instruction("brief") == "Answer in one short sentence."


# ---------------------------------------------------------------- undo and confirmation
def test_undo_journal_order_age_and_errors(monkeypatch):
    j = UndoJournal()
    assert j.undo_last() == (False, "There's nothing I can undo right now.")
    j.record("first", lambda: (True, "first undone"))
    j.record("second", lambda: (True, ""))
    assert j.undo_last() == (True, "Undid second.")
    assert j.undo_last() == (True, "first undone")
    j.record("broken", lambda: 1 / 0)
    ok, msg = j.undo_last()
    assert not ok and msg.startswith("I couldn't undo broken")
    j.record("old", lambda: (True, ""))
    later = time.time() + undo_mod.UNDO_MAX_AGE + 5
    monkeypatch.setattr(undo_mod.time, "time", lambda: later)
    assert j.can_undo() is False  # "undo" an hour later shouldn't surprise anyone


def test_confirmation_gate(monkeypatch, saved_settings):
    gate = ConfirmationGate()
    heard = []
    gate.add_listener(lambda p: heard.append(p.question if p else None))
    assert gate.ask("lock", "Lock the PC now?", lambda: (True, "Locked.")).endswith("Say yes to go ahead, or cancel.")
    assert gate.is_pending("lock")
    assert gate.confirm() == (True, "Locked.")
    assert gate.confirm() == (False, "There's nothing waiting for a yes.")
    gate.ask("lock", "Lock?", lambda: (True, ""))
    later = time.time() + undo_mod.CONFIRM_TIMEOUT + 1
    monkeypatch.setattr(undo_mod.time, "time", lambda: later)
    assert gate.pending() is None  # questions expire
    assert heard[:2] == ["Lock the PC now?", None]

    saved_settings("productivity.confirm_risky", True)
    saved_settings("productivity.confirm_actions", ["close_window"])
    assert ConfirmationGate.needs_confirmation("close_window") is True
    assert ConfirmationGate.needs_confirmation("volume_up") is False
    saved_settings("productivity.confirm_risky", False)
    assert ConfirmationGate.needs_confirmation("close_window") is False


@pytest.mark.parametrize("text,expected", [
    ("yes", "yes"), ("Yes please.", "yes"), ("go ahead", "yes"), ("cancel", "no"), ("never mind", "no"),
    ("undo that", "undo"), ("hey aura undo", "undo"), ("yes, but first open chrome", None), ("maybe", None),
])
def test_classify_reply(text, expected):
    assert classify_reply(text) == expected


# ---------------------------------------------------------------- clipboard history
def test_clipboard_history_keeps_recent_unique_text():
    clip = ClipboardHistory(max_items=3)
    for t in ("a", "b", "a", "c", "d"):
        clip.record(t)
    assert [i["text"] for i in clip.items()] == ["d", "c", "a"]
    assert clip.record("   ") is False and clip.record("x" * 20001) is False
    clip.enabled = False
    assert clip.record("e") is False
    assert clip.remove(0) and clip.get(0) == "c"
    assert clip.paste(9) == (False, "There isn't anything that far back in your clipboard history.")


def test_clipboard_paste_uses_the_chosen_item(no_desktop):
    clip = ClipboardHistory()
    clip.record("older")
    clip.record("newest")
    assert clip.paste(1) == (True, "Pasted: older")
    assert no_desktop["pasted"] == [("older", None)]


@pytest.mark.parametrize("text,expected", [
    ("paste the second clipboard item", ("paste", 1)), ("paste the last thing I copied", ("paste", 0)),
    ("paste item 3 from clipboard", ("paste", 2)), ("paste the one before that", ("paste", 1)),
    ("show my clipboard history", ("show", 0)), ("clear clipboard history", ("clear", 0)), ("paste", None),
])
def test_parse_clipboard_command(text, expected):
    assert parse_clipboard_command(text) == expected


# ---------------------------------------------------------------- rewriting text
@pytest.mark.parametrize("text,expected", [
    ("make this more formal", ("formal", "")), ("fix the grammar of this", ("grammar", "")),
    ("translate this to hindi", ("translate", "Hindi")), ("shorten this", ("shorter", "")),
    ("rewrite this", ("improve", "")), ("what is this", None),
])
def test_parse_rewrite_command(text, expected):
    from productivity.text_tools import parse_rewrite_command
    assert parse_rewrite_command(text) == expected


def test_tidy_result_and_instructions():
    from productivity.text_tools import MODES, instruction_for, tidy_result
    assert tidy_result("hello", "Here is the improved text:\n“Hello.”") == "Hello."
    assert tidy_result("line\n", "Line") == "Line\n"
    assert "Hindi" in instruction_for("translate", "Hindi")
    assert {m.key for m in MODES} >= {"grammar", "improve", "shorter", "formal", "friendly", "translate", "reply", "explain"}


# ---------------------------------------------------------------- notes, Obsidian, Notion, digest
def test_obsidian_note_links_from_the_daily_note(saved_settings, tmp_path):
    from productivity.notes_export import send_to_notes
    vault = tmp_path / "vault"
    saved_settings("productivity.notes_destination", "obsidian")
    saved_settings("productivity.obsidian_vault", str(vault))
    saved_settings("productivity.obsidian_folder", "AURA")
    ok, msg, path = send_to_notes("What is DNA?", "Genetic code.")
    assert ok and msg.startswith("Saved to Obsidian") and path.parent == vault / "AURA"
    daily = (vault / f"{datetime.now():%Y-%m-%d}.md").read_text(encoding="utf-8")
    assert f"[[AURA/{path.stem}|What is DNA?]]" in daily


def test_notion_falls_back_to_markdown_when_not_set_up(saved_settings, tmp_path, monkeypatch):
    import productivity.notes_export as ne
    monkeypatch.setattr(ne, "_notion_token", lambda: "")
    saved_settings("productivity.notes_destination", "notion")
    saved_settings("productivity.notes_folder", str(tmp_path / "md"))
    ok, msg, path = ne.send_to_notes("q", "an answer")
    assert ok and path.parent == tmp_path / "md", "nothing is lost when Notion isn't connected"


def test_save_notion_posts_a_child_page():
    import json
    from productivity.notes_export import build_note, save_notion
    sent = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"url": "https://notion.so/page-1"}'

    def opener(req, timeout):
        sent["url"], sent["body"], sent["auth"] = req.full_url, json.loads(req.data), req.get_header("Authorization")
        return Resp()
    title, md = build_note("What is DNA?", "Genetic code.")
    assert save_notion(title, md, "parent-id", "secret-token", opener=opener) == "https://notion.so/page-1"
    assert sent["url"] == "https://api.notion.com/v1/pages" and sent["auth"] == "Bearer secret-token"
    assert sent["body"]["parent"] == {"page_id": "parent-id"}


def test_digest_lists_notes_from_the_chosen_folder(saved_settings, tmp_path):
    from productivity.notes_export import build_digest, digest_spoken
    folder = tmp_path / "my notes"
    folder.mkdir()
    (folder / f"{datetime.now():%Y-%m-%d}_100000_DNA.md").write_text("x", encoding="utf-8")
    saved_settings("productivity.notes_folder", str(folder))
    md = build_digest(todos=[{"text": "Buy milk", "done": False}],
                      turns=[{"question": "What is DNA?", "answer": "Genetic code."}])
    assert "## Notes saved" in md and "_DNA.md" in md and "**What is DNA?**" in md
    assert build_digest(turns=[], todos=[], notes_dir=tmp_path / "none").endswith("nothing asked, finished or scheduled.\n")
    assert digest_spoken([], [], []) == "Your day is clear: no events, reminders or open to-dos."


@pytest.mark.parametrize("text,expected", [
    ("save that to my notes", "save_answer"), ("send this to obsidian", "save_answer"), ("save that", "save_answer"),
    ("daily digest", "digest"), ("summarize my day", "digest"), ("what's my day looking like", "digest"),
    ("save the file", None),
])
def test_parse_notes_command(text, expected):
    from productivity.notes_export import parse_notes_command
    assert parse_notes_command(text) == expected


# ---------------------------------------------------------------- search inside files
def test_search_contents_ranks_and_skips_junk(tmp_path):
    from productivity.file_search import describe_result, search_contents
    (tmp_path / "invoice_march.txt").write_text("Invoice total 4,200 for March consulting.", encoding="utf-8")
    (tmp_path / "notes.md").write_text("Remember to send the invoice to Priya.", encoding="utf-8")
    (tmp_path / "other.txt").write_text("Nothing to see here.", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "invoice.txt").write_text("invoice invoice", encoding="utf-8")
    res = search_contents("invoice", roots=[tmp_path])
    names = [h.path.name for h in res.hits]
    assert names == ["invoice_march.txt", "notes.md"]  # the file name counts too; node_modules is skipped
    assert "Invoice total" in res.hits[0].snippet
    assert describe_result("invoice", res).endswith("I found 1 more on the Workspace page.")
    assert search_contents("", roots=[tmp_path]).hits == []
    assert "didn't find" in describe_result("zebra", search_contents("zebra", roots=[tmp_path]))


def test_search_reads_word_files(tmp_path):
    import zipfile
    from productivity.file_search import search_contents
    with zipfile.ZipFile(tmp_path / "plan.docx", "w") as z:
        z.writestr("word/document.xml", "<w:document><w:t>Quarterly budget plan</w:t></w:document>")
    assert [h.path.name for h in search_contents("quarterly budget", roots=[tmp_path]).hits] == ["plan.docx"]


@pytest.mark.parametrize("text,expected", [
    ("find the file that mentions invoice", "invoice"), ("search my files for budget 2026", "budget 2026"),
    ("Hey Aura, find files containing quarterly report?", "quarterly report"), ("find my keys", None),
])
def test_parse_search_command(text, expected):
    from productivity.file_search import parse_search_command
    assert parse_search_command(text) == expected


# ---------------------------------------------------------------- window layouts
def test_layout_store_save_and_names(tmp_path):
    from productivity.window_layouts import parse_layout_command
    store = LayoutStore(tmp_path / "layouts.json")
    wins = [{"hwnd": 1, "exe": "C:/code.exe", "title": "a.py - VS Code", "rect": [0, 0, 10, 10], "state": "max"},
            {"hwnd": 2, "exe": "C:/x.exe", "title": "x", "rect": [0, 0, 1, 1], "state": "min"}]
    assert store.save_current("Coding", wins) == (True, "Saved the coding layout with 1 window.")
    assert store.names() == ["coding"] and store.get("CODING")[0]["state"] == "max"
    assert store.save_current("  ", wins)[0] is False
    assert store.delete("coding") and store.names() == []
    assert parse_layout_command("save this layout as study") == ("save", "study")
    assert parse_layout_command("switch to coding layout") == ("apply", "coding")


# ---------------------------------------------------------------- routines: schedules and habits
def test_routine_steps_read_naturally():
    assert describe_step({"tool": "open_application", "args": {"app_name": "vscode"}}) == "Open VS Code"
    assert describe_step({"tool": "open_application", "args": {"app_name": "whatsapp"}}) == "Open WhatsApp"
    assert describe_step({"tool": "open_application", "args": {"app_name": "spotify"}}) == "Open Spotify"


def test_routine_schedule_runs_once_a_day(tmp_path):
    store = RoutineStore(tmp_path / "r.json")
    store.set_schedule("Morning", "daily", "09:00", [0, 1, 2, 3, 4])
    store.set_schedule("Boot", "startup")
    assert store.describe("morning") == "Weekdays at 9:00 AM"
    assert store.describe("boot") == "When AURA starts" and store.startup_routines() == ["boot"]
    friday = datetime(2026, 12, 4, 9, 10)
    assert store.due(friday) == ["morning"]
    assert store.due(friday + timedelta(minutes=5)) == []           # not twice the same day
    assert store.due(datetime(2026, 12, 5, 9, 10)) == []            # Saturday is off
    assert store.due(datetime(2026, 12, 7, 10, 0)) == []            # more than 30 min late waits a day
    with pytest.raises(ValueError):
        store.set_schedule("x", "hourly")


def test_routine_suggestions_from_habits(tmp_path):
    store = RoutineStore(tmp_path / "r.json")
    for day in (1, 2, 3):  # Tue-Thu around 9:05
        store.log_action("open_application", {"app_name": "Slack"}, datetime(2026, 12, day, 9, 5))
    store.log_action("get_weather", {}, datetime(2026, 12, 3, 9, 0))  # not a logged kind of action
    sugg = store.suggestions(now=datetime(2026, 12, 4, 8, 0))
    assert len(sugg) == 1 and sugg[0]["time"] == "09:00" and sugg[0]["days"] == [0, 1, 2, 3, 4]
    assert "around 9:00 AM most weekdays" in sugg[0]["text"]
    assert store.suggestions(existing_steps=[sugg[0]["steps"]], now=datetime(2026, 12, 4, 8, 0)) == []
    store.dismiss_suggestion(sugg[0]["key"])
    assert store.suggestions(now=datetime(2026, 12, 4, 8, 0)) == []


# ---------------------------------------------------------------- calendar
ICAL = "\r\n".join([
    "BEGIN:VCALENDAR",
    "BEGIN:VEVENT", "DTSTART:20261204T100000", "DTEND:20261204T103000", "SUMMARY:Standup\\, team", "LOCATION:Room 2",
    "RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR", "EXDATE:20261209T100000", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261204", "SUMMARY:Holiday", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:20261204T150000", "SUMMARY:Cancelled call", "STATUS:CANCELLED", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:20261204T160000", "SUMMARY:Long title that", " continues", "END:VEVENT",
    "END:VCALENDAR",
])


def test_parse_ical_recurring_all_day_and_cancelled():
    from datetime import date
    from productivity.calendar_mail import parse_ical
    events = parse_ical(ICAL, date(2026, 12, 4))
    assert [e.title for e in events] == ["Holiday", "Standup, team", "Long title thatcontinues"]
    assert events[0].all_day and events[1].location == "Room 2"
    assert events[1].end - events[1].start == timedelta(minutes=30)
    assert [e.title for e in parse_ical(ICAL, date(2026, 12, 7))] == ["Standup, team"]  # Monday
    assert parse_ical(ICAL, date(2026, 12, 9)) == []                                     # EXDATE
    assert parse_ical(ICAL, date(2026, 12, 8)) == []                                     # Tuesday


def test_google_calendar_uses_the_saved_link_only(monkeypatch):
    from datetime import date
    import productivity.calendar_mail as cm
    monkeypatch.setattr(cm, "_cred_read", lambda target: "https://calendar.example/basic.ics")
    seen = []
    events = cm.google_events(date(2026, 12, 4), fetch=lambda url: (seen.append(url), ICAL)[1])
    assert seen == ["https://calendar.example/basic.ics"] and len(events) == 3
    monkeypatch.setattr(cm, "_cred_read", lambda target: "")
    assert cm.google_events(date(2026, 12, 4), fetch=lambda url: 1 / 0) == []


@pytest.mark.parametrize("text,expected", [
    ("what's next", ("next", "")), ("what's on my calendar tomorrow", ("day", "tomorrow")),
    ("my schedule", ("day", "today")), ("check my email", ("unread", "")),
    ("draft a reply to this email", ("draft_reply", "")), ("what's the weather", None),
])
def test_parse_calendar_command(text, expected):
    from productivity.calendar_mail import parse_calendar_command
    assert parse_calendar_command(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("start meeting notes", "start"), ("take notes of this lecture", "start"), ("start taking notes", "start"),
    ("stop meeting notes", "stop"), ("stop taking notes", "stop"), ("end the recording", "stop"),
    ("what was the meeting about", None),
])
def test_parse_meeting_command(text, expected):
    from productivity.meeting_notes import parse_meeting_command
    assert parse_meeting_command(text) == expected


# ---------------------------------------------------------------- voice typing
@pytest.mark.parametrize("raw,previous,expected", [
    ("hello world period how are you question mark", "", "Hello world. How are you?"),
    ("new line next item", "", "\nNext item"),
    ("and then", "Hello there.", " And then"),
    ("and then", "Hello there", " and then"),
    ("i think comma maybe", "", "I think, maybe"),
])
def test_format_dictation(raw, previous, expected):
    from productivity.dictation import format_dictation
    assert format_dictation(raw, previous) == expected


class FakeMic:
    def __init__(self, pcm=b"\x01\x00" * 800, silent=False):
        self.pcm, self.silent, self.started = pcm, silent, 0

    def start_recording_turn(self):
        self.started += 1

    def end_recording_turn(self):
        return self.pcm

    def is_silent(self, pcm):
        return self.silent


def _session(mic, words, pasted, states, busy=False, undo=None):
    from productivity.dictation import DictationSession
    words = list(words)
    return DictationSession(mic, transcribe=lambda pcm: words.pop(0), paste=lambda t, h: pasted.append((t, h)) or True,
                            target_window=lambda: 99, undo=undo, on_state=lambda s, m: states.append((s, m)),
                            busy=lambda: busy)


def _wait_for(states, state, message=None, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if any(s == state and (message is None or m == message) for s, m in list(states)):
            return True
        time.sleep(0.02)
    return False


def test_dictation_tap_types_into_the_window_it_started_in():
    pasted, states, undone = [], [], []
    s = _session(FakeMic(), ["hello comma world", "scratch that"], pasted, states, undo=undone.append)
    s.key_down()
    s.key_up()                        # a quick tap keeps listening
    assert s.active and states[0][0] == "listening"
    s.key_down()                      # the second tap stops
    assert not s.active and _wait_for(states, "done")
    assert pasted == [("Hello, world", 99)]
    s.start()
    s.stop()
    assert _wait_for(states, "idle", "Removed the last dictation")
    assert undone == [99]


def test_dictation_silence_busy_and_cancel():
    pasted, states = [], []
    s = _session(FakeMic(silent=True), [], pasted, states)
    s.start()
    s.stop()
    assert states[-1] == ("idle", "No speech heard") and pasted == []
    busy = _session(FakeMic(), [], pasted, states, busy=True)
    assert busy.start() is False and states[-1][0] == "error"
    s2 = _session(FakeMic(), [], pasted, states)
    s2.start()
    s2.cancel()
    assert states[-1] == ("idle", "Voice typing cancelled") and not s2.active


# ---------------------------------------------------------------- app suggestions and power
def test_app_suggestions_follow_the_front_app():
    from productivity.app_context import classify, suggestions_for
    assert classify("C:/x/Code.exe") == "code" and classify("chrome.exe") == "browser"
    assert classify("WINWORD.EXE") == "writing" and classify("random.exe") == "default"
    kind, sugg = suggestions_for("C:/x/Code.exe", "main.py")
    assert kind == "code" and sugg[0].label == "Explain this error" and sugg[0].kind == "window"
    kind, sugg = suggestions_for("winword.exe", "Report")
    assert [s.kind for s in sugg] == ["rewrite:grammar", "rewrite:shorter", "rewrite:formal"]


def test_low_power_mode():
    from productivity.power import low_power_wanted
    assert low_power_wanted("on") is True and low_power_wanted("off") is False
    assert low_power_wanted("auto", (True, 60, False)) is True     # on battery
    assert low_power_wanted("auto", (False, 60, True)) is True     # battery saver
    assert low_power_wanted("auto", (False, 60, False)) is False   # plugged in
    assert low_power_wanted("auto", (None, None, False)) is False  # a desktop PC


# ---------------------------------------------------------------- the Brain picks the engine
class FakeEngine:
    def __init__(self, text="offline answer"):
        self.text, self.calls = text, 0

    def complete(self, instruction, text, max_tokens=500, image_bytes=None):
        self.calls += 1
        return self.text

    def transcribe(self, pcm):
        return "offline words"


class FakeCred:
    def __init__(self, key):
        self.key = key

    def get_api_key(self):
        return self.key


def _brain(mode, key="k", cloud="cloud answer", engine=None):
    cloud_calls = []

    def cloud_fn(instruction, text, max_tokens, image):
        cloud_calls.append(text)
        return cloud
    b = Brain(local_engine=engine or FakeEngine(), credential_manager=FakeCred(key), mode_fn=lambda: mode,
              cloud_fn=cloud_fn)
    return b, cloud_calls


def test_brain_routes_by_mode_and_privacy():
    b, calls = _brain("hybrid")
    assert b.ask("x", "selected text", private=True).source == "offline" and calls == []
    assert b.ask("x", "general", private=False).source == "cloud"
    b, calls = _brain("cloud", cloud=None)
    assert b.ask("x", "t").source == "offline_fallback"             # Gemini failed: this PC answers
    b, calls = _brain("local")
    assert b.ask("x", "t", private=False).source == "offline" and calls == []
    b, _ = _brain("hybrid", engine=FakeEngine(text=None))
    res = b.ask("x", "t", private=True)
    assert not res.ok and "@cloud" in res.error


def test_brain_keeps_voice_on_this_pc_in_hybrid():
    b, _ = _brain("hybrid")
    assert b.transcribe(b"pcm") == BrainResult("offline words", "offline")
    b, _ = _brain("cloud", key=None)
    assert b.transcribe(b"pcm").source == "offline_fallback"
