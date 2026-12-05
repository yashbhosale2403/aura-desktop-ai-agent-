"""
Main Application Window for AURA: the "Orb studio" dashboard (Aurora teal on graphite).

Three columns:
- Left: a slim icon rail (Home, Conversations · Tasks, Routines, Notes & Meetings, Memory ·
  Workspace, Tools & Macros · Voice & Models, Quick Settings), with History and Settings at the
  bottom. Labels show as tooltips.
- Center: a top bar (Offline / Hybrid / Cloud, answer length, New Topic, Spotlight, Zen, side
  panel, minimize), then the voice orb. With nothing asked yet the orb sits large in the middle
  with a greeting and suggestion pills; once there is a question it shrinks into a slim header
  above the Q&A. A pill-shaped composer for typing sits at the bottom. Other pages swap in here.
- Right (Home only, can be hidden): Up next (next event, reminders, to-dos, quick add), Recent
  and Insights, with the mode and hotkey in a footer.
"""

import os
import re
import time
import html
import logging
from datetime import datetime
from typing import Callable, Optional, List, Dict

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QBoxLayout,
    QPushButton, QFrame, QProgressBar, QGraphicsDropShadowEffect,
    QSizePolicy, QApplication, QComboBox, QLineEdit, QScrollArea,
    QStackedWidget, QCheckBox, QButtonGroup
)
from PySide6.QtCore import Qt, QTimer, Signal, QEvent, QPropertyAnimation, QEasingCurve, QPointF, QSize, Slot
from PySide6.QtGui import (
    QColor, QCloseEvent, QShortcut, QKeySequence, QPainter, QPen,
    QBrush, QLinearGradient, QPainterPath, QPalette
)

from controllers.push_to_talk import PushToTalkController, AssistantState
from settings.settings_manager import settings_manager
from diagnostics.performance_monitor import perf_monitor
from ui.voice_orb_widget import VoiceOrbWidget
from ui.shortcut_label import shortcut_display_name, talk_hint
from ui.segmented_switch import ModeInfoButton, SegmentedEngineSwitch
from ui.ui_kit import apply_dark_dwm_frame, vector_icon, ensure_chevron_png, WindowsTaskbarController, ToggleSwitch
from ui.theme import (
    COLOR_BG_ROOT, COLOR_BG_CANVAS, COLOR_BG_CARD, COLOR_BG_INPUT, COLOR_BG_ELEVATED, COLOR_BG_SUBTLE,
    COLOR_BORDER_SUBTLE, COLOR_BORDER_MEDIUM, COLOR_BORDER_RAIL, COLOR_BORDER_PILL,
    COLOR_ACCENT, COLOR_ACCENT_STRONG, COLOR_ACCENT_TINT, COLOR_ACCENT_TINT_DIM,
    COLOR_ACCENT_SOFT_BG, COLOR_ACCENT_SOFT_BG_HOVER, COLOR_ON_ACCENT, COLOR_THINKING, COLOR_WARM,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_BODY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED, COLOR_ICON,
    COLOR_STATUS_LISTENING, COLOR_STATUS_SPEAKING, COLOR_STATUS_ERROR, COLOR_STATUS_SUCCESS,
    FONT_FAMILY_PRIMARY, FONT_FAMILY_DISPLAY, FONT_FAMILY_MONO,
    scrollbar_qss, tooltip_qss, pill_button_qss, primary_button_qss, ghost_button_qss, danger_button_qss,
    icon_button_qss, input_qss, combo_qss, checkbox_qss,
)

logger = logging.getLogger("AURA.MainWindow")


def _time_greeting() -> str:
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def _turns_per_day(entries, days: int = 7) -> List[int]:
    """How many saved questions fall on each of the last `days` days (oldest first)."""
    today = datetime.now().date()
    counts = [0] * days
    for e in entries or []:
        ts = e.get("timestamp") if isinstance(e, dict) else None
        if not ts:
            continue
        try:
            d = datetime.fromisoformat(str(ts)).date()
        except ValueError:
            continue
        age = (today - d).days
        if 0 <= age < days:
            counts[days - 1 - age] += 1
    return counts


# Windows sign-in names that are not a person's name
_GENERIC_ACCOUNT_NAMES = {"admin", "administrator", "user", "owner", "pc", "guest", "default", "root", "home"}


def _resolve_user_first_name() -> str:
    """The person's first name from their Windows sign-in, or "" when there isn't a real one."""
    try:
        user = (os.getenv("USERNAME") or os.getenv("USER") or "").strip()
        if not user:
            return ""
        clean = user.split()[0].split(".")[0].split("_")[0]
        clean = "".join(ch for ch in clean if ch.isalpha())
        if len(clean) < 2 or clean.lower() in _GENERIC_ACCOUNT_NAMES:
            return ""
        return clean.capitalize()
    except Exception:
        return ""


def _greeting_text() -> str:
    """"Good morning, Sam." with a name, "Good morning." without one."""
    name = _resolve_user_first_name()
    return f"{_time_greeting()}, {name}." if name else f"{_time_greeting()}."


def _greeting_options() -> List[str]:
    """The greeting, then shorter forms for a narrow header ("Hi, Sam." beats "Good morning,...")."""
    name = _resolve_user_first_name()
    if not name:
        return [_greeting_text()]
    return [_greeting_text(), f"Hi, {name}."]


class ElidedLabel(QLabel):
    """One-line label that shortens with "..." instead of being cut mid-word, and shows
    nothing at all when not even a few characters fit (the header greeting)."""

    def __init__(self, text: str = "", min_visible_chars: int = 8, parent=None):
        super().__init__(text, parent)
        self._min_visible_chars = min_visible_chars
        self._options: List[str] = []
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def setText(self, text: str):
        self._options = []
        super().setText(text)

    def set_options(self, options: List[str]):
        """Longest first: shows the first one that fits whole, before shortening the last."""
        self._options = [o for o in options if o]
        super().setText(self._options[0] if self._options else "")
        self.update()

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def shown_text(self) -> str:
        """What is actually painted at the current width ("" when hidden)."""
        width = self.contentsRect().width()
        metrics = self.fontMetrics()
        for option in self._options:
            if metrics.horizontalAdvance(option) <= width:
                return option
        text = self._options[-1] if self._options else self.text()
        shown = metrics.elidedText(text, Qt.ElideRight, width)
        if shown != text and len(shown.rstrip("\u2026").strip()) < self._min_visible_chars:
            return ""
        return shown

    def paintEvent(self, event):
        shown = self.shown_text()
        if not shown:
            return
        painter = QPainter(self)
        self.style().drawItemText(painter, self.contentsRect(), int(self.alignment()),
                                  self.palette(), self.isEnabled(), shown, QPalette.WindowText)


class SparklineWidget(QWidget):
    """Minimalist glowing cyan-to-violet sparkline chart for the Insights card."""

    def __init__(self, values: Optional[List[float]] = None, parent=None):
        super().__init__(parent)
        # Starts empty: the chart only ever shows real data (see set_values)
        self._values: List[float] = [float(v) for v in (values or [])]
        self.setFixedHeight(28)
        self.setMinimumWidth(68)

    def set_values(self, values: List[float]):
        self._values = [float(v) for v in values][-12:]
        self.update()

    def values(self) -> List[float]:
        return list(self._values)

    def push_value(self, val: float):
        self._values.append(max(0.05, float(val)))
        if len(self._values) > 12:
            self._values = self._values[-12:]
        self.update()

    def paintEvent(self, event):
        if len(self._values) < 2 or max(self._values) <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w = float(self.width()) - 4.0
        h = float(self.height()) - 6.0
        lo, hi = min(self._values), max(self._values)
        span = max(1e-3, hi - lo)
        pts = [
            QPointF(
                2.0 + (i / (len(self._values) - 1)) * w,
                3.0 + (1.0 - ((v - lo) / span)) * h,
            )
            for i, v in enumerate(self._values)
        ]

        line_path = QPainterPath(pts[0])
        for pt in pts[1:]:
            line_path.lineTo(pt)

        area_path = QPainterPath(line_path)
        area_path.lineTo(pts[-1].x(), float(self.height()))
        area_path.lineTo(pts[0].x(), float(self.height()))
        area_path.closeSubpath()

        fill_grad = QLinearGradient(0, 0, 0, float(self.height()))
        fill_grad.setColorAt(0.0, QColor(94, 234, 212, 60))
        fill_grad.setColorAt(1.0, QColor(94, 234, 212, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(fill_grad))
        painter.drawPath(area_path)

        stroke_grad = QLinearGradient(0, 0, float(self.width()), 0)
        stroke_grad.setColorAt(0.0, QColor(45, 212, 191, 170))
        stroke_grad.setColorAt(1.0, QColor(153, 246, 228))
        painter.setPen(QPen(QBrush(stroke_grad), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(line_path)
        # the latest value, as a dot
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(153, 246, 228))
        painter.drawEllipse(pts[-1], 2.2, 2.2)
        painter.end()


class ClickableHeroCard(QFrame):
    """Clickable and holdable hero card to trigger voice listening directly from UI."""

    def __init__(self, on_press: Optional[Callable[[], None]] = None, on_release: Optional[Callable[[float], None]] = None,
                 parent=None, on_hover: Optional[Callable[[bool], None]] = None):
        super().__init__(parent)
        self._on_press = on_press
        self._on_release = on_release
        self._on_hover = on_hover
        self._press_time = 0.0
        self.setCursor(Qt.PointingHandCursor)
        # Reachable with Tab and usable with Space/Enter, and named for screen readers
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Microphone")
        self.setAccessibleDescription("Press to start talking, press again to send")

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
            # A key press is a tap: start listening, or send if already listening
            if self._on_press:
                self._on_press()
            if self._on_release:
                self._on_release(0.0)
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_time = time.perf_counter()
            if self._on_press:
                self._on_press()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            duration = time.perf_counter() - self._press_time
            if self._on_release:
                self._on_release(duration)
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        if self._on_hover:
            self._on_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self._on_hover:
            self._on_hover(False)
        super().leaveEvent(event)


class _ClickShield(QWidget):
    """Holds controls inside the clickable orb area: a click here never starts listening."""

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()


class HistoryLineEdit(QLineEdit):
    """QLineEdit with terminal-style Up/Down arrow history navigation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._history: List[str] = []
        self._hist_idx = 0
        self._draft = ""

    def record_history(self, text: str):
        clean = (text or "").strip()
        if not clean:
            return
        if not self._history or self._history[-1] != clean:
            self._history.append(clean)
            if len(self._history) > 25:
                self._history = self._history[-25:]
        self._hist_idx = len(self._history)
        self._draft = ""

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Up and self._history:
            if self._hist_idx == len(self._history):
                self._draft = self.text()
            if self._hist_idx > 0:
                self._hist_idx -= 1
                self.setText(self._history[self._hist_idx])
                self.setCursorPosition(len(self.text()))
            event.accept()
            return
        if event.key() == Qt.Key_Down and self._history:
            if self._hist_idx < len(self._history):
                self._hist_idx += 1
                if self._hist_idx == len(self._history):
                    self.setText(self._draft)
                else:
                    self.setText(self._history[self._hist_idx])
                self.setCursorPosition(len(self.text()))
            event.accept()
            return
        super().keyPressEvent(event)


EMPTY_ANSWER_HINT = "Ask out loud or type below, or try one of these:"
NEW_TOPIC_HINT = "✦ New topic started. Ask out loud or type below, or try one of these:"
# Texts the answer card shows when there is no real answer to copy, paste or keep
PLACEHOLDER_ANSWERS = ("Answers will appear here concisely.", EMPTY_ANSWER_HINT, "Thinking...", "...")


class MainWindow(QMainWindow):
    """Primary desktop widescreen voice intelligence dashboard."""

    new_topic_requested = Signal()
    open_history_requested = Signal()
    open_spotlight_requested = Signal()
    open_settings_requested = Signal()
    emergency_stop_requested = Signal()
    voice_changed_requested = Signal(str)
    replay_answer_requested = Signal()
    minimized_to_tray_signal = Signal()
    engine_mode_changed = Signal(str)
    text_query_submitted = Signal(str, bool)
    timer_cancel_requested = Signal(str)
    # Things only the app can do: ("region"|"rewrite"|"explain_window"|"save_note"|"undo"|"confirm"|
    # "cancel"|"snooze"|"done_reminder"|"open_settings"|"length"|"palette", argument)
    productivity_command = Signal(str, str)
    _setting_synced = Signal(str, object)  # settings changed on another thread
    _tasks_changed = Signal()  # reminders or to-dos changed on another thread

    # Page indexes in the center stack (0-4 were there first; tests and older code use them)
    PAGE_INDEX = {"home": 0, "overview": 0, "conversations": 1, "tools": 2, "models": 3, "quick_settings": 4,
                  "tasks": 5, "routines": 6, "notes": 7, "memory": 8, "workspace": 9}

    def __init__(self, controller: PushToTalkController, parent=None):
        super().__init__(parent)
        self.controller = controller

        self.setWindowTitle("AURA - Voice Intelligence")
        from ui.app_icon import get_app_icon
        self.setWindowIcon(get_app_icon())
        self.resize(1180, 724)
        self.setMinimumSize(960, 620)

        self._zen_mode = False
        self._session_turns = []
        self._current_turn_idx = -1
        self._raw_answer_text = ""
        self._raw_answer_text_was_streamed = False
        self._answer_empty = True   # nothing asked yet: the answer card shows suggestions
        self._has_question = False
        self._typewriter_full_text = ""
        self._typewriter_idx = 0
        self._ui_timers = {}
        self.taskbar = WindowsTaskbarController(self)
        self._fade_anim: Optional[QPropertyAnimation] = None
        self._thinking_start_ts: float = 0.0
        self._thinking_phase: int = 0
        self._action_toast_active = False

        self._task_hide_timer = QTimer(self)
        self._task_hide_timer.setSingleShot(True)
        self._task_hide_timer.timeout.connect(self.hide_task_progress)

        self._thinking_timer = QTimer(self)
        self._thinking_timer.timeout.connect(self._on_thinking_tick)

        self._typewriter_timer = QTimer(self)
        self._typewriter_timer.timeout.connect(self._on_typewriter_tick)

        self._timer_ui_tick = QTimer(self)
        self._timer_ui_tick.timeout.connect(self._on_timer_ui_tick)

        self.setStyleSheet(f"""
            QMainWindow {{ background-color: {COLOR_BG_ROOT}; color: {COLOR_TEXT_PRIMARY}; }}
            QWidget {{ font-family: {FONT_FAMILY_PRIMARY}; }}
            QLabel {{ color: {COLOR_TEXT_PRIMARY}; }}
            {scrollbar_qss()}
            {tooltip_qss()}
        """)

        self._init_ui()
        self._update_shortcut_badge()
        self.refresh_engine_mode_ui()
        self._refresh_recent_conversations()
        self._watch_tasks()
        self._refresh_today()
        self.update_state(self.controller.current_state, self.controller.status_message)
        apply_dark_dwm_frame(self)

        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.timeout.connect(self._refresh_telemetry)
        self.telemetry_timer.start(1000)
        self._setup_settings_sync()

    # ------------------------------------------------------------------
    # Shared styling helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _glass_card_qss(obj_name: str, radius: int = 16, border: str = COLOR_BORDER_SUBTLE, bg: str = COLOR_BG_CARD) -> str:
        """A flat graphite card (the name dates from the older glass look)."""
        return f"QFrame#{obj_name} {{ background-color: {bg}; border-radius: {radius}px; border: 1px solid {border}; }}"

    @staticmethod
    def _combo_qss() -> str:
        return combo_qss(ensure_chevron_png(COLOR_TEXT_MUTED), radius=10, font_px=13)

    @staticmethod
    def _link_button(text: str) -> QPushButton:
        """Quiet text link for section headers ("Tasks ›", "View all ›")."""
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {COLOR_TEXT_MUTED}; font-size: 12px; font-weight: 500;
                           border: none; padding: 2px 0px; }}
            QPushButton:hover {{ color: {COLOR_ACCENT}; }}
        """)
        return btn

    @staticmethod
    def _page_header(title: str, subtitle: str = "", actions: tuple = ()) -> QHBoxLayout:
        """Big title, a muted line under it, and the page's own buttons on the right."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(3)
        t = QLabel(title)
        t.setStyleSheet(f"font-size: 22px; font-weight: 600; color: {COLOR_TEXT_PRIMARY}; "
                        f"font-family: {FONT_FAMILY_DISPLAY}; border: none; background: transparent;")
        col.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setWordWrap(True)
            s.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
            col.addWidget(s)
        row.addLayout(col, 1)
        for a in actions:
            row.addWidget(a, 0, Qt.AlignTop)
        return row

    @staticmethod
    def _section_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {COLOR_TEXT_MUTED}; letter-spacing: 0.6px; "
                          "border: none; background: transparent;")
        return lbl

    # ------------------------------------------------------------------
    # Top-level 3-Column Layout Construction
    # ------------------------------------------------------------------
    def _init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        root_hbox = QHBoxLayout(central_widget)
        root_hbox.setContentsMargins(0, 0, 0, 0)
        root_hbox.setSpacing(0)

        # 1. Icon rail
        self.sidebar_panel = self._build_left_sidebar()
        root_hbox.addWidget(self.sidebar_panel)

        # 2. Center column: top bar, banners, then the pages
        center_container = QWidget()
        center_container.setStyleSheet("background: transparent;")
        center_vbox = QVBoxLayout(center_container)
        self._center_vbox = center_vbox
        center_vbox.setContentsMargins(24, 14, 24, 16)
        center_vbox.setSpacing(10)

        self.top_bar_widget = self._build_top_header()
        center_vbox.addWidget(self.top_bar_widget)
        self._build_dynamic_banners(center_vbox)

        self.center_stack = QStackedWidget()
        self.center_stack.setStyleSheet("background: transparent;")
        self.page_overview = self._build_overview_page()
        self.page_conversations = self._build_conversations_page()
        self.page_tools = self._build_tools_page()
        self.page_models = self._build_models_page()
        self.page_quick_settings = self._build_quick_settings_page()

        for page in (
            self.page_overview,
            self.page_conversations,
            self.page_tools,
            self.page_models,
            self.page_quick_settings,
        ):
            self.center_stack.addWidget(page)
        self.page_overview.installEventFilter(self)  # the orb follows the page height

        # Productivity pages (5-9) are built the first time they are opened: a faster start, and
        # nothing reads tasks, notes or memory until you look.
        self._lazy_pages: Dict[int, QWidget] = {}
        self._built_pages: Dict[str, QWidget] = {}
        for name in ("tasks", "routines", "notes", "memory", "workspace"):
            holder = QWidget()
            holder.setStyleSheet("background: transparent;")
            QVBoxLayout(holder).setContentsMargins(0, 0, 0, 0)
            self._lazy_pages[self.PAGE_INDEX[name]] = holder
            self.center_stack.addWidget(holder)

        center_vbox.addWidget(self.center_stack, 1)
        root_hbox.addWidget(center_container, 1)

        # Short notes from any page ("Saved routine", "Copied"), floating over the bottom edge
        self.page_toast_lbl = QLabel("", center_container)
        self.page_toast_lbl.setObjectName("PageToast")
        self.page_toast_lbl.setStyleSheet(f"""
            QLabel#PageToast {{
                background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_PRIMARY}; font-size: 13px; font-weight: 500;
                padding: 8px 16px; border-radius: 18px; border: 1px solid rgba(94, 234, 212, 0.40);
            }}
        """)
        self.page_toast_lbl.hide()
        self._page_toast_timer = QTimer(self)
        self._page_toast_timer.setSingleShot(True)
        self._page_toast_timer.timeout.connect(self.page_toast_lbl.hide)
        self._center_container = center_container

        # 3. Right side panel (Home only, can be hidden): Up next, Recent, Insights
        self.right_rail_panel = self._build_right_rail()
        root_hbox.addWidget(self.right_rail_panel)
        self._sync_right_rail()
        self._sync_answer_area()

        self._register_shortcuts()

    # ------------------------------------------------------------------
    # Left icon rail
    # ------------------------------------------------------------------
    NAV_ICON_PX = 18

    def _rail_button(self, icon_name: str, tip: str, name: str) -> QPushButton:
        btn = QPushButton()
        btn.setFixedSize(40, 38)
        btn.setIconSize(QSize(self.NAV_ICON_PX, self.NAV_ICON_PX))
        btn.setIcon(vector_icon(icon_name, COLOR_ICON, self.NAV_ICON_PX))
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.TabFocus)  # a click doesn't leave a focus ring behind
        btn.setToolTip(tip)
        btn.setAccessibleName(name)
        return btn

    def _build_left_sidebar(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("LeftSidebar")
        panel.setFixedWidth(64)
        panel.setStyleSheet(f"""
            QFrame#LeftSidebar {{ background-color: {COLOR_BG_ROOT}; border: none; border-right: 1px solid {COLOR_BORDER_RAIL}; }}
            QFrame#LeftSidebar QPushButton {{ background-color: transparent; border: 1px solid transparent; border-radius: 11px; padding: 0px; }}
            QFrame#LeftSidebar QPushButton:hover {{ background-color: {COLOR_BG_ELEVATED}; }}
            QFrame#LeftSidebar QPushButton:pressed {{ background-color: {COLOR_ACCENT_SOFT_BG}; }}
            QFrame#LeftSidebar QPushButton:checked {{ background-color: {COLOR_ACCENT_TINT}; border-color: rgba(94, 234, 212, 0.22); }}
        """)
        vbox = QVBoxLayout(panel)
        vbox.setContentsMargins(12, 14, 12, 12)
        vbox.setSpacing(3)

        logo = QLabel()
        logo.setObjectName("RailLogo")
        logo.setFixedSize(38, 38)
        logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(vector_icon("sparkles", COLOR_ACCENT, 18).pixmap(18, 18))
        logo.setToolTip("AURA · Voice Intelligence")
        logo.setAccessibleName("AURA")
        logo.setStyleSheet(f"QLabel#RailLogo {{ background-color: {COLOR_ACCENT_TINT_DIM}; "
                           "border: 1px solid rgba(94, 234, 212, 0.30); border-radius: 12px; }")
        vbox.addWidget(logo, 0, Qt.AlignHCenter)
        vbox.addSpacing(14)

        # Navigation, in groups: what you use most first, setup last. Names show as tooltips.
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: List[QPushButton] = []
        self._nav_meta: List[tuple] = []  # (page index, icon) per button, same order
        self._nav_badges: Dict[int, QLabel] = {}

        nav_groups = [
            [(0, "Home", "home"), (1, "Conversations", "chat")],
            [(5, "Tasks", "check"), (6, "Routines", "repeat"), (7, "Notes & Meetings", "note"), (8, "Memory", "brain")],
            [(9, "Workspace", "grid"), (2, "Tools & Macros", "wand")],
            [(3, "Voice & Models", "mic"), (4, "Quick Settings", "sliders")],
        ]
        for gi, items in enumerate(nav_groups):
            if gi:
                sep = QFrame()
                sep.setFixedSize(22, 1)
                sep.setStyleSheet(f"background-color: {COLOR_BORDER_SUBTLE}; border: none;")
                vbox.addSpacing(5)
                vbox.addWidget(sep, 0, Qt.AlignHCenter)
                vbox.addSpacing(5)
            for idx, label, ico_name in items:
                btn = self._rail_button(ico_name, label, label)
                btn.setIcon(vector_icon(ico_name, COLOR_ACCENT if idx == 0 else COLOR_ICON, self.NAV_ICON_PX))
                btn.setCheckable(True)
                btn.setChecked(idx == 0)
                btn.clicked.connect(lambda _c=False, page_idx=idx: self._switch_dashboard_page(page_idx))
                if idx == 5:  # Tasks: how many are open or due
                    inner = QVBoxLayout(btn)
                    inner.setContentsMargins(0, 0, 0, 0)
                    badge = QLabel("")
                    badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                    badge.setAlignment(Qt.AlignCenter)
                    badge.setMinimumWidth(17)
                    badge.setFixedHeight(17)
                    badge.setStyleSheet(f"background-color: {COLOR_ACCENT}; color: {COLOR_ON_ACCENT}; font-size: 12px; "
                                        "font-weight: 700; padding: 0px 4px; border-radius: 8px; border: none;")
                    badge.hide()
                    inner.addWidget(badge, 0, Qt.AlignTop | Qt.AlignRight)
                    self._nav_badges[idx] = badge
                self._nav_group.addButton(btn, idx)
                self._nav_buttons.append(btn)
                self._nav_meta.append((idx, ico_name))
                vbox.addWidget(btn, 0, Qt.AlignHCenter)

        vbox.addStretch(1)

        self.btn_history = self._rail_button("history", "Conversation History (Ctrl+H)", "History")
        self.btn_history.clicked.connect(self.open_history_requested.emit)
        vbox.addWidget(self.btn_history, 0, Qt.AlignHCenter)

        self.btn_settings = self._rail_button("settings", "Settings (Ctrl+,)", "Settings")
        self.btn_settings.clicked.connect(self.open_settings_requested.emit)
        vbox.addWidget(self.btn_settings, 0, Qt.AlignHCenter)
        return panel

    def _switch_dashboard_page(self, index: int):
        if index in getattr(self, "_lazy_pages", {}):
            self._ensure_page(index)
        if hasattr(self, "center_stack") and 0 <= index < self.center_stack.count():
            self.center_stack.setCurrentIndex(index)
        for btn, (page_idx, ico_name) in zip(getattr(self, "_nav_buttons", []), getattr(self, "_nav_meta", [])):
            btn.setChecked(page_idx == index)
            btn.setIcon(vector_icon(ico_name, COLOR_ACCENT if page_idx == index else COLOR_ICON, self.NAV_ICON_PX))
        if index == 1:
            self._populate_embedded_conversations()
        elif index == 2:
            self._populate_embedded_macros()
        elif index == 0:
            self.refresh_context_chips()
        self._sync_right_rail()
        self._sync_top_bar()

    def show_page(self, name: str):
        """Open a dashboard page by name ("tasks", "memory", "notes"...)."""
        key = (name or "").strip().lower().replace(" ", "_")
        idx = self.PAGE_INDEX.get(self._PAGE_ALIASES.get(key, key))
        if idx is not None:
            if getattr(self, "_zen_mode", False) and idx != 0:
                self.toggle_zen_mode()
            self._switch_dashboard_page(idx)

    def _ensure_page(self, index: int) -> Optional[QWidget]:
        """Build a productivity page the first time it is needed."""
        name = next((n for n, i in self.PAGE_INDEX.items() if i == index and n not in ("home", "overview")), "")
        if name in self._built_pages:
            return self._built_pages[name]
        holder = self._lazy_pages.get(index)
        if holder is None:
            return None
        from ui import productivity_pages as pp
        factories = {"tasks": pp.TasksPage, "routines": pp.RoutinesPage, "notes": pp.NotesPage,
                     "memory": pp.MemoryPage, "workspace": pp.WorkspacePage}
        try:
            page = factories[name]()
        except Exception as exc:
            logger.warning("Could not build the %s page: %s", name, exc)
            page = QLabel(f"This page could not load: {exc}")
            page.setWordWrap(True)
            page.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 13px;")
        holder.layout().addWidget(page)
        if hasattr(page, "toast"):
            page.toast.connect(self.show_page_toast)
        if hasattr(page, "command"):
            page.command.connect(self.productivity_command.emit)
        self._built_pages[name] = page
        setattr(self, f"page_{name}", page)
        return page

    def page_widget(self, name: str) -> Optional[QWidget]:
        """The productivity page called `name`, built if it wasn't yet."""
        idx = self.PAGE_INDEX.get(name)
        return self._ensure_page(idx) if idx in getattr(self, "_lazy_pages", {}) else None

    def show_page_toast(self, text: str, ms: int = 3200):
        lbl = getattr(self, "page_toast_lbl", None)
        if lbl is None or not text:
            return
        lbl.setText(str(text)[:140])
        lbl.adjustSize()
        host = self._center_container
        lbl.move(max(8, (host.width() - lbl.width()) // 2), max(8, host.height() - lbl.height() - 84))
        lbl.raise_()
        lbl.show()
        self._page_toast_timer.start(ms)

    # Right side panel: only on Home (other pages use the full width), and it can be hidden
    def _sync_right_rail(self):
        rail = getattr(self, "right_rail_panel", None)
        on_overview = not hasattr(self, "center_stack") or self.center_stack.currentIndex() == 0
        collapsed = bool(settings_manager.get("ui.right_rail_collapsed", False))
        zen = bool(getattr(self, "_zen_mode", False))
        narrow = self.width() < self._rail_min_window_width()  # the answer and header need the room
        self._rail_laid_out_narrow = narrow
        if rail is not None:
            rail.setVisible(on_overview and not collapsed and not zen and not narrow)
        btn = getattr(self, "btn_rail", None)
        if btn is not None:
            btn.setVisible(on_overview and not zen and not narrow)
            btn.setIcon(vector_icon("panel_right", COLOR_ICON if collapsed else COLOR_ACCENT, 16))
            if collapsed:
                btn.setToolTip("Show side panel (up next, recent topics and insights)")
                btn.setAccessibleName("Show side panel")
            else:
                btn.setToolTip("Hide side panel to give the answer more room")
                btn.setAccessibleName("Hide side panel")

    def toggle_right_rail(self):
        collapsed = not bool(settings_manager.get("ui.right_rail_collapsed", False))
        settings_manager.set("ui.right_rail_collapsed", collapsed)
        self._sync_right_rail()

    RAIL_MIN_WINDOW_WIDTH = 1100

    def _rail_min_window_width(self) -> int:
        """Narrowest window that still has the side panel: never so narrow that the top bar's
        buttons would overlap (bigger Windows text sizes make them wider)."""
        need = self.RAIL_MIN_WINDOW_WIDTH
        bar = getattr(self, "_top_bar", None)
        rail = getattr(self, "right_rail_panel", None)
        side = getattr(self, "sidebar_panel", None)
        if bar is not None and rail is not None:
            m = self._center_vbox.contentsMargins() if hasattr(self, "_center_vbox") else None
            margins = (m.left() + m.right()) if m is not None else 48
            side_w = side.width() if side is not None else 64
            need = max(need, side_w + rail.width() + bar.minimumSize().width() + margins + 24)
        return need

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Compare with what the panel was last laid out for: a resize made before the window
        # was first shown arrives with no real old size, so the old width can't be trusted
        narrow = event.size().width() < self._rail_min_window_width()
        if narrow != getattr(self, "_rail_laid_out_narrow", None):
            self._sync_right_rail()

    def eventFilter(self, obj, event):
        etype = event.type()
        # Suggestions: 5 across when there's room, else 3 or 2
        if obj is getattr(self, "quick_chips_grid", None) and etype == QEvent.Resize:
            w = event.size().width()
            self._layout_suggestion_chips(5 if w >= 700 else (3 if w >= 420 else 2))
        elif obj is getattr(self, "page_overview", None) and etype == QEvent.Resize:
            self._fit_orb()
        elif obj is getattr(self, "text_input", None) and etype in (QEvent.FocusIn, QEvent.FocusOut):
            self._style_composer(etype == QEvent.FocusIn)
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------
    # Top bar: mode switch on the left, answer length and window buttons on the right
    # ------------------------------------------------------------------
    def _build_top_header(self) -> QWidget:
        bar_w = QWidget()
        bar_w.setObjectName("TopBar")
        bar_w.setStyleSheet("QWidget#TopBar { background: transparent; }")
        top_bar = QHBoxLayout(bar_w)
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(6)
        self._top_bar = top_bar

        # Offline | Hybrid | Cloud, and an "i" with a short chart of what runs where
        cur_engine = settings_manager.get("ai.engine_mode", "cloud")
        self.engine_switch = SegmentedEngineSwitch(current_mode=cur_engine, parent=bar_w)
        self.engine_switch.mode_changed.connect(self._on_engine_switch_toggled)
        self.engine_pill = self.engine_switch
        self.engine_info_btn = ModeInfoButton(cur_engine, bar_w)
        top_bar.addWidget(self.engine_switch)
        top_bar.addWidget(self.engine_info_btn)
        top_bar.addStretch(1)

        # While a meeting is being recorded: "● Recording 04:12", click to open Notes & Meetings
        self.sidebar_meeting_btn = QPushButton("● Recording", bar_w)
        self.sidebar_meeting_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_meeting_btn.setToolTip("Meeting notes are recording. Open Notes & Meetings")
        self.sidebar_meeting_btn.setStyleSheet("""
            QPushButton { background-color: rgba(248, 113, 113, 0.12); color: #FCA5A5; font-size: 12px; font-weight: 600;
                          padding: 5px 12px; border-radius: 14px; border: 1px solid rgba(248, 113, 113, 0.40); }
            QPushButton:hover { background-color: rgba(248, 113, 113, 0.22); color: #FECACA; }
        """)
        self.sidebar_meeting_btn.clicked.connect(lambda: self.show_page("notes"))
        self.sidebar_meeting_btn.hide()
        top_bar.addWidget(self.sidebar_meeting_btn)

        # Answer length: Brief / Normal / Detailed (also "make it shorter" by voice)
        from productivity.answer_style import LABELS as _LEN_LABELS, LENGTHS as _LENGTHS, TIPS as _LEN_TIPS, current_length
        self.length_seg = QFrame(bar_w)
        self.length_seg.setObjectName("LengthSeg")
        self.length_seg.setStyleSheet(f"""
            QFrame#LengthSeg {{ background-color: transparent; border: 1px solid {COLOR_BORDER_PILL}; border-radius: 15px; }}
            QFrame#LengthSeg QPushButton {{
                background: transparent; color: {COLOR_TEXT_MUTED}; font-size: 12px; font-weight: 500;
                padding: 4px 10px; border-radius: 12px; border: none;
            }}
            QFrame#LengthSeg QPushButton:hover {{ color: {COLOR_TEXT_PRIMARY}; }}
            QFrame#LengthSeg QPushButton:checked {{ background-color: {COLOR_ACCENT_TINT}; color: {COLOR_ACCENT}; font-weight: 600; }}
        """)
        seg_lay = QHBoxLayout(self.length_seg)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(0)
        self._length_group = QButtonGroup(self)
        self._length_group.setExclusive(True)
        self._length_btns: Dict[str, QPushButton] = {}
        cur_len = current_length(for_cloud=settings_manager.get("ai.engine_mode", "cloud") == "cloud")
        for key in _LENGTHS:
            b = QPushButton(_LEN_LABELS[key])
            b.setCheckable(True)
            b.setChecked(key == cur_len)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"Answer length: {_LEN_TIPS[key]}")
            b.setAccessibleName(f"Answer length {_LEN_LABELS[key]}")
            b.clicked.connect(lambda _c=False, k=key: self._on_length_clicked(k))
            self._length_group.addButton(b)
            self._length_btns[key] = b
            seg_lay.addWidget(b)
        top_bar.addWidget(self.length_seg)
        top_bar.addSpacing(2)

        self.btn_new_topic = QPushButton(" New Topic", bar_w)
        self.btn_new_topic.setIcon(vector_icon("plus", COLOR_ACCENT, 14))
        self.btn_new_topic.setIconSize(QSize(14, 14))
        self.btn_new_topic.setCursor(Qt.PointingHandCursor)
        self.btn_new_topic.setToolTip("Start a fresh topic: AURA forgets the conversation so far (Ctrl+N)")
        self.btn_new_topic.setStyleSheet(pill_button_qss("QPushButton", font_px=12, pad="5px 13px 5px 10px", radius=14))
        self.btn_new_topic.clicked.connect(self._on_new_topic_clicked)
        top_bar.addWidget(self.btn_new_topic)

        ib_qss = icon_button_qss("QPushButton", size=32, radius=10)

        def _icon_btn(icon: str, tip: str, name: str, slot) -> QPushButton:
            b = QPushButton(bar_w)
            b.setIcon(vector_icon(icon, COLOR_ICON, 16))
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(32, 32)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tip)
            b.setAccessibleName(name)
            b.setStyleSheet(ib_qss)
            b.clicked.connect(slot)
            top_bar.addWidget(b)
            return b

        self.btn_spotlight = _icon_btn("search", "Spotlight bar: ask from anywhere (Ctrl+Shift+Space)", "Spotlight",
                                       self.open_spotlight_requested.emit)
        self.btn_zen = _icon_btn("zen", "Compact mode: just the orb and the answer", "Zen Mode", self.toggle_zen_mode)
        # Shows or hides the right side panel (Home only); icon and tip set in _sync_right_rail
        self.btn_rail = _icon_btn("panel_right", "", "Hide side panel", self.toggle_right_rail)
        self.btn_minimize = _icon_btn("minimize", "Minimize to the tray (AURA keeps running)", "Minimize to tray", self.hide)
        return bar_w

    def _sync_top_bar(self):
        """Zen mode keeps only what fits a small window; answer length only matters on Home."""
        zen = bool(getattr(self, "_zen_mode", False))
        on_home = not hasattr(self, "center_stack") or self.center_stack.currentIndex() == 0
        if hasattr(self, "length_seg"):
            self.length_seg.setVisible(on_home and not zen)
        if hasattr(self, "btn_spotlight"):
            self.btn_spotlight.setVisible(not zen)

    # ------------------------------------------------------------------
    # Banners under the top bar: timer, background task, reminder, confirm
    # ------------------------------------------------------------------
    def _build_dynamic_banners(self, parent_layout: QVBoxLayout):
        small_ghost = ghost_button_qss("QPushButton", font_px=12, pad="4px 12px", radius=9)

        # Active timer
        self.timer_badge_frame = QFrame()
        self.timer_badge_frame.setObjectName("TimerBanner")
        self.timer_badge_frame.setStyleSheet(self._glass_card_qss("TimerBanner", radius=12, border="rgba(94, 234, 212, 0.30)"))
        timer_row = QHBoxLayout(self.timer_badge_frame)
        timer_row.setContentsMargins(14, 6, 8, 6)
        timer_row.setSpacing(8)
        self.timer_countdown_lbl = QLabel("⏱ 00:00 · Timer")
        self.timer_countdown_lbl.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 13px; font-weight: 600; border: none; background: transparent;")
        timer_row.addWidget(self.timer_countdown_lbl, 1)
        self.btn_cancel_timer = QPushButton("Cancel")
        self.btn_cancel_timer.setCursor(Qt.PointingHandCursor)
        self.btn_cancel_timer.setStyleSheet(small_ghost)
        self.btn_cancel_timer.clicked.connect(self._on_cancel_timer_clicked)
        timer_row.addWidget(self.btn_cancel_timer)
        self.timer_badge_frame.hide()
        parent_layout.addWidget(self.timer_badge_frame)

        # Background task progress (offline model warming up, downloads)
        self.task_progress_frame = QFrame()
        self.task_progress_frame.setObjectName("TaskProgressFrame")
        self.task_progress_frame.setStyleSheet(self._glass_card_qss("TaskProgressFrame", radius=12))
        tp_layout = QVBoxLayout(self.task_progress_frame)
        tp_layout.setContentsMargins(14, 8, 12, 9)
        tp_layout.setSpacing(6)

        tp_top = QHBoxLayout()
        self.task_progress_lbl = QLabel("Warming up offline AI engine...")
        self.task_progress_lbl.setStyleSheet(f"color: {COLOR_TEXT_BODY}; font-size: 12px; font-weight: 500; border: none; background: transparent;")
        tp_top.addWidget(self.task_progress_lbl, 1)
        self.task_progress_pct = QLabel("0%")
        self.task_progress_pct.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: 12px; font-weight: 600; font-family: {FONT_FAMILY_MONO}; border: none; background: transparent;")
        tp_top.addWidget(self.task_progress_pct)

        self.btn_task_switch_cloud = QPushButton("Use Cloud")
        self.btn_task_switch_cloud.setCursor(Qt.PointingHandCursor)
        self.btn_task_switch_cloud.setStyleSheet(pill_button_qss("QPushButton", font_px=12, pad="2px 10px"))
        self.btn_task_switch_cloud.clicked.connect(lambda: self.engine_mode_changed.emit("cloud"))
        self.btn_task_switch_cloud.hide()
        tp_top.addWidget(self.btn_task_switch_cloud)
        tp_layout.addLayout(tp_top)

        self.task_progress_bar = QProgressBar()
        self.task_progress_bar.setRange(0, 100)
        self.task_progress_bar.setValue(0)
        self.task_progress_bar.setTextVisible(False)
        self.task_progress_bar.setFixedHeight(4)
        self.task_progress_bar.setStyleSheet(f"""
            QProgressBar {{ background-color: {COLOR_BORDER_SUBTLE}; border-radius: 2px; border: none; }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {COLOR_ACCENT_STRONG}, stop:1 {COLOR_ACCENT});
                border-radius: 2px;
            }}
        """)
        tp_layout.addWidget(self.task_progress_bar)
        self.task_progress_frame.hide()
        parent_layout.addWidget(self.task_progress_frame)

        # Reminder due: text, Snooze 10 min, Done
        self.reminder_bar = QFrame()
        self.reminder_bar.setObjectName("ReminderBar")
        self.reminder_bar.setStyleSheet(self._glass_card_qss("ReminderBar", radius=12, border="rgba(251, 191, 119, 0.40)",
                                                             bg="rgba(251, 191, 119, 0.07)"))
        rb = QHBoxLayout(self.reminder_bar)
        rb.setContentsMargins(14, 6, 8, 6)
        rb.setSpacing(8)
        bell = QLabel()
        bell.setPixmap(vector_icon("bell", COLOR_WARM, 15).pixmap(15, 15))
        bell.setStyleSheet("border: none; background: transparent;")
        rb.addWidget(bell)
        self.reminder_lbl = QLabel("")
        self.reminder_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 13px; font-weight: 500; border: none; background: transparent;")
        self.reminder_lbl.setWordWrap(True)
        rb.addWidget(self.reminder_lbl, 1)
        self.btn_reminder_snooze = QPushButton("Snooze 10 min")
        self.btn_reminder_snooze.setCursor(Qt.PointingHandCursor)
        self.btn_reminder_snooze.setStyleSheet(small_ghost)
        self.btn_reminder_snooze.clicked.connect(lambda: self._on_reminder_button("snooze"))
        rb.addWidget(self.btn_reminder_snooze)
        self.btn_reminder_done = QPushButton("Done")
        self.btn_reminder_done.setCursor(Qt.PointingHandCursor)
        self.btn_reminder_done.setStyleSheet(primary_button_qss("QPushButton", font_px=12, pad="4px 14px", radius=9))
        self.btn_reminder_done.clicked.connect(lambda: self._on_reminder_button("done_reminder"))
        rb.addWidget(self.btn_reminder_done)
        self._reminder_id = ""
        self.reminder_bar.hide()
        parent_layout.addWidget(self.reminder_bar)

        # "Shut down the PC?" Yes / Cancel (also answered by voice)
        self.confirm_bar = QFrame()
        self.confirm_bar.setObjectName("ConfirmBar")
        self.confirm_bar.setStyleSheet(self._glass_card_qss("ConfirmBar", radius=12, border="rgba(248, 113, 113, 0.40)",
                                                            bg="rgba(248, 113, 113, 0.07)"))
        cb = QHBoxLayout(self.confirm_bar)
        cb.setContentsMargins(14, 6, 8, 6)
        cb.setSpacing(8)
        self.confirm_lbl = QLabel("")
        self.confirm_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 13px; font-weight: 500; border: none; background: transparent;")
        self.confirm_lbl.setWordWrap(True)
        cb.addWidget(self.confirm_lbl, 1)
        self.btn_confirm_yes = QPushButton("Yes, do it")
        self.btn_confirm_yes.setCursor(Qt.PointingHandCursor)
        self.btn_confirm_yes.setStyleSheet(danger_button_qss("QPushButton", font_px=12, pad="4px 14px", radius=9))
        self.btn_confirm_yes.clicked.connect(lambda: self._on_confirm_button("confirm"))
        cb.addWidget(self.btn_confirm_yes)
        self.btn_confirm_cancel = QPushButton("Cancel")
        self.btn_confirm_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_confirm_cancel.setStyleSheet(small_ghost)
        self.btn_confirm_cancel.clicked.connect(lambda: self._on_confirm_button("cancel"))
        cb.addWidget(self.btn_confirm_cancel)
        self.confirm_bar.hide()
        parent_layout.addWidget(self.confirm_bar)

    # ------------------------------------------------------------------
    # Page 0: Home (the orb, the Q&A, suggestions and the composer)
    # ------------------------------------------------------------------
    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self._overview_layout = layout

        # Spacers above and below centre the orb while nothing has been asked
        self._hero_top_spacer = QWidget()
        self._hero_top_spacer.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        layout.addWidget(self._hero_top_spacer, 1)

        # 1. The orb: click or hold to talk. Large and centred when idle, a slim header once asked.
        self.hero_card = ClickableHeroCard(
            on_press=self._on_hero_press,
            on_release=self._on_hero_release,
            on_hover=lambda on: self.voice_orb.set_hover(on),
        )
        self.hero_card.setObjectName("HeroCard")
        self.hero_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.hero_card.setStyleSheet("""
            QFrame#HeroCard { background: transparent; border: 1px solid transparent; border-radius: 24px; }
        """)
        # Kept for older code; off, because a shadow on an animated widget repaints it every frame
        self.hero_glow = QGraphicsDropShadowEffect(self.hero_card)
        self.hero_glow.setBlurRadius(0)
        self.hero_glow.setOffset(0, 0)
        self.hero_glow.setEnabled(False)

        self._hero_box = QBoxLayout(QBoxLayout.TopToBottom, self.hero_card)
        self._hero_box.setContentsMargins(12, 6, 12, 6)
        self._hero_box.setSpacing(10)

        self.voice_orb = VoiceOrbWidget(self.hero_card)
        self.voice_orb.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.voice_orb.setFixedSize(180, 180)
        self._hero_box.addWidget(self.voice_orb, 0, Qt.AlignHCenter)

        self._hero_text_w = QWidget(self.hero_card)
        self._hero_text_w.setStyleSheet("background: transparent;")
        self.greet_box = self._hero_text_w  # older name
        self._hero_text = QVBoxLayout(self._hero_text_w)
        self._hero_text.setContentsMargins(0, 0, 0, 0)
        self._hero_text.setSpacing(4)
        self._hero_text.addStretch(1)

        self.greeting_lbl = ElidedLabel("", min_visible_chars=8)
        self.greeting_lbl.set_options(_greeting_options())
        self.greeting_lbl.setAlignment(Qt.AlignCenter)
        self.greeting_lbl.setStyleSheet(f"font-size: 26px; font-weight: 600; color: {COLOR_TEXT_PRIMARY}; "
                                        f"font-family: {FONT_FAMILY_DISPLAY}; background: transparent;")
        self._hero_text.addWidget(self.greeting_lbl)
        # Older second greeting line; the orb and the hint below say enough now
        self.greeting_sub_lbl = ElidedLabel("How can I help today?", min_visible_chars=len("How can I help today?"))
        self.greeting_sub_lbl.hide()

        self.state_icon_lbl = QLabel("")
        self.state_icon_lbl.hide()
        self.state_title_lbl = QLabel("Tap to speak")
        self.state_title_lbl.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {COLOR_ACCENT}; border: none; background: transparent;")
        self.state_title_lbl.hide()
        self._hero_text.addWidget(self.state_title_lbl)

        self.shortcut_hint_lbl = QLabel("Hold F8 or click the mic")
        self.shortcut_hint_lbl.setAlignment(Qt.AlignCenter)
        self.shortcut_hint_lbl.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
        self._hero_text.addWidget(self.shortcut_hint_lbl)
        self._hero_text.addStretch(1)
        self._hero_box.addWidget(self._hero_text_w)

        # 2. Status row by the orb: the one status pill, the live mic level, and the one Stop.
        # Clicks here never start listening.
        self.meter_row_widget = _ClickShield(self.hero_card)
        self.meter_row_widget.setStyleSheet("background: transparent;")
        meter_row = QHBoxLayout(self.meter_row_widget)
        meter_row.setContentsMargins(0, 0, 0, 0)
        meter_row.setSpacing(8)

        self.conn_pill = QLabel("● Ready")
        meter_row.addWidget(self.conn_pill)

        self.mic_icon = QLabel()
        self.mic_icon.setPixmap(vector_icon("mic", COLOR_STATUS_LISTENING, 14).pixmap(14, 14))
        self.mic_icon.setStyleSheet("background: transparent; border: none;")
        self.mic_icon.hide()
        meter_row.addWidget(self.mic_icon)

        self.mic_vu_bar = QProgressBar()
        self.mic_vu_bar.setRange(-60, 0)
        self.mic_vu_bar.setValue(-60)
        self.mic_vu_bar.setTextVisible(False)
        self.mic_vu_bar.setFixedSize(84, 4)
        self.mic_vu_bar.setAccessibleName("Microphone level")
        self.mic_vu_bar.setStyleSheet(f"""
            QProgressBar {{ background-color: {COLOR_BORDER_SUBTLE}; border-radius: 2px; border: none; }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {COLOR_ACCENT_STRONG}, stop:1 {COLOR_STATUS_LISTENING});
                border-radius: 2px;
            }}
        """)
        self.mic_vu_bar.hide()
        meter_row.addWidget(self.mic_vu_bar)

        # The one Stop: by the orb, shown only while AURA is thinking or speaking
        self.btn_stop = QPushButton(" Stop  Esc")
        self.btn_stop.setIcon(vector_icon("stop", "#FCA5A5", 11))
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setToolTip("Stop thinking or speaking (Esc)")
        self.btn_stop.setAccessibleName("Stop")
        self.btn_stop.setStyleSheet(danger_button_qss("QPushButton", font_px=12, pad="4px 12px", radius=13))
        self.btn_stop.clicked.connect(self.emergency_stop_requested.emit)
        self.btn_stop.hide()
        meter_row.addWidget(self.btn_stop)
        self.btn_stop_compact = self.btn_stop  # older name for the same button
        self._hero_box.addWidget(self.meter_row_widget, 0, Qt.AlignHCenter)
        layout.addWidget(self.hero_card)

        # 3. What you asked: a quiet quote above the answer
        self.q_card = QFrame()
        self.q_card.setObjectName("QuestionCard")
        self.q_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.q_card.setStyleSheet(f"QFrame#QuestionCard {{ background: transparent; border: none; "
                                  f"border-left: 2px solid {COLOR_BORDER_MEDIUM}; }}")
        q_layout = QVBoxLayout(self.q_card)
        q_layout.setContentsMargins(14, 2, 8, 2)
        q_layout.setSpacing(2)
        q_hdr = QLabel("You asked")
        q_hdr.setStyleSheet(f"font-size: 12px; font-weight: 500; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
        q_layout.addWidget(q_hdr)
        self.q_text_lbl = QLabel("Hold shortcut key or click orb to ask a question...")
        self.q_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_BODY}; padding-top: 2px; border: none; background: transparent;")
        self.q_text_lbl.setWordWrap(True)
        self.q_text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.q_text_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        q_layout.addWidget(self.q_text_lbl)
        layout.addWidget(self.q_card)

        # 4. The answer. While empty: a short hint and suggestion pills, no card around them.
        self.a_card = QFrame()
        self.a_card.setObjectName("AnswerCard")
        self.a_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        a_layout = QVBoxLayout(self.a_card)
        a_layout.setContentsMargins(18, 14, 16, 12)
        a_layout.setSpacing(8)

        self._a_header_w = QWidget()
        self._a_header_w.setStyleSheet("background: transparent;")
        a_hdr_row = QHBoxLayout(self._a_header_w)
        a_hdr_row.setContentsMargins(0, 0, 0, 0)
        a_hdr_row.setSpacing(6)
        a_dot = QLabel("●")
        a_dot.setStyleSheet(f"font-size: 12px; color: {COLOR_ACCENT}; border: none; background: transparent;")
        a_hdr_row.addWidget(a_dot)
        a_hdr = QLabel("AURA")
        a_hdr.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {COLOR_TEXT_SECONDARY}; letter-spacing: 1px; border: none; background: transparent;")
        a_hdr_row.addWidget(a_hdr)
        a_hdr_row.addSpacing(4)

        nav_qss = f"""
            QPushButton {{ background: transparent; color: {COLOR_TEXT_MUTED}; font-size: 13px; font-weight: 600;
                           padding: 0px 7px; border-radius: 9px; border: 1px solid {COLOR_BORDER_PILL}; }}
            QPushButton:hover {{ color: {COLOR_TEXT_PRIMARY}; border-color: rgba(94, 234, 212, 0.45); }}
            QPushButton:disabled {{ color: #3A4052; border-color: {COLOR_BORDER_SUBTLE}; }}
        """
        self.btn_prev_turn = QPushButton("‹")
        self.btn_prev_turn.setToolTip("Previous answer in this topic")
        self.btn_prev_turn.setAccessibleName("Previous answer")
        self.btn_prev_turn.setCursor(Qt.PointingHandCursor)
        self.btn_prev_turn.setStyleSheet(nav_qss)
        self.btn_prev_turn.clicked.connect(lambda: self._step_session_turn(-1))
        self.turn_nav_lbl = QLabel("1/1")
        self.turn_nav_lbl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
        self.btn_next_turn = QPushButton("›")
        self.btn_next_turn.setToolTip("Next answer in this topic")
        self.btn_next_turn.setAccessibleName("Next answer")
        self.btn_next_turn.setCursor(Qt.PointingHandCursor)
        self.btn_next_turn.setStyleSheet(nav_qss)
        self.btn_next_turn.clicked.connect(lambda: self._step_session_turn(1))
        for w in (self.btn_prev_turn, self.turn_nav_lbl, self.btn_next_turn):
            w.hide()
            a_hdr_row.addWidget(w)

        # Hybrid: where this answer came from (this PC, the cloud, or this PC because the cloud failed)
        self.answer_source_lbl = QLabel("")
        self.answer_source_lbl.hide()
        a_hdr_row.addWidget(self.answer_source_lbl)
        a_hdr_row.addStretch()
        a_layout.addWidget(self._a_header_w)

        # Thinking: elapsed time and a thin moving bar
        self.thinking_shimmer_wrap = QWidget()
        self.thinking_shimmer_wrap.setStyleSheet("background: transparent; border: none;")
        ts_layout = QVBoxLayout(self.thinking_shimmer_wrap)
        ts_layout.setContentsMargins(0, 1, 0, 1)
        ts_layout.setSpacing(4)
        self.thinking_status_lbl = QLabel("Thinking... 0.0s")
        self.thinking_status_lbl.setStyleSheet(
            f"color: {COLOR_THINKING}; font-size: 12px; font-weight: 500; "
            f"font-family: {FONT_FAMILY_MONO}; border: none; background: transparent;"
        )
        ts_layout.addWidget(self.thinking_status_lbl)
        self.thinking_shimmer_bar = QProgressBar()
        self.thinking_shimmer_bar.setRange(0, 100)
        self.thinking_shimmer_bar.setValue(18)
        self.thinking_shimmer_bar.setTextVisible(False)
        self.thinking_shimmer_bar.setFixedHeight(3)
        self.thinking_shimmer_bar.setStyleSheet(f"""
            QProgressBar {{ background-color: {COLOR_BORDER_SUBTLE}; border-radius: 1px; border: none; }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {COLOR_ACCENT}, stop:1 {COLOR_THINKING});
                border-radius: 1px;
            }}
        """)
        ts_layout.addWidget(self.thinking_shimmer_bar)
        self.thinking_shimmer_wrap.hide()
        a_layout.addWidget(self.thinking_shimmer_wrap)

        self.a_scroll = QScrollArea()
        self.a_scroll.setWidgetResizable(True)
        self.a_scroll.setFrameShape(QFrame.NoFrame)
        self.a_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.a_scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollArea > QWidget > QWidget {{ background: transparent; }}
            {scrollbar_qss()}
        """)
        self.a_text_lbl = QLabel(EMPTY_ANSWER_HINT)
        self.a_text_lbl.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_MUTED}; background: transparent;")
        self.a_text_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.a_text_lbl.setWordWrap(True)
        self.a_text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.a_text_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.a_scroll.setWidget(self.a_text_lbl)
        a_layout.addWidget(self.a_scroll, 1)

        # Under the answer: Replay, Copy, Paste, Save; what AURA just did, and Undo
        actions_row = QHBoxLayout()
        actions_row.setContentsMargins(0, 2, 0, 0)
        actions_row.setSpacing(6)
        act_qss = pill_button_qss("QPushButton", font_px=12, pad="4px 12px 4px 10px")

        def _act_btn(text: str, icon: str, tip: str, slot, name: str = "") -> QPushButton:
            b = QPushButton(text)
            b.setIcon(vector_icon(icon, COLOR_TEXT_SECONDARY, 13))
            b.setIconSize(QSize(13, 13))
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tip)
            if name:
                b.setAccessibleName(name)
            b.setStyleSheet(act_qss)
            b.clicked.connect(slot)
            actions_row.addWidget(b)
            return b

        self.btn_replay_answer = _act_btn(" Replay", "volume", "Replay the spoken answer (Ctrl+R)", self._on_replay_clicked)
        self.btn_replay_answer.setIcon(vector_icon("volume", COLOR_ACCENT, 13))
        self.btn_copy_answer = _act_btn(" Copy", "copy", "Copy the answer", self._copy_answer_to_clipboard)
        self.btn_paste_answer = _act_btn(" Paste", "paste", "Paste the answer into the window you were using",
                                         self._paste_answer_to_selection)
        self.btn_save_note = _act_btn(" Save", "note", "Save this answer to your notes (Markdown, Obsidian or Notion)",
                                      lambda: self.productivity_command.emit("save_note", ""), "Save answer to notes")
        actions_row.addStretch()

        self.action_chip_lbl = QLabel("")
        self.action_chip_lbl.setStyleSheet(
            "background-color: rgba(74, 222, 128, 0.10); color: #86EFAC; font-size: 12px; font-weight: 500; "
            "padding: 4px 11px; border-radius: 13px; border: 1px solid rgba(74, 222, 128, 0.30);"
        )
        self.action_chip_lbl.hide()
        actions_row.addWidget(self.action_chip_lbl)
        self.btn_undo_action = QPushButton(" Undo")
        self.btn_undo_action.setIcon(vector_icon("undo", "#86EFAC", 12))
        self.btn_undo_action.setCursor(Qt.PointingHandCursor)
        self.btn_undo_action.setToolTip("Undo that (or say “undo”)")
        self.btn_undo_action.setAccessibleName("Undo last action")
        self.btn_undo_action.setStyleSheet("""
            QPushButton { background-color: transparent; color: #86EFAC; font-size: 12px; font-weight: 600;
                          padding: 4px 11px; border-radius: 13px; border: 1px solid rgba(74, 222, 128, 0.30); }
            QPushButton:hover { background-color: rgba(74, 222, 128, 0.14); color: #DCFCE7; }
        """)
        self.btn_undo_action.clicked.connect(self._on_undo_clicked)
        self.btn_undo_action.hide()
        actions_row.addWidget(self.btn_undo_action)
        a_layout.addLayout(actions_row)

        # When something went wrong: straight to Settings, or answer on this PC instead
        self.error_cta_row = QWidget()
        self.error_cta_row.setStyleSheet("background: transparent;")
        cta_layout = QHBoxLayout(self.error_cta_row)
        cta_layout.setContentsMargins(0, 2, 0, 0)
        cta_layout.setSpacing(8)
        self.btn_error_settings = QPushButton(" Open Settings")
        self.btn_error_settings.setIcon(vector_icon("settings", COLOR_TEXT_PRIMARY, 13))
        self.btn_error_settings.setCursor(Qt.PointingHandCursor)
        self.btn_error_settings.setStyleSheet(ghost_button_qss("QPushButton", font_px=12, pad="5px 12px", radius=10))
        self.btn_error_settings.clicked.connect(self.open_settings_requested.emit)
        cta_layout.addWidget(self.btn_error_settings)
        self.btn_error_local = QPushButton(" Switch to Offline Model")
        self.btn_error_local.setIcon(vector_icon("monitor", COLOR_ON_ACCENT, 13))
        self.btn_error_local.setCursor(Qt.PointingHandCursor)
        self.btn_error_local.setStyleSheet(primary_button_qss("QPushButton", font_px=12, pad="5px 12px", radius=10))
        self.btn_error_local.clicked.connect(self._on_error_switch_local)
        cta_layout.addWidget(self.btn_error_local)
        cta_layout.addStretch()
        self.error_cta_row.hide()
        a_layout.addWidget(self.error_cta_row)

        # Suggestions live in the empty answer and step aside once there is one:
        # first a row for the app you were just using, then the everyday quick actions
        self.quick_chips_row = QWidget()
        self.quick_chips_row.setStyleSheet("background: transparent;")
        qc_lay = QVBoxLayout(self.quick_chips_row)
        qc_lay.setContentsMargins(0, 0, 0, 0)
        qc_lay.setSpacing(8)
        self.context_chips_row = QWidget()
        self.context_chips_row.setStyleSheet("background: transparent;")
        ctx_lay = QHBoxLayout(self.context_chips_row)
        ctx_lay.setContentsMargins(0, 0, 0, 0)
        ctx_lay.setSpacing(6)
        ctx_lay.addStretch(1)
        self.context_app_lbl = QLabel("")
        self.context_app_lbl.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {COLOR_ACCENT}; border: none; background: transparent;")
        ctx_lay.addWidget(self.context_app_lbl)
        self._context_chip_layout = ctx_lay
        self.context_chips: List[QPushButton] = []
        ctx_lay.addStretch(1)
        self.context_chips_row.hide()
        qc_lay.addWidget(self.context_chips_row)
        self.quick_chips_grid = self._build_suggestion_chips()
        qc_lay.addWidget(self.quick_chips_grid)
        self.quick_chips_grid.installEventFilter(self)
        a_layout.addWidget(self.quick_chips_row)
        self._a_spacer = QWidget()  # older layouts pushed the suggestions up with this; no longer shown
        self._a_spacer.setStyleSheet("background: transparent;")
        self._a_spacer.hide()
        a_layout.addWidget(self._a_spacer)
        self._a_layout = a_layout
        layout.addWidget(self.a_card, 1)

        self._hero_bottom_spacer = QWidget()
        self._hero_bottom_spacer.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        layout.addWidget(self._hero_bottom_spacer, 1)

        # 5. The composer: type instead of talking
        input_frame = QFrame()
        input_frame.setObjectName("SilentInputFrame")
        input_frame.setFixedHeight(52)
        self.composer_frame = input_frame
        input_row = QHBoxLayout(input_frame)
        input_row.setContentsMargins(20, 7, 8, 7)
        input_row.setSpacing(6)

        self.text_input = HistoryLineEdit()
        self.text_input.setPlaceholderText("Ask anything or type a command…   Ctrl+T · ↑↓ history")
        self.text_input.setAccessibleName("Type a question")
        self.text_input.setStyleSheet(f"""
            QLineEdit {{ background: transparent; border: none; color: {COLOR_TEXT_PRIMARY}; font-size: 14px; padding: 4px 2px;
                         selection-background-color: {COLOR_ACCENT_TINT}; selection-color: {COLOR_ACCENT}; }}
        """)
        self.text_input.returnPressed.connect(self._on_text_query_submit)
        self.text_input.installEventFilter(self)
        input_row.addWidget(self.text_input, 1)

        round_qss = f"""
            QPushButton {{ background-color: transparent; border: 1px solid transparent; border-radius: 18px; }}
            QPushButton:hover {{ background-color: {COLOR_BG_ELEVATED}; border-color: {COLOR_BORDER_PILL}; }}
            QPushButton:checked {{ background-color: {COLOR_ACCENT_TINT}; border-color: rgba(94, 234, 212, 0.40); }}
        """
        self.btn_text_voice_toggle = QPushButton()
        self.btn_text_voice_toggle.setIcon(vector_icon("volume_off", COLOR_ICON, 16))
        self.btn_text_voice_toggle.setIconSize(QSize(16, 16))
        self.btn_text_voice_toggle.setCheckable(True)
        self.btn_text_voice_toggle.setChecked(False)
        self.btn_text_voice_toggle.setFixedSize(36, 36)
        self.btn_text_voice_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_text_voice_toggle.setToolTip("Speak answers to typed questions too (off: answers stay silent)")
        self.btn_text_voice_toggle.setAccessibleName("Speak answers to typed questions")
        self.btn_text_voice_toggle.toggled.connect(self._on_text_voice_toggled)
        self.btn_text_voice_toggle.setStyleSheet(round_qss)
        input_row.addWidget(self.btn_text_voice_toggle)

        self.btn_composer_mic = QPushButton()
        self.btn_composer_mic.setIcon(vector_icon("mic", COLOR_ACCENT, 17))
        self.btn_composer_mic.setIconSize(QSize(17, 17))
        self.btn_composer_mic.setFixedSize(36, 36)
        self.btn_composer_mic.setCursor(Qt.PointingHandCursor)
        self.btn_composer_mic.setToolTip("Talk instead: tap to start, tap again to send")
        self.btn_composer_mic.setAccessibleName("Talk")
        self.btn_composer_mic.setStyleSheet(round_qss)
        self.btn_composer_mic.clicked.connect(self._on_hero_press)
        input_row.addWidget(self.btn_composer_mic)

        self.btn_send_text = QPushButton()
        self.btn_send_text.setIcon(vector_icon("send", COLOR_ON_ACCENT, 16))
        self.btn_send_text.setIconSize(QSize(16, 16))
        self.btn_send_text.setFixedSize(38, 38)
        self.btn_send_text.setCursor(Qt.PointingHandCursor)
        self.btn_send_text.setToolTip("Send (Enter)")
        self.btn_send_text.setAccessibleName("Send")
        self.btn_send_text.clicked.connect(self._on_text_query_submit)
        self.btn_send_text.setStyleSheet(f"""
            QPushButton {{ background-color: {COLOR_ACCENT}; border: none; border-radius: 19px; }}
            QPushButton:hover {{ background-color: #7FF0DE; }}
            QPushButton:pressed {{ background-color: {COLOR_ACCENT_STRONG}; }}
        """)
        input_row.addWidget(self.btn_send_text)
        self._style_composer(False)
        layout.addWidget(input_frame)

        return page

    def _style_composer(self, focused: bool):
        frame = getattr(self, "composer_frame", None)
        if frame is None:
            return
        border = "rgba(94, 234, 212, 0.55)" if focused else COLOR_BORDER_PILL
        frame.setStyleSheet(f"QFrame#SilentInputFrame {{ background-color: {COLOR_BG_INPUT}; "
                            f"border: 1px solid {border}; border-radius: 26px; }}")

    def _build_suggestion_chips(self) -> QWidget:
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        rows = QVBoxLayout(box)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        chip_defs = [
            ("monitor", "Read my screen", "What is on my screen?"),
            ("wand", "Explain selection", "Explain my selection"),
            ("clipboard", "Summarize clipboard", "Summarize what I copied"),
            ("timer", "5-minute timer", "Set a 5 minute timer"),
            ("folder", "Open Downloads", "Open downloads folder"),
        ]
        self.quick_action_chips: List[QPushButton] = []
        chip_qss = pill_button_qss("QPushButton", font_px=13, pad="7px 15px 7px 12px", radius=15)
        for icon, label, prompt_cmd in chip_defs:
            btn = QPushButton(f" {label}", box)
            btn.setIcon(vector_icon(icon, COLOR_ACCENT, 15))
            btn.setIconSize(QSize(15, 15))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(f"Ask: “{prompt_cmd}”")
            btn.setAccessibleName(f"Ask: {prompt_cmd}")
            btn.setStyleSheet(chip_qss)
            btn.clicked.connect(lambda _checked=False, p=prompt_cmd: self._on_quick_chip_clicked(p))
            self.quick_action_chips.append(btn)
        self._chip_rows = rows
        self._chip_grid = rows  # older name
        self._chip_cols = 0
        self._layout_suggestion_chips(3)
        return box

    def _layout_suggestion_chips(self, cols: int):
        """Centred rows of pills: all five in one row when there's room, else 3 or 2 per row."""
        if cols == getattr(self, "_chip_cols", 0):
            return
        self._chip_cols = cols
        rows = self._chip_rows
        while rows.count():
            item = rows.takeAt(0)
            sub = item.layout()
            if sub is not None:
                while sub.count():
                    sub.takeAt(0)
                sub.deleteLater()
        for start in range(0, len(self.quick_action_chips), cols):
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addStretch(1)
            for btn in self.quick_action_chips[start:start + cols]:
                row.addWidget(btn)
            row.addStretch(1)
            rows.addLayout(row)

    def _has_real_answer(self) -> bool:
        t = (getattr(self, "_raw_answer_text", "") or "").strip()
        return bool(t) and t not in PLACEHOLDER_ANSWERS and not t.startswith("✦")

    def _set_answer_empty(self, empty: bool):
        self._answer_empty = bool(empty)
        self._sync_answer_area()

    def _fit_orb(self):
        """Large orb while idle (sized to the window's height), a small one beside the status once asked."""
        orb = getattr(self, "voice_orb", None)
        if orb is None:
            return
        if getattr(self, "_hero_compact", False):
            side = 64
        else:
            page = getattr(self, "page_overview", None)
            h = page.height() if page is not None and page.height() > 100 else 600
            side = max(112, min(200, int(h * 0.31)))
        if orb.width() != side:
            orb.setFixedSize(side, side)

    def _apply_hero_mode(self, compact: bool):
        """Centred column (big orb, greeting, hint) or one slim row (small orb, status, Stop)."""
        if getattr(self, "_hero_compact", None) == compact:
            return
        self._hero_compact = compact
        box = self._hero_box
        if compact:
            box.setDirection(QBoxLayout.LeftToRight)
            box.setContentsMargins(0, 0, 4, 0)
            box.setSpacing(12)
            box.setAlignment(self.voice_orb, Qt.AlignVCenter)
            box.setAlignment(self.meter_row_widget, Qt.AlignVCenter)
            box.setStretchFactor(self._hero_text_w, 1)
            text_align = Qt.AlignLeft | Qt.AlignVCenter
        else:
            box.setDirection(QBoxLayout.TopToBottom)
            box.setContentsMargins(12, 6, 12, 6)
            box.setSpacing(10)
            box.setAlignment(self.voice_orb, Qt.AlignHCenter)
            box.setAlignment(self.meter_row_widget, Qt.AlignHCenter)
            box.setStretchFactor(self._hero_text_w, 0)
            text_align = Qt.AlignCenter
        self.greeting_lbl.setVisible(not compact)
        self.state_title_lbl.setVisible(compact)
        self.shortcut_hint_lbl.setAlignment(text_align)
        self.state_title_lbl.setAlignment(text_align)
        self._sync_status_pill()
        self._fit_orb()

    def _sync_answer_area(self):
        """Empty: big orb and suggestions, no cards. Otherwise a slim orb header and the Q&A."""
        zen = bool(getattr(self, "_zen_mode", False))
        empty = bool(getattr(self, "_answer_empty", True))
        if hasattr(self, "q_card"):
            self.q_card.setVisible(not zen and not empty)
        # Nothing to copy or replay while AURA is still listening or thinking
        busy = getattr(self, "_last_ui_state", None) in (AssistantState.LISTENING, AssistantState.PROCESSING)
        if hasattr(self, "quick_chips_row"):
            self.quick_chips_row.setVisible(not zen and empty and not busy)  # step aside while it listens
        for name in ("btn_replay_answer", "btn_copy_answer", "btn_paste_answer", "btn_save_note"):
            btn = getattr(self, name, None)
            if btn is not None:
                btn.setVisible(not empty and not busy)
        if not hasattr(self, "a_card"):
            return
        self._apply_hero_mode(not empty)
        if getattr(self, "_answer_layout_empty", None) != empty:
            self._answer_layout_empty = empty
            if empty:
                self.a_card.setStyleSheet("QFrame#AnswerCard { background: transparent; border: none; }")
                self._a_layout.setContentsMargins(0, 0, 0, 0)
                self.a_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
                self.a_scroll.setMaximumHeight(40)
                self.a_text_lbl.setAlignment(Qt.AlignCenter)
            else:
                self.a_card.setStyleSheet(self._glass_card_qss("AnswerCard", radius=18))
                self._a_layout.setContentsMargins(20, 14, 16, 12)
                self.a_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
                self.a_scroll.setMaximumHeight(16777215)
                self.a_text_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            self._a_header_w.setVisible(not empty)
            self._hero_top_spacer.setVisible(empty)
            self._hero_bottom_spacer.setVisible(empty)
            self._overview_layout.setStretchFactor(self.a_card, 0 if empty else 1)
            self._a_layout.setStretchFactor(self.a_scroll, 0 if empty else 1)
            if hasattr(self, "text_input"):
                self.text_input.setPlaceholderText(
                    "Ask anything or type a command…   Ctrl+T · ↑↓ history" if empty
                    else "Ask a follow-up…   Ctrl+T · ↑↓ history")
        self._a_spacer.setVisible(False)
        # The greeting and the hint already invite a question; the default line would repeat them
        self.a_scroll.setVisible(not empty or self.a_text_lbl.text() not in (EMPTY_ANSWER_HINT, "..."))

    def _show_empty_answer(self, hint: str = EMPTY_ANSWER_HINT):
        self._typewriter_timer.stop()
        self._clear_answer_source()
        self._has_question = False
        self.q_text_lbl.setText("")
        self.a_text_lbl.setTextFormat(Qt.PlainText)
        self.a_text_lbl.setText(hint)
        self.a_text_lbl.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_MUTED}; background: transparent;")
        self._set_answer_empty(True)

    # ------------------------------------------------------------------
    # Pages 1-4 share one look: a big title, then flat graphite cards
    # ------------------------------------------------------------------
    @staticmethod
    def _plain_page(obj_name: str) -> tuple:
        page = QFrame()
        page.setObjectName(obj_name)
        page.setStyleSheet(f"QFrame#{obj_name} {{ background: transparent; border: none; }}")
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(4, 6, 4, 0)
        vbox.setSpacing(14)
        return page, vbox

    @staticmethod
    def _plain_scroll() -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} "
                             f"QScrollArea > QWidget > QWidget {{ background: transparent; }} {scrollbar_qss()}")
        return scroll

    def _settings_card(self, obj_name: str) -> tuple:
        card = QFrame()
        card.setObjectName(obj_name)
        card.setStyleSheet(self._glass_card_qss(obj_name, radius=16))
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(12)
        return card, lay

    @staticmethod
    def _row_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setMinimumWidth(180)
        lbl.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {COLOR_TEXT_BODY}; border: none; background: transparent;")
        return lbl

    # ------------------------------------------------------------------
    # Page 1: Conversations
    # ------------------------------------------------------------------
    def _build_conversations_page(self) -> QWidget:
        page, vbox = self._plain_page("ConvPage")

        btn_full = QPushButton("Open Full History Window ↗")
        btn_full.setCursor(Qt.PointingHandCursor)
        btn_full.setStyleSheet(ghost_button_qss("QPushButton", font_px=12, pad="6px 14px", radius=10))
        btn_full.clicked.connect(self.open_history_requested.emit)
        vbox.addLayout(self._page_header("Conversations", "Your recent questions and answers. Click one to see it again.",
                                         (btn_full,)))

        self.conv_search_input = QLineEdit()
        self.conv_search_input.setPlaceholderText("Filter recent questions or answers…")
        self.conv_search_input.setAccessibleName("Filter conversations")
        self.conv_search_input.setClearButtonEnabled(True)
        self.conv_search_input.addAction(vector_icon("search", COLOR_TEXT_MUTED, 14), QLineEdit.LeadingPosition)
        self.conv_search_input.setStyleSheet(input_qss("QLineEdit", radius=12, font_px=13))
        self.conv_search_input.textChanged.connect(lambda _t: self._populate_embedded_conversations())
        vbox.addWidget(self.conv_search_input)

        scroll = self._plain_scroll()
        self._conv_list_host = QWidget()
        self._conv_list_layout = QVBoxLayout(self._conv_list_host)
        self._conv_list_layout.setContentsMargins(0, 0, 6, 0)
        self._conv_list_layout.setSpacing(8)
        self._conv_list_layout.addStretch()
        scroll.setWidget(self._conv_list_host)
        vbox.addWidget(scroll, 1)
        return page

    # ------------------------------------------------------------------
    # Page 2: Tools & Macros
    # ------------------------------------------------------------------
    def _build_tools_page(self) -> QWidget:
        page, vbox = self._plain_page("ToolsPage")
        vbox.addLayout(self._page_header(
            "Tools & Macros",
            "One click for screen reading, documents, the clipboard, audio, windows and your own workflows."))

        scroll = self._plain_scroll()
        body = QWidget()
        grid_wrap = QVBoxLayout(body)
        grid_wrap.setContentsMargins(0, 0, 6, 0)
        grid_wrap.setSpacing(10)

        tool_btn_qss = f"""
            QPushButton {{
                background-color: {COLOR_BG_CARD}; color: {COLOR_TEXT_BODY}; font-size: 13px; font-weight: 500;
                padding: 11px 14px; border-radius: 12px; border: 1px solid {COLOR_BORDER_SUBTLE}; text-align: left;
            }}
            QPushButton:hover {{
                background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_PRIMARY}; border: 1px solid rgba(94, 234, 212, 0.45);
            }}
            QPushButton:pressed {{ background-color: {COLOR_ACCENT_TINT_DIM}; }}
        """

        def _add_tool_section(heading: str, items: List[tuple]):
            grid_wrap.addSpacing(4)
            grid_wrap.addWidget(self._section_label(heading))
            g = QGridLayout()
            g.setHorizontalSpacing(8)
            g.setVerticalSpacing(8)
            for idx, (btn_label, fn) in enumerate(items):
                b = QPushButton(btn_label)
                b.setCursor(Qt.PointingHandCursor)
                b.setStyleSheet(tool_btn_qss)
                b.clicked.connect(fn)
                g.addWidget(b, idx // 3, idx % 3)
            for c in range(3):
                g.setColumnStretch(c, 1)
            grid_wrap.addLayout(g)

        _add_tool_section("AI CONTEXT & SCREEN", [
            ("🖥 Read Active Screen", lambda: self._run_tool_prompt("What is on my screen?")),
            ("🔭 Full Monitor Vision", lambda: self._run_tool_prompt("See my full screen and describe it")),
            ("✨ Explain Selection", lambda: self._run_tool_prompt("Explain my selection")),
            ("✍ Rewrite Selection", lambda: self._run_tool_prompt("Rewrite my selection clearly and paste back")),
            ("📋 Summarize Clipboard", lambda: self._run_tool_prompt("Summarize what I copied")),
            ("📄 Read Document / PDF", lambda: self._run_tool_prompt("Read my latest resume or report document")),
        ])

        _add_tool_section("SYSTEM, AUDIO & WINDOW CONTROLS", [
            ("📸 Save Screenshot", lambda: self._exec_direct_action("screenshot")),
            ("🔊 Volume Up", lambda: self._exec_direct_action("volume_up")),
            ("🔉 Volume Down", lambda: self._exec_direct_action("volume_down")),
            ("🔇 Mute / Unmute", lambda: self._exec_direct_action("mute")),
            ("⏯ Play / Pause Media", lambda: self._exec_direct_action("media_play_pause")),
            ("⏭ Next Track", lambda: self._exec_direct_action("media_next")),
            ("🌙 Dark Mode", lambda: self._exec_direct_action("dark_mode")),
            ("☀ Light Mode", lambda: self._exec_direct_action("light_mode")),
            ("◧ Snap Left / Right", lambda: self._exec_direct_action("snap_left")),
            ("🗖 Maximize Window", lambda: self._exec_direct_action("maximize_window")),
            ("🔋 Battery && CPU Info", lambda: self._run_tool_prompt("Check my battery and CPU telemetry")),
            ("📂 Open Downloads", lambda: self._run_tool_prompt("Open downloads folder")),
        ])

        grid_wrap.addSpacing(4)
        macro_hdr = QHBoxLayout()
        macro_hdr.addWidget(self._section_label("CUSTOM MACROS"))
        macro_hdr.addStretch()
        btn_manage_macros = self._link_button("Edit Macros ↗")
        btn_manage_macros.clicked.connect(self._open_macro_editor_direct)
        macro_hdr.addWidget(btn_manage_macros)
        grid_wrap.addLayout(macro_hdr)

        self._macro_grid_host = QWidget()
        self._macro_grid_layout = QGridLayout(self._macro_grid_host)
        self._macro_grid_layout.setContentsMargins(0, 0, 0, 0)
        self._macro_grid_layout.setSpacing(8)
        grid_wrap.addWidget(self._macro_grid_host)
        grid_wrap.addStretch()

        scroll.setWidget(body)
        vbox.addWidget(scroll, 1)
        self._populate_embedded_macros()
        return page

    # ------------------------------------------------------------------
    # Page 3: Voice & Models
    # ------------------------------------------------------------------
    def _build_voice_controls(self):
        """Cloud voice picker (or the offline voice name) and the speaking-speed buttons."""
        self.combo_voice = QComboBox()
        self.combo_voice.setCursor(Qt.PointingHandCursor)
        self.combo_voice.setToolTip("Gemini voice and accent used in Cloud mode")
        self.combo_voice.setAccessibleName("Cloud voice")
        self.combo_voice.setStyleSheet(self._combo_qss())

        def _get_flag(accent_str: str) -> str:
            acc = accent_str.lower()
            if "india" in acc:
                return "🇮🇳"
            if "america" in acc or "us" in acc:
                return "🇺🇸"
            if "brit" in acc or "uk" in acc:
                return "🇬🇧"
            return "🎙️"

        from ai.prompt_config import VOICE_PROFILES, DEFAULT_VOICE
        for profile in VOICE_PROFILES:
            v_name = profile.get("voice_name", profile.get("id"))
            accent = profile.get("accent", "")
            gender = profile.get("gender", "")
            region = accent.split()[0] if accent else ""
            desc = f"{region} {gender}".strip()
            label = f"{_get_flag(accent)} {v_name} ({desc})" if desc else v_name
            self.combo_voice.addItem(label, userData=profile)

        cur_voice = settings_manager.get("ai.voice", DEFAULT_VOICE)
        for i in range(self.combo_voice.count()):
            p_data = self.combo_voice.itemData(i)
            if p_data and isinstance(p_data, dict) and cur_voice in (p_data.get("id"), p_data.get("voice_name")):
                self.combo_voice.setCurrentIndex(i)
                break
        self.combo_voice.currentIndexChanged.connect(self._on_front_voice_changed)

        # Offline mode speaks with the local Piper voice instead
        self.local_voice_pill = QLabel("🎙️ Piper Neural (Offline)")
        self.local_voice_pill.setToolTip("Offline mode speaks using local Piper Neural ONNX voice")
        self.local_voice_pill.setStyleSheet(f"""
            background-color: {COLOR_ACCENT_SOFT_BG}; color: {COLOR_ACCENT}; font-size: 12px; font-weight: 600;
            padding: 6px 12px; border-radius: 10px; border: 1px solid rgba(94, 234, 212, 0.30);
        """)
        self.local_voice_pill.hide()

        # Speaking speed (0.9x | 1.0x | 1.2x)
        speed_row = QHBoxLayout()
        speed_row.setContentsMargins(0, 0, 0, 0)
        speed_row.setSpacing(6)
        self._speed_btns: Dict[float, QPushButton] = {}
        cur_spd = float(settings_manager.get("audio.playback_speed", 1.0))
        spd_qss = pill_button_qss("QPushButton", font_px=12, pad="5px 14px")
        for spd in (0.9, 1.0, 1.2):
            sb = QPushButton(f"{spd:.1f}x")
            sb.setCheckable(True)
            sb.setChecked(abs(cur_spd - spd) < 0.08)
            sb.setCursor(Qt.PointingHandCursor)
            sb.setStyleSheet(spd_qss)
            sb.setAccessibleName(f"Speaking speed {spd:.1f} times")
            sb.clicked.connect(lambda _c=False, val=spd: self._set_playback_speed(val))
            self._speed_btns[spd] = sb
            speed_row.addWidget(sb)
        speed_row.addStretch()

        voice_box = QWidget()
        voice_box.setStyleSheet("background: transparent;")
        vb = QHBoxLayout(voice_box)
        vb.setContentsMargins(0, 0, 0, 0)
        vb.setSpacing(0)
        vb.addWidget(self.combo_voice, 1)
        vb.addWidget(self.local_voice_pill, 1)
        speed_box = QWidget()
        speed_box.setStyleSheet("background: transparent;")
        speed_box.setLayout(speed_row)
        return voice_box, speed_box

    def _build_models_page(self) -> QWidget:
        page, outer = self._plain_page("ModelsPage")
        btn_mm = QPushButton("Open Model Manager ↗")
        btn_mm.setCursor(Qt.PointingHandCursor)
        btn_mm.setStyleSheet(ghost_button_qss("QPushButton", font_px=12, pad="6px 14px", radius=10))
        btn_mm.clicked.connect(self._open_model_manager_direct)
        outer.addLayout(self._page_header("Voice & Models", "How AURA sounds, and which models run on this PC.", (btn_mm,)))

        scroll = self._plain_scroll()
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 6, 0)
        body_lay.setSpacing(14)

        def _row_box(lay: QVBoxLayout, label_txt: str, widget: QWidget):
            if not widget.accessibleName():
                widget.setAccessibleName(label_txt)
            r = QHBoxLayout()
            r.setSpacing(12)
            r.addWidget(self._row_label(label_txt))
            r.addWidget(widget, 1)
            lay.addLayout(r)

        body_lay.addWidget(self._section_label("VOICE"))
        voice_card, vc = self._settings_card("VoiceCard")
        voice_box, speed_box = self._build_voice_controls()
        _row_box(vc, "Answer voice", voice_box)
        _row_box(vc, "Speaking speed", speed_box)
        body_lay.addWidget(voice_card)

        body_lay.addWidget(self._section_label("OFFLINE MODELS"))
        model_card, mc = self._settings_card("ModelCard")

        self.dash_llm_combo = QComboBox()
        self.dash_llm_combo.setStyleSheet(self._combo_qss())
        for val, text in (
            ("auto", "Auto (1.5B -> 0.5B Smart)"),
            ("lite", "Lite · Qwen2.5 0.5B (Fastest)"),
            ("standard", "Standard · Qwen2.5 1.5B"),
            ("balanced", "Balanced · Qwen3 4B (GPU)"),
            ("pro", "Pro · Qwen2.5 7B (Max Brain)"),
            ("vision", "Vision · Qwen2.5-VL 3B"),
            ("vision_pro", "Vision Pro · Qwen2.5-VL 7B"),
        ):
            self.dash_llm_combo.addItem(text, userData=val)
        cur_llm = settings_manager.get("ai.local_llm_size", "auto")
        idx = self.dash_llm_combo.findData(cur_llm)
        if idx >= 0:
            self.dash_llm_combo.setCurrentIndex(idx)
        self.dash_llm_combo.currentIndexChanged.connect(
            lambda _i: self._save_quick_setting("ai.local_llm_size", self.dash_llm_combo.currentData())
        )
        _row_box(mc, "Offline model", self.dash_llm_combo)

        self.dash_whisper_combo = QComboBox()
        self.dash_whisper_combo.setStyleSheet(self._combo_qss())
        for wid, wlabel in (
            ("base.en", "Fast · Whisper base.en"),
            ("small.en", "Accurate · Whisper small.en"),
            ("distil-small.en", "Technical · Distil-Whisper small"),
            ("distil-medium.en", "Max Accuracy · Distil-Whisper medium"),
        ):
            self.dash_whisper_combo.addItem(wlabel, userData=wid)
        widx = self.dash_whisper_combo.findData(settings_manager.get("ai.local_whisper_model", "base.en"))
        if widx >= 0:
            self.dash_whisper_combo.setCurrentIndex(widx)
        self.dash_whisper_combo.currentIndexChanged.connect(
            lambda _i: self._save_quick_setting("ai.local_whisper_model", self.dash_whisper_combo.currentData())
        )
        _row_box(mc, "Offline Speech-to-Text", self.dash_whisper_combo)

        self.dash_piper_combo = QComboBox()
        self.dash_piper_combo.setStyleSheet(self._combo_qss())
        try:
            from ai.local_engine import LOCAL_PIPER_VOICES
            for vid, info in LOCAL_PIPER_VOICES.items():
                self.dash_piper_combo.addItem(info["label"], userData=vid)
        except Exception:
            self.dash_piper_combo.addItem("Amy (US Female)", userData="en_US-amy-medium")
        pidx = self.dash_piper_combo.findData(settings_manager.get("ai.local_voice", "en_US-amy-medium"))
        if pidx >= 0:
            self.dash_piper_combo.setCurrentIndex(pidx)
        self.dash_piper_combo.currentIndexChanged.connect(self._on_dash_piper_changed)
        _row_box(mc, "Offline Piper Voice", self.dash_piper_combo)

        self.chk_dash_offline_web = ToggleSwitch("Allow Offline Web Search (DuckDuckGo Snippets)")
        self.chk_dash_offline_web.setChecked(bool(settings_manager.get("ai.offline_web_search", False)))
        self.chk_dash_offline_web.toggled.connect(lambda v: self._save_quick_setting("ai.offline_web_search", bool(v)))
        mc.addWidget(self.chk_dash_offline_web)
        body_lay.addWidget(model_card)
        body_lay.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        return page

    # ------------------------------------------------------------------
    # Page 4: Quick Settings
    # ------------------------------------------------------------------
    def _build_quick_settings_page(self) -> QWidget:
        page, outer = self._plain_page("QuickSettingsPage")
        btn_all = QPushButton("Open Full Settings (Ctrl+,) ↗")
        btn_all.setCursor(Qt.PointingHandCursor)
        btn_all.setStyleSheet(ghost_button_qss("QPushButton", font_px=12, pad="6px 14px", radius=10))
        btn_all.clicked.connect(self.open_settings_requested.emit)
        outer.addLayout(self._page_header("Quick Settings", "The settings people change most. Everything else is in Settings.",
                                          (btn_all,)))

        scroll = self._plain_scroll()
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 6, 0)
        body_lay.setSpacing(14)

        body_lay.addWidget(self._section_label("TALKING TO AURA"))
        talk_card, tc = self._settings_card("TalkCard")
        im_row = QHBoxLayout()
        im_row.setSpacing(12)
        im_row.addWidget(self._row_label("Activation Mode"))
        self.dash_interaction_combo = QComboBox()
        self.dash_interaction_combo.setAccessibleName("Activation mode")
        self.dash_interaction_combo.setStyleSheet(self._combo_qss())
        self.dash_interaction_combo.addItem("Push-to-Talk (Hold Hotkey)", userData="push_to_talk")
        self.dash_interaction_combo.addItem("Press-to-Toggle (Tap Start/Stop)", userData="toggle_to_talk")
        cur_im = settings_manager.get("interaction_mode", "push_to_talk")
        if cur_im == "toggle":
            cur_im = "toggle_to_talk"  # value saved by older builds
        im_idx = self.dash_interaction_combo.findData(cur_im)
        if im_idx >= 0:
            self.dash_interaction_combo.setCurrentIndex(im_idx)
        self.dash_interaction_combo.currentIndexChanged.connect(self._on_dash_interaction_changed)
        im_row.addWidget(self.dash_interaction_combo, 1)
        tc.addLayout(im_row)

        self.chk_dash_wake = ToggleSwitch("Hands-Free 'Hey AURA' Wake Word")
        self.chk_dash_wake.setChecked(bool(settings_manager.get("ai.wake_word_enabled", False)))
        self.chk_dash_wake.toggled.connect(self._on_dash_wake_toggled)
        tc.addWidget(self.chk_dash_wake)

        self.chk_dash_noise_gate = ToggleSwitch("Microphone Noise Gate Suppression")
        self.chk_dash_noise_gate.setChecked(bool(settings_manager.get("audio.noise_gate_enabled", True)))
        self.chk_dash_noise_gate.toggled.connect(self._on_dash_noise_gate_toggled)
        tc.addWidget(self.chk_dash_noise_gate)

        self.chk_dash_chimes = ToggleSwitch("Sound effects")
        self.chk_dash_chimes.setChecked(bool(settings_manager.get("audio.chimes_enabled", True)))
        self.chk_dash_chimes.toggled.connect(self._on_dash_chimes_toggled)
        tc.addWidget(self.chk_dash_chimes)
        body_lay.addWidget(talk_card)

        body_lay.addWidget(self._section_label("WINDOWS"))
        sys_card, sc = self._settings_card("SystemCard")
        self.chk_dash_bg_tray = ToggleSwitch("Run in Background (Closing Window Minimizes to Tray)")
        self.chk_dash_bg_tray.setChecked(bool(settings_manager.get("system.minimize_to_tray", True)))
        self.chk_dash_bg_tray.toggled.connect(self._on_bg_tray_toggled)
        sc.addWidget(self.chk_dash_bg_tray)

        self.chk_dash_autostart = ToggleSwitch("Launch Automatically with Windows")
        try:
            from app.lifecycle import WindowsStartupManager
            autostart_now = WindowsStartupManager.is_startup_enabled()  # what Windows will actually do
        except Exception:
            autostart_now = bool(settings_manager.get("system.start_with_windows", False))
        self.chk_dash_autostart.setChecked(autostart_now)
        self.chk_dash_autostart.toggled.connect(self._on_dash_autostart_toggled)
        sc.addWidget(self.chk_dash_autostart)
        body_lay.addWidget(sys_card)
        body_lay.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        return page

    # ------------------------------------------------------------------
    # Right side panel (Home only): Up next, Recent, Insights
    # ------------------------------------------------------------------
    def _build_right_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("RightRail")
        rail.setFixedWidth(272)
        rail.setStyleSheet(f"""
            QFrame#RightRail {{ background-color: {COLOR_BG_CANVAS}; border: none; border-left: 1px solid {COLOR_BORDER_RAIL}; }}
        """)
        outer = QVBoxLayout(rail)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = self._plain_scroll()
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        vbox = QVBoxLayout(body)
        vbox.setContentsMargins(18, 18, 16, 12)
        vbox.setSpacing(8)

        def _heading(text: str, extra: Optional[QWidget] = None, link: Optional[QPushButton] = None) -> QHBoxLayout:
            row = QHBoxLayout()
            row.setSpacing(6)
            t = QLabel(text)
            t.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {COLOR_TEXT_PRIMARY}; border: none; background: transparent;")
            row.addWidget(t)
            if extra is not None:
                row.addWidget(extra)
            row.addStretch()
            if link is not None:
                row.addWidget(link)
            return row

        def _divider():
            vbox.addSpacing(8)
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background-color: {COLOR_BORDER_RAIL}; border: none;")
            vbox.addWidget(line)
            vbox.addSpacing(8)

        # Up next: the next calendar event, reminders due, open to-dos, and a quick add
        today_card = QWidget()
        today_card.setObjectName("TodayCard")
        today_card.setStyleSheet("background: transparent;")
        td = QVBoxLayout(today_card)
        td.setContentsMargins(0, 0, 0, 0)
        td.setSpacing(8)
        self.today_date_lbl = QLabel(datetime.now().strftime("%a %d %b").replace(" 0", " "))
        self.today_date_lbl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
        btn_tasks = self._link_button("Tasks ›")
        btn_tasks.clicked.connect(lambda: self.show_page("tasks"))
        td.addLayout(_heading("Up next", self.today_date_lbl, btn_tasks))

        self.today_event_lbl = QLabel("")
        self.today_event_lbl.setWordWrap(True)
        self.today_event_lbl.setStyleSheet(f"""
            QLabel {{ background-color: {COLOR_BG_CARD}; color: {COLOR_TEXT_PRIMARY}; font-size: 13px; font-weight: 500;
                      padding: 9px 11px; border: 1px solid {COLOR_BORDER_SUBTLE}; border-left: 3px solid {COLOR_ACCENT};
                      border-radius: 10px; }}
        """)
        self.today_event_lbl.hide()
        td.addWidget(self.today_event_lbl)
        self._today_list = QVBoxLayout()
        self._today_list.setContentsMargins(2, 0, 0, 0)
        self._today_list.setSpacing(6)
        td.addLayout(self._today_list)
        self.today_quick_add = QLineEdit()
        self.today_quick_add.setPlaceholderText("Add a to-do, or “call Sam at 5 pm”")
        self.today_quick_add.setAccessibleName("Quick add a to-do or reminder")
        self.today_quick_add.addAction(vector_icon("plus", COLOR_TEXT_MUTED, 13), QLineEdit.LeadingPosition)
        self.today_quick_add.setStyleSheet(input_qss("QLineEdit", radius=10, font_px=12))
        self.today_quick_add.returnPressed.connect(self._on_today_quick_add)
        td.addWidget(self.today_quick_add)
        vbox.addWidget(today_card)
        self.today_card = today_card

        _divider()

        # Recent topics
        btn_view_all = self._link_button("View all ›")
        btn_view_all.clicked.connect(lambda: self._switch_dashboard_page(1))
        vbox.addLayout(_heading("Recent", None, btn_view_all))
        self._recent_list_layout = QVBoxLayout()
        self._recent_list_layout.setContentsMargins(0, 2, 0, 0)
        self._recent_list_layout.setSpacing(2)
        vbox.addLayout(self._recent_list_layout)

        _divider()

        # Insights: real numbers only, the charts start empty
        vbox.addLayout(_heading("Insights"))

        def _metric_row(title_t: str, value_lbl: QLabel, spark: Optional[SparklineWidget] = None):
            r = QHBoxLayout()
            r.setSpacing(8)
            col = QVBoxLayout()
            col.setSpacing(0)
            tl = QLabel(title_t)
            tl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
            value_lbl.setStyleSheet(f"font-size: 18px; font-weight: 600; color: {COLOR_TEXT_PRIMARY}; "
                                    f"font-family: {FONT_FAMILY_DISPLAY}; border: none; background: transparent;")
            col.addWidget(tl)
            col.addWidget(value_lbl)
            r.addLayout(col, 1)
            if spark is not None:
                r.addWidget(spark, 0, Qt.AlignBottom)
            vbox.addLayout(r)

        self.insight_turns_lbl = QLabel("0")
        self.spark_turns = SparklineWidget()
        self.spark_turns.setToolTip("Questions saved per day, last 7 days")
        _metric_row("Saved Turns", self.insight_turns_lbl, self.spark_turns)

        self.insight_latency_lbl = QLabel("-- ms")
        self.spark_latency = SparklineWidget()
        self.spark_latency.setToolTip("Time until AURA starts speaking, recent answers (lower is faster)")
        _metric_row("Response Speed", self.insight_latency_lbl, self.spark_latency)

        self.insight_sys_lbl = QLabel("CPU 0% · RAM --")
        self.insight_sys_lbl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; font-family: {FONT_FAMILY_MONO}; "
                                           "border: none; background: transparent;")
        vbox.addWidget(self.insight_sys_lbl)
        vbox.addStretch()

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # Footer: where answers come from, and the talk hotkey
        footer = QFrame()
        footer.setObjectName("RailFooter")
        footer.setStyleSheet(f"QFrame#RailFooter {{ background: transparent; border: none; border-top: 1px solid {COLOR_BORDER_RAIL}; }}")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(18, 10, 16, 12)
        fl.setSpacing(8)
        self.sidebar_mode_lbl = QLabel("Cloud · Gemini")
        self.sidebar_mode_lbl.setToolTip("Answers come from Google Gemini.")
        self.sidebar_mode_lbl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_SECONDARY}; border: none; background: transparent;")
        fl.addWidget(self.sidebar_mode_lbl)
        fl.addStretch()
        self.sidebar_hotkey_lbl = QLabel("Hotkey: F8")
        self.sidebar_hotkey_lbl.setStyleSheet(f"font-size: 12px; font-family: {FONT_FAMILY_MONO}; color: {COLOR_ACCENT}; "
                                              "border: none; background: transparent;")
        fl.addWidget(self.sidebar_hotkey_lbl)
        outer.addWidget(footer)
        return rail

    # ------------------------------------------------------------------
    # Productivity: answer length, undo, app-aware suggestions, Today, banners
    # ------------------------------------------------------------------
    _PAGE_ALIASES = {"search": "workspace", "clipboard": "workspace", "layouts": "workspace", "files": "workspace",
                     "reminders": "tasks", "todos": "tasks", "to-do": "tasks", "meetings": "notes",
                     "routine": "routines", "macros": "tools", "settings": "quick_settings",
                     "history": "conversations"}

    def _on_length_clicked(self, key: str):
        from productivity.answer_style import LABELS, TIPS, set_length
        if set_length(key):
            self.show_status_toast(f"Answers: {LABELS[key]}. {TIPS[key]}")
        self._sync_length_buttons(key)

    def _sync_length_buttons(self, key: Optional[str] = None):
        from productivity.answer_style import current_length
        key = key or current_length(for_cloud=settings_manager.get("ai.engine_mode", "cloud") == "cloud")
        for k, b in getattr(self, "_length_btns", {}).items():
            b.blockSignals(True)
            b.setChecked(k == key)
            b.blockSignals(False)

    def offer_undo(self, label: str = ""):
        """Show Undo next to the action that just ran (the app calls this when it can be undone)."""
        btn = getattr(self, "btn_undo_action", None)
        if btn is None:
            return
        btn.setToolTip(f"Undo {label}" if label else "Undo that (or say \u201cundo\u201d)")
        btn.show()

    def _on_undo_clicked(self):
        self.btn_undo_action.hide()
        self.productivity_command.emit("undo", "")

    # App-aware suggestions -------------------------------------------------
    def refresh_context_chips(self):
        """Suggestions for the app you were using before AURA (VS Code, a browser, Word...)."""
        row = getattr(self, "context_chips_row", None)
        if row is None:
            return
        if not settings_manager.get("assistant.app_suggestions", True):
            kind, sugg = "default", []
        else:
            try:
                from productivity.app_context import APP_NAMES, suggestions_for
                kind, sugg = suggestions_for()
            except Exception:
                kind, sugg = "default", []
        for chip in self.context_chips:
            self._context_chip_layout.removeWidget(chip)
            chip.hide()
            chip.deleteLater()
        self.context_chips = []
        if kind == "default" or not sugg:
            row.hide()
            return
        from productivity.app_context import APP_NAMES
        name = APP_NAMES.get(kind, "this app")
        self.context_app_lbl.setText(f"For {name}:")
        chip_qss = f"""
            QPushButton {{
                background-color: {COLOR_ACCENT_SOFT_BG}; color: #CCFBF1; font-size: 12px; font-weight: 500;
                padding: 5px 12px; border-radius: 14px; border: 1px solid rgba(94, 234, 212, 0.30);
            }}
            QPushButton:hover {{ background-color: {COLOR_ACCENT_SOFT_BG_HOVER}; color: #FFFFFF; border-color: rgba(94, 234, 212, 0.60); }}
        """
        for i, sg in enumerate(sugg[:3]):
            chip = QPushButton(sg.label)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setStyleSheet(chip_qss)
            chip.setToolTip(sg.prompt or sg.label)
            chip.setAccessibleName(sg.label)
            chip.clicked.connect(lambda _c=False, g=sg: self._on_context_chip(g.kind, g.prompt))
            self._context_chip_layout.insertWidget(2 + i, chip)  # after the stretch and the app name
            self.context_chips.append(chip)
        row.show()

    def _on_context_chip(self, kind: str, prompt: str):
        if kind == "ask":
            self._on_quick_chip_clicked(prompt)
        elif kind.startswith("rewrite:"):
            self.productivity_command.emit("rewrite", kind.split(":", 1)[1])
        elif kind == "region":
            self.productivity_command.emit("region", prompt)
        elif kind == "window":
            self.productivity_command.emit("explain_window", prompt)
        elif kind == "fill":
            self.text_input.setText(prompt)
            self.text_input.setFocus()
            self.text_input.setCursorPosition(len(prompt))

    # Today card and the Tasks badge ------------------------------------------
    def _watch_tasks(self):
        import weakref
        ref = weakref.ref(self)
        self._tasks_changed.connect(self._refresh_today)

        def _listener(*_a):
            win = ref()
            if win is None:
                return
            try:
                win._tasks_changed.emit()
            except RuntimeError:
                pass
        try:
            from productivity.tasks import task_store
            task_store.add_listener(_listener)
            self._tasks_listener = _listener
            self.destroyed.connect(lambda *_: task_store.remove_listener(_listener))
        except Exception:
            pass

    def _refresh_today(self):
        layout = getattr(self, "_today_list", None)
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        try:
            from productivity.tasks import describe_due, task_store
            reminders = task_store.list_reminders()
            todos = [t for t in task_store.list_todos(include_done=False) if not t.get("done")]
        except Exception:
            reminders, todos = [], []
        today = datetime.now().date().isoformat()
        due_today = [r for r in reminders if str(r.get("due", "")).startswith(today)]
        badge = getattr(self, "_nav_badges", {}).get(5)
        if badge is not None:
            n = len(todos) + len(due_today)
            badge.setText(str(n))
            badge.setVisible(n > 0)
            badge.setToolTip(f"{len(todos)} open to-dos, {len(due_today)} reminders today")
        row_qss = f"font-size: 13px; color: {COLOR_TEXT_PRIMARY}; border: none; background: transparent;"
        for r in reminders[:2]:
            when = describe_due(r["due"])
            row = QWidget()
            row.setStyleSheet("background: transparent;")
            row.setToolTip(f"{r['text']} ({when})")
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            text_lbl = ElidedLabel(f"⏰ {r['text']}", min_visible_chars=4)  # shortens with "…"; the time stays
            text_lbl.setStyleSheet(row_qss)
            when_lbl = QLabel(when)
            when_lbl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
            h.addWidget(text_lbl, 1)
            h.addWidget(when_lbl)
            layout.addWidget(row)
        check_qss = checkbox_qss("QCheckBox", font_px=13)
        for t in todos[:3]:
            chk = QCheckBox(t["text"][:36].replace("&", "&&"))
            chk.setToolTip(t["text"])
            chk.setStyleSheet(check_qss)
            chk.toggled.connect(lambda on, tid=t["id"]: self._complete_todo(tid, on))
            layout.addWidget(chk)
        more = len(todos) - 3
        if more > 0:
            lbl = QLabel(f"+{more} more to-do{'s' if more != 1 else ''}")
            lbl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
            layout.addWidget(lbl)
        if not reminders and not todos:
            lbl = QLabel("Nothing due. Add something below.")
            lbl.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
            layout.addWidget(lbl)

    def _complete_todo(self, item_id: str, done: bool):
        try:
            from productivity.tasks import task_store
            task_store.set_done(item_id, done)
            if done:
                self.show_status_toast("Done ✓")
        except Exception:
            pass

    def _on_today_quick_add(self):
        text = self.today_quick_add.text().strip()
        if not text:
            return
        try:
            from productivity.tasks import describe_from_now, parse_quick_add, task_store
            parsed = parse_quick_add(text)
            if parsed and parsed[0] > datetime.now():
                when, label = parsed
                task_store.add_reminder(label, when)
                self.show_status_toast(f"Reminder set: {label}, {describe_from_now(when.isoformat())}")
            else:
                task_store.add_todo(text)
                self.show_status_toast("Added to your to-do list")
            self.today_quick_add.clear()
        except Exception as exc:
            logger.debug("Quick add failed: %s", exc)

    def set_today_event(self, text: str):
        """The next calendar event, or "" when there is none (or the calendar is off)."""
        lbl = getattr(self, "today_event_lbl", None)
        if lbl is not None:
            lbl.setText(f"📅 {text}" if text else "")
            lbl.setVisible(bool(text))

    # Banners -------------------------------------------------------------------
    def show_reminder(self, item: Dict):
        self._reminder_id = str(item.get("id", ""))
        self.reminder_lbl.setText(f"Reminder: {item.get('text', '')}")
        self.reminder_bar.show()

    def _on_reminder_button(self, action: str):
        self.reminder_bar.hide()
        if self._reminder_id:
            self.productivity_command.emit(action, self._reminder_id)

    def show_confirm_prompt(self, question: str):
        if not question:
            self.hide_confirm_prompt()
            return
        self.confirm_lbl.setText(question)
        self.confirm_bar.show()

    def hide_confirm_prompt(self):
        if hasattr(self, "confirm_bar"):
            self.confirm_bar.hide()

    def _on_confirm_button(self, action: str):
        self.confirm_bar.hide()
        self.productivity_command.emit(action, "")

    def set_meeting_state(self, state: str, message: str = ""):
        """'recording' / 'status' while a meeting records, 'done' (message = note path) when saved."""
        btn = getattr(self, "sidebar_meeting_btn", None)
        recording = state in ("recording", "status")
        if btn is not None:
            btn.setVisible(recording)
            if not hasattr(self, "_meeting_timer"):
                self._meeting_timer = QTimer(self)
                self._meeting_timer.setInterval(1000)
                self._meeting_timer.timeout.connect(self._tick_meeting)
            if recording:
                self._meeting_started = getattr(self, "_meeting_started", 0.0) or time.monotonic()
                self._meeting_timer.start()
                self._tick_meeting()
            else:
                self._meeting_started = 0.0
                self._meeting_timer.stop()
        page = self._built_pages.get("notes") if hasattr(self, "_built_pages") else None
        if page is not None and hasattr(page, "set_meeting_state"):
            page.set_meeting_state(state, message)
        if state == "done" and message:
            self.show_page_toast(f"Meeting notes saved: {os.path.basename(message)}", 5000)

    def _tick_meeting(self):
        secs = int(time.monotonic() - (getattr(self, "_meeting_started", 0.0) or time.monotonic()))
        self.sidebar_meeting_btn.setText(f"● Recording {secs // 60:02d}:{secs % 60:02d}")

    def show_dictation_state(self, state: str, message: str = ""):
        """Voice typing: 'listening', 'typing', 'done', 'error'."""
        if message:
            self.show_status_toast(message)

    def _register_shortcuts(self):
        self.shortcut_new_topic = QShortcut(QKeySequence("Ctrl+N"), self)
        self.shortcut_new_topic.activated.connect(self._on_new_topic_clicked)

        self.shortcut_history = QShortcut(QKeySequence("Ctrl+H"), self)
        self.shortcut_history.activated.connect(self.open_history_requested.emit)

        self.shortcut_settings = QShortcut(QKeySequence("Ctrl+,"), self)
        self.shortcut_settings.activated.connect(self.open_settings_requested.emit)

        self.shortcut_replay = QShortcut(QKeySequence("Ctrl+R"), self)
        self.shortcut_replay.activated.connect(self._on_replay_clicked)

        self.shortcut_focus_input = QShortcut(QKeySequence("Ctrl+T"), self)
        self.shortcut_focus_input.activated.connect(self.text_input.setFocus)

        self.shortcut_explain_selection = QShortcut(QKeySequence("Ctrl+Shift+S"), self)
        self.shortcut_explain_selection.activated.connect(lambda: self._on_quick_chip_clicked("Explain my selection"))

        self.shortcut_esc = QShortcut(QKeySequence("Esc"), self)
        self.shortcut_esc.activated.connect(self.emergency_stop_requested.emit)

    # ------------------------------------------------------------------
    # Dashboard Quick Actions & Sync Helpers
    # ------------------------------------------------------------------
    def _run_tool_prompt(self, prompt: str):
        self._switch_dashboard_page(0)
        self._on_quick_chip_clicked(prompt)

    def _exec_direct_action(self, action_key: str):
        try:
            from ai.system_actions import action_dispatcher
            ok, msg = action_dispatcher.system_control(action_key)
            if msg:
                self.show_action_toast(msg)
        except Exception as exc:
            logger.debug("Direct tool action skipped: %s", exc)

    def _save_quick_setting(self, key: str, value):
        try:
            settings_manager.set(key, value, auto_save=True)
        except Exception:
            pass

    def _on_dash_wake_toggled(self, enabled: bool):
        self._save_quick_setting("ai.wake_word_enabled", bool(enabled))
        if enabled and settings_manager.get("privacy.strict_zero_listen_idle", False):
            self.show_status_toast("'Hey AURA' is paused: the mic closes between questions (Settings > Privacy)")

    def _on_dash_autostart_toggled(self, enabled: bool):
        try:
            from app.lifecycle import WindowsStartupManager
            ok = WindowsStartupManager.set_startup_enabled(bool(enabled), start_minimized=True)
        except Exception as exc:
            logger.warning("Could not change Windows startup: %s", exc)
            ok = False
        if not ok:
            # Put the switch back so it never claims something Windows won't do
            self.chk_dash_autostart.blockSignals(True)
            self.chk_dash_autostart.setChecked(not enabled)
            self.chk_dash_autostart.blockSignals(False)
            self.show_status_toast("Couldn't change Windows startup")
            return
        self._save_quick_setting("system.start_with_windows", bool(enabled))

    def _on_dash_piper_changed(self, _idx: int):
        vid = self.dash_piper_combo.currentData()
        if vid:
            # The app loads the new voice itself when Offline is in use
            self._save_quick_setting("ai.local_voice", vid)
            self._sync_voice_mode_visibility(settings_manager.get("ai.engine_mode", "cloud"))

    def _on_dash_interaction_changed(self, _idx: int):
        mode = self.dash_interaction_combo.currentData()
        if mode:
            self._save_quick_setting("interaction_mode", mode)
            self._update_shortcut_badge()

    # ------------------------------------------------------------------
    # Keep the dashboard's controls in step with Settings, the tray and the welcome
    # ------------------------------------------------------------------
    _SYNCED_TOGGLES = {
        "audio.chimes_enabled": ("chk_dash_chimes", True),
        "audio.noise_gate_enabled": ("chk_dash_noise_gate", True),
        "system.minimize_to_tray": ("chk_dash_bg_tray", True),
        "ai.wake_word_enabled": ("chk_dash_wake", False),
        "system.start_with_windows": ("chk_dash_autostart", False),
        "ai.offline_web_search": ("chk_dash_offline_web", False),
    }
    _SYNCED_COMBOS = {
        "interaction_mode": ("dash_interaction_combo", "push_to_talk"),
        "ai.local_llm_size": ("dash_llm_combo", "auto"),
        "ai.local_whisper_model": ("dash_whisper_combo", "base.en"),
        "ai.local_voice": ("dash_piper_combo", "en_US-amy-medium"),
    }

    def _setup_settings_sync(self):
        import weakref
        ref = weakref.ref(self)
        # Auto connection: runs at once on the UI thread, queued from any other thread
        self._setting_synced.connect(self._on_setting_synced)

        def _listener(key, value):
            win = ref()
            if win is None:
                settings_manager.remove_listener(_listener)
                return
            try:
                win._setting_synced.emit(key, value)
            except RuntimeError:
                settings_manager.remove_listener(_listener)  # window already destroyed

        self._settings_sync_listener = _listener
        settings_manager.add_listener(_listener)
        self.destroyed.connect(lambda *_: settings_manager.remove_listener(_listener))

    def _on_setting_synced(self, key: str, value):
        keys = (
            list(self._SYNCED_TOGGLES) + list(self._SYNCED_COMBOS)
            + ["ai.voice", "audio.playback_speed", "ai.engine_mode", "ai.answer_length"]
            if key == "*" else [key]
        )
        for k in keys:
            v = settings_manager.get(k) if key == "*" else value
            self._sync_one_setting(k, v)

    def _sync_one_setting(self, key: str, value):
        if key in self._SYNCED_TOGGLES:
            attr, default = self._SYNCED_TOGGLES[key]
            w = getattr(self, attr, None)
            if w is not None:
                w.blockSignals(True)
                w.setChecked(bool(default if value is None else value))
                w.blockSignals(False)
        elif key in self._SYNCED_COMBOS:
            attr, default = self._SYNCED_COMBOS[key]
            w = getattr(self, attr, None)
            if key == "interaction_mode" and value == "toggle":
                value = "toggle_to_talk"
            if w is not None:
                idx = w.findData(value if value is not None else default)
                if idx >= 0 and idx != w.currentIndex():
                    w.blockSignals(True)
                    w.setCurrentIndex(idx)
                    w.blockSignals(False)
            if key == "interaction_mode":
                self._update_shortcut_badge()
            elif key == "ai.local_voice":
                self._sync_voice_mode_visibility(settings_manager.get("ai.engine_mode", "cloud"))
        elif key == "ai.voice" and hasattr(self, "combo_voice"):
            self.refresh_voice_selection()
        elif key == "audio.playback_speed":
            try:
                spd = float(value)
            except (TypeError, ValueError):
                return
            for k, btn in getattr(self, "_speed_btns", {}).items():
                btn.blockSignals(True)
                btn.setChecked(abs(k - spd) < 0.08)
                btn.blockSignals(False)
        elif key == "ai.engine_mode":
            self.refresh_engine_mode_ui()
            self._sync_length_buttons()
        elif key in ("ai.answer_length", "ai.short_answer_strict"):
            self._sync_length_buttons()

    def _set_playback_speed(self, spd: float):
        self._save_quick_setting("audio.playback_speed", float(spd))
        for k, btn in self._speed_btns.items():
            btn.setChecked(abs(k - spd) < 0.08)
        try:
            if hasattr(self.controller, "audio_player") and hasattr(self.controller.audio_player, "set_playback_speed"):
                self.controller.audio_player.set_playback_speed(float(spd))
        except Exception:
            pass

    def _on_dash_chimes_toggled(self, enabled: bool):
        self._save_quick_setting("audio.chimes_enabled", bool(enabled))
        try:
            if hasattr(self.controller, "chime_player") and hasattr(self.controller.chime_player, "set_enabled"):
                self.controller.chime_player.set_enabled(bool(enabled))
        except Exception:
            pass

    def _on_dash_noise_gate_toggled(self, enabled: bool):
        self._save_quick_setting("audio.noise_gate_enabled", bool(enabled))
        try:
            if hasattr(self.controller, "microphone"):
                self.controller.microphone.noise_gate_enabled = bool(enabled)
        except Exception:
            pass

    def _on_bg_tray_toggled(self, enabled: bool):
        self._save_quick_setting("system.minimize_to_tray", bool(enabled))

    def _open_model_manager_direct(self):
        try:
            from ui.model_manager_dialog import ModelManagerDialog
            dlg = ModelManagerDialog(self)
            dlg.exec()
        except Exception:
            self.open_settings_requested.emit()

    def _open_macro_editor_direct(self):
        try:
            from ui.model_manager_dialog import MacroEditorDialog
            dlg = MacroEditorDialog(self)
            dlg.exec()
            self._populate_embedded_macros()
        except Exception:
            self.open_settings_requested.emit()

    def _populate_embedded_macros(self):
        if not hasattr(self, "_macro_grid_layout"):
            return
        while self._macro_grid_layout.count():
            item = self._macro_grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        try:
            from ai.macros import macro_manager
            macros = macro_manager.list_macros()
        except Exception:
            macros = []
        if not macros:
            empty = QLabel("No custom macros yet. Click 'Edit Macros' to add multi-step routines.")
            empty.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_MUTED}; border: none; background: transparent;")
            self._macro_grid_layout.addWidget(empty, 0, 0)
            return
        for idx, m in enumerate(macros):
            name = m.get("name", "Macro")
            btn = QPushButton(f"⚡ {name}".replace("&", "&&"))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(f"QPushButton {{ background: {COLOR_ACCENT_SOFT_BG}; color: #CCFBF1; font-size: 13px; font-weight: 500; "
                              f"padding: 10px 14px; border-radius: 12px; border: 1px solid rgba(94, 234, 212, 0.28); text-align: left; }} "
                              f"QPushButton:hover {{ background: {COLOR_ACCENT_SOFT_BG_HOVER}; border-color: rgba(94, 234, 212, 0.60); color: #FFFFFF; }}")
            btn.clicked.connect(lambda _c=False, mn=name: self._run_macro_name(mn))
            self._macro_grid_layout.addWidget(btn, idx // 3, idx % 3)

    def _run_macro_name(self, macro_name: str):
        try:
            from ai.macros import macro_manager
            from ai.system_actions import action_dispatcher
            ok, msg = macro_manager.run_macro_by_name(macro_name, action_dispatcher)
            if msg:
                self.show_action_toast(msg)
        except Exception:
            pass

    def _refresh_recent_conversations(self):
        if not hasattr(self, "_recent_list_layout"):
            return
        while self._recent_list_layout.count():
            item = self._recent_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        try:
            from history.history_manager import history_manager
            entries = history_manager.get_entries() or []
        except Exception:
            entries = []

        if hasattr(self, "insight_turns_lbl"):
            self.insight_turns_lbl.setText(str(len(entries)))
        if hasattr(self, "spark_turns"):
            self.spark_turns.set_values(_turns_per_day(entries, days=7))

        recent = list(reversed(entries[-3:]))
        if not recent:
            placeholder = QLabel("No recent conversations yet.")
            placeholder.setStyleSheet(f"font-size: 12px; color: {COLOR_TEXT_MUTED}; padding: 4px 0; border: none; background: transparent;")
            self._recent_list_layout.addWidget(placeholder)
            return

        for entry in recent:
            q_txt = (entry.get("question") or "Voice query").strip()
            ts_raw = str(entry.get("timestamp") or "").strip()
            m_time = re.search(r"(\d{2}:\d{2})(?::\d{2})?", ts_raw)
            t_short = m_time.group(1) if m_time else ""
            short_q = (q_txt[:22] + "…") if len(q_txt) > 23 else q_txt
            btn_label = f"{short_q} · {t_short}" if t_short else short_q
            btn = QPushButton(btn_label.replace("&", "&&"))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(f"Q: {q_txt}\nA: {entry.get('answer', '')[:160]}")
            btn.setIcon(vector_icon("chat", COLOR_TEXT_MUTED, 13))
            btn.setIconSize(QSize(13, 13))
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent; color: {COLOR_TEXT_BODY};
                    font-size: 13px; font-weight: 400; padding: 7px 8px;
                    border-radius: 8px; border: none; text-align: left;
                }}
                QPushButton:hover {{ background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_PRIMARY}; }}
            """)
            btn.clicked.connect(lambda _c=False, e=entry: self._load_history_entry_into_overview(e))
            self._recent_list_layout.addWidget(btn)

    def _populate_embedded_conversations(self):
        if not hasattr(self, "_conv_list_layout"):
            return
        while self._conv_list_layout.count():
            item = self._conv_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        try:
            from history.history_manager import history_manager
            entries = list(reversed(history_manager.get_entries() or []))
        except Exception:
            entries = []
        q_filter = (self.conv_search_input.text() or "").strip().lower() if hasattr(self, "conv_search_input") else ""
        shown = 0
        for entry in entries:
            q_txt = entry.get("question", "")
            a_txt = entry.get("answer", "")
            if q_filter and q_filter not in q_txt.lower() and q_filter not in a_txt.lower():
                continue
            # Your own words on a button: Qt would treat a single '&' as a shortcut marker and hide it
            card = QPushButton(f"Q: {q_txt[:85]}\nA: {a_txt[:115]}".replace("&", "&&"))
            card.setCursor(Qt.PointingHandCursor)
            card.setStyleSheet(f"""
                QPushButton {{
                    background-color: {COLOR_BG_CARD}; color: {COLOR_TEXT_BODY}; font-size: 13px; padding: 12px 16px;
                    border-radius: 12px; border: 1px solid {COLOR_BORDER_SUBTLE}; text-align: left;
                }}
                QPushButton:hover {{ background-color: {COLOR_BG_ELEVATED}; color: {COLOR_TEXT_PRIMARY}; border-color: rgba(94, 234, 212, 0.45); }}
            """)
            card.clicked.connect(lambda _c=False, e=entry: self._load_history_entry_into_overview(e))
            self._conv_list_layout.addWidget(card)
            shown += 1
            if shown >= 30:
                break
        if shown == 0:
            if q_filter:
                lbl = QLabel("No conversations match your search.")
            elif entries:
                lbl = QLabel("No conversations to show.")
            else:
                lbl = QLabel("No conversations yet. Hold your shortcut and ask something: it will show up here.")
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 13px; border: none; background: transparent;")
            self._conv_list_layout.addWidget(lbl)
        self._conv_list_layout.addStretch()

    def _load_history_entry_into_overview(self, entry: dict):
        q_txt = entry.get("question", "")
        a_txt = entry.get("answer", "")
        self._switch_dashboard_page(0)
        if q_txt:
            self.q_text_lbl.setText(q_txt)
        if a_txt:
            self._raw_answer_text = a_txt
            self._typewriter_full_text = a_txt
            self._finish_typewriter()

    # ------------------------------------------------------------------
    # Existing Public Methods & State Machine (100% Contract Preserved)
    # ------------------------------------------------------------------
    def toggle_zen_mode(self):
        """Collapse or restore sidebars and secondary cards for compact docked Zen Mode."""
        self._zen_mode = not self._zen_mode
        show_full = not self._zen_mode
        # The answer card and the status row stay: compact mode still shows what AURA said
        if hasattr(self, "sidebar_panel"):
            self.sidebar_panel.setVisible(show_full)
        if hasattr(self, "btn_zen"):
            self.btn_zen.setIcon(vector_icon("zen", COLOR_ACCENT if self._zen_mode else COLOR_ICON, 16))
            self.btn_zen.setToolTip("Leave compact mode" if self._zen_mode else "Compact mode: just the orb and the answer")
        self._sync_stop_button(getattr(self.controller, "current_state", AssistantState.IDLE))
        self._sync_answer_area()
        self._sync_top_bar()
        if self._zen_mode:
            self._switch_dashboard_page(0)
            self.setMinimumSize(460, 500)
            self.resize(540, 560)
        else:
            self.setMinimumSize(960, 620)
            self.resize(1180, 724)
        self._sync_right_rail()

    def _sync_status_pill(self):
        """The status pill speaks up only when it adds something: a short note, or a state the
        centred orb can't name (the slim header already says Listening, Thinking...)."""
        pill = getattr(self, "conn_pill", None)
        if pill is None:
            return
        state = getattr(self, "_last_ui_state", AssistantState.IDLE)
        toast = bool(getattr(self, "_action_toast_active", False))
        compact = bool(getattr(self, "_hero_compact", False))
        pill.setVisible(toast or (not compact and state != AssistantState.IDLE))

    def _sync_stop_button(self, state):
        """Stop shows by the mic only while there is something to stop: thinking or speaking."""
        if hasattr(self, "btn_stop"):
            self.btn_stop.setVisible(state in (AssistantState.PROCESSING, AssistantState.SPEAKING))

    _sync_compact_stop = _sync_stop_button  # older name

    def _on_hero_press(self):
        if self.controller.current_state == AssistantState.LISTENING:
            self.controller.on_key_up()
        elif self.controller.current_state in (AssistantState.IDLE, AssistantState.ERROR):
            self.controller.on_key_down()

    def _on_hero_release(self, hold_duration: float):
        if hold_duration >= 0.35 and self.controller.current_state == AssistantState.LISTENING:
            self.controller.on_key_up()

    def update_state(self, state: AssistantState, message: str = ""):
        actual_state = state() if callable(state) else state
        actual_message = message() if callable(message) else (str(message) if message else "")

        state_configs = {
            AssistantState.IDLE: ("✦", "Tap to speak", COLOR_ACCENT, "rgba(94, 234, 212, 0.08)", COLOR_TEXT_SECONDARY, COLOR_BORDER_PILL),
            AssistantState.LISTENING: ("🔴", "Listening...", COLOR_STATUS_LISTENING, "rgba(153, 246, 228, 0.12)", COLOR_STATUS_LISTENING, "rgba(153, 246, 228, 0.40)"),
            AssistantState.PROCESSING: ("✨", "Thinking...", COLOR_THINKING, "rgba(167, 139, 250, 0.12)", "#C4B5FD", "rgba(167, 139, 250, 0.40)"),
            AssistantState.SPEAKING: ("🔊", "Speaking...", COLOR_STATUS_SPEAKING, "rgba(45, 212, 191, 0.12)", COLOR_ACCENT, "rgba(45, 212, 191, 0.42)"),
            AssistantState.RECONNECTING: ("🔄", "Connecting...", COLOR_WARM, "rgba(251, 191, 119, 0.10)", COLOR_WARM, "rgba(251, 191, 119, 0.40)"),
            AssistantState.ERROR: ("⚠️", "Attention Required", COLOR_STATUS_ERROR, "rgba(248, 113, 113, 0.10)", "#FCA5A5", "rgba(248, 113, 113, 0.42)"),
        }
        icon, title, hero_color, pill_bg, pill_fg, pill_border = state_configs.get(
            actual_state, ("✦", "Tap to speak", COLOR_ACCENT, "rgba(94, 234, 212, 0.08)", COLOR_TEXT_SECONDARY, COLOR_BORDER_PILL)
        )

        is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
        display_title = actual_message if actual_message and actual_state != AssistantState.IDLE else title
        if is_local and actual_state == AssistantState.IDLE:
            display_title = "Tap to speak (Offline)"

        self.state_icon_lbl.setText(icon)
        self.state_title_lbl.setText(display_title)
        self.state_title_lbl.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {hero_color}; border: none; background: transparent;")

        if hasattr(self, "hero_glow"):
            glow_map = {
                AssistantState.IDLE: QColor(94, 234, 212, 55),
                AssistantState.LISTENING: QColor(153, 246, 228, 110),
                AssistantState.PROCESSING: QColor(167, 139, 250, 110),
                AssistantState.SPEAKING: QColor(45, 212, 191, 115),
                AssistantState.ERROR: QColor(248, 113, 113, 110),
            }
            self.hero_glow.setColor(glow_map.get(actual_state, QColor(94, 234, 212, 55)))

        self.voice_orb.set_state(actual_state)
        listening = actual_state == AssistantState.LISTENING
        self.mic_icon.setVisible(listening)  # the live level only means something while listening
        self.mic_vu_bar.setVisible(listening)

        pill_label = "Ready" if actual_state == AssistantState.IDLE else title
        conn_text = f"● {pill_label}"
        self._sync_stop_button(actual_state)

        if not getattr(self, "_action_toast_active", False):
            self.conn_pill.setText(conn_text)
            self.conn_pill.setStyleSheet(f"""
                background-color: {pill_bg}; color: {pill_fg}; font-size: 12px; font-weight: 600;
                padding: 4px 12px; border-radius: 13px; border: 1px solid {pill_border};
            """)

        # A new question starts: the last answer's "where it came from" badge no longer applies
        previous_state = getattr(self, "_last_ui_state", None)
        if actual_state == AssistantState.LISTENING or (
            actual_state == AssistantState.PROCESSING and previous_state != AssistantState.PROCESSING
        ):
            self._clear_answer_source()
        self._last_ui_state = actual_state
        self._sync_status_pill()

        if actual_state == AssistantState.LISTENING and self._answer_empty:
            pass  # a fresh question: keep the big orb in the middle while it listens
        elif actual_state in (AssistantState.LISTENING, AssistantState.PROCESSING):
            self._set_answer_empty(False)
        elif (
            actual_state == AssistantState.IDLE and not self._answer_empty
            and not self._session_turns and not self._has_question and not self._has_real_answer()
        ):
            self._show_empty_answer()  # listened but nothing was asked: back to the suggestions
        elif actual_state == AssistantState.IDLE and self._answer_empty and self.a_text_lbl.text() == "...":
            self._show_empty_answer()  # clear the listening placeholder

        if actual_state == AssistantState.LISTENING:
            self._raw_answer_text_was_streamed = False
            self.shortcut_hint_lbl.setText("Tap or release key to send")
            self.q_text_lbl.setText("Listening...")
            self.q_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_SECONDARY}; font-style: italic; padding-top: 2px; border: none; background: transparent;")
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText("...")
            self.a_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_MUTED}; background: transparent;")
        elif actual_state == AssistantState.PROCESSING:
            self._raw_answer_text_was_streamed = False
            self.mic_vu_bar.setValue(-60)
            self._update_shortcut_badge()
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText("Thinking on-device..." if is_local else "Thinking...")
            self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {COLOR_THINKING}; background: transparent;")
            self._start_thinking_indicator(is_local)
        elif actual_state == AssistantState.SPEAKING:
            self._stop_thinking_indicator()
            self.mic_vu_bar.setValue(-60)
            self._update_shortcut_badge()
        else:
            self._stop_thinking_indicator()
            self.mic_vu_bar.setValue(-60)
            self._update_shortcut_badge()

        if hasattr(self, "taskbar"):
            badge_colors = {
                AssistantState.LISTENING: ("#99F6E4", "Listening"),
                AssistantState.PROCESSING: ("#A78BFA", "Thinking"),
                AssistantState.SPEAKING: ("#2DD4BF", "Speaking"),
                AssistantState.ERROR: ("#F87171", "Attention Required"),
            }
            col, desc = badge_colors.get(actual_state, (None, ""))
            self.taskbar.set_badge_color(col, desc)
            if not (hasattr(self, "task_progress_frame") and not self.task_progress_frame.isHidden()):
                if actual_state == AssistantState.PROCESSING:
                    self.taskbar.set_progress(0, 100, self.taskbar.TBPF_INDETERMINATE)
                elif actual_state == AssistantState.ERROR:
                    self.taskbar.set_progress(100, 100, self.taskbar.TBPF_ERROR)
                else:
                    self.taskbar.clear_progress()

        if hasattr(self, "error_cta_row"):
            if actual_state == AssistantState.ERROR:
                self.btn_error_local.setVisible(not is_local)
                self.error_cta_row.show()
            else:
                self.error_cta_row.hide()
        self._sync_answer_area()

    def update_mic_level(self, dbfs: float, is_clipping: bool):
        self.voice_orb.set_mic_level(dbfs)
        if self.controller.current_state != AssistantState.LISTENING:
            self.mic_vu_bar.setValue(-60)
            return
        self.mic_vu_bar.setValue(max(-60, min(0, int(dbfs))))

    def set_question_text(self, text: str):
        if text:
            self._has_question = True
            self._set_answer_empty(False)
            if hasattr(self, "action_chip_lbl"):
                self.action_chip_lbl.hide()
                self.action_chip_lbl.setText("")
            if hasattr(self, "btn_undo_action"):
                self.btn_undo_action.hide()
            self.q_text_lbl.setText(text)
            self.q_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_PRIMARY}; font-style: normal; padding-top: 2px; line-height: 1.45; border: none; background: transparent;")
            if (
                self.controller.current_state in (AssistantState.LISTENING, AssistantState.PROCESSING)
                and not getattr(self, "_raw_answer_text_was_streamed", False)
            ):
                self._typewriter_timer.stop()
                self.a_text_lbl.setTextFormat(Qt.PlainText)
                self.a_text_lbl.setText("Thinking...")
                self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {COLOR_THINKING}; background: transparent;")
            self.q_text_lbl.adjustSize()
            self.q_card.adjustSize()
            self.q_card.updateGeometry()

    def _format_rich_text(self, text: str) -> str:
        code_blocks = []

        def _extract_fence(match):
            lang = html.escape((match.group(1) or "").strip())
            body = html.escape(match.group(2).strip("\r\n"))
            header = f'<div style="color:#8F96A3;font-size:12px;margin-bottom:4px;">{lang}</div>' if lang else ""
            rendered = (
                f'<div style="background-color:#0B0813;border:1px solid rgba(94,234,212,0.22);'
                f'border-radius:8px;padding:8px 10px;margin:6px 0;font-family:Consolas,monospace;'
                f'font-size:13px;color:#D5F5EE;white-space:pre-wrap;">{header}{body}</div>'
            )
            idx = len(code_blocks)
            code_blocks.append(rendered)
            return f"@@CODEBLOCK{idx}@@"

        stashed = re.sub(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```", _extract_fence, text)
        escaped = html.escape(stashed)
        escaped = re.sub(
            r'`([^`]+)`',
            f'<span style="background-color: #161922; color: {COLOR_ACCENT}; padding: 1px 6px; border-radius: 4px; font-family: Consolas, monospace; font-size: 13px; border: 1px solid rgba(94, 234, 212, 0.30);">\\1</span>',
            escaped
        )
        escaped = re.sub(
            r'\*\*([^*]+)\*\*',
            r'<strong style="color: #FFFFFF; font-weight: 600;">\1</strong>',
            escaped
        )
        escaped = escaped.replace("\n", "<br/>")
        for idx, block_html in enumerate(code_blocks):
            escaped = escaped.replace(f"@@CODEBLOCK{idx}@@", block_html)
        return escaped

    def set_answer_text(self, text: str):
        if not text:
            return
        self._raw_answer_text = text

        if text in PLACEHOLDER_ANSWERS or text.startswith("✦"):
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(text)
            if text == "Thinking...":
                self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {COLOR_THINKING}; background: transparent;")
                is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
                self._start_thinking_indicator(is_local)
            elif text.startswith("✦"):
                self._stop_thinking_indicator()
                self.a_text_lbl.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {COLOR_ACCENT}; background: transparent;")
            else:
                self._stop_thinking_indicator()
                self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 400; color: {COLOR_TEXT_SECONDARY}; background: transparent;")
            if hasattr(self, "a_scroll"):
                self.a_scroll.verticalScrollBar().setValue(0)
            return

        self._stop_thinking_indicator()
        self._set_answer_empty(False)
        if hasattr(self, "error_cta_row") and getattr(self.controller, "current_state", None) != AssistantState.ERROR:
            self.error_cta_row.hide()

        self._typewriter_timer.stop()
        self._typewriter_full_text = text
        self._typewriter_idx = 0
        self.a_text_lbl.setStyleSheet(f"font-size: 15px; font-weight: 400; color: {COLOR_TEXT_PRIMARY}; font-style: normal; line-height: 1.5; background: transparent;")

        if self.controller.current_state == AssistantState.PROCESSING:
            self.controller.on_answer_ready()

        if not self.isVisible() or len(text) <= 25 or "`" in text or "**" in text or self._raw_answer_text_was_streamed:
            self._raw_answer_text_was_streamed = False
            self._finish_typewriter()
        else:
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(text[:2])
            self._typewriter_timer.start(16)

    def _scroll_answer_to_bottom(self):
        if hasattr(self, "a_scroll"):
            sb = self.a_scroll.verticalScrollBar()
            sb.setValue(sb.maximum())

    def stream_answer_text(self, partial_text: str):
        if not partial_text:
            return
        self._stop_thinking_indicator()
        self._set_answer_empty(False)
        self._typewriter_timer.stop()
        self._raw_answer_text = partial_text
        self._typewriter_full_text = partial_text
        self._raw_answer_text_was_streamed = True
        self.a_text_lbl.setStyleSheet(f"font-size: 15px; font-weight: 400; color: {COLOR_TEXT_PRIMARY}; font-style: normal; line-height: 1.5; background: transparent;")
        if "`" in partial_text or "**" in partial_text:
            self.a_text_lbl.setTextFormat(Qt.RichText)
            self.a_text_lbl.setText(self._format_rich_text(partial_text))
        else:
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(partial_text)
        self.a_text_lbl.adjustSize()
        self._scroll_answer_to_bottom()

    def _on_text_voice_toggled(self, checked: bool):
        self.btn_text_voice_toggle.setIcon(
            vector_icon("volume" if checked else "volume_off", COLOR_ACCENT if checked else COLOR_ICON, 16)
        )

    def _on_text_query_submit(self):
        if not hasattr(self, "text_input"):
            return
        text = self.text_input.text().strip()
        if not text:
            return
        if hasattr(self.text_input, "record_history"):
            self.text_input.record_history(text)
        self.text_input.clear()
        speak = bool(self.btn_text_voice_toggle.isChecked()) if hasattr(self, "btn_text_voice_toggle") else False
        self.text_query_submitted.emit(text, speak)

    def _on_quick_chip_clicked(self, prompt_cmd: str):
        clean = (prompt_cmd or "").strip()
        if not clean:
            return
        speak = bool(self.btn_text_voice_toggle.isChecked()) if hasattr(self, "btn_text_voice_toggle") else False
        self.text_query_submitted.emit(clean, speak)

    def _on_error_switch_local(self):
        if hasattr(self, "error_cta_row"):
            self.error_cta_row.hide()
        self.set_engine_mode("local")
        self.engine_mode_changed.emit("local")

    def add_active_timer(self, timer_id: str, duration_sec: float, label: str):
        expire_ts = time.monotonic() + max(1.0, float(duration_sec))
        self._ui_timers[timer_id] = (expire_ts, (label or "Reminder").strip())
        self._on_timer_ui_tick()
        if hasattr(self, "_timer_ui_tick") and not self._timer_ui_tick.isActive():
            self._timer_ui_tick.start(1000)

    def remove_active_timer(self, timer_id: str):
        self._ui_timers.pop(timer_id, None)
        self._on_timer_ui_tick()

    def _on_timer_ui_tick(self):
        if not hasattr(self, "timer_badge_frame"):
            return
        if not self._ui_timers:
            self.timer_badge_frame.hide()
            if hasattr(self, "_timer_ui_tick") and self._timer_ui_tick.isActive():
                self._timer_ui_tick.stop()
            return
        now = time.monotonic()
        for tid in [t for t, (exp, _) in self._ui_timers.items() if exp <= now]:
            self._ui_timers.pop(tid, None)
        if not self._ui_timers:
            self.timer_badge_frame.hide()
            if hasattr(self, "_timer_ui_tick") and self._timer_ui_tick.isActive():
                self._timer_ui_tick.stop()
            return
        next_tid, (exp, lbl) = min(self._ui_timers.items(), key=lambda kv: kv[1][0])
        rem = max(0, int(round(exp - now)))
        hrs, rem_s = divmod(rem, 3600)
        mins, secs = divmod(rem_s, 60)
        clock_str = f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs > 0 else f"{mins:02d}:{secs:02d}"
        extra = f" (+{len(self._ui_timers) - 1})" if len(self._ui_timers) > 1 else ""
        self.timer_countdown_lbl.setText(f"⏱ {clock_str} · {lbl}{extra}")
        self.btn_cancel_timer.setProperty("timer_id", next_tid)
        self.timer_badge_frame.show()

    def _on_cancel_timer_clicked(self):
        tid = self.btn_cancel_timer.property("timer_id") or ""
        if tid:
            self.remove_active_timer(str(tid))
            self.timer_cancel_requested.emit(str(tid))

    def _on_typewriter_tick(self):
        self._typewriter_idx += 2
        if self._typewriter_idx >= len(self._typewriter_full_text):
            self._finish_typewriter()
        else:
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(self._typewriter_full_text[:self._typewriter_idx])

    def _update_turn_nav(self):
        total = len(self._session_turns)
        show_nav = total > 1
        for w in (self.btn_prev_turn, self.turn_nav_lbl, self.btn_next_turn):
            w.setVisible(show_nav)
        if show_nav:
            self.turn_nav_lbl.setText(f"{self._current_turn_idx + 1}/{total}")
            self.btn_prev_turn.setEnabled(self._current_turn_idx > 0)
            self.btn_next_turn.setEnabled(self._current_turn_idx < total - 1)

    def _step_session_turn(self, delta: int):
        if not self._session_turns:
            return
        new_idx = max(0, min(len(self._session_turns) - 1, self._current_turn_idx + delta))
        if new_idx == self._current_turn_idx:
            return
        self._current_turn_idx = new_idx
        q, a, act_chip = self._session_turns[new_idx]
        self.q_text_lbl.setText(q)
        self._raw_answer_text = a
        self._typewriter_full_text = a
        if "`" in a or "**" in a or "```" in a:
            self.a_text_lbl.setTextFormat(Qt.RichText)
            self.a_text_lbl.setText(self._format_rich_text(a))
        else:
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(a)
        if hasattr(self, "action_chip_lbl"):
            if act_chip:
                self.action_chip_lbl.setText(f"⚡ Executed: {act_chip}")
                self.action_chip_lbl.show()
            else:
                self.action_chip_lbl.hide()
        self._update_turn_nav()

    def _finish_typewriter(self):
        self._typewriter_timer.stop()
        if "`" in self._typewriter_full_text or "**" in self._typewriter_full_text or "```" in self._typewriter_full_text:
            self.a_text_lbl.setTextFormat(Qt.RichText)
            self.a_text_lbl.setText(self._format_rich_text(self._typewriter_full_text))
        else:
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(self._typewriter_full_text)

        q_now = self.q_text_lbl.text().strip()
        a_now = (self._typewriter_full_text or "").strip()
        if a_now and a_now not in PLACEHOLDER_ANSWERS and not a_now.startswith("✦"):
            act_txt = self.action_chip_lbl.text().replace("⚡ Executed: ", "") if (hasattr(self, "action_chip_lbl") and not self.action_chip_lbl.isHidden()) else ""
            if not self._session_turns or self._session_turns[-1][0] != q_now or self._session_turns[-1][1] != a_now:
                self._session_turns.append((q_now, a_now, act_txt))
                if len(self._session_turns) > 20:
                    self._session_turns = self._session_turns[-20:]
            self._current_turn_idx = len(self._session_turns) - 1
            self._update_turn_nav()
            self.btn_replay_answer.setEnabled(True)
            QTimer.singleShot(120, self._refresh_recent_conversations)

        self.a_text_lbl.adjustSize()
        self._scroll_answer_to_bottom()

    def _on_replay_clicked(self):
        # The click replays here; replay_answer_requested is only a notification, so listeners
        # must not start a second replay.
        if hasattr(self.controller, "replay_last_response"):
            if self.controller.replay_last_response():
                self.btn_replay_answer.setText(" Playing...")
                QTimer.singleShot(2200, lambda: self.btn_replay_answer.setText(" Replay"))
            elif not settings_manager.get("privacy.retain_audio", True):
                self.show_status_toast("Replay is off: turn on 'Keep the last spoken answer' in Settings > Privacy")
        self.replay_answer_requested.emit()

    def _on_new_topic_clicked(self):
        self.new_topic_requested.emit()

    def reset_for_new_topic(self):
        self._typewriter_timer.stop()
        self._session_turns.clear()
        self._current_turn_idx = -1
        self._update_turn_nav()
        if hasattr(self, "action_chip_lbl"):
            self.action_chip_lbl.hide()
            self.action_chip_lbl.setText("")
        if hasattr(self, "btn_undo_action"):
            self.btn_undo_action.hide()
        self.btn_replay_answer.setEnabled(False)
        self.btn_replay_answer.setText(" Replay")
        self._raw_answer_text = ""
        self._show_empty_answer(NEW_TOPIC_HINT)
        self._refresh_recent_conversations()

    def _copy_answer_to_clipboard(self):
        text = (self._raw_answer_text or self.a_text_lbl.text()).strip()
        if text and text not in PLACEHOLDER_ANSWERS and not text.startswith("✦"):
            QApplication.clipboard().setText(text)
            self.btn_copy_answer.setText("✓ Copied")
            QTimer.singleShot(1500, lambda: self.btn_copy_answer.setText(" Copy"))

    def _paste_answer_to_selection(self):
        text = (self._raw_answer_text or self.a_text_lbl.text()).strip()
        if not text or text in PLACEHOLDER_ANSWERS or text.startswith("✦"):
            return
        try:
            from ai.system_actions import action_dispatcher
            if action_dispatcher.replace_selection_with_text(text):
                self.btn_paste_answer.setText("✓ Pasted")
                QTimer.singleShot(1500, lambda: self.btn_paste_answer.setText(" Paste"))
        except Exception:
            pass

    def _on_front_voice_changed(self, index: int):
        profile = self.combo_voice.itemData(index)
        if profile and isinstance(profile, dict):
            voice_name = profile.get("id") or profile.get("voice_name")
            self.voice_changed_requested.emit(voice_name)

    def refresh_voice_selection(self):
        from ai.prompt_config import DEFAULT_VOICE
        cur_voice = settings_manager.get("ai.voice", DEFAULT_VOICE)
        for i in range(self.combo_voice.count()):
            p_data = self.combo_voice.itemData(i)
            if p_data and isinstance(p_data, dict) and cur_voice in (p_data.get("id"), p_data.get("voice_name")):
                self.combo_voice.blockSignals(True)
                self.combo_voice.setCurrentIndex(i)
                self.combo_voice.blockSignals(False)
                break

    def _on_engine_switch_toggled(self, mode: str):
        self._sync_voice_mode_visibility(mode)
        self.engine_mode_changed.emit(mode)

    def _sync_voice_mode_visibility(self, mode: str):
        is_local = (mode == "local")
        is_hybrid = (mode == "hybrid")
        if hasattr(self, "local_voice_pill"):
            try:
                from ai.local_engine import get_local_piper_voice_info
                vid = settings_manager.get("ai.local_voice", "en_US-amy-medium")
                short_name = get_local_piper_voice_info(vid).get("label", "Amy").split("(")[0].strip()
                self.local_voice_pill.setText(f"🎙️ {short_name} · Piper (Offline)")
            except Exception:
                self.local_voice_pill.setText("🎙️ Piper Neural (Offline)")
        if hasattr(self, "combo_voice") and hasattr(self, "local_voice_pill"):
            # Hybrid speaks with the voice of whichever side answered, so both are shown
            self.combo_voice.setVisible(not is_local)
            self.local_voice_pill.setVisible(is_local or is_hybrid)
        if hasattr(self, "sidebar_mode_lbl"):
            # Short enough for the sidebar card; the tooltip says what it means
            self.sidebar_mode_lbl.setText("Offline mode" if is_local else "Hybrid mode" if is_hybrid
                                          else "Cloud · Gemini")
            self.sidebar_mode_lbl.setToolTip(
                "Answers on this PC. Nothing leaves it." if is_local
                else "Private things stay on this PC; the rest can use Google Gemini." if is_hybrid
                else "Answers come from Google Gemini.")
        if hasattr(self, "engine_info_btn"):
            self.engine_info_btn.set_mode(mode)
        if not is_hybrid and hasattr(self, "answer_source_lbl"):
            self.answer_source_lbl.hide()

    _SOURCE_STYLES = {
        "offline": ("🔒 On this PC", "#5EEAD4", "rgba(94, 234, 212, 0.10)", "rgba(94, 234, 212, 0.32)"),
        "cloud": ("☁ Gemini", "#7DD3FC", "rgba(125, 211, 252, 0.10)", "rgba(125, 211, 252, 0.32)"),
        "offline_fallback": ("Answered offline", "#FBBF77", "rgba(251, 191, 119, 0.10)", "rgba(251, 191, 119, 0.40)"),
    }
    _FALLBACK_REASONS = {
        "no_key": "No Gemini key is saved",
        "unreachable": "Couldn't reach Gemini (check the internet)",
        "slow": "Gemini didn't reply within a few seconds",
        "error": "The Gemini connection failed",
        "not_sent": "The question couldn't be sent to Gemini",
    }

    @Slot(str, str)
    def set_answer_source(self, source: str, detail: str = ""):
        """Hybrid: show where the current answer came from."""
        if not hasattr(self, "answer_source_lbl"):
            return
        style = self._SOURCE_STYLES.get(source)
        if style is None:
            self.answer_source_lbl.hide()
            return
        text, color, bg, border = style
        self.answer_source_lbl.setText(text)
        self.answer_source_lbl.setStyleSheet(
            f"background-color: {bg}; color: {color}; font-size: 12px; font-weight: 600; "
            f"padding: 2px 9px; border-radius: 10px; border: 1px solid {border};"
        )
        if source == "offline_fallback":
            why = self._FALLBACK_REASONS.get(detail, "The cloud wasn't available")
            tip = f"{why}, so this PC answered. The next question tries the cloud again."
        elif source == "offline":
            tip = "Hybrid kept this one on this PC (commands, screen, selection and files stay here)."
        else:
            tip = "Hybrid sent this question's text to Google Gemini."
        self.answer_source_lbl.setToolTip(tip)
        self.answer_source_lbl.setAccessibleName(f"{text}. {tip}")
        self.answer_source_lbl.show()
        if hasattr(self, "_a_header_w"):
            self._a_header_w.show()  # the badge sits in the answer's header row

    def _clear_answer_source(self):
        if hasattr(self, "answer_source_lbl"):
            self.answer_source_lbl.hide()

    def set_engine_mode(self, mode: str):
        if hasattr(self, "engine_switch"):
            self.engine_switch.set_mode(mode, emit_signal=False)
        self._sync_voice_mode_visibility(mode)

    def refresh_engine_mode_ui(self):
        mode = settings_manager.get("ai.engine_mode", "cloud")
        if hasattr(self, "engine_switch"):
            self.engine_switch.set_mode(mode, emit_signal=False)
        self._sync_voice_mode_visibility(mode)

    def _update_shortcut_badge(self):
        self.shortcut_hint_lbl.setText(talk_hint("the mic"))
        if hasattr(self, "sidebar_hotkey_lbl"):
            self.sidebar_hotkey_lbl.setText(f"Hotkey: {shortcut_display_name()}")

    def show_status_toast(self, text: str):
        """Show a short note in the status pill (not a success, and not tied to the current answer)."""
        if not text or not hasattr(self, "conn_pill"):
            return
        self._action_toast_active = True
        self._sync_status_pill()
        self.conn_pill.setText(text)
        self.conn_pill.setStyleSheet("""
            background-color: rgba(251, 191, 119, 0.10); color: #FBBF77; font-size: 12px; font-weight: 600;
            padding: 4px 12px; border-radius: 13px; border: 1px solid rgba(251, 191, 119, 0.42);
        """)

        def _restore():
            self._action_toast_active = False
            self.update_state(self.controller.current_state, getattr(self.controller, "status_message", ""))

        QTimer.singleShot(3500, _restore)

    def show_action_toast(self, action_text: str):
        if not action_text or not hasattr(self, "conn_pill"):
            return
        self._action_toast_active = True
        self._sync_status_pill()
        self.conn_pill.setText(f"⚡ {action_text}")
        self.conn_pill.setStyleSheet("""
            background-color: rgba(74, 222, 128, 0.10); color: #86EFAC; font-size: 12px; font-weight: 600;
            padding: 4px 12px; border-radius: 13px; border: 1px solid rgba(74, 222, 128, 0.40);
        """)
        if hasattr(self, "action_chip_lbl"):
            self.action_chip_lbl.setText(f"⚡ Executed: {action_text}")
            self.action_chip_lbl.show()
            if self._session_turns:
                q_last, a_last, _ = self._session_turns[-1]
                self._session_turns[-1] = (q_last, a_last, action_text)

        def _restore():
            self._action_toast_active = False
            self.update_state(self.controller.current_state, getattr(self.controller, "status_message", ""))

        QTimer.singleShot(2200, _restore)

    def _refresh_telemetry(self):
        metrics = perf_monitor.get_system_metrics()
        latest = perf_monitor.get_latest_timings()

        if latest and latest.keyup_to_first_audible_ms > 0 and hasattr(self, "insight_latency_lbl"):
            self.insight_latency_lbl.setText(f"{latest.keyup_to_first_audible_ms:.0f} ms")
        if hasattr(self, "spark_latency"):
            self.spark_latency.set_values(perf_monitor.get_recent_latencies(12))

        if hasattr(self, "insight_sys_lbl"):
            self.insight_sys_lbl.setText(f"CPU {metrics['cpu_percent']}% · RAM {metrics['ram_mb']} MB")

    def show_task_progress(self, percent: int, message: str = "", show_switch_cloud: bool = False):
        pct = max(0, min(100, int(percent)))
        self._task_hide_timer.stop()
        if hasattr(self, "task_progress_lbl") and message:
            self.task_progress_lbl.setText(message)
        if hasattr(self, "task_progress_pct"):
            self.task_progress_pct.setText(f"{pct}%")
        if hasattr(self, "task_progress_bar"):
            self.task_progress_bar.setValue(pct)
        if hasattr(self, "btn_task_switch_cloud"):
            self.btn_task_switch_cloud.setVisible(bool(show_switch_cloud) and pct < 100)
        if hasattr(self, "task_progress_frame"):
            self.task_progress_frame.show()
        if hasattr(self, "taskbar"):
            if pct >= 100:
                self.taskbar.clear_progress()
            else:
                self.taskbar.set_progress(pct, 100, self.taskbar.TBPF_NORMAL)
        if pct >= 100:
            self._task_hide_timer.start(950)

    def hide_task_progress(self):
        self._task_hide_timer.stop()
        if hasattr(self, "task_progress_frame"):
            self.task_progress_frame.hide()
        if hasattr(self, "taskbar"):
            self.taskbar.clear_progress()

    def _start_thinking_indicator(self, is_local: bool = False):
        self._thinking_start_ts = time.monotonic()
        self._thinking_phase = 15
        if hasattr(self, "thinking_status_lbl"):
            self.thinking_status_lbl.setText("Thinking locally... 0.0s" if is_local else "Thinking... 0.0s")
        if hasattr(self, "thinking_shimmer_bar"):
            self.thinking_shimmer_bar.setValue(15)
        if hasattr(self, "thinking_shimmer_wrap"):
            self.thinking_shimmer_wrap.show()
        if not self._thinking_timer.isActive():
            self._thinking_timer.start(100)

    def _stop_thinking_indicator(self):
        if hasattr(self, "_thinking_timer") and self._thinking_timer.isActive():
            self._thinking_timer.stop()
        if hasattr(self, "thinking_shimmer_wrap"):
            self.thinking_shimmer_wrap.hide()

    def _on_thinking_tick(self):
        elapsed = max(0.0, time.monotonic() - self._thinking_start_ts)
        is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
        prefix = "Thinking locally..." if is_local else "Thinking..."
        if hasattr(self, "thinking_status_lbl"):
            self.thinking_status_lbl.setText(f"{prefix} {elapsed:.1f}s")
        self._thinking_phase = (self._thinking_phase + 11) % 100
        if hasattr(self, "thinking_shimmer_bar"):
            self.thinking_shimmer_bar.setValue(max(12, self._thinking_phase))

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "telemetry_timer") and self.telemetry_timer.isActive():
            self.telemetry_timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_dwm_frame(self)
        if hasattr(self, "greeting_lbl"):
            self.greeting_lbl.set_options(_greeting_options())  # morning → afternoon while AURA sat in the tray
        if not event.spontaneous():
            try:
                if self._fade_anim is not None:
                    self._fade_anim.stop()
                self.setWindowOpacity(0.0)
                anim = QPropertyAnimation(self, b"windowOpacity", self)
                anim.setDuration(130)
                anim.setStartValue(0.0)
                anim.setEndValue(1.0)
                anim.setEasingCurve(QEasingCurve.OutCubic)
                anim.start()
                self._fade_anim = anim
            except Exception:
                self.setWindowOpacity(1.0)
        self._refresh_recent_conversations()
        self._refresh_today()
        if self.center_stack.currentIndex() == 0:
            QTimer.singleShot(0, self.refresh_context_chips)
        if hasattr(self, "telemetry_timer") and not self.telemetry_timer.isActive():
            self._refresh_telemetry()
            self.telemetry_timer.start(1000)

    def hide_with_fade(self):
        try:
            if not self.isVisible():
                return
            if self._fade_anim is not None:
                self._fade_anim.stop()
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(110)
            anim.setStartValue(self.windowOpacity())
            anim.setEndValue(0.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            def _finish_hide():
                self.hide()
                self.setWindowOpacity(1.0)
            anim.finished.connect(_finish_hide)
            anim.start()
            self._fade_anim = anim
        except Exception:
            self.hide()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.ActivationChange and self.isActiveWindow()
                and hasattr(self, "center_stack") and self.center_stack.currentIndex() == 0):
            QTimer.singleShot(0, self.refresh_context_chips)
        if event.type() == QEvent.WindowStateChange:
            if self.isMinimized() or self.isHidden():
                if hasattr(self, "telemetry_timer") and self.telemetry_timer.isActive():
                    self.telemetry_timer.stop()
            elif hasattr(self, "telemetry_timer") and not self.telemetry_timer.isActive() and self.isVisible():
                self._refresh_telemetry()
                self.telemetry_timer.start(1000)

    def closeEvent(self, event: QCloseEvent):
        if settings_manager.get("system.minimize_to_tray", True):
            event.ignore()
            self.hide_with_fade()
            self.minimized_to_tray_signal.emit()
        else:
            event.accept()
