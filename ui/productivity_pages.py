"""Dashboard pages for the productivity features: Tasks, Routines, Notes & Meetings, Memory and
Workspace (clipboard history, window layouts, search inside files).

Each page reads its own store, refreshes when that store changes (from any thread), runs slow
work off the UI thread, and reports short results through `toast`. Anything only the app can do
(open Settings on a page, the screen-area picker...) goes out through `command(name, arg)`.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
import weakref
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QObject, QTime, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QCompleter, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QTextEdit, QTimeEdit,
    QVBoxLayout, QWidget,
)

from ui.theme import primary_button_qss, ghost_button_qss, danger_button_qss
from ui.theme import (
    COLOR_AURA_CYAN, COLOR_AURA_LAVENDER, COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
)
from ui.ui_kit import vector_icon

# ---------------------------------------------------------------------- shared look
QSS_CARD = """
    QFrame#{name} {{
        background-color: rgba(12, 13, 19, 0.84);
        border-radius: 14px;
        border: 1px solid rgba(143, 150, 163, 0.14);
        border-top: 1px solid rgba(255, 255, 255, 0.07);
    }}
"""
QSS_INPUT = f"""
    QLineEdit, QTextEdit, QTimeEdit {{
        background-color: #0C0D13; color: {COLOR_TEXT_PRIMARY}; font-size: 13px;
        padding: 6px 10px; border-radius: 9px; border: 1px solid rgba(143, 150, 163, 0.20);
        selection-background-color: rgba(94, 234, 212, 0.35);
    }}
    QLineEdit:focus, QTextEdit:focus, QTimeEdit:focus {{ border: 1px solid rgba(94, 234, 212, 0.60); }}
"""
QSS_PRIMARY = primary_button_qss(font_px=12, pad="6px 14px", radius=9)
QSS_GHOST = f"""
    QPushButton {{
        background-color: #161922; color: {COLOR_TEXT_SECONDARY}; font-size: 12px; font-weight: 600;
        padding: 5px 11px; border-radius: 9px; border: 1px solid rgba(143, 150, 163, 0.22);
    }}
    QPushButton:hover {{ background-color: #23263A; color: #FFFFFF; border: 1px solid rgba(94, 234, 212, 0.45); }}
    QPushButton:checked {{ background-color: rgba(94, 234, 212, 0.16); color: #FFFFFF; border: 1px solid rgba(94, 234, 212, 0.50); }}
    QPushButton:disabled {{ color: #5A6072; }}
"""
QSS_ICON = """
    QPushButton {
        background-color: transparent; border-radius: 8px; border: 1px solid transparent;
    }
    QPushButton:hover { background-color: rgba(255, 255, 255, 0.06); border: 1px solid rgba(143, 150, 163, 0.25); }
"""
QSS_ROW = """
    QFrame#ListRow {
        background-color: rgba(22, 25, 34, 0.55);
        border-radius: 10px;
        border: 1px solid rgba(143, 150, 163, 0.10);
    }
    QFrame#ListRow:hover { border: 1px solid rgba(94, 234, 212, 0.30); }
"""
QSS_COMBO = f"""
    QComboBox {{
        background-color: #0C0D13; color: {COLOR_TEXT_PRIMARY}; font-size: 12px; padding: 5px 9px;
        border-radius: 9px; border: 1px solid rgba(143, 150, 163, 0.20);
    }}
    QComboBox QAbstractItemView {{
        background-color: #12141C; color: {COLOR_TEXT_PRIMARY}; selection-background-color: #17463C; selection-color: #5EEAD4;
        border: 1px solid rgba(94, 234, 212, 0.35);
    }}
"""
QSS_SCROLL = """
    QScrollArea { background: transparent; border: none; }
    QScrollArea > QWidget > QWidget { background: transparent; }
    QScrollBar:vertical { background: transparent; width: 6px; margin: 2px 0; }
    QScrollBar::handle:vertical { background: rgba(143, 150, 163, 0.32); border-radius: 3px; min-height: 24px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
"""
QSS_CHECK = f"""
    QCheckBox {{ color: {COLOR_TEXT_PRIMARY}; font-size: 13px; spacing: 9px; background: transparent; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid rgba(143, 150, 163, 0.45); background: #0C0D13; }}
    QCheckBox::indicator:checked {{ background: {COLOR_AURA_CYAN}; border: 1px solid {COLOR_AURA_CYAN}; }}
"""


def note_title(stem: str) -> str:
    """File name -> title: '2026-12-04_0930_Weekly_sync' -> 'Weekly sync', '2026-12-04_daily_digest' -> 'Daily digest'."""
    m = re.match(r"^\d{4}-\d{2}-\d{2}_(?:\d{4}_)?(.+)$", stem)
    title = (m.group(1) if m else stem).replace("_", " ").strip() or stem
    return _upper_first(title)


def _upper_first(text: str) -> str:
    """'today at 3:48 PM' -> 'Today at 3:48 PM' (str.capitalize() would make it '3:48 pm')."""
    return text[:1].upper() + text[1:]


def _label(text: str = "", size: int = 13, color: str = COLOR_TEXT_PRIMARY, weight: int = 400,
           wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(f"font-size: {size}px; font-weight: {weight}; color: {color}; background: transparent; border: none;")
    lbl.setWordWrap(wrap)
    return lbl


def _button(text: str, kind: str = "ghost", icon: str = "", tip: str = "") -> QPushButton:
    btn = QPushButton((" " + text) if (icon and text) else text)
    btn.setCursor(Qt.PointingHandCursor)
    if icon:
        btn.setIcon(vector_icon(icon, "#FFFFFF" if kind == "primary" else COLOR_TEXT_SECONDARY, 13))
    btn.setStyleSheet(QSS_PRIMARY if kind == "primary" else QSS_GHOST)
    if tip:
        btn.setToolTip(tip)
    btn.setAccessibleName(text or tip)
    return btn


def _icon_button(icon: str, tip: str, color: str = COLOR_TEXT_SECONDARY) -> QPushButton:
    btn = QPushButton()
    btn.setIcon(vector_icon(icon, color, 14))
    btn.setFixedSize(28, 28)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setToolTip(tip)
    btn.setAccessibleName(tip)
    btn.setStyleSheet(QSS_ICON)
    return btn


def _line_edit(placeholder: str, accessible: str = "") -> QLineEdit:
    le = QLineEdit()
    le.setPlaceholderText(placeholder)
    le.setAccessibleName(accessible or placeholder)
    le.setStyleSheet(QSS_INPUT)
    return le


def _card(name: str) -> QFrame:
    card = QFrame()
    card.setObjectName(name)
    card.setStyleSheet(QSS_CARD.format(name=name))
    return card


def _scroll_list() -> (QScrollArea, QVBoxLayout):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setStyleSheet(QSS_SCROLL)
    host = QWidget()
    host.setStyleSheet("background: transparent;")
    lay = QVBoxLayout(host)
    lay.setContentsMargins(0, 0, 4, 0)
    lay.setSpacing(6)
    lay.addStretch()
    scroll.setWidget(host)
    return scroll, lay


def _clear(layout: QVBoxLayout):
    """Remove every row but the trailing stretch."""
    while layout.count() > 1:
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.deleteLater()


def _row() -> (QFrame, QHBoxLayout):
    row = QFrame()
    row.setObjectName("ListRow")
    row.setStyleSheet(QSS_ROW)
    lay = QHBoxLayout(row)
    lay.setContentsMargins(10, 7, 6, 7)
    lay.setSpacing(8)
    return row, lay


def _empty(text: str) -> QLabel:
    lbl = _label(text, 12, COLOR_TEXT_MUTED, wrap=True)
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setContentsMargins(8, 18, 8, 18)
    return lbl


def _ago(ts: float) -> str:
    secs = max(0, int(time.time() - ts))
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{secs // 60} min ago"
    if secs < 86400:
        return f"{secs // 3600} h ago"
    return f"{secs // 86400} d ago"


def open_path(path: Path, select: bool = False):
    """Open a file or folder with its usual app (or show it selected in Explorer)."""
    try:
        if select:
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            os.startfile(str(path))  # noqa: S606 - the user's own file, opened on their click
    except Exception:
        pass


class _Bridge(QObject):
    """Brings a worker thread's result back to the UI thread."""
    finished = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.finished.connect(self._deliver)

    @Slot(object, object)
    def _deliver(self, callback, result):
        try:
            callback(result)
        except RuntimeError:
            pass  # the page closed meanwhile


_bridge: Optional[_Bridge] = None


def run_async(fn: Callable, callback: Optional[Callable] = None):
    """Run fn on a worker thread; callback(result or exception) runs on the UI thread."""
    global _bridge
    if _bridge is None:
        _bridge = _Bridge()

    def _work():
        try:
            res = fn()
        except Exception as e:  # handed to the callback to report
            res = e
        if callback is not None:
            _bridge.finished.emit(callback, res)

    threading.Thread(target=_work, daemon=True, name="AURA_PageWork").start()


class _UndoBar(QFrame):
    """'Deleted X · Undo' for a few seconds after something is removed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("UndoBar")
        self.setStyleSheet("""
            QFrame#UndoBar { background-color: rgba(94, 234, 212, 0.10); border-radius: 10px;
                             border: 1px solid rgba(94, 234, 212, 0.30); }
        """)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 5, 6, 5)
        self.lbl = _label("", 12, COLOR_TEXT_PRIMARY, 600)
        lay.addWidget(self.lbl, 1)
        self.btn = _button("Undo", icon="undo")
        self.btn.clicked.connect(self._undo)
        lay.addWidget(self.btn)
        self._fn: Optional[Callable] = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        self.hide()

    def offer(self, text: str, undo_fn: Callable, seconds: int = 8):
        self._fn = undo_fn
        self.lbl.setText(text)
        self.show()
        self._timer.start(seconds * 1000)

    def _undo(self):
        fn, self._fn = self._fn, None
        self.dismiss()
        if fn is not None:
            fn()

    def dismiss(self):
        self._timer.stop()
        self._fn = None
        self.hide()


class ProductivityPage(QWidget):
    toast = Signal(str)
    command = Signal(str, str)
    _store_changed = Signal()

    TITLE = ""
    SUBTITLE = ""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.title_lbl = _label(self.TITLE, 17, "#ECEEF2", 700)
        col.addWidget(self.title_lbl)
        self.subtitle_lbl = _label(self.SUBTITLE, 12, COLOR_TEXT_SECONDARY, wrap=True)
        col.addWidget(self.subtitle_lbl)
        head.addLayout(col, 1)
        self._head_actions = QHBoxLayout()
        self._head_actions.setSpacing(6)
        head.addLayout(self._head_actions)
        self._root.addLayout(head)
        self.undo_bar = _UndoBar()
        self._root.addWidget(self.undo_bar)
        self._store_changed.connect(self.refresh)

    def _watch(self, store):
        """Refresh when the store changes, from any thread, without keeping the page alive."""
        ref = weakref.ref(self)

        def _listener(*_a):
            page = ref()
            if page is None:
                return
            try:
                page._store_changed.emit()
            except RuntimeError:
                pass
        self._listener = _listener
        if hasattr(store, "add_listener"):
            store.add_listener(_listener)
            self.destroyed.connect(lambda *_: getattr(store, "remove_listener", lambda _l: None)(_listener))

    def refresh(self):
        pass

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()


# ====================================================================== Tasks
class TasksPage(ProductivityPage):
    TITLE = "Tasks"
    SUBTITLE = "Reminders pop up even after a restart. Say “remind me to call Sam at 5 pm” or “add milk to my to-do list”."

    def __init__(self, store=None, parent=None):
        super().__init__(parent)
        from productivity.tasks import task_store
        self.store = store or task_store
        cols = QHBoxLayout()
        cols.setSpacing(12)

        # Reminders
        rem = _card("RemindersCard")
        rl = QVBoxLayout(rem)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(8)
        hdr = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(vector_icon("bell", COLOR_AURA_CYAN, 15).pixmap(15, 15))
        hdr.addWidget(icon)
        hdr.addWidget(_label("Reminders", 14, "#ECEEF2", 700))
        hdr.addStretch()
        self.rem_count_lbl = _label("", 12, COLOR_TEXT_SECONDARY)
        hdr.addWidget(self.rem_count_lbl)
        rl.addLayout(hdr)
        self.rem_text = _line_edit("Remind me to…", "Reminder text")
        self.rem_when = _line_edit("When? 5 pm · tomorrow 9 am · in 20 min", "Reminder time")
        self.rem_text.returnPressed.connect(self._add_reminder)
        self.rem_when.returnPressed.connect(self._add_reminder)
        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        add_row.addWidget(self.rem_text, 3)
        add_row.addWidget(self.rem_when, 2)
        self.btn_add_reminder = _button("Add", "primary", "plus")
        self.btn_add_reminder.clicked.connect(self._add_reminder)
        add_row.addWidget(self.btn_add_reminder)
        rl.addLayout(add_row)
        self.rem_error_lbl = _label("", 12, "#FCA5A5", wrap=True)
        self.rem_error_lbl.hide()
        rl.addWidget(self.rem_error_lbl)
        scroll, self._rem_list = _scroll_list()
        rl.addWidget(scroll, 1)
        cols.addWidget(rem, 1)

        # To-dos
        todo = _card("TodosCard")
        tl = QVBoxLayout(todo)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(8)
        hdr2 = QHBoxLayout()
        icon2 = QLabel()
        icon2.setPixmap(vector_icon("check", COLOR_AURA_CYAN, 15).pixmap(15, 15))
        hdr2.addWidget(icon2)
        hdr2.addWidget(_label("To-do", 14, "#ECEEF2", 700))
        hdr2.addStretch()
        self.todo_count_lbl = _label("", 12, COLOR_TEXT_SECONDARY)
        hdr2.addWidget(self.todo_count_lbl)
        self.btn_clear_done = _button("Clear done", tip="Remove ticked-off items")
        self.btn_clear_done.clicked.connect(self._clear_done)
        hdr2.addWidget(self.btn_clear_done)
        tl.addLayout(hdr2)
        add2 = QHBoxLayout()
        add2.setSpacing(6)
        self.todo_input = _line_edit("Add a to-do and press Enter", "New to-do")
        self.todo_input.returnPressed.connect(self._add_todo)
        add2.addWidget(self.todo_input, 1)
        self.btn_add_todo = _button("Add", "primary", "plus")
        self.btn_add_todo.clicked.connect(self._add_todo)
        add2.addWidget(self.btn_add_todo)
        tl.addLayout(add2)
        scroll2, self._todo_list = _scroll_list()
        tl.addWidget(scroll2, 1)
        cols.addWidget(todo, 1)

        self._root.addLayout(cols, 1)
        self._watch(self.store)
        self.refresh()

    # -------------------------------------------------------------- actions
    def _show_error(self, text: str):
        self.rem_error_lbl.setText(text)
        self.rem_error_lbl.setVisible(bool(text))

    def _add_reminder(self):
        from productivity.tasks import parse_reminder, parse_when
        text = self.rem_text.text().strip()
        when_txt = self.rem_when.text().strip()
        if not text:
            self._show_error("What should I remind you about?")
            return
        when = None
        if when_txt:
            when, _ = parse_when(when_txt)
        if when is None:
            sentence = text if text.lower().startswith(("remind", "set a reminder")) else f"remind me to {text} {when_txt}"
            parsed = parse_reminder(sentence.strip())
            if parsed:
                when, text = parsed
        if when is None:
            self._show_error("When? Try “5 pm”, “tomorrow 9 am” or “in 20 minutes”.")
            return
        if when < datetime.now():
            self._show_error("That time has already passed.")
            return
        self._show_error("")
        self.store.add_reminder(text, when)
        self.rem_text.clear()
        self.rem_when.clear()
        self.rem_text.setFocus()

    def _add_todo(self):
        text = self.todo_input.text().strip()
        if text and self.store.add_todo(text):
            self.todo_input.clear()

    def _clear_done(self):
        n = self.store.clear_done()
        if n:
            self.toast.emit(f"Cleared {n} done item{'s' if n != 1 else ''}")

    def _delete(self, item_id: str, what: str):
        item = self.store.delete(item_id)
        if item:
            self.undo_bar.offer(f"Deleted {what} “{item.get('text', '')[:40]}”", lambda: self.store.restore(item))

    # -------------------------------------------------------------- lists
    def refresh(self):
        from productivity.tasks import describe_due
        _clear(self._rem_list)
        reminders = self.store.list_reminders()
        self.rem_count_lbl.setText(f"{len(reminders)} upcoming" if reminders else "")
        if not reminders:
            self._rem_list.insertWidget(0, _empty("No reminders. Add one above or just say it."))
        for i, r in enumerate(reminders):
            row, lay = _row()
            col = QVBoxLayout()
            col.setSpacing(1)
            t = _label(r["text"], 13, COLOR_TEXT_PRIMARY, 600, wrap=True)
            col.addWidget(t)
            col.addWidget(_label(_upper_first(describe_due(r["due"])), 12, COLOR_AURA_CYAN))
            lay.addLayout(col, 1)
            snooze = _button("+10 min", tip="Push this reminder back 10 minutes")
            snooze.clicked.connect(lambda _c=False, rid=r["id"]: self.store.snooze(rid, 10))
            lay.addWidget(snooze)
            rm = _icon_button("trash", "Delete reminder")
            rm.clicked.connect(lambda _c=False, rid=r["id"]: self._delete(rid, "reminder"))
            lay.addWidget(rm)
            self._rem_list.insertWidget(i, row)

        _clear(self._todo_list)
        todos = self.store.list_todos(include_done=True)
        open_n = sum(1 for t in todos if not t.get("done"))
        self.todo_count_lbl.setText(f"{open_n} open" if todos else "")
        self.btn_clear_done.setVisible(any(t.get("done") for t in todos))
        if not todos:
            self._todo_list.insertWidget(0, _empty("Nothing to do. Nice."))
        for i, t in enumerate(todos):
            row, lay = _row()
            chk = QCheckBox(t["text"].replace("&", "&&"))  # "&" would underline the next letter
            chk.setToolTip(t["text"])
            chk.setStyleSheet(QSS_CHECK)
            chk.setChecked(bool(t.get("done")))
            if t.get("done"):
                f = chk.font()
                f.setStrikeOut(True)
                chk.setFont(f)
                chk.setStyleSheet(QSS_CHECK.replace(f"color: {COLOR_TEXT_PRIMARY}; font-size: 13px", f"color: {COLOR_TEXT_MUTED}; font-size: 13px"))
            chk.toggled.connect(lambda on, tid=t["id"]: self.store.set_done(tid, on))
            lay.addWidget(chk, 1)
            rm = _icon_button("trash", "Delete to-do")
            rm.clicked.connect(lambda _c=False, tid=t["id"]: self._delete(tid, "to-do"))
            lay.addWidget(rm)
            self._todo_list.insertWidget(i, row)


# ====================================================================== Routines
class _StepRow(QFrame):
    removed = Signal(object)

    def __init__(self, step: Optional[Dict] = None, completions: Optional[Dict[str, List[str]]] = None):
        super().__init__()
        from productivity.routines import STEP_TOOLS
        self._tools = STEP_TOOLS
        self._completions = completions or {}
        self.setObjectName("ListRow")
        self.setStyleSheet(QSS_ROW)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 4, 5)
        lay.setSpacing(6)
        self.tool_combo = QComboBox()
        self.tool_combo.setStyleSheet(QSS_COMBO)
        self.tool_combo.setAccessibleName("Step")
        for key, spec in STEP_TOOLS.items():
            self.tool_combo.addItem(spec["label"], key)
        lay.addWidget(self.tool_combo, 2)
        self.arg_edit = _line_edit("", "Step detail")
        lay.addWidget(self.arg_edit, 3)
        rm = _icon_button("trash", "Remove step")
        rm.clicked.connect(lambda: self.removed.emit(self))
        lay.addWidget(rm)
        self.tool_combo.currentIndexChanged.connect(self._sync_hint)
        if step:
            idx = self.tool_combo.findData(step.get("tool"))
            if idx >= 0:
                self.tool_combo.setCurrentIndex(idx)
            spec = STEP_TOOLS.get(step.get("tool"), {})
            arg = spec.get("arg", "")
            if arg:
                self.arg_edit.setText(str((step.get("args") or {}).get(arg, "")))
        self._sync_hint()

    def _sync_hint(self):
        tool = self.tool_combo.currentData()
        spec = self._tools.get(tool, {})
        self.arg_edit.setPlaceholderText(spec.get("hint", ""))
        self.arg_edit.setVisible(bool(spec.get("arg")))
        words = self._completions.get(tool)
        if words:
            comp = QCompleter(words, self.arg_edit)
            comp.setCaseSensitivity(Qt.CaseInsensitive)
            self.arg_edit.setCompleter(comp)
        else:
            self.arg_edit.setCompleter(None)

    def step(self) -> Optional[Dict]:
        tool = self.tool_combo.currentData()
        spec = self._tools.get(tool, {})
        arg = spec.get("arg", "")
        if not arg:
            return {"tool": tool, "args": {}}
        value = self.arg_edit.text().strip()
        if not value:
            return None
        if tool == "set_timer":
            try:
                secs = int(float(value))
            except ValueError:
                return None
            return {"tool": tool, "args": {"duration_seconds": secs, "label": "Routine timer"}}
        return {"tool": tool, "args": {arg: value}}


class RoutinesPage(ProductivityPage):
    TITLE = "Routines"
    SUBTITLE = "Several steps under one phrase, run when you say it, every day at a set time, or when AURA starts."

    def __init__(self, macros=None, routines=None, parent=None):
        super().__init__(parent)
        from ai.macros import macro_manager
        from productivity.routines import routine_store
        self.macros = macros or macro_manager
        self.routines = routines or routine_store
        self._editing: Optional[str] = None

        self.btn_new = _button("New routine", "primary", "plus")
        self.btn_new.clicked.connect(lambda: self.edit_routine(None))
        self._head_actions.addWidget(self.btn_new)

        # Suggestions from habits
        self.suggest_card = _card("RoutineSuggestCard")
        self.suggest_card.setStyleSheet(QSS_CARD.format(name="RoutineSuggestCard").replace(
            "rgba(143, 150, 163, 0.14)", "rgba(94, 234, 212, 0.30)"))
        sl = QVBoxLayout(self.suggest_card)
        sl.setContentsMargins(14, 10, 14, 10)
        sl.setSpacing(6)
        sl.addWidget(_label("Suggested from your habits", 12, COLOR_AURA_CYAN, 700))
        self._suggest_list = QVBoxLayout()
        self._suggest_list.setSpacing(6)
        sl.addLayout(self._suggest_list)
        self.suggest_card.hide()
        self._root.addWidget(self.suggest_card)

        body = QHBoxLayout()
        body.setSpacing(12)
        list_card = _card("RoutineListCard")
        ll = QVBoxLayout(list_card)
        ll.setContentsMargins(12, 12, 12, 12)
        scroll, self._list = _scroll_list()
        ll.addWidget(scroll)
        body.addWidget(list_card, 3)

        # Editor
        self.editor = _card("RoutineEditor")
        el = QVBoxLayout(self.editor)
        el.setContentsMargins(14, 12, 14, 12)
        el.setSpacing(8)
        self.editor_title = _label("New routine", 14, "#ECEEF2", 700)
        el.addWidget(self.editor_title)
        el.addWidget(_label("Name", 12, COLOR_TEXT_SECONDARY, 600))
        self.name_edit = _line_edit("e.g. morning start", "Routine name")
        el.addWidget(self.name_edit)
        el.addWidget(_label("Also run it when I say (comma separated)", 12, COLOR_TEXT_SECONDARY, 600))
        self.triggers_edit = _line_edit("start my day, good morning aura", "Trigger phrases")
        el.addWidget(self.triggers_edit)
        el.addWidget(_label("Steps, in order", 12, COLOR_TEXT_SECONDARY, 600))
        self._steps_box = QVBoxLayout()
        self._steps_box.setSpacing(5)
        el.addLayout(self._steps_box)
        self.btn_add_step = _button("Add step", icon="plus")
        self.btn_add_step.clicked.connect(lambda: self._add_step(None))
        el.addWidget(self.btn_add_step, 0, Qt.AlignLeft)

        el.addWidget(_label("Runs by itself", 12, COLOR_TEXT_SECONDARY, 600))
        sched = QHBoxLayout()
        sched.setSpacing(6)
        self.sched_combo = QComboBox()
        self.sched_combo.setStyleSheet(QSS_COMBO)
        self.sched_combo.setAccessibleName("Schedule")
        self.sched_combo.addItem("Only when I ask", "off")
        self.sched_combo.addItem("Every day at", "daily")
        self.sched_combo.addItem("When AURA starts", "startup")
        sched.addWidget(self.sched_combo, 1)
        self.time_edit = QTimeEdit(QTime(9, 0))
        self.time_edit.setDisplayFormat("hh:mm AP")
        self.time_edit.setStyleSheet(QSS_INPUT)
        self.time_edit.setAccessibleName("Time")
        sched.addWidget(self.time_edit)
        el.addLayout(sched)
        days = QHBoxLayout()
        days.setSpacing(4)
        from productivity.routines import WEEKDAYS
        self._day_btns: List[QPushButton] = []
        for i, d in enumerate(WEEKDAYS):
            b = _button(d)
            b.setCheckable(True)
            b.setChecked(i < 5)
            b.setFixedWidth(42)
            self._day_btns.append(b)
            days.addWidget(b)
        days.addStretch()
        self._days_row = QWidget()
        self._days_row.setLayout(days)
        el.addWidget(self._days_row)
        self.sched_combo.currentIndexChanged.connect(self._sync_schedule_widgets)

        self.editor_error = _label("", 12, "#FCA5A5", wrap=True)
        self.editor_error.hide()
        el.addWidget(self.editor_error)
        el.addStretch()
        actions = QHBoxLayout()
        self.btn_save = _button("Save routine", "primary")
        self.btn_save.clicked.connect(self._save)
        self.btn_cancel = _button("Cancel")
        self.btn_cancel.clicked.connect(self._close_editor)
        actions.addWidget(self.btn_save)
        actions.addWidget(self.btn_cancel)
        actions.addStretch()
        el.addLayout(actions)
        self.editor.hide()
        body.addWidget(self.editor, 2)
        self._root.addLayout(body, 1)
        self._step_rows: List[_StepRow] = []
        self._sync_schedule_widgets()
        self.refresh()

    # -------------------------------------------------------------- list
    def refresh(self):
        from productivity.routines import describe_step
        _clear(self._list)
        macros = sorted(self.macros.list_macros(), key=lambda m: m.get("name", ""))
        if not macros:
            self._list.insertWidget(0, _empty("No routines yet. Make one with “New routine”."))
        for i, m in enumerate(macros):
            name = m.get("name", "")
            row = QFrame()
            row.setObjectName("ListRow")
            row.setStyleSheet(QSS_ROW)
            v = QVBoxLayout(row)
            v.setContentsMargins(12, 9, 8, 9)
            v.setSpacing(3)
            top = QHBoxLayout()
            top.addWidget(_label(name.title(), 14, COLOR_TEXT_PRIMARY, 700), 1)
            sched = self.routines.describe(name)
            pill = _label(sched, 12, COLOR_AURA_CYAN if sched != "Only when you ask" else COLOR_TEXT_MUTED, 600)
            top.addWidget(pill)
            run = _icon_button("play", f"Run {name}", COLOR_AURA_CYAN)
            run.clicked.connect(lambda _c=False, n=name: self._run(n))
            top.addWidget(run)
            ed = _icon_button("edit", f"Edit {name}")
            ed.clicked.connect(lambda _c=False, n=name: self.edit_routine(n))
            top.addWidget(ed)
            rm = _icon_button("trash", f"Delete {name}")
            rm.clicked.connect(lambda _c=False, n=name: self._delete(n))
            top.addWidget(rm)
            v.addLayout(top)
            steps = " → ".join(describe_step(s) for s in m.get("steps", []))
            v.addWidget(_label(steps, 12, COLOR_TEXT_SECONDARY, wrap=True))
            trig = [t for t in m.get("triggers", []) if t != name][:3]
            say = "Say “" + name + "”" + ("".join(f" or “{t}”" for t in trig))
            v.addWidget(_label(say, 12, COLOR_TEXT_MUTED, wrap=True))
            self._list.insertWidget(i, row)
        self._refresh_suggestions(macros)

    def _refresh_suggestions(self, macros):
        while self._suggest_list.count():
            item = self._suggest_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        try:
            sugg = self.routines.suggestions([m.get("steps", []) for m in macros])
        except Exception:
            sugg = []
        for s in sugg:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(_label(s["text"], 13, COLOR_TEXT_PRIMARY, wrap=True), 1)
            make = _button("Make it a routine", "primary")
            make.clicked.connect(lambda _c=False, sg=s: self.edit_routine(None, suggestion=sg))
            h.addWidget(make)
            no = _button("Not now")
            no.clicked.connect(lambda _c=False, k=s["key"]: (self.routines.dismiss_suggestion(k), self.refresh()))
            h.addWidget(no)
            self._suggest_list.addWidget(row)
        self.suggest_card.setVisible(bool(sugg))

    def _run(self, name: str):
        from ai.system_actions import SystemActionDispatcher as D
        self.toast.emit(f"Running {name.title()}…")
        run_async(lambda: self.macros.run_macro_by_name(name, D),
                  lambda res: self.toast.emit(res[1][:120] if isinstance(res, tuple) else f"{name.title()} failed"))

    def _delete(self, name: str):
        macro = next((m for m in self.macros.list_macros() if m.get("name") == name), None)
        schedule = self.routines.get_schedule(name)
        if not self.macros.delete_macro(name):
            return
        self.routines.forget(name)

        def _restore():
            if macro:
                self.macros.save_macro(macro["name"], macro.get("triggers", []), macro.get("steps", []))
                self.routines.set_schedule(macro["name"], schedule.get("type", "off"), schedule.get("time", "09:00"),
                                           schedule.get("days"))
            self.refresh()
        self.undo_bar.offer(f"Deleted routine “{name.title()}”", _restore)
        if self._editing == name:
            self._close_editor()
        self.refresh()

    # -------------------------------------------------------------- editor
    def _completions(self) -> Dict[str, List[str]]:
        from productivity.routines import SYSTEM_ACTIONS
        try:
            from productivity.window_layouts import layout_store
            layouts = layout_store.names()
        except Exception:
            layouts = []
        return {
            "system_control": list(SYSTEM_ACTIONS),
            "apply_layout": layouts,
            "run_macro": [m.get("name", "") for m in self.macros.list_macros()],
            "open_folder": ["downloads", "documents", "desktop", "pictures", "music", "videos"],
            "open_application": ["chrome", "edge", "vscode", "notepad", "spotify", "explorer", "word", "excel", "outlook"],
        }

    def _add_step(self, step: Optional[Dict]):
        row = _StepRow(step, self._completions())
        row.removed.connect(self._remove_step)
        self._step_rows.append(row)
        self._steps_box.addWidget(row)

    def _remove_step(self, row):
        if row in self._step_rows:
            self._step_rows.remove(row)
            row.hide()
            row.deleteLater()

    def _sync_schedule_widgets(self):
        daily = self.sched_combo.currentData() == "daily"
        self.time_edit.setVisible(daily)
        self._days_row.setVisible(daily)

    def edit_routine(self, name: Optional[str], suggestion: Optional[Dict] = None):
        for r in list(self._step_rows):
            self._remove_step(r)
        self.editor_error.hide()
        self._editing = name
        macro = next((m for m in self.macros.list_macros() if m.get("name") == name), None) if name else None
        if macro:
            self.editor_title.setText(f"Edit “{name.title()}”")
            self.name_edit.setText(name)
            self.triggers_edit.setText(", ".join(t for t in macro.get("triggers", []) if t != name))
            for st in macro.get("steps", []):
                self._add_step(st)
            sched = self.routines.get_schedule(name)
        else:
            self.editor_title.setText("New routine")
            self.name_edit.setText((suggestion or {}).get("name", ""))
            self.triggers_edit.clear()
            for st in (suggestion or {}).get("steps", []) or [None]:
                self._add_step(st)
            sched = {"type": "daily", "time": suggestion["time"], "days": suggestion["days"]} if suggestion else {"type": "off"}
            if suggestion:
                self.routines.dismiss_suggestion(suggestion["key"])
        idx = self.sched_combo.findData(sched.get("type", "off"))
        self.sched_combo.setCurrentIndex(max(0, idx))
        try:
            hh, mm = (int(x) for x in str(sched.get("time", "09:00")).split(":")[:2])
        except ValueError:
            hh, mm = 9, 0
        self.time_edit.setTime(QTime(hh, mm))
        days = sched.get("days") or [0, 1, 2, 3, 4]
        for i, b in enumerate(self._day_btns):
            b.setChecked(i in days)
        self._sync_schedule_widgets()
        self.editor.show()
        self.name_edit.setFocus()

    def _close_editor(self):
        self._editing = None
        self.editor.hide()

    def _save(self):
        name = " ".join(self.name_edit.text().strip().lower().split())
        steps = [r.step() for r in self._step_rows]
        if not name:
            return self._editor_fail("Give the routine a name.")
        if not steps or any(s is None for s in steps):
            return self._editor_fail("Fill in every step (or remove the empty ones). Timers take seconds.")
        triggers = [t.strip().lower() for t in self.triggers_edit.text().split(",") if t.strip()]
        kind = self.sched_combo.currentData()
        days = [i for i, b in enumerate(self._day_btns) if b.isChecked()]
        if kind == "daily" and not days:
            return self._editor_fail("Pick at least one day.")
        old = self._editing
        if not self.macros.save_macro(name, triggers, steps):
            return self._editor_fail("I couldn't save that routine.")
        if old and old != name:
            self.macros.delete_macro(old)
            self.routines.rename(old, name)
        self.routines.set_schedule(name, kind, self.time_edit.time().toString("HH:mm"), days)
        self.toast.emit(f"Saved routine “{name.title()}”")
        self._close_editor()
        self.refresh()

    def _editor_fail(self, text: str):
        self.editor_error.setText(text)
        self.editor_error.show()


# ====================================================================== Notes & meetings
class NotesPage(ProductivityPage):
    TITLE = "Notes & Meetings"
    SUBTITLE = "Record a meeting or lecture and get a summary with action items. Save any answer as a note."

    def __init__(self, hub_fn: Optional[Callable] = None, parent=None):
        super().__init__(parent)
        self._hub_fn = hub_fn
        grid = QGridLayout()
        grid.setSpacing(12)

        # Meeting recorder
        meet = _card("MeetingCard")
        ml = QVBoxLayout(meet)
        ml.setContentsMargins(14, 12, 14, 12)
        ml.setSpacing(8)
        hdr = QHBoxLayout()
        hdr.addWidget(_label("Meeting notes", 14, "#ECEEF2", 700))
        hdr.addStretch()
        self.meeting_time_lbl = _label("", 13, COLOR_AURA_CYAN, 700)
        hdr.addWidget(self.meeting_time_lbl)
        ml.addLayout(hdr)
        self.meeting_title = _line_edit("Title, e.g. Weekly sync or Physics lecture", "Meeting title")
        ml.addWidget(self.meeting_title)
        row = QHBoxLayout()
        self.btn_meeting = _button("Start recording", "primary", "record")
        self.btn_meeting.clicked.connect(self._toggle_meeting)
        row.addWidget(self.btn_meeting)
        row.addStretch()
        ml.addLayout(row)
        self.meeting_status_lbl = _label("Uses its own microphone stream, so you can still ask AURA questions. "
                                         "The transcript and summary stay on this PC unless you allow the cloud in Settings.",
                                         12, COLOR_TEXT_SECONDARY, wrap=True)
        ml.addWidget(self.meeting_status_lbl)
        self.live_lbl = _label("", 12, COLOR_TEXT_MUTED, wrap=True)
        self.live_lbl.hide()
        ml.addWidget(self.live_lbl)
        ml.addStretch()
        grid.addWidget(meet, 0, 0)

        # Quick actions
        quick = _card("NotesQuickCard")
        ql = QVBoxLayout(quick)
        ql.setContentsMargins(14, 12, 14, 12)
        ql.setSpacing(8)
        ql.addWidget(_label("Notes", 14, "#ECEEF2", 700))
        self.dest_lbl = _label("", 12, COLOR_TEXT_SECONDARY, wrap=True)
        ql.addWidget(self.dest_lbl)
        btns = QHBoxLayout()
        btns.setSpacing(6)
        self.btn_save_answer = _button("Save last answer", "primary", "note")
        self.btn_save_answer.clicked.connect(self._save_answer)
        btns.addWidget(self.btn_save_answer)
        self.btn_digest = _button("Today's digest", icon="calendar")
        self.btn_digest.clicked.connect(self._digest)
        btns.addWidget(self.btn_digest)
        btns.addStretch()
        ql.addLayout(btns)
        btns2 = QHBoxLayout()
        btns2.setSpacing(6)
        self.btn_open_folder = _button("Open notes folder")
        self.btn_open_folder.clicked.connect(self._open_folder)
        btns2.addWidget(self.btn_open_folder)
        self.btn_change_dest = _button("Change where notes go")
        self.btn_change_dest.clicked.connect(lambda: self.command.emit("open_settings", "notes"))
        btns2.addWidget(self.btn_change_dest)
        btns2.addStretch()
        ql.addLayout(btns2)
        self.digest_lbl = _label("", 13, COLOR_TEXT_PRIMARY, wrap=True)
        self.digest_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.digest_lbl.hide()
        ql.addWidget(self.digest_lbl)
        ql.addStretch()
        grid.addWidget(quick, 0, 1)

        # Recent notes
        recent = _card("RecentNotesCard")
        rl = QVBoxLayout(recent)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(8)
        rl.addWidget(_label("Recent notes", 14, "#ECEEF2", 700))
        scroll, self._notes_list = _scroll_list()
        rl.addWidget(scroll, 1)
        grid.addWidget(recent, 1, 0, 1, 2)
        grid.setRowStretch(1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self._root.addLayout(grid, 1)

        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._update_meeting_time)
        self.refresh()

    def _hub(self):
        if self._hub_fn is not None:
            return self._hub_fn()
        from productivity.hub import get_hub
        return get_hub()

    def _recording(self) -> bool:
        m = getattr(self._hub(), "meeting", None)
        return bool(m is not None and m.recording)

    def _toggle_meeting(self):
        hub = self._hub()
        if self._recording():
            self.toast.emit(hub.stop_meeting())
        else:
            title = self.meeting_title.text().strip() or "Meeting"
            self.toast.emit(hub.start_meeting(title))
        self._sync_meeting()

    def set_meeting_state(self, state: str, message: str):
        """From the app: 'recording', 'status', 'done' (message = note path)."""
        if state == "done":
            self.meeting_status_lbl.setText(f"Saved: {Path(message).name}" if message else "Stopped.")
            self.refresh()
        elif state == "status" and message:
            self.meeting_status_lbl.setText(message)
        self._sync_meeting()

    def _sync_meeting(self):
        rec = self._recording()
        self.btn_meeting.setText(" Stop and summarise" if rec else " Start recording")
        self.btn_meeting.setIcon(vector_icon("stop" if rec else "record", "#FFFFFF", 13))
        self.meeting_title.setEnabled(not rec)
        self.live_lbl.setVisible(rec)
        if rec and not self._tick.isActive():
            self._tick.start()
        elif not rec:
            self._tick.stop()
            self.meeting_time_lbl.setText("")
        self._update_meeting_time()

    def _update_meeting_time(self):
        m = getattr(self._hub(), "meeting", None)
        if m is None or not m.recording:
            return
        secs = int(m.elapsed)
        self.meeting_time_lbl.setText(f"● {secs // 60:02d}:{secs % 60:02d}")
        live = (m.live_text or "").strip()
        self.live_lbl.setText(("…" + live[-220:]) if len(live) > 220 else (live or "Listening…"))

    def _save_answer(self):
        self.toast.emit(self._hub().save_answer_to_notes())
        self.refresh()

    def _digest(self):
        self.btn_digest.setEnabled(False)
        self.digest_lbl.setText("Putting your day together…")
        self.digest_lbl.show()

        def _done(res):
            self.btn_digest.setEnabled(True)
            self.digest_lbl.setText(res if isinstance(res, str) else "I couldn't build the digest just now.")
            self.refresh()
        run_async(lambda: self._hub().digest(save=True), _done)

    def _open_folder(self):
        from productivity.notes_export import notes_folder
        folder = notes_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        open_path(folder)

    def refresh(self):
        from productivity.notes_export import notes_folder, recent_notes
        try:
            from settings.settings_manager import settings_manager
            dest = settings_manager.get("productivity.notes_destination", "markdown")
        except Exception:
            dest = "markdown"
        names = {"markdown": "Markdown files", "obsidian": "your Obsidian vault", "notion": "Notion"}
        where = names.get(dest, "Markdown files")
        self.dest_lbl.setText(f"Notes go to {where}" + (f" · {notes_folder()}" if dest == "markdown" else ""))
        _clear(self._notes_list)
        try:
            notes = recent_notes(12)
        except Exception:
            notes = []
        if not notes:
            self._notes_list.insertWidget(0, _empty("No notes yet. Save an answer or record a meeting."))
        for i, p in enumerate(notes):
            row, lay = _row()
            ico = QLabel()
            ico.setPixmap(vector_icon("note", COLOR_AURA_LAVENDER, 14).pixmap(14, 14))
            lay.addWidget(ico)
            lay.addWidget(_label(note_title(p.stem), 13, COLOR_TEXT_PRIMARY, 600), 1)
            try:
                when = datetime.fromtimestamp(p.stat().st_mtime).strftime("%d %b, %I:%M %p").replace(" 0", " ")
            except Exception:
                when = ""
            lay.addWidget(_label(when, 12, COLOR_TEXT_MUTED))
            op = _button("Open")
            op.clicked.connect(lambda _c=False, path=p: open_path(path))
            lay.addWidget(op)
            self._notes_list.insertWidget(i, row)
        self._sync_meeting()


# ====================================================================== Memory
class MemoryPage(ProductivityPage):
    TITLE = "Memory"
    SUBTITLE = "What AURA remembers. Facts shape its answers; past questions help it recall context. It all stays on this PC."

    def __init__(self, store=None, parent=None):
        super().__init__(parent)
        from history.memory_store import memory_store
        self.store = store or memory_store
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.search = _line_edit("Search memory…", "Search memory")
        self.search.textChanged.connect(lambda _t: self._debounce.start())
        bar.addWidget(self.search, 1)
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        self._filters = {}
        for key, text in (("", "All"), ("fact", "Facts"), ("turn", "Past questions")):
            b = _button(text)
            b.setCheckable(True)
            b.setChecked(key == "")
            b.clicked.connect(lambda _c=False: self.refresh())
            self._filter_group.addButton(b)
            self._filters[key] = b
            bar.addWidget(b)
        self._root.addLayout(bar)

        add = QHBoxLayout()
        add.setSpacing(6)
        self.fact_input = _line_edit("Teach AURA something, e.g. “I prefer metric units”", "New fact")
        self.fact_input.returnPressed.connect(self._add_fact)
        add.addWidget(self.fact_input, 1)
        self.btn_add_fact = _button("Remember", "primary", "plus")
        self.btn_add_fact.clicked.connect(self._add_fact)
        add.addWidget(self.btn_add_fact)
        self.btn_forget_all = _button("Forget everything")
        self.btn_forget_all.clicked.connect(self._forget_all)
        add.addWidget(self.btn_forget_all)
        self._root.addLayout(add)

        card = _card("MemoryListCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(6)
        self.count_lbl = _label("", 12, COLOR_TEXT_SECONDARY)
        cl.addWidget(self.count_lbl)
        scroll, self._list = _scroll_list()
        cl.addWidget(scroll, 1)
        self._root.addWidget(card, 1)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self.refresh)
        self.refresh()

    def _kind(self) -> Optional[str]:
        for key, b in self._filters.items():
            if b.isChecked():
                return key or None
        return None

    def _add_fact(self):
        text = self.fact_input.text().strip()
        if text and self.store.save_fact(text):
            self.fact_input.clear()
            self.toast.emit("Got it. I'll remember that.")
            self.refresh()

    def _forget_all(self):
        n = self.store.count()
        if not n:
            return
        box = QMessageBox(self)
        box.setWindowTitle("Forget everything?")
        box.setText(f"Delete all {n} memories? This can't be undone.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec() == QMessageBox.Yes:
            self.store.clear()
            self.toast.emit("Memory cleared")
            self.refresh()

    def _delete(self, entry: Dict):
        if self.store.delete_entry(entry["id"]):
            def _restore():
                if entry["kind"] == "fact":
                    self.store.save_fact(entry["answer"])
                else:
                    self.store.index_turn(entry["question"], entry["answer"], kind=entry["kind"])
                self.refresh()
            self.undo_bar.offer("Forgot it", _restore)
            self.refresh()

    def _edit(self, row: QFrame, entry: Dict):
        lay = row.layout()
        editor = QTextEdit()
        editor.setPlainText(entry["answer"])
        editor.setStyleSheet(QSS_INPUT)
        editor.setFixedHeight(72)
        editor.setAccessibleName("Edit memory")
        save = _button("Save", "primary")
        cancel = _button("Cancel")
        holder = QWidget()
        h = QHBoxLayout(holder)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(editor, 1)
        v = QVBoxLayout()
        v.addWidget(save)
        v.addWidget(cancel)
        h.addLayout(v)
        for i in range(lay.count()):
            item = lay.itemAt(i)
            if item.widget():
                item.widget().hide()
        lay.addWidget(holder)
        save.clicked.connect(lambda: (self.store.update_entry(entry["id"], editor.toPlainText()), self.refresh()))
        cancel.clicked.connect(self.refresh)
        editor.setFocus()

    def refresh(self):
        _clear(self._list)
        kind = self._kind()
        entries = self.store.list_entries(kind=kind, search=self.search.text(), limit=150)
        total = self.store.count()
        self.count_lbl.setText(f"Showing {len(entries)} of {total}" if total else "")
        self.btn_forget_all.setEnabled(total > 0)
        if not entries:
            self._list.insertWidget(0, _empty("Nothing here yet. Say “remember that I…”, or add a fact above."
                                              if not self.search.text() else "No matches."))
        for i, e in enumerate(entries):
            row, lay = _row()
            badge = _label("Fact" if e["kind"] == "fact" else "Q&A", 12,
                           COLOR_AURA_CYAN if e["kind"] == "fact" else COLOR_AURA_LAVENDER, 700)
            badge.setFixedWidth(34)
            lay.addWidget(badge, 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(1)
            if e["kind"] == "fact":
                col.addWidget(_label(e["answer"][:300], 13, COLOR_TEXT_PRIMARY, wrap=True))
            else:
                col.addWidget(_label(e["question"][:160], 13, COLOR_TEXT_PRIMARY, 600, wrap=True))
                col.addWidget(_label(e["answer"][:220], 12, COLOR_TEXT_SECONDARY, wrap=True))
            col.addWidget(_label(e.get("created_at", "")[:16].replace("T", " "), 12, COLOR_TEXT_MUTED))
            lay.addLayout(col, 1)
            ed = _icon_button("edit", "Edit")
            ed.clicked.connect(lambda _c=False, r=row, en=e: self._edit(r, en))
            lay.addWidget(ed, 0, Qt.AlignTop)
            rm = _icon_button("trash", "Forget")
            rm.clicked.connect(lambda _c=False, en=e: self._delete(en))
            lay.addWidget(rm, 0, Qt.AlignTop)
            self._list.insertWidget(i, row)


# ====================================================================== Workspace
class WorkspacePage(ProductivityPage):
    TITLE = "Workspace"
    SUBTITLE = "Clipboard history, saved window layouts and search inside your files."

    def __init__(self, hub_fn: Optional[Callable] = None, clipboard=None, layouts=None, parent=None):
        super().__init__(parent)
        from productivity.clipboard_history import clipboard_history
        from productivity.window_layouts import layout_store
        self._hub_fn = hub_fn
        self.clipboard = clipboard or clipboard_history
        self.layouts = layouts or layout_store
        grid = QGridLayout()
        grid.setSpacing(12)

        # Clipboard
        clip = _card("ClipboardCard")
        cl = QVBoxLayout(clip)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(8)
        hdr = QHBoxLayout()
        hdr.addWidget(_label("Clipboard history", 14, "#ECEEF2", 700))
        hdr.addStretch()
        self.chk_clip = QCheckBox("Keep")
        self.chk_clip.setStyleSheet(QSS_CHECK)
        self.chk_clip.setToolTip("Remember the last 25 things you copy (text only, in memory, cleared when AURA closes)")
        self.chk_clip.toggled.connect(self._toggle_clip)
        hdr.addWidget(self.chk_clip)
        self.btn_clear_clip = _button("Clear")
        self.btn_clear_clip.clicked.connect(self._clear_clip)
        hdr.addWidget(self.btn_clear_clip)
        cl.addLayout(hdr)
        cl.addWidget(_label("Say “paste the one before that”. Copies from password managers are skipped.",
                            12, COLOR_TEXT_SECONDARY, wrap=True))
        scroll, self._clip_list = _scroll_list()
        cl.addWidget(scroll, 1)
        grid.addWidget(clip, 0, 0, 2, 1)

        # Layouts
        lay_card = _card("LayoutsCard")
        ll = QVBoxLayout(lay_card)
        ll.setContentsMargins(14, 12, 14, 12)
        ll.setSpacing(8)
        ll.addWidget(_label("Window layouts", 14, "#ECEEF2", 700))
        save_row = QHBoxLayout()
        save_row.setSpacing(6)
        self.layout_name = _line_edit("Name, e.g. coding", "Layout name")
        self.layout_name.returnPressed.connect(self._save_layout)
        save_row.addWidget(self.layout_name, 1)
        self.btn_save_layout = _button("Save current windows", "primary")
        self.btn_save_layout.clicked.connect(self._save_layout)
        save_row.addWidget(self.btn_save_layout)
        ll.addLayout(save_row)
        scroll2, self._layout_list = _scroll_list()
        ll.addWidget(scroll2, 1)
        grid.addWidget(lay_card, 0, 1)

        # Search in files
        search = _card("FileSearchCard")
        sl = QVBoxLayout(search)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(8)
        shdr = QHBoxLayout()
        shdr.addWidget(_label("Search inside files", 14, "#ECEEF2", 700))
        shdr.addStretch()
        self.btn_add_folder = _button("Add folder")
        self.btn_add_folder.clicked.connect(self._add_folder)
        shdr.addWidget(self.btn_add_folder)
        sl.addLayout(shdr)
        q_row = QHBoxLayout()
        q_row.setSpacing(6)
        self.search_input = _line_edit("Words inside a document, e.g. invoice March", "Search words")
        self.search_input.returnPressed.connect(self._search)
        q_row.addWidget(self.search_input, 1)
        self.btn_search = _button("Search", "primary", "search")
        self.btn_search.clicked.connect(self._search)
        q_row.addWidget(self.btn_search)
        sl.addLayout(q_row)
        self.search_status = _label("", 12, COLOR_TEXT_SECONDARY, wrap=True)
        sl.addWidget(self.search_status)
        scroll3, self._results = _scroll_list()
        sl.addWidget(scroll3, 1)
        grid.addWidget(search, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 2)
        self._root.addLayout(grid, 1)
        self._watch(self.clipboard)
        self._sync_folders_label()
        self.refresh()

    def _hub(self):
        if self._hub_fn is not None:
            return self._hub_fn()
        from productivity.hub import get_hub
        return get_hub()

    # -------------------------------------------------------------- clipboard
    def _toggle_clip(self, on: bool):
        try:
            from settings.settings_manager import settings_manager
            settings_manager.set("productivity.clipboard_history", bool(on))
        except Exception:
            pass
        self.clipboard.enabled = bool(on)
        if not on:
            self.clipboard.clear()

    def _clear_clip(self):
        self.clipboard.clear()

    def _paste(self, index: int):
        self.toast.emit(self._hub().paste_history(index))

    def _copy(self, index: int):
        text = self.clipboard.get(index)
        if text:
            try:
                from ai.system_actions import SystemActionDispatcher as D
                D.copy_to_clipboard(text)
                self.toast.emit("Copied")
            except Exception:
                pass

    # -------------------------------------------------------------- layouts
    def _save_layout(self):
        name = self.layout_name.text().strip()
        if not name:
            self.toast.emit("Give the layout a name first")
            return
        self.toast.emit(self._hub().save_layout(name))
        self.layout_name.clear()
        self.refresh()

    def _apply_layout(self, name: str):
        self.toast.emit(f"Arranging {name}…")
        run_async(lambda: self._hub().apply_layout(name), lambda res: self.toast.emit(str(res)[:120]))

    def _delete_layout(self, name: str):
        saved = self.layouts.get(name)
        if self.layouts.delete(name):
            def _restore():
                if saved:
                    self.layouts.save_current(name, saved)
                self.refresh()
            self.undo_bar.offer(f"Deleted layout “{name}”", _restore)
            self.refresh()

    # -------------------------------------------------------------- search
    def _sync_folders_label(self):
        from productivity.file_search import default_roots
        try:
            roots = default_roots()
        except Exception:
            roots = []
        names = ", ".join(p.name or str(p) for p in roots[:5])
        self.search_status.setText(f"Looks in {names}." if names else "")

    def _add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add a folder to search")
        if not folder:
            return
        try:
            from settings.settings_manager import settings_manager
            current = list(settings_manager.get("productivity.search_folders", []) or [])
            if folder not in current:
                current.append(folder)
                settings_manager.set("productivity.search_folders", current)
        except Exception:
            pass
        self._sync_folders_label()

    def _search(self):
        query = self.search_input.text().strip()
        if not query:
            return
        self.btn_search.setEnabled(False)
        self.search_status.setText(f"Searching for “{query}”…")
        _clear(self._results)
        from productivity.file_search import search_contents
        run_async(lambda: search_contents(query), lambda res: self.show_results(query, res))

    def show_results(self, query: str, res):
        self.btn_search.setEnabled(True)
        _clear(self._results)
        if isinstance(res, Exception) or res is None:
            self.search_status.setText("The search didn't finish. Try again.")
            return
        more = " (stopped early, try more specific words)" if getattr(res, "timed_out", False) else ""
        n = len(res.hits)
        files = "1 file mentions" if n == 1 else f"{n} files mention"
        self.search_status.setText(f"{files} “{query}” · {res.scanned} checked{more}")
        if not res.hits:
            self._results.insertWidget(0, _empty("No files mention that."))
        for i, h in enumerate(res.hits):
            row = QFrame()
            row.setObjectName("ListRow")
            row.setStyleSheet(QSS_ROW)
            v = QVBoxLayout(row)
            v.setContentsMargins(10, 7, 6, 7)
            v.setSpacing(2)
            top = QHBoxLayout()
            top.addWidget(_label(Path(h.path).name, 13, COLOR_TEXT_PRIMARY, 600), 1)
            op = _button("Open")
            op.clicked.connect(lambda _c=False, p=Path(h.path): open_path(p))
            top.addWidget(op)
            show = _icon_button("search", "Show in folder")
            show.clicked.connect(lambda _c=False, p=Path(h.path): open_path(p, select=True))
            top.addWidget(show)
            v.addLayout(top)
            v.addWidget(_label(str(Path(h.path).parent), 12, COLOR_TEXT_MUTED))
            if h.snippet:
                v.addWidget(_label(h.snippet[:200], 12, COLOR_TEXT_SECONDARY, wrap=True))
            self._results.insertWidget(i, row)

    # -------------------------------------------------------------- refresh
    def refresh(self):
        try:
            from settings.settings_manager import settings_manager
            on = bool(settings_manager.get("productivity.clipboard_history", True))
        except Exception:
            on = True
        self.chk_clip.blockSignals(True)
        self.chk_clip.setChecked(on)
        self.chk_clip.blockSignals(False)
        _clear(self._clip_list)
        items = self.clipboard.items()
        self.btn_clear_clip.setEnabled(bool(items))
        if not items:
            self._clip_list.insertWidget(0, _empty("Copy some text and it shows up here." if on else
                                                   "Clipboard history is off."))
        for i, it in enumerate(items):
            row, lay = _row()
            col = QVBoxLayout()
            col.setSpacing(1)
            preview = " ".join(it["text"].split())
            col.addWidget(_label(preview[:90] + ("…" if len(preview) > 90 else ""), 13, COLOR_TEXT_PRIMARY))
            col.addWidget(_label(("Latest · " if i == 0 else "") + _ago(it.get("time", time.time())), 12, COLOR_TEXT_MUTED))
            lay.addLayout(col, 1)
            p = _icon_button("paste", "Paste into the app you were using", COLOR_AURA_CYAN)
            p.clicked.connect(lambda _c=False, idx=i: self._paste(idx))
            lay.addWidget(p)
            c = _icon_button("copy", "Copy again")
            c.clicked.connect(lambda _c=False, idx=i: self._copy(idx))
            lay.addWidget(c)
            rm = _icon_button("trash", "Remove")
            rm.clicked.connect(lambda _c=False, idx=i: self.clipboard.remove(idx))
            lay.addWidget(rm)
            self._clip_list.insertWidget(i, row)

        _clear(self._layout_list)
        names = self.layouts.names()
        if not names:
            self._layout_list.insertWidget(0, _empty("Arrange your windows, then save them under a name. "
                                                     "Later say “set up coding”."))
        for i, name in enumerate(names):
            row, lay = _row()
            wins = self.layouts.get(name) or []
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(_label(name.title(), 13, COLOR_TEXT_PRIMARY, 600))
            col.addWidget(_label(f"{len(wins)} window{'s' if len(wins) != 1 else ''}", 12, COLOR_TEXT_MUTED))
            lay.addLayout(col, 1)
            ap = _button("Apply", icon="grid")
            ap.clicked.connect(lambda _c=False, n=name: self._apply_layout(n))
            lay.addWidget(ap)
            rm = _icon_button("trash", f"Delete {name}")
            rm.clicked.connect(lambda _c=False, n=name: self._delete_layout(n))
            lay.addWidget(rm)
            self._layout_list.insertWidget(i, row)
