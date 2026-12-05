"""The productivity features on screen: the dashboard (answer length, Undo, app suggestions, the Today
card, banners, pages by name), the five pages, Spotlight as a command palette, the tray's Productivity
menu, Settings › Productivity, and the wiring that connects them to the app.

Every store lives in a temp folder. Nothing opens the microphone, pastes, moves windows, scans your
folders, opens files or reads or writes Windows Credential Manager.
"""
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QTime, Qt
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QPushButton, QTextEdit

import productivity.hub as hub_mod
import productivity.tasks as tasks_mod
import productivity.undo as undo_mod
from controllers.push_to_talk import AssistantState, PushToTalkController
from productivity.brain import BrainResult
from productivity.clipboard_history import ClipboardHistory
from productivity.hub import NullUI, ProductivityHub, set_hub
from productivity.routines import RoutineStore
from productivity.tasks import TaskStore
from productivity.undo import ConfirmationGate, UndoJournal
from productivity.window_layouts import LayoutStore
from settings.settings_manager import settings_manager

WINDOWS = [  # what list_windows() reports, for saving a layout without reading the screen
    {"hwnd": 1, "exe": "code.exe", "title": "main.py - project - Visual Studio Code", "rect": [0, 0, 960, 1040],
     "state": "normal"},
    {"hwnd": 2, "exe": "chrome.exe", "title": "Docs - Google Chrome", "rect": [960, 0, 960, 1040], "state": "normal"},
]


# ---------------------------------------------------------------- helpers and fixtures
def _wait(qapp, cond, timeout=3.0):
    """Let worker threads finish and their results arrive on the UI thread."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return cond()


def _rows(layout):
    return [layout.itemAt(i).widget() for i in range(layout.count()) if layout.itemAt(i).widget() is not None]


def _texts(widget):
    out = [widget.text()] if isinstance(widget, QLabel) else []
    return out + [lbl.text() for lbl in widget.findChildren(QLabel)]


def _row_texts(layout):
    return [t for w in _rows(layout) for t in _texts(w)]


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
def keep_settings():
    keys = ("ai.answer_length", "ai.short_answer_strict", "productivity.clipboard_history",
            "productivity.daily_digest_time")
    before = {k: settings_manager.get(k, None) for k in keys}
    yield
    for k, v in before.items():
        settings_manager.set(k, v, auto_save=False)


class StubBrain:
    def ask(self, instruction, text="", *, private=True, max_tokens=500, image_bytes=None):
        return BrainResult(f"NEW {text}".strip(), "offline")

    def transcribe(self, pcm):
        return BrainResult("hello there", "offline")


@pytest.fixture
def stores(tmp_path, monkeypatch):
    """Fresh stores in a temp folder, swapped in wherever the app looks them up."""
    s = {
        "tasks": TaskStore(tmp_path / "tasks.json"),
        "clipboard": ClipboardHistory(),
        "routines": RoutineStore(tmp_path / "routines.json"),
        "layouts": LayoutStore(tmp_path / "layouts.json"),
        "undo": UndoJournal(),
        "gate": ConfirmationGate(),
    }
    import productivity.clipboard_history as clip_mod
    import productivity.routines as routines_mod
    import productivity.window_layouts as layouts_mod
    monkeypatch.setattr(tasks_mod, "task_store", s["tasks"])
    monkeypatch.setattr(clip_mod, "clipboard_history", s["clipboard"])
    monkeypatch.setattr(layouts_mod, "layout_store", s["layouts"])
    monkeypatch.setattr(routines_mod, "routine_store", s["routines"])
    monkeypatch.setattr(hub_mod, "task_store", s["tasks"])
    monkeypatch.setattr(hub_mod, "clipboard_history", s["clipboard"])
    monkeypatch.setattr(hub_mod, "routine_store", s["routines"])
    monkeypatch.setattr(hub_mod, "layout_store", s["layouts"])
    monkeypatch.setattr(hub_mod, "undo_journal", s["undo"])
    monkeypatch.setattr(hub_mod, "confirmation_gate", s["gate"])
    monkeypatch.setattr(undo_mod, "undo_journal", s["undo"])
    monkeypatch.setattr(undo_mod, "confirmation_gate", s["gate"])
    return s


@pytest.fixture
def hub(stores, saved_settings, tmp_path):
    saved_settings("productivity.notes_folder", str(tmp_path / "notes"))
    saved_settings("productivity.notes_destination", "markdown")
    saved_settings("productivity.calendar_enabled", False)
    h = ProductivityHub(brain=StubBrain(), ui=NullUI())
    previous = hub_mod._hub
    set_hub(h)
    yield h
    set_hub(previous)


@pytest.fixture
def mw(qapp, stores, hub):
    """The dashboard, with every productivity_command it sends recorded in mw.sent."""
    from ui.main_window import MainWindow
    controller = MagicMock(spec=PushToTalkController)
    controller.current_state = AssistantState.IDLE
    controller.status_message = "Ready"
    w = MainWindow(controller)
    w.sent = []
    w.productivity_command.connect(lambda kind, arg: w.sent.append((kind, arg)))
    yield w
    w.telemetry_timer.stop()
    w.hide()
    w.deleteLater()


@pytest.fixture
def wiring(mw, stores, monkeypatch):
    """ProductivityWiring on a stand-in app; `wiring.visible` says whether the dashboard is open."""
    from app.productivity_wiring import ProductivityWiring
    app = MagicMock()
    app.main_window = mw
    app.controller = MagicMock(current_state=AssistantState.IDLE)
    app.spotlight_overlay = None
    app.floating_indicator.isVisible.return_value = False
    previous = hub_mod._hub
    w = ProductivityWiring(app)
    w.hub.brain = StubBrain()
    w.visible = True
    monkeypatch.setattr(w, "_window_visible", lambda: w.visible)
    yield w
    w.hub.meeting = None
    w.shutdown()
    set_hub(previous)


class FakeHub:
    """What the pages ask the hub for, without a microphone or the desktop."""

    def __init__(self):
        self.meeting = None
        self.started = []

    def save_answer_to_notes(self):
        return "Saved to notes: answer.md"

    def digest(self, save=True):
        return "Your day: 2 to-dos."

    def start_meeting(self, title):
        self.started.append(title)
        self.meeting = SimpleNamespace(recording=True, elapsed=75, live_text="we agreed to ship on Friday")
        return "Taking notes."

    def stop_meeting(self):
        self.meeting.recording = False
        return "Stopped. Writing the summary."

    def paste_history(self, index):
        return f"Pasted item {index}"

    def save_layout(self, name):
        return f"Saved the {name} layout"

    def apply_layout(self, name):
        return f"Arranged {name}"


class FakeMacros:
    def __init__(self):
        self.macros = {}

    def list_macros(self):
        return [dict(m) for m in self.macros.values()]

    def save_macro(self, name, triggers, steps):
        self.macros[name] = {"name": name, "triggers": [name] + list(triggers), "steps": list(steps)}
        return True

    def delete_macro(self, name):
        return self.macros.pop(name, None) is not None

    def run_macro_by_name(self, name, dispatcher):
        return True, f"Ran {name}"


# ================================================================ the dashboard
def test_length_buttons_show_and_change_the_setting(mw):
    assert set(mw._length_btns) == {"brief", "normal", "detailed"}
    mw._sync_length_buttons("brief")
    assert [k for k, b in mw._length_btns.items() if b.isChecked()] == ["brief"]

    mw._length_btns["detailed"].click()
    assert settings_manager.get("ai.answer_length") == "detailed"
    assert [k for k, b in mw._length_btns.items() if b.isChecked()] == ["detailed"]
    assert mw.conn_pill.text().startswith("Answers: Detailed")


def test_undo_button_appears_and_sends_undo(mw):
    mw.offer_undo("the rewrite")
    assert not mw.btn_undo_action.isHidden()
    assert mw.btn_undo_action.toolTip() == "Undo the rewrite"
    mw.btn_undo_action.click()
    assert mw.sent == [("undo", "")]
    assert mw.btn_undo_action.isHidden()


def test_context_chips_follow_the_app_you_used(mw, monkeypatch, saved_settings):
    import productivity.app_context as ac
    saved_settings("assistant.app_suggestions", True)
    sugg = [ac.Suggestion("Explain this error", "Explain the error on screen", "region"),
            ac.Suggestion("Fix grammar", "", "rewrite:grammar"),
            ac.Suggestion("Add comments", "Add comments to this code", "ask"),
            ac.Suggestion("Never shown", "a fourth one", "ask")]
    monkeypatch.setattr(ac, "suggestions_for", lambda *a, **k: ("code", sugg))
    asked = []
    monkeypatch.setattr(mw, "_on_quick_chip_clicked", asked.append)

    mw.refresh_context_chips()
    assert not mw.context_chips_row.isHidden()
    assert mw.context_app_lbl.text() == "For your code editor:"
    assert [c.text() for c in mw.context_chips] == ["Explain this error", "Fix grammar", "Add comments"]
    for chip in mw.context_chips:
        chip.click()
    assert mw.sent == [("region", "Explain the error on screen"), ("rewrite", "grammar")]
    assert asked == ["Add comments to this code"]

    mw._on_context_chip("window", "Explain this window")
    assert mw.sent[-1] == ("explain_window", "Explain this window")
    mw._on_context_chip("fill", "Summarise ")
    assert mw.text_input.text() == "Summarise "

    saved_settings("assistant.app_suggestions", False)
    mw.refresh_context_chips()
    assert mw.context_chips_row.isHidden() and mw.context_chips == []


def test_today_card_lists_what_is_due_and_the_tasks_badge(mw, stores):
    store = stores["tasks"]
    mw._refresh_today()
    assert [_texts(w)[0] for w in _rows(mw._today_list)] == ["Nothing due. Add something below."]
    assert mw._nav_badges[5].isHidden()

    now = datetime.now()
    due = now + timedelta(minutes=30)
    store.add_reminder("Stretch", due)
    for text in ("Buy milk", "Call the bank", "Fix A&B report", "Water plants", "Book tickets"):
        store.add_todo(text)
    mw._refresh_today()
    widgets = _rows(mw._today_list)
    reminder = _texts(widgets[0])
    assert reminder[0] == "⏰ Stretch" and reminder[1].startswith(("today at ", "tomorrow at "))  # time kept apart
    checks = [w for w in widgets if isinstance(w, QCheckBox)]
    assert [c.text() for c in checks] == ["Buy milk", "Call the bank", "Fix A&&B report"]  # "&&" shows one "&"
    assert widgets[-1].text() == "+2 more to-dos"
    today = 1 if due.date() == now.date() else 0
    assert mw._nav_badges[5].text() == str(5 + today) and not mw._nav_badges[5].isHidden()

    checks[0].setChecked(True)  # ticking it off finishes the to-do
    assert next(t for t in store.list_todos() if t["text"] == "Buy milk")["done"]
    assert mw._nav_badges[5].text() == str(4 + today)
    assert mw.conn_pill.text() == "Done ✓"


def test_quick_add_makes_a_todo_or_a_reminder(mw, stores):
    store = stores["tasks"]
    mw.today_quick_add.setText("buy milk")
    mw.today_quick_add.returnPressed.emit()
    assert [t["text"] for t in store.list_todos()] == ["Buy milk"]
    assert mw.today_quick_add.text() == ""
    assert mw.conn_pill.text() == "Added to your to-do list"

    mw.today_quick_add.setText("call Sam in 20 minutes")
    mw.today_quick_add.returnPressed.emit()
    assert [r["text"] for r in store.list_reminders()] == ["call Sam"]  # capitals kept
    assert mw.conn_pill.text().startswith("Reminder set: call Sam, ")
    assert [t["text"] for t in store.list_todos()] == ["Buy milk"]


def test_reminder_and_confirm_banners_send_their_answers(mw):
    mw.show_reminder({"id": "r1", "text": "Stretch"})
    assert not mw.reminder_bar.isHidden() and mw.reminder_lbl.text() == "Reminder: Stretch"
    mw.btn_reminder_snooze.click()
    assert mw.reminder_bar.isHidden()
    mw.show_reminder({"id": "r2", "text": "Drink water"})
    mw.btn_reminder_done.click()

    mw.show_confirm_prompt("Close all windows?")
    assert not mw.confirm_bar.isHidden() and mw.confirm_lbl.text() == "Close all windows?"
    mw.show_confirm_prompt("")
    assert mw.confirm_bar.isHidden()
    mw.show_confirm_prompt("Shut down the PC?")
    mw.btn_confirm_yes.click()
    assert mw.confirm_bar.isHidden()
    mw.show_confirm_prompt("Shut down the PC?")
    mw.btn_confirm_cancel.click()
    assert mw.sent == [("snooze", "r1"), ("done_reminder", "r2"), ("confirm", ""), ("cancel", "")]


def test_meeting_button_and_pages_by_name(mw, tmp_path):
    mw.set_meeting_state("recording", "Recording")
    assert not mw.sidebar_meeting_btn.isHidden()
    assert mw.sidebar_meeting_btn.text().startswith("● Recording 00:0")
    mw.set_meeting_state("done", str(tmp_path / "2026-12-04_0930_Weekly_sync.md"))
    assert mw.sidebar_meeting_btn.isHidden()
    assert mw.page_toast_lbl.text() == "Meeting notes saved: 2026-12-04_0930_Weekly_sync.md"

    for name, idx in (("reminders", 5), ("routines", 6), ("meetings", 7), ("memory", 8), ("clipboard", 9),
                      ("files", 9), ("history", 1), ("Home", 0), ("to-do", 5)):
        mw.show_page(name)
        assert mw.center_stack.currentIndex() == idx, name
    mw.show_page("no such page")
    assert mw.center_stack.currentIndex() == 5
    for name in ("tasks", "routines", "notes", "memory", "workspace"):
        page = mw.page_widget(name)
        assert page is not None and page is getattr(mw, f"page_{name}")
    assert mw.page_widget("home") is None


def test_next_event_line(mw):
    mw.set_today_event("Standup at 10:00 AM")
    assert mw.today_event_lbl.text() == "📅 Standup at 10:00 AM" and not mw.today_event_lbl.isHidden()
    mw.set_today_event("")
    assert mw.today_event_lbl.isHidden()


def test_page_buttons_and_toasts_reach_the_dashboard(mw):
    notes = mw.page_widget("notes")
    notes.btn_change_dest.click()
    assert mw.sent[-1] == ("open_settings", "notes")
    notes.toast.emit("Saved a note")
    assert mw.page_toast_lbl.text() == "Saved a note"


# ================================================================ the pages
def test_tasks_page_adds_ticks_clears_and_undoes(qapp, stores):
    from ui.productivity_pages import TasksPage
    store = stores["tasks"]
    page = TasksPage(store=store)
    toasts = []
    page.toast.connect(toasts.append)
    try:
        page._add_reminder()
        assert page.rem_error_lbl.text() == "What should I remind you about?"
        page.rem_text.setText("Stretch")
        page._add_reminder()
        assert page.rem_error_lbl.text().startswith("When?")
        page.rem_when.setText("in 20 minutes")
        page.btn_add_reminder.click()
        assert page.rem_error_lbl.isHidden()
        assert [r["text"] for r in store.list_reminders()] == ["Stretch"]
        assert page.rem_count_lbl.text() == "1 upcoming"
        assert any(x.endswith(("AM", "PM")) for x in _row_texts(page._rem_list))  # not "3:48 pm"
        assert page.rem_text.text() == "" and page.rem_when.text() == ""

        page.todo_input.setText("Fix A&B report")
        page.btn_add_todo.click()
        assert page.todo_count_lbl.text() == "1 open"
        checks = [c for w in _rows(page._todo_list) for c in w.findChildren(QCheckBox)]
        assert [c.text() for c in checks] == ["Fix A&&B report"]  # shows "Fix A&B report"
        checks[0].setChecked(True)
        assert store.list_todos()[0]["done"]
        assert page.todo_count_lbl.text() == "0 open" and not page.btn_clear_done.isHidden()
        page.btn_clear_done.click()
        assert toasts == ["Cleared 1 done item"] and store.list_todos() == []

        page._delete(store.list_reminders()[0]["id"], "reminder")
        assert store.list_reminders() == []
        assert not page.undo_bar.isHidden() and "Stretch" in page.undo_bar.lbl.text()
        page.undo_bar.btn.click()
        assert [r["text"] for r in store.list_reminders()] == ["Stretch"]
        assert page.undo_bar.isHidden()
    finally:
        page.deleteLater()


def test_routines_page_makes_edits_renames_deletes_and_runs(qapp, stores):
    from ui.productivity_pages import RoutinesPage
    macros, routines = FakeMacros(), stores["routines"]
    page = RoutinesPage(macros=macros, routines=routines)
    toasts = []
    page.toast.connect(toasts.append)
    try:
        assert any("No routines yet" in t for t in _row_texts(page._list))
        page.btn_new.click()
        assert not page.editor.isHidden() and len(page._step_rows) == 1
        page.btn_save.click()
        assert page.editor_error.text() == "Give the routine a name."
        page.name_edit.setText("  Morning   Start ")
        page.btn_save.click()
        assert page.editor_error.text().startswith("Fill in every step")

        first = page._step_rows[0]
        first.tool_combo.setCurrentIndex(first.tool_combo.findData("open_application"))
        first.arg_edit.setText("notepad")
        page.btn_add_step.click()
        timer = page._step_rows[1]
        timer.tool_combo.setCurrentIndex(timer.tool_combo.findData("set_timer"))
        timer.arg_edit.setText("ten")
        page.btn_save.click()
        assert "Timers take seconds" in page.editor_error.text()
        timer.arg_edit.setText("1500")
        page.btn_add_step.click()
        digest = page._step_rows[2]
        digest.tool_combo.setCurrentIndex(digest.tool_combo.findData("daily_digest"))
        assert digest.arg_edit.isHidden()  # nothing to fill in

        page.triggers_edit.setText("Start My Day, good morning aura")
        page.sched_combo.setCurrentIndex(page.sched_combo.findData("daily"))
        assert not page.time_edit.isHidden()
        for b in page._day_btns:
            b.setChecked(False)
        page.btn_save.click()
        assert page.editor_error.text() == "Pick at least one day."
        page._day_btns[0].setChecked(True)
        page.time_edit.setTime(QTime(7, 30))
        page.btn_save.click()

        assert page.editor.isHidden()
        saved = macros.macros["morning start"]
        assert saved["steps"] == [{"tool": "open_application", "args": {"app_name": "notepad"}},
                                  {"tool": "set_timer", "args": {"duration_seconds": 1500, "label": "Routine timer"}},
                                  {"tool": "daily_digest", "args": {}}]
        assert saved["triggers"][1:] == ["start my day", "good morning aura"]
        assert routines.get_schedule("morning start") == {"type": "daily", "time": "07:30", "days": [0]}
        assert toasts[-1] == "Saved routine “Morning Start”"
        texts = _row_texts(page._list)
        assert "Morning Start" in texts and "Mon at 7:30 AM" in texts

        # Editing shows the saved schedule (and saving keeps it)
        page.edit_routine("morning start")
        assert page.name_edit.text() == "morning start"
        assert page.triggers_edit.text() == "start my day, good morning aura"
        assert len(page._step_rows) == 3
        assert page.sched_combo.currentData() == "daily"
        assert page.time_edit.time() == QTime(7, 30)
        assert [b.isChecked() for b in page._day_btns] == [True] + [False] * 6
        page.name_edit.setText("workday")
        page.btn_save.click()
        assert set(macros.macros) == {"workday"}
        assert routines.get_schedule("workday") == {"type": "daily", "time": "07:30", "days": [0]}
        assert routines.get_schedule("morning start") == {"type": "off"}

        # Delete, then Undo brings back the steps and the schedule
        page._delete("workday")
        assert macros.macros == {} and routines.get_schedule("workday") == {"type": "off"}
        page.undo_bar.btn.click()
        assert "workday" in macros.macros
        assert routines.get_schedule("workday") == {"type": "daily", "time": "07:30", "days": [0]}

        page._run("workday")
        assert toasts[-1] == "Running Workday…"
        assert _wait(qapp, lambda: toasts[-1] == "Ran workday")
    finally:
        page.deleteLater()


def test_routines_page_turns_a_habit_into_a_routine(qapp, stores, monkeypatch):
    from ui.productivity_pages import RoutinesPage
    macros, routines = FakeMacros(), stores["routines"]
    suggestion = {"key": "open_application:spotify", "text": "You open Spotify around 9:00 AM most weekdays.",
                  "name": "open spotify", "steps": [{"tool": "open_application", "args": {"app_name": "spotify"}}],
                  "time": "09:00", "days": [0, 1, 2, 3, 4]}
    monkeypatch.setattr(routines, "suggestions",
                        lambda existing=None, now=None: [] if suggestion["key"] in routines._data()["dismissed"]
                        else [suggestion])
    page = RoutinesPage(macros=macros, routines=routines)
    try:
        assert not page.suggest_card.isHidden()
        make = next(b for b in page.suggest_card.findChildren(QPushButton) if b.text().strip() == "Make it a routine")
        make.click()
        assert page.name_edit.text() == "open spotify"
        assert page._step_rows[0].step() == {"tool": "open_application", "args": {"app_name": "spotify"}}
        assert page.sched_combo.currentData() == "daily" and page.time_edit.time() == QTime(9, 0)
        assert [b.isChecked() for b in page._day_btns] == [True] * 5 + [False] * 2
        page.btn_save.click()
        assert routines.get_schedule("open spotify") == {"type": "daily", "time": "09:00", "days": [0, 1, 2, 3, 4]}
        assert page.suggest_card.isHidden()  # not offered again
    finally:
        page.deleteLater()


def test_notes_page_records_saves_and_builds_the_digest(qapp, saved_settings, tmp_path, monkeypatch):
    import ui.productivity_pages as pp
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    (notes_dir / "2026-12-04_0930_Weekly_sync.md").write_text("# Weekly sync", encoding="utf-8")
    saved_settings("productivity.notes_folder", str(notes_dir))
    saved_settings("productivity.notes_destination", "markdown")
    opened = []
    monkeypatch.setattr(pp, "open_path", lambda p, select=False: opened.append((Path(p), select)))
    fake = FakeHub()
    page = pp.NotesPage(hub_fn=lambda: fake)
    toasts, sent = [], []
    page.toast.connect(toasts.append)
    page.command.connect(lambda kind, arg: sent.append((kind, arg)))
    try:
        assert page.dest_lbl.text() == f"Notes go to Markdown files · {notes_dir}"
        assert "Weekly sync" in _row_texts(page._notes_list)

        page.meeting_title.setText("Physics lecture")
        page.btn_meeting.click()
        assert fake.started == ["Physics lecture"]
        assert page.btn_meeting.text().strip() == "Stop and summarise"
        assert not page.meeting_title.isEnabled() and not page.live_lbl.isHidden()
        assert page.meeting_time_lbl.text() == "● 01:15"
        assert page.live_lbl.text() == "we agreed to ship on Friday"
        page.btn_meeting.click()
        assert toasts == ["Taking notes.", "Stopped. Writing the summary."]
        assert page.btn_meeting.text().strip() == "Start recording" and page.meeting_time_lbl.text() == ""
        page.set_meeting_state("done", str(notes_dir / "2026-12-04_1100_Physics_lecture.md"))
        assert page.meeting_status_lbl.text() == "Saved: 2026-12-04_1100_Physics_lecture.md"

        page.btn_save_answer.click()
        assert toasts[-1] == "Saved to notes: answer.md"
        page.btn_digest.click()
        assert not page.btn_digest.isEnabled()
        assert _wait(qapp, lambda: page.digest_lbl.text() == "Your day: 2 to-dos.")
        assert page.btn_digest.isEnabled()
        page.btn_open_folder.click()
        assert opened == [(notes_dir, False)]
        page.btn_change_dest.click()
        assert sent == [("open_settings", "notes")]
    finally:
        page.deleteLater()


def test_memory_page_adds_filters_edits_forgets_and_undoes(qapp, tmp_path, monkeypatch):
    import ui.productivity_pages as pp
    from history.memory_store import MemoryStore
    store = MemoryStore(db_path=tmp_path / "memory.db")
    store.index_turn("What is the capital of France?", "Paris is the capital of France.")
    page = pp.MemoryPage(store=store)
    toasts = []
    page.toast.connect(toasts.append)
    try:
        assert page.count_lbl.text() == "Showing 1 of 1"
        page.fact_input.setText("I prefer metric units")
        page.btn_add_fact.click()
        assert toasts == ["Got it. I'll remember that."] and page.fact_input.text() == ""
        assert page.count_lbl.text() == "Showing 2 of 2"
        page._filters["fact"].click()
        assert page.count_lbl.text() == "Showing 1 of 2"
        page._filters["turn"].click()
        assert page.count_lbl.text() == "Showing 1 of 2"
        page._filters[""].click()
        page.search.setText("metric")
        page.refresh()
        assert page.count_lbl.text() == "Showing 1 of 2"
        page.search.setText("")
        page.refresh()

        fact = store.list_entries(kind="fact")[0]
        row = next(r for r in _rows(page._list) if "I prefer metric units" in _texts(r))
        page._edit(row, fact)
        editor = row.findChildren(QTextEdit)[0]
        editor.setPlainText("I prefer metric units and 24-hour time")
        next(b for b in row.findChildren(QPushButton) if b.text().strip() == "Save").click()
        assert store.list_entries(kind="fact")[0]["answer"] == "I prefer metric units and 24-hour time"

        page._delete(store.list_entries(kind="fact")[0])
        assert store.list_entries(kind="fact") == []
        page.undo_bar.btn.click()
        assert [e["answer"] for e in store.list_entries(kind="fact")] == ["I prefer metric units and 24-hour time"]

        monkeypatch.setattr(pp.QMessageBox, "exec", lambda self: pp.QMessageBox.Yes)  # "Forget everything?" → Yes
        page.btn_forget_all.click()
        assert store.count() == 0 and toasts[-1] == "Memory cleared"
        assert not page.btn_forget_all.isEnabled()
    finally:
        page.deleteLater()


def test_workspace_page_clipboard_layouts_and_search(qapp, stores, saved_settings, tmp_path, monkeypatch):
    import productivity.file_search as fs
    import ui.productivity_pages as pp
    from ai.system_actions import SystemActionDispatcher as D
    saved_settings("productivity.clipboard_history", True)
    clip, layouts = stores["clipboard"], stores["layouts"]
    clip.record("first copied text")
    clip.record("second   copied\ntext")
    copied, opened = [], []
    monkeypatch.setattr(D, "copy_to_clipboard", classmethod(lambda cls, text: copied.append(text) or True))
    monkeypatch.setattr(pp, "open_path", lambda p, select=False: opened.append((Path(p), select)))
    fake = FakeHub()
    page = pp.WorkspacePage(hub_fn=lambda: fake, clipboard=clip, layouts=layouts)
    toasts = []
    page.toast.connect(toasts.append)
    try:
        rows = [_texts(r) for r in _rows(page._clip_list)]
        assert rows[0][0] == "second copied text" and rows[0][1].startswith("Latest · ")
        assert rows[1][0] == "first copied text"
        page._paste(1)
        page._copy(0)
        assert toasts == ["Pasted item 1", "Copied"] and copied == ["second   copied\ntext"]
        clip.record("third")
        assert len(_rows(page._clip_list)) == 3  # follows the clipboard by itself

        page.chk_clip.setChecked(False)
        assert clip.items() == [] and clip.enabled is False
        assert settings_manager.get("productivity.clipboard_history") is False
        assert _row_texts(page._clip_list) == ["Clipboard history is off."]
        page.chk_clip.setChecked(True)
        assert clip.enabled is True

        page._save_layout()
        assert toasts[-1] == "Give the layout a name first"
        page.layout_name.setText("coding")
        page.btn_save_layout.click()
        assert toasts[-1] == "Saved the coding layout"
        layouts.save_current("coding", WINDOWS)
        page.refresh()
        assert "Coding" in _row_texts(page._layout_list) and "2 windows" in _row_texts(page._layout_list)
        saved = layouts.get("coding")
        page._delete_layout("coding")
        assert layouts.names() == []
        page.undo_bar.btn.click()  # the saved layout comes back unchanged
        assert layouts.names() == ["coding"] and layouts.get("coding") == saved
        page._apply_layout("coding")
        assert toasts[-1] == "Arranging coding…"
        assert _wait(qapp, lambda: toasts[-1] == "Arranged coding")

        hit = SimpleNamespace(path=str(tmp_path / "docs" / "invoice_march.pdf"), snippet="Invoice for March")
        res = SimpleNamespace(hits=[hit], scanned=42, timed_out=False)
        monkeypatch.setattr(fs, "search_contents", lambda query: res)
        page.search_input.setText("invoice")
        page.btn_search.click()
        assert _wait(qapp, lambda: page.btn_search.isEnabled())
        assert page.search_status.text() == "1 file mentions “invoice” · 42 checked"
        assert "invoice_march.pdf" in _row_texts(page._results)
        result_row = _rows(page._results)[0]
        next(b for b in result_row.findChildren(QPushButton) if b.text().strip() == "Open").click()
        assert opened == [(Path(hit.path), False)]

        page.show_results("x", SimpleNamespace(hits=[hit, hit], scanned=900, timed_out=True))
        assert page.search_status.text().startswith("2 files mention “x” · 900 checked (stopped early")
        page.show_results("x", RuntimeError("boom"))
        assert page.search_status.text() == "The search didn't finish. Try again."
        assert page.btn_search.isEnabled()
    finally:
        page.deleteLater()


# ================================================================ Spotlight, the tray, Settings
def test_spotlight_is_a_command_palette(qapp):
    from ui.spotlight_window import DEFAULT_COMMANDS, SpotlightOverlay
    spot = SpotlightOverlay()
    chosen = []
    spot.command_chosen.connect(chosen.append)
    try:
        layout_cmd = ("layout:coding", "Layout: Coding", "Put your windows back this way", "grid")
        spot.set_command_provider(lambda: [layout_cmd, ("region", "A duplicate", "", "")])
        spot._load_commands()
        ids = [c[0] for c in spot._commands]
        assert ids.count("region") == 1 and ids[-1] == "layout:coding"
        assert len(ids) == len(DEFAULT_COMMANDS) + 1
        assert spot.matching_commands("layout")[0] == (3, layout_cmd)
        assert spot.matching_commands("tasks")[0][1][0] == "page:tasks"

        spot.input_box.setText(">coding")
        spot._refresh_commands()
        item = spot.command_list.item(0)
        assert item.data(Qt.UserRole) == "layout:coding" and item.isSelected()
        spot._run_command_item(item)
        assert chosen == ["layout:coding"] and spot.input_box.text() == ""

        spot.input_box.setText("what time is it in tokyo right now")  # a question, not a command
        spot._refresh_commands()
        assert spot.command_list.isHidden()

        spot.set_command_provider(lambda: 1 / 0)  # a broken provider still leaves the built-in commands
        spot._load_commands()
        assert [c[0] for c in spot._commands] == [c[0] for c in DEFAULT_COMMANDS]
    finally:
        spot.deleteLater()


def test_every_palette_and_tray_command_has_a_handler():
    from productivity.answer_style import LENGTHS
    from ui.main_window import MainWindow
    from ui.spotlight_window import DEFAULT_COMMANDS
    from ui.tray_manager import TrayManager
    simple = {"region", "rewrite", "dictation", "search_files", "whats_next", "meeting", "save_note", "digest", "undo"}
    for cid in [c[0] for c in DEFAULT_COMMANDS] + [c for c, _ in TrayManager.PRODUCTIVITY_ITEMS]:
        if cid.startswith("page:"):
            name = cid.split(":", 1)[1]
            assert name == "settings" or MainWindow._PAGE_ALIASES.get(name, name) in MainWindow.PAGE_INDEX, cid
        elif cid.startswith("length:"):
            assert cid.split(":", 1)[1] in LENGTHS, cid
        else:
            assert cid in simple, cid


def test_tray_productivity_menu_sends_commands(qapp):
    from ui.tray_manager import TrayManager
    tray = TrayManager()
    got = []
    tray.command_requested.connect(got.append)
    try:
        actions = tray.productivity_menu.actions()
        assert [a.text() for a in actions] == [label for _, label in TrayManager.PRODUCTIVITY_ITEMS]
        for action in actions:
            action.trigger()
        assert got == [cid for cid, _ in TrayManager.PRODUCTIVITY_ITEMS]
    finally:
        tray.tray_icon.hide()
        tray.deleteLater()


def test_productivity_settings_load_and_bindings(qapp, saved_settings):
    from ui.productivity_settings import ProductivitySettingsWidget
    saved_settings("ai.answer_length", "detailed")
    saved_settings("productivity.notes_destination", "obsidian")
    saved_settings("system.low_power_mode", "on")
    saved_settings("productivity.daily_digest_time", "18:00")
    saved_settings("assistant.follow_up_listening", False)
    saved_settings("productivity.obsidian_folder", "")
    w = ProductivitySettingsWidget(secrets=False)
    try:
        assert w.notion_token is None and w.google_ical is None
        bindings = {key: (read, write) for key, _w, read, write, _sig in w.bindings()}
        assert len(bindings) == len(w.bindings()) == 21
        assert w.combo_length.currentData() == "detailed"
        assert w.combo_power.currentData() == "on"
        assert w.combo_digest.currentData() == "18:00"
        assert not w.chk_follow_up.isChecked()
        assert w.obsidian_vault.isEnabled() and not w.notion_page.isEnabled()
        values = {key: read() for key, (read, _write) in bindings.items()}
        assert values["ai.answer_length"] == "detailed" and values["productivity.obsidian_folder"] == "AURA"

        read, write = bindings["ai.answer_length"]
        write("brief")
        assert read() == "brief"
        write("")
        assert read() == ""  # Automatic
        bindings["productivity.notes_destination"][1]("notion")
        assert w.notion_page.isEnabled() and not w.obsidian_vault.isEnabled()
        bindings["system.low_power_mode"][1](None)
        assert bindings["system.low_power_mode"][0]() == "auto"
        bindings["assistant.follow_up_listening"][1](True)
        assert w.chk_follow_up.isChecked()
    finally:
        w.deleteLater()


def test_secret_field_saves_without_showing_the_secret(qapp):
    from ui.productivity_settings import SecretField
    saved = {"value": ""}

    def save(text):
        if text == "bad":
            return False
        saved["value"] = text
        return True
    f = SecretField("Paste it", "Token", save, lambda: bool(saved["value"]))
    try:
        assert f.status.text() == "Not set" and not f.btn_remove.isEnabled()
        assert f.edit.echoMode() == QLineEdit.Password
        f.btn_save.click()
        assert f.status.text() == "Paste it in the box first."
        f.edit.setText("test-value-123")
        f.btn_save.click()
        assert saved["value"] == "test-value-123" and f.edit.text() == ""
        assert f.status.text() == "✓ Saved in Windows Credential Manager" and f.btn_remove.isEnabled()
        f.edit.setText("bad")
        f.edit.returnPressed.emit()
        assert f.status.text() == "Couldn't save that. Check it and try again."
        f.btn_remove.click()
        assert saved["value"] == "" and f.status.text() == "Not set"
    finally:
        f.deleteLater()


def test_settings_dialog_opens_sections_by_name_and_applies_changes(qapp, monkeypatch, saved_settings):
    import ui.productivity_settings as ps
    monkeypatch.setattr(ps, "_notion_saved", lambda: False)
    monkeypatch.setattr(ps, "_google_saved", lambda: False)
    monkeypatch.setattr(ps, "_save_notion", lambda t: pytest.fail("must not save a secret"))
    monkeypatch.setattr(ps, "_save_google", lambda t: pytest.fail("must not save a secret"))
    from ui.settings_window import SettingsDialog
    cred = MagicMock()
    cred.get_api_key.return_value = None
    cred.is_api_key_configured.return_value = False
    dlg = SettingsDialog(shortcut_manager=MagicMock(_shortcut=None), microphone=MagicMock(),
                         audio_player=MagicMock(), credential_manager=cred)
    try:
        prod = dlg.tab_productivity
        assert prod.notion_token is not None and prod.notion_token.status.text() == "Not set"
        assert prod.google_ical is not None and prod.google_ical.status.text() == "Not set"
        for name, idx in (("calendar", 5), ("power", 5), ("notes", 5), ("audio", 1), ("ai", 2), ("privacy", 4)):
            dlg.show_section(name)
            assert dlg.tabs.currentIndex() == idx, name
        dlg.show_section("nowhere")
        assert dlg.tabs.currentIndex() == 4

        saved_settings("ai.answer_length", "")
        saved_settings("productivity.daily_digest_time", "")
        prod.combo_length.setCurrentIndex(prod.combo_length.findData("brief"))
        prod.combo_digest.setCurrentIndex(prod.combo_digest.findData("19:00"))
        dlg.flush_pending()
        assert settings_manager.get("ai.answer_length") == "brief"
        assert settings_manager.get("productivity.daily_digest_time") == "19:00"
    finally:
        dlg.deleteLater()


# ================================================================ the wiring
def test_bridge_turns_calls_into_signals(qapp):
    from app.productivity_wiring import QtBridge
    b = QtBridge()
    got = []
    for name in ("notify_signal", "page_signal", "region_signal", "rewrite_menu_signal", "dictation_signal",
                 "reminder_signal", "confirm_signal", "answer_signal", "speak_signal", "meeting_signal"):
        getattr(b, name).connect(lambda *args, n=name: got.append((n, args)))
    b.notify("", "", "")
    b.show_page("")
    b.request_region(None)
    b.show_rewrite_menu()
    b.dictation_state("listening", None)
    b.reminder_due(None)
    b.confirm_prompt(None)
    b.show_answer("Q", "A")
    b.speak(None)
    b.meeting_state("done", None)
    assert got == [("notify_signal", ("AURA", "", "info")), ("page_signal", ("home",)), ("region_signal", ("",)),
                   ("rewrite_menu_signal", ()), ("dictation_signal", ("listening", "")), ("reminder_signal", ({},)),
                   ("confirm_signal", ("",)), ("answer_signal", ("Q", "A", "")), ("speak_signal", ("",)),
                   ("meeting_signal", ("done", ""))]


def test_wiring_connects_hotkeys_and_the_tray(wiring):
    app = wiring.app
    for attr in ("on_dictation_down", "on_dictation_up", "on_rewrite", "on_region"):
        assert callable(getattr(app.shortcut_manager, attr))
    app.tray_manager.command_requested.connect.assert_called_once_with(wiring.run_palette_command)
    assert wiring.hub.dictation is not None  # there is a microphone
    assert hub_mod._hub is wiring.hub


def test_reminder_alert_snooze_and_done(wiring, stores, qapp):
    mw, store, app = wiring.app.main_window, stores["tasks"], wiring.app
    due = datetime.now().replace(microsecond=0) + timedelta(minutes=5)
    store.add_reminder("Stretch", due)
    rid = store.list_reminders()[0]["id"]

    wiring.bridge.reminder_due({"id": rid, "text": "Stretch"})
    assert mw.reminder_lbl.text() == "Reminder: Stretch" and not mw.reminder_bar.isHidden()
    app.tray_manager.show_message.assert_called_with("AURA Reminder", "Stretch", essential=True, timeout_ms=8000)
    app.chime_player.play_answer_ready.assert_called_once()

    mw.btn_reminder_snooze.click()
    assert datetime.fromisoformat(store.list_reminders()[0]["due"]) > due
    assert mw.page_toast_lbl.text() == "Snoozed for 10 minutes."
    wiring.run_command("snooze", "missing")
    assert mw.page_toast_lbl.text() == "That reminder is gone."

    mw.show_reminder({"id": rid, "text": "Stretch"})
    mw.btn_reminder_done.click()
    assert store.list_reminders() == []


def test_confirm_question_on_the_dashboard_or_the_tray(wiring, stores, qapp):
    mw, tray = wiring.app.main_window, wiring.app.tray_manager
    stores["gate"].ask("close_all", "Close all windows?", lambda: (True, "Closed all windows."))
    assert not mw.confirm_bar.isHidden() and mw.confirm_lbl.text() == "Close all windows?"
    mw.btn_confirm_yes.click()
    assert _wait(qapp, lambda: "Closed all windows." in mw.page_toast_lbl.text())

    wiring.visible = False
    wiring.bridge.confirm_prompt("Shut down the PC?")
    tray.show_message.assert_called_with("AURA needs a yes", "Shut down the PC? Say “yes” or “cancel”.",
                                         essential=True)
    wiring.bridge.confirm_prompt("")
    assert mw.confirm_bar.isHidden()


def test_dashboard_commands(wiring, stores, qapp, monkeypatch):
    app, mw = wiring.app, wiring.app.main_window
    wiring.run_command("open_settings", "calendar")
    app.show_settings.assert_called_once()
    app.settings_dialog.show_section.assert_called_once_with("calendar")
    wiring.run_command("length", "brief")
    assert mw._length_btns["brief"].isChecked()

    stores["undo"].record("the note", lambda: (True, "Removed that note."))
    wiring.run_command("undo")
    assert _wait(qapp, lambda: "Removed that note." in mw.page_toast_lbl.text())

    monkeypatch.setattr(wiring.hub, "start_meeting", lambda title: f"Taking notes for {title}.")
    wiring.run_command("meeting")
    assert mw.page_toast_lbl.text() == "Taking notes for Meeting."
    wiring.hub.meeting = SimpleNamespace(recording=True)
    monkeypatch.setattr(wiring.hub, "stop_meeting", lambda: "Stopped.")
    wiring.run_command("meeting")
    assert mw.page_toast_lbl.text() == "Stopped."
    wiring.hub.meeting = None

    monkeypatch.setattr(wiring.hub, "toggle_dictation", lambda: "Voice typing on.")
    wiring.run_command("dictation")
    assert mw.page_toast_lbl.text() == "Voice typing on."
    wiring.hub.dictation = None
    wiring._on_dictation_down()
    assert mw.page_toast_lbl.text() == "Voice typing isn't available on this PC."

    wiring.run_command("whats_next")  # the calendar is off: the answer says how to turn it on
    assert _wait(qapp, lambda: app.history_manager.add_entry.called)
    assert app.history_manager.add_entry.call_args.kwargs["question"] == "What's next today?"
    assert "Calendar and mail are off" in app.history_manager.add_entry.call_args.kwargs["answer"]
    wiring.run_command("no such command")  # ignored


def test_digest_command_saves_a_note_and_shows_it(wiring, stores, qapp, tmp_path):
    stores["tasks"].add_todo("Send the report")
    wiring.run_command("digest")
    entry = wiring.app.history_manager.add_entry
    assert _wait(qapp, lambda: entry.called, timeout=5)
    assert entry.call_args.kwargs["question"] == "Daily digest"
    assert "Send the report" in entry.call_args.kwargs["answer"]
    assert list((tmp_path / "notes").glob("*_daily_digest.md"))
    assert wiring._busy is False


def test_palette_commands(wiring, qapp, monkeypatch):
    app, mw = wiring.app, wiring.app.main_window
    wiring.run_palette_command("page:tasks")
    app.show_main_window.assert_called()
    assert mw.center_stack.currentIndex() == 5
    wiring.run_palette_command("page:settings")
    app.show_settings.assert_called_once()
    wiring.run_palette_command("search_files")
    assert mw.center_stack.currentIndex() == 9

    wiring.run_palette_command("length:detailed")
    assert settings_manager.get("ai.answer_length") == "detailed"
    assert mw._length_btns["detailed"].isChecked()
    assert mw.page_toast_lbl.text() == "Answers: Detailed"
    wiring.run_palette_command("length:huge")
    assert settings_manager.get("ai.answer_length") == "detailed"

    monkeypatch.setattr(wiring.hub, "apply_layout", lambda name: f"Arranged {name}.")
    wiring.run_palette_command("layout:coding")
    assert _wait(qapp, lambda: mw.page_toast_lbl.text() == "Arranged coding.")
    from ai.macros import macro_manager
    monkeypatch.setattr(macro_manager, "run_macro_by_name", lambda name, dispatcher: (True, f"Ran {name}."))
    wiring.run_palette_command("routine:morning start")
    assert _wait(qapp, lambda: mw.page_toast_lbl.text() == "Ran morning start.")
    wiring.run_palette_command("nonsense")  # ignored


def test_spotlight_lists_saved_layouts_and_routines(wiring, stores, monkeypatch):
    stores["layouts"].save_current("coding", WINDOWS)
    from ai.macros import macro_manager
    monkeypatch.setattr(macro_manager, "list_macros", lambda: [{"name": "morning start"}, {"name": ""}])
    assert wiring.palette_extras() == [
        ("layout:coding", "Layout: Coding", "Put your windows back this way", "grid"),
        ("routine:morning start", "Run routine: Morning Start", "Run its steps now", "repeat"),
    ]


def test_notices_go_to_the_dashboard_or_the_tray(wiring):
    from PySide6.QtWidgets import QSystemTrayIcon
    mw, tray = wiring.app.main_window, wiring.app.tray_manager
    wiring.bridge.notify("Saved", "Note saved", "success")
    assert mw.page_toast_lbl.text() == "Note saved"
    tray.show_message.assert_not_called()

    wiring.visible = False
    wiring.bridge.notify("Saved", "Note saved", "success")
    tray.show_message.assert_called_once_with("Saved", "Note saved", QSystemTrayIcon.Information, 5000)
    wiring.bridge.notify("Oops", "It failed", "error")
    tray.show_message.assert_called_with("Oops", "It failed", QSystemTrayIcon.Warning, 5000)
    tray.show_message.reset_mock()
    wiring.bridge.notify("AURA", "Working…", "progress")
    wiring.bridge.notify("AURA", "", "info")
    tray.show_message.assert_not_called()


def test_voice_typing_state_shows_on_the_floating_pill(wiring):
    ind, mw, tray = wiring.app.floating_indicator, wiring.app.main_window, wiring.app.tray_manager
    wiring.bridge.dictation_state("listening", "Listening")
    ind.set_state.assert_called_with("LISTENING", "Voice typing")
    ind.show.assert_called_once()
    assert mw.conn_pill.text() == "Listening"
    wiring.bridge.dictation_state("processing", "")
    ind.set_state.assert_called_with("PROCESSING", "Typing...")
    wiring.bridge.dictation_state("done", "hello there")
    ind.set_state.assert_called_with("IDLE", "Typed")
    assert mw.conn_pill.text() == "Typed it ✓"
    wiring.visible = False
    wiring.bridge.dictation_state("error", "I didn't catch that.")
    ind.set_state.assert_called_with("ERROR", "")
    tray.show_message.assert_called_with("Voice typing", "I didn't catch that.")


def test_answers_from_features_show_on_home_and_in_history(wiring):
    app, mw = wiring.app, wiring.app.main_window
    mw.show_page("tasks")
    wiring.visible = False
    wiring.bridge.show_answer("Daily digest", "You finished 3 things.", "offline")
    app.show_main_window.assert_called()
    assert mw.center_stack.currentIndex() == 0
    app.history_manager.add_entry.assert_called_with(question="Daily digest", answer="You finished 3 things.")
    wiring.bridge.show_page("settings")
    app.show_settings.assert_called_once()


def test_low_power_mode_slows_checks_and_meters(wiring, monkeypatch):
    sm, mw = wiring.app.shortcut_manager, wiring.app.main_window
    wiring.apply_power_mode(True)
    sm.set_low_power.assert_called_once_with(True)
    assert mw.telemetry_timer.interval() == 3000
    wiring.apply_power_mode(True)
    sm.set_low_power.assert_called_once_with(True)  # only on a change
    wiring.apply_power_mode(False)
    sm.set_low_power.assert_called_with(False)
    assert mw.telemetry_timer.interval() == 1000

    import productivity.power as power
    monkeypatch.setattr(power, "low_power_wanted", lambda: True)
    wiring.apply_power_mode()
    assert mw.telemetry_timer.interval() == 3000


def test_daily_digest_runs_once_a_day_after_its_time(wiring, saved_settings, tmp_path, monkeypatch):
    runs = []
    monkeypatch.setattr(wiring, "_run_digest", lambda spoken: runs.append(spoken))
    saved_settings("productivity.daily_digest_time", "")
    wiring._maybe_digest(datetime(2026, 12, 4, 19, 0))
    assert runs == []
    saved_settings("productivity.daily_digest_time", "18:00")
    wiring._maybe_digest(datetime(2026, 12, 4, 17, 59))
    assert runs == []
    wiring._maybe_digest(datetime(2026, 12, 4, 18, 0))
    assert runs == [False]
    wiring._maybe_digest(datetime(2026, 12, 4, 21, 0))
    assert runs == [False]  # once a day

    notes = tmp_path / "notes"
    notes.mkdir(parents=True, exist_ok=True)
    (notes / "2026-12-05_daily_digest.md").write_text("# Digest", encoding="utf-8")
    wiring._maybe_digest(datetime(2026, 12, 5, 18, 30))
    assert runs == [False]  # already saved today (by an earlier run)
    wiring._maybe_digest(datetime(2026, 12, 6, 18, 30))
    assert runs == [False, False]
    wiring._busy = True
    wiring._maybe_digest(datetime(2026, 12, 7, 18, 30))
    assert runs == [False, False]


def test_clipboard_changes_are_kept_only_when_allowed(wiring, saved_settings, monkeypatch):
    calls = []
    monkeypatch.setattr(wiring.hub.clipboard, "capture_now", lambda: calls.append(1) or True)
    saved_settings("productivity.clipboard_history", False)
    wiring._on_clipboard_changed()
    assert calls == []
    saved_settings("productivity.clipboard_history", True)
    wiring._on_clipboard_changed()
    assert calls == [1]


def test_next_calendar_event_on_the_today_card(wiring, saved_settings, qapp, monkeypatch):
    mw = wiring.app.main_window
    mw.set_today_event("Old event")
    saved_settings("productivity.calendar_enabled", False)
    wiring._refresh_next_event()
    assert mw.today_event_lbl.isHidden()

    import productivity.calendar_mail as cm
    saved_settings("productivity.calendar_enabled", True)
    event = SimpleNamespace(title="Standup", start=datetime(2026, 12, 4, 10, 0))
    monkeypatch.setattr(cm, "next_event", lambda *a, **k: (event, None))
    wiring._refresh_next_event()
    assert _wait(qapp, lambda: mw.today_event_lbl.text().startswith("📅 Standup at "))
    assert not mw.today_event_lbl.isHidden()


def test_note_titles_come_from_file_names():
    from ui.productivity_pages import note_title
    assert note_title("2026-12-04_0930_Weekly_sync") == "Weekly sync"
    assert note_title("2026-12-04_daily_digest") == "Daily digest"
    assert note_title("2026-12-04_1100_physics_lecture") == "Physics lecture"
    assert note_title("shopping list") == "Shopping list"
