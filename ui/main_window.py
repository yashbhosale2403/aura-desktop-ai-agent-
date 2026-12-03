"""
Main Application Window for AURA (Voice Intelligence Dashboard).
Widescreen 3-Column Dark Glass Architecture:
- Left Navigation Sidebar: Overview, Conversations, Tools & Macros, Voices & Models, Quick Settings, and Background Status Profile.
- Center Workspace: Dynamic greeting, glowing cyan-violet waveform voice orb HeroCard, live Q&A transcript cards, command bar, and 5 suggestion/quick-tool cards (plus embedded subpages).
- Right Contextual Rail: Recent Conversations, always-accessible Quick Settings & Desktop Tools, and live Insights telemetry sparklines.
"""

import os
import re
import time
import html
import logging
from datetime import datetime
from typing import Callable, Optional, List, Dict

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QFrame, QProgressBar, QGraphicsDropShadowEffect,
    QSizePolicy, QApplication, QComboBox, QLineEdit, QScrollArea,
    QStackedWidget, QCheckBox, QButtonGroup
)
from PySide6.QtCore import Qt, QTimer, Signal, QEvent, QPropertyAnimation, QEasingCurve, QPointF
from PySide6.QtGui import (
    QColor, QCloseEvent, QShortcut, QKeySequence, QPainter, QPen,
    QBrush, QLinearGradient, QPainterPath
)

from controllers.push_to_talk import PushToTalkController, AssistantState
from settings.settings_manager import settings_manager
from diagnostics.performance_monitor import perf_monitor
from ui.voice_orb_widget import VoiceOrbWidget
from ui.segmented_switch import SegmentedEngineSwitch
from ui.ui_kit import apply_dark_dwm_frame, vector_icon, ensure_chevron_png, WindowsTaskbarController, ToggleSwitch
from ui.theme import (
    COLOR_BG_ROOT, COLOR_BG_CANVAS, COLOR_BG_CARD, COLOR_BG_CARD_RGBA, COLOR_BG_CARD_HOVER,
    COLOR_BG_INPUT, COLOR_BG_SIDEBAR, COLOR_BORDER_SUBTLE, COLOR_BORDER_MEDIUM, COLOR_BORDER_ACTIVE,
    COLOR_AURA_CYAN, COLOR_AURA_BLUE, COLOR_AURA_VIOLET, COLOR_AURA_INDIGO,
    COLOR_AURA_LAVENDER, COLOR_AURA_MAGENTA, COLOR_AURA_PEACH, COLOR_AURA_CORAL,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED, COLOR_STATUS_ERROR,
    FONT_FAMILY_PRIMARY, FONT_FAMILY_MONO
)

logger = logging.getLogger("AURA.MainWindow")


def _time_greeting() -> str:
    hour = datetime.now().hour
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def _resolve_user_first_name() -> str:
    try:
        user = os.getenv("USERNAME") or os.getenv("USER") or "Yash"
        clean = user.strip().split()[0].split(".")[0]
        return clean.capitalize() if clean else "Yash"
    except Exception:
        return "Yash"


class SparklineWidget(QWidget):
    """Minimalist glowing cyan-to-violet sparkline chart for the Insights card."""

    def __init__(self, values: Optional[List[float]] = None, parent=None):
        super().__init__(parent)
        self._values: List[float] = list(values or [0.42, 0.56, 0.49, 0.72, 0.64, 0.88, 0.76, 0.94])
        self.setFixedHeight(28)
        self.setMinimumWidth(68)

    def push_value(self, val: float):
        self._values.append(max(0.05, float(val)))
        if len(self._values) > 12:
            self._values = self._values[-12:]
        self.update()

    def paintEvent(self, event):
        if len(self._values) < 2:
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
        fill_grad.setColorAt(0.0, QColor(34, 211, 238, 65))
        fill_grad.setColorAt(1.0, QColor(108, 56, 247, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(fill_grad))
        painter.drawPath(area_path)

        stroke_grad = QLinearGradient(0, 0, float(self.width()), 0)
        stroke_grad.setColorAt(0.0, QColor(34, 211, 238))
        stroke_grad.setColorAt(0.55, QColor(99, 102, 241))
        stroke_grad.setColorAt(1.0, QColor(232, 96, 172))
        painter.setPen(QPen(QBrush(stroke_grad), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(line_path)
        painter.end()


class ClickableHeroCard(QFrame):
    """Clickable and holdable hero card to trigger voice listening directly from UI."""

    def __init__(self, on_press: Optional[Callable[[], None]] = None, on_release: Optional[Callable[[float], None]] = None, parent=None):
        super().__init__(parent)
        self._on_press = on_press
        self._on_release = on_release
        self._press_time = 0.0
        self.setCursor(Qt.PointingHandCursor)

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

    def __init__(self, controller: PushToTalkController, parent=None):
        super().__init__(parent)
        self.controller = controller

        self.setWindowTitle("AURA - Voice Intelligence")
        from ui.app_icon import get_app_icon
        self.setWindowIcon(get_app_icon())
        self.resize(1180, 724)
        self.setMinimumSize(960, 620)

        self._telemetry_expanded = False
        self._zen_mode = False
        self._session_turns = []
        self._current_turn_idx = -1
        self._raw_answer_text = ""
        self._raw_answer_text_was_streamed = False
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
            QMainWindow {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #060812, stop:0.55 #0A0E1E, stop:1 #0D0B1C);
                color: {COLOR_TEXT_PRIMARY};
            }}
            QLabel {{
                color: {COLOR_TEXT_PRIMARY};
                font-family: {FONT_FAMILY_PRIMARY};
            }}
        """)

        self._init_ui()
        self._update_shortcut_badge()
        self.refresh_engine_mode_ui()
        self._refresh_recent_conversations()
        self.update_state(self.controller.current_state, self.controller.status_message)
        apply_dark_dwm_frame(self)

        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.timeout.connect(self._refresh_telemetry)
        self.telemetry_timer.start(1000)

    # ------------------------------------------------------------------
    # Shared Glass Styling Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _glass_card_qss(obj_name: str, radius: int = 16, border: str = "rgba(148, 163, 184, 0.14)", bg: str = "rgba(15, 20, 38, 0.84)") -> str:
        return f"""
            QFrame#{obj_name} {{
                background-color: {bg};
                border-radius: {radius}px;
                border: 1px solid {border};
                border-top: 1px solid rgba(255, 255, 255, 0.08);
            }}
        """

    @staticmethod
    def _combo_qss() -> str:
        chevron_path = ensure_chevron_png("#9D95B5")
        return f"""
            QComboBox {{
                background-color: #12172B;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 11px;
                font-weight: 600;
                padding: 5px 10px;
                border-radius: 9px;
                border: 1px solid rgba(148, 163, 184, 0.22);
            }}
            QComboBox:hover {{
                background-color: #19213C;
                color: #FFFFFF;
                border: 1px solid rgba(34, 211, 238, 0.45);
            }}
            QComboBox::drop-down {{ border: none; width: 20px; }}
            QComboBox::down-arrow {{ image: url({chevron_path}); width: 11px; height: 11px; margin-right: 4px; }}
            QComboBox QAbstractItemView {{
                background-color: #12172B;
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(139, 92, 246, 0.35);
                selection-background-color: {COLOR_AURA_VIOLET};
                selection-color: #FFFFFF;
                border-radius: 8px;
                padding: 4px;
                outline: none;
            }}
        """

    # ------------------------------------------------------------------
    # Top-level 3-Column Layout Construction
    # ------------------------------------------------------------------
    def _init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        root_hbox = QHBoxLayout(central_widget)
        root_hbox.setContentsMargins(0, 0, 0, 0)
        root_hbox.setSpacing(0)

        # 1. Left Navigation Sidebar
        self.sidebar_panel = self._build_left_sidebar()
        root_hbox.addWidget(self.sidebar_panel)

        # 2. Center Workspace Column
        center_container = QWidget()
        center_container.setStyleSheet("background: transparent;")
        center_vbox = QVBoxLayout(center_container)
        center_vbox.setContentsMargins(22, 18, 18, 16)
        center_vbox.setSpacing(12)

        center_vbox.addLayout(self._build_top_header())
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

        center_vbox.addWidget(self.center_stack, 1)
        root_hbox.addWidget(center_container, 1)

        # 3. Right Contextual Rail (Recent Conversations, Quick Controls/Tools, Insights)
        self.right_rail_panel = self._build_right_rail()
        root_hbox.addWidget(self.right_rail_panel)

        self._register_shortcuts()

    # ------------------------------------------------------------------
    # Left Navigation Sidebar
    # ------------------------------------------------------------------
    def _build_left_sidebar(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("LeftSidebar")
        panel.setFixedWidth(202)
        panel.setStyleSheet("""
            QFrame#LeftSidebar {
                background-color: rgba(8, 11, 22, 0.92);
                border-right: 1px solid rgba(148, 163, 184, 0.12);
            }
        """)
        vbox = QVBoxLayout(panel)
        vbox.setContentsMargins(14, 18, 14, 16)
        vbox.setSpacing(10)

        # Brand Header
        brand_row = QHBoxLayout()
        brand_row.setSpacing(9)
        logo_lbl = QLabel()
        logo_lbl.setPixmap(vector_icon("sparkles", COLOR_AURA_CYAN, 22).pixmap(22, 22))
        brand_row.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        app_title = QLabel("AURA")
        app_title.setStyleSheet("font-size: 18px; font-weight: 800; color: #FFFFFF; letter-spacing: 1.4px;")
        sub_title = QLabel("Voice Intelligence")
        sub_title.setStyleSheet(f"font-size: 10px; font-weight: 500; color: {COLOR_TEXT_SECONDARY};")
        title_col.addWidget(app_title)
        title_col.addWidget(sub_title)
        brand_row.addLayout(title_col)
        brand_row.addStretch()
        vbox.addLayout(brand_row)
        vbox.addSpacing(8)

        # Navigation Stack Buttons
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: List[QPushButton] = []

        nav_items = [
            (0, "Overview", "zen"),
            (1, "Conversations", "history"),
            (2, "Tools && Macros", "sparkles"),
            (3, "Voice && Models", "mic"),
            (4, "Quick Settings", "settings"),
        ]
        nav_qss = """
            QPushButton {
                background-color: transparent;
                color: #8E97B5;
                font-size: 12px;
                font-weight: 600;
                padding: 9px 12px;
                border-radius: 10px;
                border: 1px solid transparent;
                text-align: left;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.04);
                color: #E2E8F0;
            }
            QPushButton:checked {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(34, 211, 238, 0.16), stop:1 rgba(108, 56, 247, 0.18));
                color: #FFFFFF;
                border: 1px solid rgba(34, 211, 238, 0.34);
            }
        """
        for idx, label, ico_name in nav_items:
            btn = QPushButton(f"  {label}")
            btn.setIcon(vector_icon(ico_name, COLOR_AURA_CYAN if idx == 0 else "#94A3B8", 15))
            btn.setCheckable(True)
            btn.setChecked(idx == 0)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(nav_qss)
            btn.clicked.connect(lambda _c=False, page_idx=idx: self._switch_dashboard_page(page_idx))
            self._nav_group.addButton(btn, idx)
            self._nav_buttons.append(btn)
            vbox.addWidget(btn)

        vbox.addStretch()

        # Background Mode Live Indicator Card
        bg_pill = QFrame()
        bg_pill.setObjectName("BgStatusCard")
        bg_pill.setStyleSheet(self._glass_card_qss("BgStatusCard", radius=11, border="rgba(34, 211, 238, 0.22)", bg="rgba(16, 23, 44, 0.72)"))
        bg_lay = QHBoxLayout(bg_pill)
        bg_lay.setContentsMargins(10, 7, 10, 7)
        bg_lay.setSpacing(6)
        self.bg_daemon_lbl = QLabel("● Background Tray Active")
        self.bg_daemon_lbl.setToolTip("Closing window minimizes AURA to the Windows system tray cleanly")
        self.bg_daemon_lbl.setStyleSheet("color: #34D399; font-size: 10px; font-weight: 700; border: none; background: transparent;")
        bg_lay.addWidget(self.bg_daemon_lbl)
        vbox.addWidget(bg_pill)

        # Bottom Profile / Plan Card (matching bottom-left card in reference image)
        profile_card = QFrame()
        profile_card.setObjectName("SidebarProfileCard")
        profile_card.setStyleSheet(self._glass_card_qss("SidebarProfileCard", radius=13, border="rgba(148, 163, 184, 0.14)", bg="rgba(14, 19, 36, 0.90)"))
        p_lay = QVBoxLayout(profile_card)
        p_lay.setContentsMargins(10, 10, 10, 10)
        p_lay.setSpacing(6)

        user_row = QHBoxLayout()
        user_row.setSpacing(8)
        first_name = _resolve_user_first_name()
        avatar = QLabel(first_name[0].upper())
        avatar.setFixedSize(28, 28)
        avatar.setAlignment(Qt.AlignCenter)
        avatar.setStyleSheet("""
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #22D3EE, stop:1 #6C38F7);
            color: #FFFFFF; font-size: 12px; font-weight: 800; border-radius: 14px; border: none;
        """)
        user_row.addWidget(avatar)

        u_col = QVBoxLayout()
        u_col.setSpacing(0)
        u_name = QLabel(first_name)
        u_name.setStyleSheet("font-size: 12px; font-weight: 700; color: #F8FAFC; border: none; background: transparent;")
        self.sidebar_mode_lbl = QLabel("API Key · Gemini Live")
        self.sidebar_mode_lbl.setStyleSheet("font-size: 10px; color: #94A3B8; border: none; background: transparent;")
        u_col.addWidget(u_name)
        u_col.addWidget(self.sidebar_mode_lbl)
        user_row.addLayout(u_col)
        user_row.addStretch()
        p_lay.addLayout(user_row)

        self.sidebar_hotkey_lbl = QLabel("Hotkey: Num / · Ready")
        self.sidebar_hotkey_lbl.setStyleSheet("font-size: 10px; font-family: 'Consolas', monospace; color: #22D3EE; border: none; background: transparent;")
        p_lay.addWidget(self.sidebar_hotkey_lbl)

        vbox.addWidget(profile_card)
        return panel

    def _switch_dashboard_page(self, index: int):
        if hasattr(self, "center_stack") and 0 <= index < self.center_stack.count():
            self.center_stack.setCurrentIndex(index)
        for idx, btn in enumerate(getattr(self, "_nav_buttons", [])):
            ico_names = ("zen", "history", "sparkles", "mic", "settings")
            btn.setChecked(idx == index)
            btn.setIcon(vector_icon(ico_names[idx], COLOR_AURA_CYAN if idx == index else "#94A3B8", 15))
        if index == 1:
            self._populate_embedded_conversations()
        elif index == 2:
            self._populate_embedded_macros()

    # ------------------------------------------------------------------
    # Top Greeting & Action Bar
    # ------------------------------------------------------------------
    def _build_top_header(self) -> QHBoxLayout:
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(8)

        greet_col = QVBoxLayout()
        greet_col.setSpacing(2)

        self.greeting_lbl = QLabel(f"{_time_greeting()}, {_resolve_user_first_name()}.")
        self.greeting_lbl.setStyleSheet("font-size: 17px; font-weight: 700; color: #F8FAFC; letter-spacing: -0.2px;")
        greet_col.addWidget(self.greeting_lbl)

        sub_row = QHBoxLayout()
        sub_row.setContentsMargins(0, 0, 0, 0)
        sub_row.setSpacing(8)
        sub_lbl = QLabel("How can I help today?")
        sub_lbl.setStyleSheet("font-size: 11px; color: #8E97B5;")
        sub_row.addWidget(sub_lbl)

        self.conn_pill = QLabel("● Ready")
        self.conn_pill.setStyleSheet(f"""
            background-color: rgba(34, 211, 238, 0.14);
            color: {COLOR_AURA_CYAN};
            font-size: 10px;
            font-weight: 600;
            padding: 2px 9px;
            border-radius: 10px;
            border: 1px solid rgba(34, 211, 238, 0.35);
        """)
        sub_row.addWidget(self.conn_pill)
        sub_row.addStretch()
        greet_col.addLayout(sub_row)

        top_bar.addLayout(greet_col, 1)

        # Segmented Engine Switch [ Model | API Key ] right on the top control strip
        cur_engine = settings_manager.get("ai.engine_mode", "cloud")
        self.engine_switch = SegmentedEngineSwitch(current_mode=cur_engine, parent=self)
        self.engine_switch.mode_changed.connect(self._on_engine_switch_toggled)
        self.engine_pill = self.engine_switch
        top_bar.addWidget(self.engine_switch)

        # New Topic Pill
        self.btn_new_topic = QPushButton("✦ New Topic")
        self.btn_new_topic.setCursor(Qt.PointingHandCursor)
        self.btn_new_topic.setToolTip("Start a fresh topic and flush Gemini Live context (Ctrl+N)")
        self.btn_new_topic.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(108, 56, 247, 0.18);
                color: {COLOR_AURA_LAVENDER};
                font-size: 11px;
                font-weight: 600;
                padding: 6px 13px;
                border-radius: 10px;
                border: 1px solid rgba(184, 124, 248, 0.35);
            }}
            QPushButton:hover {{
                background-color: rgba(108, 56, 247, 0.34);
                color: #FFFFFF;
                border: 1px solid rgba(34, 211, 238, 0.55);
            }}
        """)
        self.btn_new_topic.clicked.connect(self._on_new_topic_clicked)
        top_bar.addWidget(self.btn_new_topic)

        # Circular Glass Utility Buttons
        btn_circle_qss = f"""
            QPushButton {{
                background-color: #111629;
                color: {COLOR_TEXT_PRIMARY};
                border-radius: 16px;
                border: 1px solid rgba(148, 163, 184, 0.20);
            }}
            QPushButton:hover {{
                background-color: #1A223D;
                border: 1px solid rgba(34, 211, 238, 0.55);
            }}
        """

        self.btn_spotlight = QPushButton()
        self.btn_spotlight.setIcon(vector_icon("sparkles", COLOR_AURA_CYAN, 15))
        self.btn_spotlight.setFixedSize(32, 32)
        self.btn_spotlight.setCursor(Qt.PointingHandCursor)
        self.btn_spotlight.setToolTip("Open Floating Spotlight Bar (Ctrl+Shift+Space)")
        self.btn_spotlight.setAccessibleName("Spotlight")
        self.btn_spotlight.setStyleSheet(btn_circle_qss)
        self.btn_spotlight.clicked.connect(self.open_spotlight_requested.emit)
        top_bar.addWidget(self.btn_spotlight)

        self.btn_zen = QPushButton()
        self.btn_zen.setIcon(vector_icon("zen", COLOR_TEXT_SECONDARY, 14))
        self.btn_zen.setFixedSize(32, 32)
        self.btn_zen.setCursor(Qt.PointingHandCursor)
        self.btn_zen.setToolTip("Toggle Compact Zen Mode")
        self.btn_zen.setAccessibleName("Zen Mode")
        self.btn_zen.setStyleSheet(btn_circle_qss)
        self.btn_zen.clicked.connect(self.toggle_zen_mode)
        top_bar.addWidget(self.btn_zen)

        self.btn_history = QPushButton()
        self.btn_history.setIcon(vector_icon("history", COLOR_TEXT_PRIMARY, 15))
        self.btn_history.setFixedSize(32, 32)
        self.btn_history.setCursor(Qt.PointingHandCursor)
        self.btn_history.setToolTip("Conversation History (Ctrl+H)")
        self.btn_history.setAccessibleName("History")
        self.btn_history.setStyleSheet(btn_circle_qss)
        self.btn_history.clicked.connect(self.open_history_requested.emit)
        top_bar.addWidget(self.btn_history)

        self.btn_settings = QPushButton()
        self.btn_settings.setIcon(vector_icon("settings", COLOR_TEXT_PRIMARY, 15))
        self.btn_settings.setFixedSize(32, 32)
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.setToolTip("Hardware & AURA Settings (Ctrl+,)")
        self.btn_settings.setAccessibleName("Settings")
        self.btn_settings.setStyleSheet(btn_circle_qss)
        self.btn_settings.clicked.connect(self.open_settings_requested.emit)
        top_bar.addWidget(self.btn_settings)

        self.btn_minimize = QPushButton()
        self.btn_minimize.setIcon(vector_icon("minimize", COLOR_TEXT_SECONDARY, 14))
        self.btn_minimize.setFixedSize(32, 32)
        self.btn_minimize.setCursor(Qt.PointingHandCursor)
        self.btn_minimize.setToolTip("Minimize to System Tray (Runs in Background)")
        self.btn_minimize.setStyleSheet(btn_circle_qss)
        self.btn_minimize.clicked.connect(self.hide)
        top_bar.addWidget(self.btn_minimize)

        return top_bar

    def _build_dynamic_banners(self, parent_layout: QVBoxLayout):
        # Active Timer Strip
        self.timer_badge_frame = QFrame()
        self.timer_badge_frame.setStyleSheet("""
            QFrame {
                background-color: rgba(34, 211, 238, 0.12);
                border-radius: 10px;
                border: 1px solid rgba(34, 211, 238, 0.35);
            }
        """)
        timer_row = QHBoxLayout(self.timer_badge_frame)
        timer_row.setContentsMargins(12, 5, 8, 5)
        timer_row.setSpacing(8)
        self.timer_countdown_lbl = QLabel("⏱ 00:00 · Timer")
        self.timer_countdown_lbl.setStyleSheet(f"color: {COLOR_AURA_PEACH}; font-size: 11px; font-weight: 700; border: none; background: transparent;")
        timer_row.addWidget(self.timer_countdown_lbl, 1)

        self.btn_cancel_timer = QPushButton("Cancel ✕")
        self.btn_cancel_timer.setCursor(Qt.PointingHandCursor)
        self.btn_cancel_timer.setStyleSheet("""
            QPushButton {
                background-color: rgba(232, 96, 172, 0.16); color: #E860AC;
                font-size: 10px; font-weight: 700; padding: 2px 10px;
                border-radius: 8px; border: 1px solid rgba(232, 96, 172, 0.35);
            }
            QPushButton:hover { background-color: rgba(232, 96, 172, 0.30); color: #FFFFFF; }
        """)
        self.btn_cancel_timer.clicked.connect(self._on_cancel_timer_clicked)
        timer_row.addWidget(self.btn_cancel_timer)
        self.timer_badge_frame.hide()
        parent_layout.addWidget(self.timer_badge_frame)

        # Inline Background Task Progress Capsule
        self.task_progress_frame = QFrame()
        self.task_progress_frame.setObjectName("TaskProgressFrame")
        self.task_progress_frame.setStyleSheet(self._glass_card_qss("TaskProgressFrame", radius=11, border="rgba(184, 124, 248, 0.34)"))
        tp_layout = QVBoxLayout(self.task_progress_frame)
        tp_layout.setContentsMargins(12, 7, 12, 7)
        tp_layout.setSpacing(5)

        tp_top = QHBoxLayout()
        self.task_progress_lbl = QLabel("Warming up offline AI engine...")
        self.task_progress_lbl.setStyleSheet("color: #E2E8F0; font-size: 11px; font-weight: 600; border: none; background: transparent;")
        tp_top.addWidget(self.task_progress_lbl, 1)
        self.task_progress_pct = QLabel("0%")
        self.task_progress_pct.setStyleSheet(f"color: {COLOR_AURA_CYAN}; font-size: 11px; font-weight: 700; font-family: 'Consolas', monospace; border: none; background: transparent;")
        tp_top.addWidget(self.task_progress_pct)

        self.btn_task_switch_cloud = QPushButton("Use Cloud")
        self.btn_task_switch_cloud.setCursor(Qt.PointingHandCursor)
        self.btn_task_switch_cloud.setStyleSheet("""
            QPushButton {
                background-color: rgba(0, 230, 118, 0.14); color: #34D399;
                font-size: 10px; font-weight: 700; padding: 2px 8px;
                border-radius: 7px; border: 1px solid rgba(0, 230, 118, 0.35);
            }
            QPushButton:hover { background-color: rgba(0, 230, 118, 0.28); color: #FFFFFF; }
        """)
        self.btn_task_switch_cloud.clicked.connect(lambda: self.engine_mode_changed.emit("cloud"))
        self.btn_task_switch_cloud.hide()
        tp_top.addWidget(self.btn_task_switch_cloud)
        tp_layout.addLayout(tp_top)

        self.task_progress_bar = QProgressBar()
        self.task_progress_bar.setRange(0, 100)
        self.task_progress_bar.setValue(0)
        self.task_progress_bar.setTextVisible(False)
        self.task_progress_bar.setFixedHeight(4)
        self.task_progress_bar.setStyleSheet("""
            QProgressBar { background-color: #0D1224; border-radius: 2px; border: none; }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22D3EE, stop:1 #E860AC);
                border-radius: 2px;
            }
        """)
        tp_layout.addWidget(self.task_progress_bar)
        self.task_progress_frame.hide()
        parent_layout.addWidget(self.task_progress_frame)

    # ------------------------------------------------------------------
    # Page 0: Overview (Hero Waveform Orb, Q&A, Input, Suggestions)
    # ------------------------------------------------------------------
    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # 1. Center Hero Stage (Wide Neon Ring + Waveform)
        self.hero_card = ClickableHeroCard(
            on_press=self._on_hero_press,
            on_release=self._on_hero_release
        )
        self.hero_card.setObjectName("HeroCard")
        self.hero_card.setFixedHeight(178)
        self.hero_card.setStyleSheet("""
            QFrame#HeroCard {
                background: qradialgradient(cx:0.5, cy:0.46, radius:0.75,
                    stop:0 rgba(28, 34, 68, 0.72), stop:0.6 rgba(13, 17, 34, 0.88), stop:1 rgba(10, 13, 27, 0.94));
                border-radius: 20px;
                border: 1px solid rgba(148, 163, 184, 0.14);
                border-top: 1px solid rgba(255, 255, 255, 0.10);
            }
            QFrame#HeroCard:hover {
                border: 1px solid rgba(34, 211, 238, 0.45);
                border-top: 1px solid rgba(255, 255, 255, 0.16);
            }
        """)
        self.hero_glow = QGraphicsDropShadowEffect(self.hero_card)
        self.hero_glow.setBlurRadius(32)
        self.hero_glow.setOffset(0, 4)
        self.hero_glow.setColor(QColor(34, 211, 238, 55))
        self.hero_card.setGraphicsEffect(self.hero_glow)

        hero_layout = QVBoxLayout(self.hero_card)
        hero_layout.setAlignment(Qt.AlignCenter)
        hero_layout.setContentsMargins(14, 10, 14, 10)
        hero_layout.setSpacing(3)

        self.voice_orb = VoiceOrbWidget(self.hero_card)
        hero_layout.addWidget(self.voice_orb)

        self.state_icon_lbl = QLabel("")
        self.state_icon_lbl.hide()

        self.state_title_lbl = QLabel("Tap to speak")
        self.state_title_lbl.setAlignment(Qt.AlignCenter)
        self.state_title_lbl.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {COLOR_AURA_CYAN}; border: none; background: transparent;")
        hero_layout.addWidget(self.state_title_lbl)

        self.shortcut_hint_lbl = QLabel("Hold  Num /  or Tap to Speak")
        self.shortcut_hint_lbl.setAlignment(Qt.AlignCenter)
        self.shortcut_hint_lbl.setStyleSheet("font-size: 11px; font-weight: 500; color: #8E97B5; border: none; background: transparent;")
        hero_layout.addWidget(self.shortcut_hint_lbl)
        layout.addWidget(self.hero_card)

        # 2. Compact Live Mic Activity Line
        self.meter_row_widget = QWidget()
        self.meter_row_widget.setStyleSheet("background: transparent;")
        meter_row = QHBoxLayout(self.meter_row_widget)
        meter_row.setContentsMargins(2, 0, 2, 0)
        meter_row.setSpacing(8)
        self.mic_icon = QLabel()
        self.mic_icon.setPixmap(vector_icon("mic", COLOR_TEXT_SECONDARY, 13).pixmap(13, 13))
        meter_row.addWidget(self.mic_icon)

        self.mic_vu_bar = QProgressBar()
        self.mic_vu_bar.setRange(-60, 0)
        self.mic_vu_bar.setValue(-60)
        self.mic_vu_bar.setTextVisible(False)
        self.mic_vu_bar.setFixedHeight(4)
        self.mic_vu_bar.setStyleSheet(f"""
            QProgressBar {{ background-color: #0E1324; border-radius: 2px; }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {COLOR_AURA_CYAN}, stop:0.5 {COLOR_AURA_BLUE}, stop:1.0 {COLOR_AURA_MAGENTA});
                border-radius: 2px;
            }}
        """)
        meter_row.addWidget(self.mic_vu_bar)

        self.mic_status_lbl = QLabel("Idle")
        self.mic_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px; font-weight: 500; min-width: 52px;")
        meter_row.addWidget(self.mic_status_lbl)
        layout.addWidget(self.meter_row_widget)

        # 3. Question Card (YOU ASKED)
        self.q_card = QFrame()
        self.q_card.setObjectName("QuestionCard")
        self.q_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.q_card.setMinimumHeight(58)
        self.q_card.setStyleSheet(self._glass_card_qss("QuestionCard", radius=14))
        q_layout = QVBoxLayout(self.q_card)
        q_layout.setContentsMargins(14, 10, 14, 10)
        q_layout.setSpacing(3)

        q_hdr = QLabel("YOU ASKED")
        q_hdr.setStyleSheet(f"font-size: 9px; font-weight: 700; color: {COLOR_AURA_CYAN}; letter-spacing: 1.5px; border: none; background: transparent;")
        q_layout.addWidget(q_hdr)

        self.q_text_lbl = QLabel("Hold shortcut key or click orb to ask a question...")
        self.q_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_PRIMARY}; padding-top: 2px; line-height: 1.45; border: none; background: transparent;")
        self.q_text_lbl.setWordWrap(True)
        self.q_text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.q_text_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        q_layout.addWidget(self.q_text_lbl)
        layout.addWidget(self.q_card)

        # 4. Answer Card (AURA)
        self.a_card = QFrame()
        self.a_card.setObjectName("AnswerCard")
        self.a_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.a_card.setMinimumHeight(115)
        self.a_card.setStyleSheet(self._glass_card_qss("AnswerCard", radius=14, border="rgba(139, 92, 246, 0.28)", bg="rgba(17, 22, 42, 0.90)"))
        a_layout = QVBoxLayout(self.a_card)
        a_layout.setContentsMargins(14, 10, 12, 10)
        a_layout.setSpacing(6)

        a_hdr_row = QHBoxLayout()
        a_hdr = QLabel("AURA")
        a_hdr.setStyleSheet(f"font-size: 10px; font-weight: 800; color: {COLOR_AURA_LAVENDER}; letter-spacing: 1.8px; border: none; background: transparent;")
        a_hdr_row.addWidget(a_hdr)

        nav_pill_qss = """
            QPushButton {
                background-color: #161E38; color: #94A3B8; font-size: 10px; font-weight: 700;
                padding: 2px 7px; border-radius: 7px; border: 1px solid rgba(148, 163, 184, 0.22);
            }
            QPushButton:hover { color: #FFFFFF; border-color: rgba(34, 211, 238, 0.50); }
        """
        self.btn_prev_turn = QPushButton("‹")
        self.btn_prev_turn.setToolTip("Previous turn in topic")
        self.btn_prev_turn.setCursor(Qt.PointingHandCursor)
        self.btn_prev_turn.setStyleSheet(nav_pill_qss)
        self.btn_prev_turn.clicked.connect(lambda: self._step_session_turn(-1))
        self.turn_nav_lbl = QLabel("1/1")
        self.turn_nav_lbl.setStyleSheet(f"font-size: 10px; color: {COLOR_TEXT_SECONDARY}; border: none; background: transparent;")
        self.btn_next_turn = QPushButton("›")
        self.btn_next_turn.setToolTip("Next turn in topic")
        self.btn_next_turn.setCursor(Qt.PointingHandCursor)
        self.btn_next_turn.setStyleSheet(nav_pill_qss)
        self.btn_next_turn.clicked.connect(lambda: self._step_session_turn(1))
        for w in (self.btn_prev_turn, self.turn_nav_lbl, self.btn_next_turn):
            w.hide()
            a_hdr_row.addWidget(w)

        a_hdr_row.addStretch()

        action_pill_qss = f"""
            QPushButton {{
                background-color: #151C34; color: {COLOR_TEXT_SECONDARY};
                font-size: 10px; font-weight: 600; padding: 3px 10px;
                border-radius: 9999px; border: 1px solid rgba(148, 163, 184, 0.22);
            }}
            QPushButton:hover {{
                background-color: #1E284A; color: #FFFFFF;
                border: 1px solid rgba(34, 211, 238, 0.45);
            }}
        """
        self.btn_replay_answer = QPushButton(" Replay")
        self.btn_replay_answer.setIcon(vector_icon("volume", COLOR_AURA_CYAN, 12))
        self.btn_replay_answer.setCursor(Qt.PointingHandCursor)
        self.btn_replay_answer.setToolTip("Replay voice answer aloud (Ctrl+R)")
        self.btn_replay_answer.setStyleSheet(action_pill_qss)
        self.btn_replay_answer.clicked.connect(self._on_replay_clicked)
        a_hdr_row.addWidget(self.btn_replay_answer)

        self.btn_copy_answer = QPushButton(" Copy")
        self.btn_copy_answer.setIcon(vector_icon("copy", COLOR_TEXT_SECONDARY, 12))
        self.btn_copy_answer.setCursor(Qt.PointingHandCursor)
        self.btn_copy_answer.setToolTip("Copy answer text to clipboard")
        self.btn_copy_answer.setStyleSheet(action_pill_qss)
        self.btn_copy_answer.clicked.connect(self._copy_answer_to_clipboard)
        a_hdr_row.addWidget(self.btn_copy_answer)

        self.btn_paste_answer = QPushButton(" Paste")
        self.btn_paste_answer.setIcon(vector_icon("paste", COLOR_TEXT_SECONDARY, 12))
        self.btn_paste_answer.setCursor(Qt.PointingHandCursor)
        self.btn_paste_answer.setToolTip("Copy answer and paste into active window")
        self.btn_paste_answer.setStyleSheet(action_pill_qss)
        self.btn_paste_answer.clicked.connect(self._paste_answer_to_selection)
        a_hdr_row.addWidget(self.btn_paste_answer)
        a_layout.addLayout(a_hdr_row)

        # Thinking Shimmer
        self.thinking_shimmer_wrap = QWidget()
        self.thinking_shimmer_wrap.setStyleSheet("background: transparent; border: none;")
        ts_layout = QVBoxLayout(self.thinking_shimmer_wrap)
        ts_layout.setContentsMargins(0, 1, 0, 1)
        ts_layout.setSpacing(3)
        self.thinking_status_lbl = QLabel("Thinking... 0.0s")
        self.thinking_status_lbl.setStyleSheet(
            f"color: {COLOR_AURA_MAGENTA}; font-size: 11px; font-weight: 600; "
            "font-family: 'Consolas', monospace; border: none; background: transparent;"
        )
        ts_layout.addWidget(self.thinking_status_lbl)
        self.thinking_shimmer_bar = QProgressBar()
        self.thinking_shimmer_bar.setRange(0, 100)
        self.thinking_shimmer_bar.setValue(18)
        self.thinking_shimmer_bar.setTextVisible(False)
        self.thinking_shimmer_bar.setFixedHeight(4)
        self.thinking_shimmer_bar.setStyleSheet("""
            QProgressBar { background-color: #0D1224; border-radius: 2px; border: none; }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22D3EE, stop:0.5 #6C38F7, stop:1 #E860AC);
                border-radius: 2px;
            }
        """)
        ts_layout.addWidget(self.thinking_shimmer_bar)
        self.thinking_shimmer_wrap.hide()
        a_layout.addWidget(self.thinking_shimmer_wrap)

        self.a_scroll = QScrollArea()
        self.a_scroll.setWidgetResizable(True)
        self.a_scroll.setFrameShape(QFrame.NoFrame)
        self.a_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.a_scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical { background: transparent; width: 6px; margin: 2px 0; }
            QScrollBar::handle:vertical { background: rgba(148, 163, 184, 0.35); border-radius: 3px; min-height: 24px; }
            QScrollBar::handle:vertical:hover { background: rgba(34, 211, 238, 0.65); }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)
        self.a_text_lbl = QLabel("Answers will appear here concisely.")
        self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 500; color: {COLOR_TEXT_PRIMARY}; padding-top: 2px; line-height: 1.45; background: transparent;")
        self.a_text_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.a_text_lbl.setWordWrap(True)
        self.a_text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.a_text_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.a_scroll.setWidget(self.a_text_lbl)
        a_layout.addWidget(self.a_scroll, 1)

        self.action_chip_lbl = QLabel("")
        self.action_chip_lbl.setStyleSheet(
            "background-color: rgba(0, 230, 118, 0.14); color: #34D399; "
            "font-size: 11px; font-weight: 600; padding: 3px 10px; "
            "border-radius: 8px; border: 1px solid rgba(0, 230, 118, 0.32);"
        )
        self.action_chip_lbl.hide()
        a_layout.addWidget(self.action_chip_lbl, 0, Qt.AlignLeft)

        # Inline Error Recovery CTA Row
        self.error_cta_row = QWidget()
        self.error_cta_row.setStyleSheet("background: transparent;")
        cta_layout = QHBoxLayout(self.error_cta_row)
        cta_layout.setContentsMargins(0, 2, 0, 0)
        cta_layout.setSpacing(8)

        self.btn_error_settings = QPushButton("⚙ Open Settings")
        self.btn_error_settings.setCursor(Qt.PointingHandCursor)
        self.btn_error_settings.setStyleSheet("""
            QPushButton {
                background-color: rgba(108, 56, 247, 0.22); color: #B87CF8;
                font-size: 11px; font-weight: 600; padding: 4px 12px;
                border-radius: 9px; border: 1px solid rgba(184, 124, 248, 0.45);
            }
            QPushButton:hover { background-color: rgba(108, 56, 247, 0.38); color: #FFFFFF; }
        """)
        self.btn_error_settings.clicked.connect(self.open_settings_requested.emit)
        cta_layout.addWidget(self.btn_error_settings)

        self.btn_error_local = QPushButton("💻 Switch to Offline Model")
        self.btn_error_local.setCursor(Qt.PointingHandCursor)
        self.btn_error_local.setStyleSheet("""
            QPushButton {
                background-color: rgba(0, 230, 118, 0.14); color: #00E676;
                font-size: 11px; font-weight: 600; padding: 4px 12px;
                border-radius: 9px; border: 1px solid rgba(0, 230, 118, 0.40);
            }
            QPushButton:hover { background-color: rgba(0, 230, 118, 0.28); color: #FFFFFF; }
        """)
        self.btn_error_local.clicked.connect(self._on_error_switch_local)
        cta_layout.addWidget(self.btn_error_local)
        cta_layout.addStretch()
        self.error_cta_row.hide()
        a_layout.addWidget(self.error_cta_row)
        layout.addWidget(self.a_card, 1)

        # 5. Type-to-Ask Input Bar
        input_frame = QFrame()
        input_frame.setObjectName("SilentInputFrame")
        input_frame.setStyleSheet(self._glass_card_qss("SilentInputFrame", radius=13, border="rgba(148, 163, 184, 0.20)", bg="#0D1223"))
        input_row = QHBoxLayout(input_frame)
        input_row.setContentsMargins(12, 4, 6, 4)
        input_row.setSpacing(6)

        self.text_input = HistoryLineEdit()
        self.text_input.setPlaceholderText("Ask anything, inspect screen, or type a command (Ctrl+T · ↑/↓ history)...")
        self.text_input.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {COLOR_TEXT_PRIMARY}; font-size: 12px; padding: 4px 2px; }}")
        self.text_input.returnPressed.connect(self._on_text_query_submit)
        input_row.addWidget(self.text_input, 1)

        self.btn_text_voice_toggle = QPushButton()
        self.btn_text_voice_toggle.setIcon(vector_icon("volume_off", COLOR_AURA_LAVENDER, 14))
        self.btn_text_voice_toggle.setCheckable(True)
        self.btn_text_voice_toggle.setChecked(False)
        self.btn_text_voice_toggle.setFixedSize(28, 26)
        self.btn_text_voice_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_text_voice_toggle.setToolTip("Toggle Silent Answer vs Spoken Voice for typed queries")
        self.btn_text_voice_toggle.toggled.connect(self._on_text_voice_toggled)
        self.btn_text_voice_toggle.setStyleSheet("""
            QPushButton { background-color: #161D35; color: #B87CF8; border-radius: 8px; border: 1px solid rgba(148, 163, 184, 0.22); }
            QPushButton:checked { background-color: rgba(0, 230, 118, 0.16); color: #00E676; border: 1px solid rgba(0, 230, 118, 0.45); }
        """)
        input_row.addWidget(self.btn_text_voice_toggle)

        self.btn_send_text = QPushButton()
        self.btn_send_text.setIcon(vector_icon("send", "#FFFFFF", 14))
        self.btn_send_text.setFixedSize(30, 26)
        self.btn_send_text.setCursor(Qt.PointingHandCursor)
        self.btn_send_text.setToolTip("Send typed query (Enter)")
        self.btn_send_text.clicked.connect(self._on_text_query_submit)
        self.btn_send_text.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #22D3EE, stop:1 #6C38F7);
                color: #FFFFFF; border-radius: 8px; border: none;
            }
            QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #38BDF8, stop:1 #7D4DF9); }
        """)
        input_row.addWidget(self.btn_send_text)
        layout.addWidget(input_frame)

        # 6. Bottom "Suggestions" Section with 5 Glass Cards (matching screenshot layout)
        self.quick_chips_row = QWidget()
        self.quick_chips_row.setStyleSheet("background: transparent;")
        sugg_vbox = QVBoxLayout(self.quick_chips_row)
        sugg_vbox.setContentsMargins(0, 2, 0, 0)
        sugg_vbox.setSpacing(6)

        sugg_hdr = QLabel("Suggestions")
        sugg_hdr.setStyleSheet("font-size: 11px; font-weight: 600; color: #94A3B8;")
        sugg_vbox.addWidget(sugg_hdr)

        cards_row = QHBoxLayout()
        cards_row.setContentsMargins(0, 0, 0, 0)
        cards_row.setSpacing(8)

        chip_defs = [
            ("🖥 Read Screen\nInspect window", "What is on my screen?"),
            ("✨ Selection\nExplain text", "Explain my selection"),
            ("📋 Clipboard\nSummarize copy", "Summarize what I copied"),
            ("⏱ 5m Timer\nQuick alert", "Set a 5 minute timer"),
            ("📂 Downloads\nOpen folder", "Open downloads folder"),
        ]
        self.quick_action_chips: List[QPushButton] = []
        sugg_card_qss = """
            QPushButton {
                background-color: rgba(15, 20, 38, 0.84);
                color: #CBD5E1;
                font-size: 11px;
                font-weight: 600;
                padding: 10px 10px;
                border-radius: 13px;
                border: 1px solid rgba(148, 163, 184, 0.14);
                text-align: left;
            }
            QPushButton:hover {
                background-color: rgba(24, 32, 58, 0.94);
                color: #FFFFFF;
                border: 1px solid rgba(34, 211, 238, 0.48);
            }
        """
        for label, prompt_cmd in chip_defs:
            btn = QPushButton(label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(56)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.setToolTip(f"Run: '{prompt_cmd}'")
            btn.setStyleSheet(sugg_card_qss)
            btn.clicked.connect(lambda _checked=False, p=prompt_cmd: self._on_quick_chip_clicked(p))
            cards_row.addWidget(btn, 1)
            self.quick_action_chips.append(btn)

        sugg_vbox.addLayout(cards_row)
        layout.addWidget(self.quick_chips_row)
        return page

    # ------------------------------------------------------------------
    # Page 1: Embedded Conversations Browser
    # ------------------------------------------------------------------
    def _build_conversations_page(self) -> QWidget:
        page = QFrame()
        page.setObjectName("ConvPage")
        page.setStyleSheet(self._glass_card_qss("ConvPage", radius=16))
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 14, 16, 14)
        vbox.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("Recent Conversations")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #F8FAFC; border: none; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        btn_full = QPushButton("Open Full History Window ↗")
        btn_full.setCursor(Qt.PointingHandCursor)
        btn_full.setStyleSheet("QPushButton { background: rgba(34,211,238,0.14); color: #22D3EE; font-size: 11px; font-weight: 600; padding: 5px 12px; border-radius: 9px; border: 1px solid rgba(34,211,238,0.35); } QPushButton:hover { color: #FFF; }")
        btn_full.clicked.connect(self.open_history_requested.emit)
        hdr.addWidget(btn_full)
        vbox.addLayout(hdr)

        self.conv_search_input = QLineEdit()
        self.conv_search_input.setPlaceholderText("Filter recent questions or answers...")
        self.conv_search_input.setStyleSheet("QLineEdit { background: #0C1020; color: #F8FAFC; font-size: 12px; padding: 7px 12px; border-radius: 10px; border: 1px solid rgba(148,163,184,0.20); }")
        self.conv_search_input.textChanged.connect(lambda _t: self._populate_embedded_conversations())
        vbox.addWidget(self.conv_search_input)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; } QScrollArea > QWidget > QWidget { background: transparent; }")
        self._conv_list_host = QWidget()
        self._conv_list_layout = QVBoxLayout(self._conv_list_host)
        self._conv_list_layout.setContentsMargins(0, 0, 4, 0)
        self._conv_list_layout.setSpacing(8)
        self._conv_list_layout.addStretch()
        scroll.setWidget(self._conv_list_host)
        vbox.addWidget(scroll, 1)
        return page

    # ------------------------------------------------------------------
    # Page 2: All Desktop Tools & Macros Grid
    # ------------------------------------------------------------------
    def _build_tools_page(self) -> QWidget:
        page = QFrame()
        page.setObjectName("ToolsPage")
        page.setStyleSheet(self._glass_card_qss("ToolsPage", radius=16))
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(16, 14, 16, 14)
        vbox.setSpacing(10)

        title = QLabel("All AURA Tools & Instant Macros")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #F8FAFC; border: none; background: transparent;")
        vbox.addWidget(title)

        sub = QLabel("One-click execution across screen vision, documents, clipboard, audio, windows, and custom workflows.")
        sub.setStyleSheet("font-size: 11px; color: #94A3B8; border: none; background: transparent;")
        vbox.addWidget(sub)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; } QScrollArea > QWidget > QWidget { background: transparent; }")
        body = QWidget()
        grid_wrap = QVBoxLayout(body)
        grid_wrap.setContentsMargins(0, 0, 4, 0)
        grid_wrap.setSpacing(12)

        tool_btn_qss = """
            QPushButton {
                background-color: #12182D; color: #E2E8F0; font-size: 11px; font-weight: 600;
                padding: 10px 10px; border-radius: 11px; border: 1px solid rgba(148,163,184,0.16); text-align: left;
            }
            QPushButton:hover {
                background-color: #1A2340; color: #FFFFFF; border: 1px solid rgba(34,211,238,0.48);
            }
        """

        def _add_tool_section(heading: str, items: List[tuple]):
            lbl = QLabel(heading)
            lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {COLOR_AURA_CYAN}; letter-spacing: 0.8px; border: none; background: transparent;")
            grid_wrap.addWidget(lbl)
            g = QGridLayout()
            g.setSpacing(8)
            for idx, (btn_label, fn) in enumerate(items):
                b = QPushButton(btn_label)
                b.setCursor(Qt.PointingHandCursor)
                b.setStyleSheet(tool_btn_qss)
                b.clicked.connect(fn)
                g.addWidget(b, idx // 3, idx % 3)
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

        macro_hdr = QHBoxLayout()
        m_lbl = QLabel("CUSTOM MACROS")
        m_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {COLOR_AURA_LAVENDER}; letter-spacing: 0.8px; border: none; background: transparent;")
        macro_hdr.addWidget(m_lbl)
        macro_hdr.addStretch()
        btn_manage_macros = QPushButton("Edit Macros ↗")
        btn_manage_macros.setCursor(Qt.PointingHandCursor)
        btn_manage_macros.setStyleSheet("QPushButton { background: transparent; color: #94A3B8; font-size: 11px; border: none; } QPushButton:hover { color: #22D3EE; }")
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
    # Page 3: Voices & Local AI Models Quick Controls
    # ------------------------------------------------------------------
    def _build_models_page(self) -> QWidget:
        page = QFrame()
        page.setObjectName("ModelsPage")
        page.setStyleSheet(self._glass_card_qss("ModelsPage", radius=16))
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(18, 16, 18, 16)
        vbox.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Voices & Local AI Models")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #F8FAFC; border: none; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        btn_mm = QPushButton("Open Model Manager ↗")
        btn_mm.setCursor(Qt.PointingHandCursor)
        btn_mm.setStyleSheet("QPushButton { background: rgba(108,56,247,0.22); color: #E9D5FF; font-size: 11px; font-weight: 600; padding: 5px 12px; border-radius: 9px; border: 1px solid rgba(184,124,248,0.40); }")
        btn_mm.clicked.connect(self._open_model_manager_direct)
        hdr.addWidget(btn_mm)
        vbox.addLayout(hdr)

        def _row_box(label_txt: str, widget: QWidget):
            r = QHBoxLayout()
            l = QLabel(label_txt)
            l.setStyleSheet("font-size: 12px; font-weight: 600; color: #CBD5E1; min-width: 170px; border: none; background: transparent;")
            r.addWidget(l)
            r.addWidget(widget, 1)
            vbox.addLayout(r)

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
        _row_box("Offline Brain Tier", self.dash_llm_combo)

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
        _row_box("Offline Speech-to-Text", self.dash_whisper_combo)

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
        _row_box("Offline Piper Voice", self.dash_piper_combo)

        self.chk_dash_offline_web = ToggleSwitch("Allow Offline Web Search (DuckDuckGo Snippets)")
        self.chk_dash_offline_web.setChecked(bool(settings_manager.get("ai.offline_web_search", False)))
        self.chk_dash_offline_web.toggled.connect(lambda v: self._save_quick_setting("ai.offline_web_search", bool(v)))
        vbox.addWidget(self.chk_dash_offline_web)

        vbox.addStretch()
        return page

    # ------------------------------------------------------------------
    # Page 4: Frequently Changeable Quick Settings
    # ------------------------------------------------------------------
    def _build_quick_settings_page(self) -> QWidget:
        page = QFrame()
        page.setObjectName("QuickSettingsPage")
        page.setStyleSheet(self._glass_card_qss("QuickSettingsPage", radius=16))
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(18, 16, 18, 16)
        vbox.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Frequently Changed Settings")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #F8FAFC; border: none; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        btn_all = QPushButton("Open Full Settings (Ctrl+,) ↗")
        btn_all.setCursor(Qt.PointingHandCursor)
        btn_all.setStyleSheet("QPushButton { background: rgba(34,211,238,0.14); color: #22D3EE; font-size: 11px; font-weight: 600; padding: 5px 12px; border-radius: 9px; border: 1px solid rgba(34,211,238,0.35); }")
        btn_all.clicked.connect(self.open_settings_requested.emit)
        hdr.addWidget(btn_all)
        vbox.addLayout(hdr)

        # Interaction Mode
        im_row = QHBoxLayout()
        im_lbl = QLabel("Activation Mode")
        im_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #CBD5E1; min-width: 170px; border: none; background: transparent;")
        im_row.addWidget(im_lbl)
        self.dash_interaction_combo = QComboBox()
        self.dash_interaction_combo.setStyleSheet(self._combo_qss())
        self.dash_interaction_combo.addItem("Push-to-Talk (Hold Hotkey)", userData="push_to_talk")
        self.dash_interaction_combo.addItem("Press-to-Toggle (Tap Start/Stop)", userData="toggle")
        cur_im = settings_manager.get("interaction_mode", "push_to_talk")
        im_idx = self.dash_interaction_combo.findData(cur_im)
        if im_idx >= 0:
            self.dash_interaction_combo.setCurrentIndex(im_idx)
        self.dash_interaction_combo.currentIndexChanged.connect(self._on_dash_interaction_changed)
        im_row.addWidget(self.dash_interaction_combo, 1)
        vbox.addLayout(im_row)

        # Toggles
        self.chk_dash_chimes = ToggleSwitch("Audio Earcon Feedback Chimes")
        self.chk_dash_chimes.setChecked(bool(settings_manager.get("audio.chimes_enabled", True)))
        self.chk_dash_chimes.toggled.connect(self._on_dash_chimes_toggled)
        vbox.addWidget(self.chk_dash_chimes)

        self.chk_dash_noise_gate = ToggleSwitch("Microphone Noise Gate Suppression")
        self.chk_dash_noise_gate.setChecked(bool(settings_manager.get("audio.noise_gate_enabled", True)))
        self.chk_dash_noise_gate.toggled.connect(self._on_dash_noise_gate_toggled)
        vbox.addWidget(self.chk_dash_noise_gate)

        self.chk_dash_bg_tray = ToggleSwitch("Run in Background (Closing Window Minimizes to Tray)")
        self.chk_dash_bg_tray.setChecked(bool(settings_manager.get("system.minimize_to_tray", True)))
        self.chk_dash_bg_tray.toggled.connect(self._on_bg_tray_toggled)
        vbox.addWidget(self.chk_dash_bg_tray)

        self.chk_dash_wake = ToggleSwitch("Hands-Free 'Hey AURA' Wake Word")
        self.chk_dash_wake.setChecked(bool(settings_manager.get("ai.wake_word_enabled", False)))
        self.chk_dash_wake.toggled.connect(lambda v: self._save_quick_setting("ai.wake_word_enabled", bool(v)))
        vbox.addWidget(self.chk_dash_wake)

        self.chk_dash_autostart = ToggleSwitch("Launch Automatically with Windows")
        self.chk_dash_autostart.setChecked(bool(settings_manager.get("system.start_with_windows", False)))
        self.chk_dash_autostart.toggled.connect(lambda v: self._save_quick_setting("system.start_with_windows", bool(v)))
        vbox.addWidget(self.chk_dash_autostart)

        vbox.addStretch()
        return page

    # ------------------------------------------------------------------
    # Right Contextual Rail (Recent Conversations + Quick Controls + Insights)
    # ------------------------------------------------------------------
    def _build_right_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("RightRail")
        rail.setFixedWidth(284)
        rail.setStyleSheet("""
            QFrame#RightRail {
                background-color: rgba(8, 11, 22, 0.55);
                border-left: 1px solid rgba(148, 163, 184, 0.10);
            }
        """)
        vbox = QVBoxLayout(rail)
        vbox.setContentsMargins(14, 18, 16, 16)
        vbox.setSpacing(12)

        # Card 1: Recent Conversations (top-right, matching screenshot)
        recent_card = QFrame()
        recent_card.setObjectName("RecentConvCard")
        recent_card.setStyleSheet(self._glass_card_qss("RecentConvCard", radius=14))
        rc_lay = QVBoxLayout(recent_card)
        rc_lay.setContentsMargins(12, 11, 12, 10)
        rc_lay.setSpacing(6)

        rc_hdr = QHBoxLayout()
        rc_title = QLabel("Recent Conversations")
        rc_title.setStyleSheet("font-size: 12px; font-weight: 700; color: #F1F5F9; border: none; background: transparent;")
        rc_hdr.addWidget(rc_title)
        rc_hdr.addStretch()
        btn_view_all = QPushButton("View all ›")
        btn_view_all.setCursor(Qt.PointingHandCursor)
        btn_view_all.setStyleSheet("QPushButton { background: transparent; color: #94A3B8; font-size: 10px; font-weight: 600; border: none; } QPushButton:hover { color: #22D3EE; }")
        btn_view_all.clicked.connect(lambda: self._switch_dashboard_page(1))
        rc_hdr.addWidget(btn_view_all)
        rc_lay.addLayout(rc_hdr)

        self._recent_list_layout = QVBoxLayout()
        self._recent_list_layout.setContentsMargins(0, 2, 0, 0)
        self._recent_list_layout.setSpacing(5)
        rc_lay.addLayout(self._recent_list_layout)
        vbox.addWidget(recent_card)

        # Card 2: Frequently Changed Controls & Quick Desktop Tools
        ctrl_card = QFrame()
        ctrl_card.setObjectName("QuickCtrlCard")
        ctrl_card.setStyleSheet(self._glass_card_qss("QuickCtrlCard", radius=14))
        cc_lay = QVBoxLayout(ctrl_card)
        cc_lay.setContentsMargins(12, 11, 12, 11)
        cc_lay.setSpacing(8)

        cc_hdr = QHBoxLayout()
        cc_title = QLabel("Quick Controls & Tools")
        cc_title.setStyleSheet("font-size: 12px; font-weight: 700; color: #F1F5F9; border: none; background: transparent;")
        cc_hdr.addWidget(cc_title)
        cc_hdr.addStretch()
        btn_more_tools = QPushButton("All ›")
        btn_more_tools.setCursor(Qt.PointingHandCursor)
        btn_more_tools.setStyleSheet("QPushButton { background: transparent; color: #94A3B8; font-size: 10px; font-weight: 600; border: none; } QPushButton:hover { color: #22D3EE; }")
        btn_more_tools.clicked.connect(lambda: self._switch_dashboard_page(2))
        cc_hdr.addWidget(btn_more_tools)
        cc_lay.addLayout(cc_hdr)

        # Voice Persona Selector (always visible right on dashboard!)
        self.combo_voice = QComboBox()
        self.combo_voice.setCursor(Qt.PointingHandCursor)
        self.combo_voice.setToolTip("Select Cloud Voice Persona & Accent")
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
        cc_lay.addWidget(self.combo_voice)

        # Mode-aware offline voice pill
        self.local_voice_pill = QLabel("🎙️ Piper Neural (Offline)")
        self.local_voice_pill.setToolTip("Offline mode speaks using local Piper Neural ONNX voice")
        self.local_voice_pill.setStyleSheet(f"""
            background-color: #12172B; color: {COLOR_AURA_CYAN}; font-size: 11px; font-weight: 600;
            padding: 5px 10px; border-radius: 9px; border: 1px solid rgba(34, 211, 238, 0.28);
        """)
        self.local_voice_pill.hide()
        cc_lay.addWidget(self.local_voice_pill)

        # Speed Pills Row (0.9x | 1.0x | 1.2x) + Chime/Bg mini switches
        speed_row = QHBoxLayout()
        speed_row.setSpacing(5)
        spd_lbl = QLabel("Speed")
        spd_lbl.setStyleSheet("font-size: 10px; color: #94A3B8; font-weight: 600; border: none; background: transparent;")
        speed_row.addWidget(spd_lbl)
        self._speed_btns: Dict[float, QPushButton] = {}
        cur_spd = float(settings_manager.get("audio.playback_speed", 1.0))
        spd_qss = """
            QPushButton { background: #12182D; color: #94A3B8; font-size: 10px; font-weight: 700; padding: 3px 8px; border-radius: 7px; border: 1px solid rgba(148,163,184,0.18); }
            QPushButton:checked { background: rgba(34,211,238,0.18); color: #22D3EE; border: 1px solid rgba(34,211,238,0.45); }
            QPushButton:hover { color: #FFFFFF; }
        """
        for spd in (0.9, 1.0, 1.2):
            sb = QPushButton(f"{spd:.1f}x")
            sb.setCheckable(True)
            sb.setChecked(abs(cur_spd - spd) < 0.08)
            sb.setCursor(Qt.PointingHandCursor)
            sb.setStyleSheet(spd_qss)
            sb.clicked.connect(lambda _c=False, val=spd: self._set_playback_speed(val))
            self._speed_btns[spd] = sb
            speed_row.addWidget(sb)
        speed_row.addStretch()
        cc_lay.addLayout(speed_row)

        # 2x3 Mini Desktop Tool Grid on Right Rail
        mini_grid = QGridLayout()
        mini_grid.setSpacing(6)
        mini_qss = """
            QPushButton {
                background-color: #12182D; color: #CBD5E1; font-size: 10px; font-weight: 600;
                padding: 6px 6px; border-radius: 8px; border: 1px solid rgba(148,163,184,0.16);
            }
            QPushButton:hover {
                background-color: #1B2442; color: #FFFFFF; border: 1px solid rgba(34,211,238,0.48);
            }
        """
        mini_tools = [
            ("📸 Shot", lambda: self._exec_direct_action("screenshot")),
            ("🌙 Dark", lambda: self._exec_direct_action("dark_mode")),
            ("🔇 Mute", lambda: self._exec_direct_action("mute")),
            ("🔊 Vol +", lambda: self._exec_direct_action("volume_up")),
            ("📄 Doc", lambda: self._run_tool_prompt("Read my latest resume or report document")),
            ("⚙ Setup", lambda: self._switch_dashboard_page(4)),
        ]
        for idx, (mlbl, mfn) in enumerate(mini_tools):
            mb = QPushButton(mlbl)
            mb.setCursor(Qt.PointingHandCursor)
            mb.setStyleSheet(mini_qss)
            mb.clicked.connect(mfn)
            mini_grid.addWidget(mb, idx // 3, idx % 3)
        cc_lay.addLayout(mini_grid)
        vbox.addWidget(ctrl_card)

        # Card 3: Insights & Live Metrics Card (bottom-right, matching screenshot)
        insights_card = QFrame()
        insights_card.setObjectName("InsightsCard")
        insights_card.setStyleSheet(self._glass_card_qss("InsightsCard", radius=14))
        ic_lay = QVBoxLayout(insights_card)
        ic_lay.setContentsMargins(12, 11, 12, 11)
        ic_lay.setSpacing(8)

        ic_hdr = QLabel("Insights")
        ic_hdr.setStyleSheet("font-size: 12px; font-weight: 700; color: #F1F5F9; border: none; background: transparent;")
        ic_lay.addWidget(ic_hdr)

        def _metric_row(title_t: str, value_lbl: QLabel, spark: Optional[SparklineWidget] = None):
            r = QHBoxLayout()
            r.setSpacing(6)
            col = QVBoxLayout()
            col.setSpacing(1)
            tl = QLabel(title_t)
            tl.setStyleSheet("font-size: 10px; color: #8E97B5; border: none; background: transparent;")
            value_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #F8FAFC; font-family: 'Consolas', monospace; border: none; background: transparent;")
            col.addWidget(tl)
            col.addWidget(value_lbl)
            r.addLayout(col, 1)
            if spark is not None:
                r.addWidget(spark)
            ic_lay.addLayout(r)

        self.insight_turns_lbl = QLabel("0")
        self.spark_turns = SparklineWidget([2, 4, 3, 6, 5, 8, 7, 10])
        _metric_row("Saved Turns", self.insight_turns_lbl, self.spark_turns)

        self.insight_latency_lbl = QLabel("-- ms")
        self.spark_latency = SparklineWidget([0.6, 0.52, 0.48, 0.44, 0.39, 0.41, 0.35, 0.33])
        _metric_row("Response Speed", self.insight_latency_lbl, self.spark_latency)

        self.insight_sys_lbl = QLabel("CPU 0% · RAM --")
        self.insight_sys_lbl.setStyleSheet("font-size: 11px; color: #94A3B8; font-family: 'Consolas', monospace; border: none; background: transparent;")
        ic_lay.addWidget(self.insight_sys_lbl)

        vbox.addWidget(insights_card)
        vbox.addStretch()

        # Bottom Diagnostics Capsule + Emergency Stop
        self.telemetry_pill = QPushButton("● Gemini Live Ready")
        self.telemetry_pill.setCursor(Qt.PointingHandCursor)
        self.telemetry_pill.setToolTip("System & Latency Diagnostics (Click to expand metrics)")
        self.telemetry_pill.setStyleSheet(f"""
            QPushButton {{
                background-color: #101528; color: {COLOR_TEXT_SECONDARY};
                font-size: 10px; font-weight: 500; padding: 6px 10px;
                border-radius: 10px; border: 1px solid rgba(148, 163, 184, 0.16); text-align: left;
            }}
            QPushButton:hover {{ background-color: #18203B; color: #FFFFFF; border-color: rgba(34, 211, 238, 0.40); }}
        """)
        self.telemetry_pill.clicked.connect(self._toggle_telemetry_expansion)
        vbox.addWidget(self.telemetry_pill)

        self.btn_stop = QPushButton(" Stop [Esc]")
        self.btn_stop.setIcon(vector_icon("stop", "#E860AC", 12))
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setToolTip("Instantly abort speech generation and playback (Esc)")
        self.btn_stop.setStyleSheet("""
            QPushButton {
                background-color: rgba(232, 96, 172, 0.14); color: #E860AC;
                font-size: 11px; font-weight: 700; padding: 7px 14px;
                border-radius: 11px; border: 1px solid rgba(232, 96, 172, 0.35);
            }
            QPushButton:hover { background-color: rgba(232, 96, 172, 0.28); color: #FFFFFF; border-color: #E860AC; }
        """)
        self.btn_stop.clicked.connect(self.emergency_stop_requested.emit)
        vbox.addWidget(self.btn_stop)

        return rail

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

    def _on_dash_piper_changed(self, _idx: int):
        vid = self.dash_piper_combo.currentData()
        if vid:
            self._save_quick_setting("ai.local_voice", vid)
            self._sync_voice_mode_visibility(settings_manager.get("ai.engine_mode", "cloud"))

    def _on_dash_interaction_changed(self, _idx: int):
        mode = self.dash_interaction_combo.currentData()
        if mode:
            self._save_quick_setting("interaction_mode", mode)
            self._update_shortcut_badge()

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
        if hasattr(self, "bg_daemon_lbl"):
            self.bg_daemon_lbl.setText("● Background Tray Active" if enabled else "○ Close Exits App")
            self.bg_daemon_lbl.setStyleSheet(
                f"color: {'#34D399' if enabled else '#94A3B8'}; font-size: 10px; font-weight: 700; border: none; background: transparent;"
            )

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
            empty.setStyleSheet("font-size: 11px; color: #64748B; border: none; background: transparent;")
            self._macro_grid_layout.addWidget(empty, 0, 0)
            return
        for idx, m in enumerate(macros):
            name = m.get("name", "Macro")
            btn = QPushButton(f"⚡ {name}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("QPushButton { background: rgba(108,56,247,0.16); color: #E9D5FF; font-size: 11px; font-weight: 600; padding: 8px 10px; border-radius: 10px; border: 1px solid rgba(184,124,248,0.32); text-align: left; } QPushButton:hover { border-color: #22D3EE; color: #FFF; }")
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

        recent = list(reversed(entries[-3:]))
        if not recent:
            placeholder = QLabel("No recent conversations yet.")
            placeholder.setStyleSheet("font-size: 11px; color: #64748B; padding: 6px 0; border: none; background: transparent;")
            self._recent_list_layout.addWidget(placeholder)
            return

        for entry in recent:
            q_txt = (entry.get("question") or "Voice query").strip()
            ts_raw = str(entry.get("timestamp") or "").strip()
            m_time = re.search(r"(\d{2}:\d{2})(?::\d{2})?", ts_raw)
            t_short = m_time.group(1) if m_time else ""
            short_q = (q_txt[:22] + "…") if len(q_txt) > 23 else q_txt
            btn_label = f"{short_q} · {t_short}" if t_short else short_q
            btn = QPushButton(btn_label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(f"Q: {q_txt}\nA: {entry.get('answer', '')[:160]}")
            btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(18, 24, 45, 0.72); color: #CBD5E1;
                    font-size: 11px; font-weight: 500; padding: 6px 9px;
                    border-radius: 9px; border: 1px solid rgba(148,163,184,0.10); text-align: left;
                }
                QPushButton:hover { background-color: #19223E; color: #FFFFFF; border-color: rgba(34,211,238,0.40); }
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
            card = QPushButton(f"Q: {q_txt[:85]}\nA: {a_txt[:115]}")
            card.setCursor(Qt.PointingHandCursor)
            card.setStyleSheet("""
                QPushButton {
                    background-color: #111629; color: #E2E8F0; font-size: 11px; padding: 10px 12px;
                    border-radius: 10px; border: 1px solid rgba(148,163,184,0.14); text-align: left;
                }
                QPushButton:hover { background-color: #19223E; border-color: rgba(34,211,238,0.45); }
            """)
            card.clicked.connect(lambda _c=False, e=entry: self._load_history_entry_into_overview(e))
            self._conv_list_layout.addWidget(card)
            shown += 1
            if shown >= 30:
                break
        if shown == 0:
            lbl = QLabel("No matching conversations found.")
            lbl.setStyleSheet("color: #64748B; font-size: 12px; border: none; background: transparent;")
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
        for widget_name in ("sidebar_panel", "right_rail_panel", "meter_row_widget", "q_card", "a_card", "quick_chips_row"):
            w = getattr(self, widget_name, None)
            if w is not None:
                w.setVisible(show_full)
        if hasattr(self, "btn_zen"):
            self.btn_zen.setIcon(vector_icon("zen", COLOR_AURA_CYAN if self._zen_mode else COLOR_TEXT_SECONDARY, 14))
        if self._zen_mode:
            self._switch_dashboard_page(0)
            self.setMinimumSize(460, 340)
            self.resize(540, 360)
        else:
            self.setMinimumSize(960, 620)
            self.resize(1180, 724)

    def _toggle_telemetry_expansion(self):
        self._telemetry_expanded = not self._telemetry_expanded
        self._refresh_telemetry()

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
            AssistantState.IDLE: ("✦", "Tap to speak", COLOR_AURA_CYAN, "rgba(34, 211, 238, 0.14)", COLOR_AURA_CYAN, "rgba(34, 211, 238, 0.35)"),
            AssistantState.LISTENING: ("🔴", "Listening...", COLOR_AURA_PEACH, "rgba(255, 149, 117, 0.18)", COLOR_AURA_PEACH, "rgba(255, 149, 117, 0.40)"),
            AssistantState.PROCESSING: ("✨", "Thinking...", COLOR_AURA_MAGENTA, "rgba(232, 96, 172, 0.18)", COLOR_AURA_MAGENTA, "rgba(232, 96, 172, 0.40)"),
            AssistantState.SPEAKING: ("🔊", "Speaking...", COLOR_AURA_LAVENDER, "rgba(108, 56, 247, 0.22)", COLOR_AURA_LAVENDER, "rgba(108, 56, 247, 0.50)"),
            AssistantState.RECONNECTING: ("🔄", "Connecting...", COLOR_AURA_PEACH, "rgba(255, 170, 138, 0.18)", COLOR_AURA_PEACH, "rgba(255, 170, 138, 0.40)"),
            AssistantState.ERROR: ("⚠️", "Attention Required", COLOR_STATUS_ERROR, "rgba(255, 82, 82, 0.18)", COLOR_STATUS_ERROR, "rgba(255, 82, 82, 0.40)"),
        }
        icon, title, hero_color, pill_bg, pill_fg, pill_border = state_configs.get(
            actual_state, ("✦", "Tap to speak", COLOR_AURA_CYAN, "rgba(34, 211, 238, 0.14)", COLOR_AURA_CYAN, "rgba(34, 211, 238, 0.35)")
        )

        is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
        display_title = actual_message if actual_message and actual_state != AssistantState.IDLE else title
        if is_local and actual_state == AssistantState.IDLE:
            display_title = "Tap to speak (Offline)"

        self.state_icon_lbl.setText(icon)
        self.state_title_lbl.setText(display_title)
        self.state_title_lbl.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {hero_color}; border: none; background: transparent;")

        if hasattr(self, "hero_glow"):
            glow_map = {
                AssistantState.IDLE: QColor(34, 211, 238, 55),
                AssistantState.LISTENING: QColor(255, 149, 117, 110),
                AssistantState.PROCESSING: QColor(232, 96, 172, 110),
                AssistantState.SPEAKING: QColor(139, 92, 246, 115),
                AssistantState.ERROR: QColor(255, 82, 82, 110),
            }
            self.hero_glow.setColor(glow_map.get(actual_state, QColor(34, 211, 238, 55)))

        self.voice_orb.set_state(actual_state)

        pill_label = "Ready" if actual_state == AssistantState.IDLE else title
        conn_text = f"● {pill_label} (Local)" if is_local else f"● {pill_label}"

        if not getattr(self, "_action_toast_active", False):
            self.conn_pill.setText(conn_text)
            self.conn_pill.setStyleSheet(f"""
                background-color: {pill_bg}; color: {pill_fg}; font-size: 11px; font-weight: 600;
                padding: 4px 11px; border-radius: 11px; border: 1px solid {pill_border};
            """)

        if actual_state == AssistantState.LISTENING:
            self._raw_answer_text_was_streamed = False
            self.mic_status_lbl.setText("Recording (Local)" if is_local else "Recording")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_AURA_PEACH}; font-weight: 600; font-size: 11px;")
            self.shortcut_hint_lbl.setText("Tap or release key to send")
            self.q_text_lbl.setText("Listening...")
            self.q_text_lbl.setStyleSheet(f"font-size: 13px; color: {COLOR_TEXT_SECONDARY}; font-style: italic; border: none; background: transparent;")
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText("...")
            self.a_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_MUTED}; background: transparent;")
        elif actual_state == AssistantState.PROCESSING:
            self._raw_answer_text_was_streamed = False
            self.mic_vu_bar.setValue(-60)
            self.mic_status_lbl.setText("Thinking (Local)" if is_local else "Thinking")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_AURA_MAGENTA}; font-weight: 600; font-size: 11px;")
            self._update_shortcut_badge()
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText("Thinking on-device..." if is_local else "Thinking...")
            self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {COLOR_AURA_MAGENTA}; background: transparent;")
            self._start_thinking_indicator(is_local)
        elif actual_state == AssistantState.SPEAKING:
            self._stop_thinking_indicator()
            self.mic_vu_bar.setValue(-60)
            self.mic_status_lbl.setText("Speaking (Local)" if is_local else "Speaking")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_AURA_LAVENDER}; font-weight: 600; font-size: 11px;")
            self._update_shortcut_badge()
        else:
            self._stop_thinking_indicator()
            self.mic_vu_bar.setValue(-60)
            self.mic_status_lbl.setText("Idle")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
            self._update_shortcut_badge()

        if hasattr(self, "taskbar"):
            badge_colors = {
                AssistantState.LISTENING: ("#FF9575", "Listening"),
                AssistantState.PROCESSING: ("#E860AC", "Thinking"),
                AssistantState.SPEAKING: ("#B87CF8", "Speaking"),
                AssistantState.ERROR: ("#FF5252", "Attention Required"),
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

    def update_mic_level(self, dbfs: float, is_clipping: bool):
        self.voice_orb.set_mic_level(dbfs)
        if self.controller.current_state != AssistantState.LISTENING:
            self.mic_vu_bar.setValue(-60)
            return
        self.mic_vu_bar.setValue(max(-60, min(0, int(dbfs))))

    def set_question_text(self, text: str):
        if text:
            if hasattr(self, "action_chip_lbl"):
                self.action_chip_lbl.hide()
                self.action_chip_lbl.setText("")
            self.q_text_lbl.setText(text)
            self.q_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_PRIMARY}; font-style: normal; padding-top: 2px; line-height: 1.45; border: none; background: transparent;")
            if (
                self.controller.current_state in (AssistantState.LISTENING, AssistantState.PROCESSING)
                and not getattr(self, "_raw_answer_text_was_streamed", False)
            ):
                self._typewriter_timer.stop()
                self.a_text_lbl.setTextFormat(Qt.PlainText)
                self.a_text_lbl.setText("Thinking...")
                self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {COLOR_AURA_MAGENTA}; background: transparent;")
            self.q_text_lbl.adjustSize()
            self.q_card.adjustSize()
            self.q_card.updateGeometry()

    def _format_rich_text(self, text: str) -> str:
        code_blocks = []

        def _extract_fence(match):
            lang = html.escape((match.group(1) or "").strip())
            body = html.escape(match.group(2).strip("\r\n"))
            header = f'<div style="color:#9D95B5;font-size:10px;margin-bottom:4px;">{lang}</div>' if lang else ""
            rendered = (
                f'<div style="background-color:#0B0813;border:1px solid rgba(184,124,248,0.28);'
                f'border-radius:8px;padding:8px 10px;margin:6px 0;font-family:Consolas,monospace;'
                f'font-size:13px;color:#E9D5FF;white-space:pre-wrap;">{header}{body}</div>'
            )
            idx = len(code_blocks)
            code_blocks.append(rendered)
            return f"@@CODEBLOCK{idx}@@"

        stashed = re.sub(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```", _extract_fence, text)
        escaped = html.escape(stashed)
        escaped = re.sub(
            r'`([^`]+)`',
            f'<span style="background-color: #161F3D; color: {COLOR_AURA_CYAN}; padding: 1px 6px; border-radius: 4px; font-family: Consolas, monospace; font-size: 13px; border: 1px solid rgba(34, 211, 238, 0.35);">\\1</span>',
            escaped
        )
        escaped = re.sub(
            r'\*\*([^*]+)\*\*',
            r'<strong style="color: #FFFFFF; font-weight: 700;">\1</strong>',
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

        if text in ("Thinking...", "...", "Answers will appear here concisely.") or text.startswith("✦"):
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(text)
            if text == "Thinking...":
                self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {COLOR_AURA_MAGENTA}; background: transparent;")
                is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
                self._start_thinking_indicator(is_local)
            elif text.startswith("✦"):
                self._stop_thinking_indicator()
                self.a_text_lbl.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {COLOR_AURA_LAVENDER}; background: transparent;")
            else:
                self._stop_thinking_indicator()
                self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 400; color: {COLOR_TEXT_SECONDARY}; background: transparent;")
            if hasattr(self, "a_scroll"):
                self.a_scroll.verticalScrollBar().setValue(0)
            return

        self._stop_thinking_indicator()
        if hasattr(self, "error_cta_row") and getattr(self.controller, "current_state", None) != AssistantState.ERROR:
            self.error_cta_row.hide()

        self._typewriter_timer.stop()
        self._typewriter_full_text = text
        self._typewriter_idx = 0
        self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 500; color: {COLOR_TEXT_PRIMARY}; font-style: normal; line-height: 1.45; background: transparent;")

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
        self._typewriter_timer.stop()
        self._raw_answer_text = partial_text
        self._typewriter_full_text = partial_text
        self._raw_answer_text_was_streamed = True
        self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 500; color: {COLOR_TEXT_PRIMARY}; font-style: normal; line-height: 1.45; background: transparent;")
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
            vector_icon("volume" if checked else "volume_off", "#00E676" if checked else COLOR_AURA_LAVENDER, 14)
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
        if a_now and a_now not in ("Thinking...", "...", "Answers will appear here concisely.") and not a_now.startswith("✦"):
            act_txt = self.action_chip_lbl.text().replace("⚡ Executed: ", "") if (hasattr(self, "action_chip_lbl") and not self.action_chip_lbl.isHidden()) else ""
            if not self._session_turns or self._session_turns[-1][0] != q_now or self._session_turns[-1][1] != a_now:
                self._session_turns.append((q_now, a_now, act_txt))
                if len(self._session_turns) > 20:
                    self._session_turns = self._session_turns[-20:]
            self._current_turn_idx = len(self._session_turns) - 1
            self._update_turn_nav()
            QTimer.singleShot(120, self._refresh_recent_conversations)

        self.a_text_lbl.adjustSize()
        self._scroll_answer_to_bottom()

    def _on_replay_clicked(self):
        if hasattr(self.controller, "replay_last_response"):
            if self.controller.replay_last_response():
                self.btn_replay_answer.setText(" Playing...")
                QTimer.singleShot(2200, lambda: self.btn_replay_answer.setText(" Replay"))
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
        self.btn_replay_answer.setEnabled(False)
        self.btn_replay_answer.setText(" Replay")
        self.q_text_lbl.setText("Hold your shortcut button and ask a question...")
        self.q_text_lbl.setStyleSheet("font-size: 13px; color: #86868B; background: transparent;")
        self.a_text_lbl.setTextFormat(Qt.PlainText)
        self.a_text_lbl.setText("✦ New topic started. Context flushed and ready.")
        self.a_text_lbl.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {COLOR_AURA_LAVENDER}; background: transparent;")
        self._refresh_recent_conversations()

    def _copy_answer_to_clipboard(self):
        text = (self._raw_answer_text or self.a_text_lbl.text()).strip()
        if text and text not in ("Answers will appear here concisely.", "Thinking...", "..."):
            QApplication.clipboard().setText(text)
            self.btn_copy_answer.setText("✓ Copied")
            QTimer.singleShot(1500, lambda: self.btn_copy_answer.setText(" Copy"))

    def _paste_answer_to_selection(self):
        text = (self._raw_answer_text or self.a_text_lbl.text()).strip()
        if not text or text in ("Answers will appear here concisely.", "Thinking...", "..."):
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
        if hasattr(self, "local_voice_pill"):
            try:
                from ai.local_engine import get_local_piper_voice_info
                vid = settings_manager.get("ai.local_voice", "en_US-amy-medium")
                short_name = get_local_piper_voice_info(vid).get("label", "Amy").split("(")[0].strip()
                self.local_voice_pill.setText(f"🎙️ {short_name} · Piper (Offline)")
            except Exception:
                self.local_voice_pill.setText("🎙️ Piper Neural (Offline)")
        if hasattr(self, "combo_voice") and hasattr(self, "local_voice_pill"):
            self.combo_voice.setVisible(not is_local)
            self.local_voice_pill.setVisible(is_local)
        if hasattr(self, "sidebar_mode_lbl"):
            self.sidebar_mode_lbl.setText("Offline · Local Model" if is_local else "API Key · Gemini Live")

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
        shortcut_name = str(settings_manager.get("shortcut.key_name", "F8") or "F8")
        if shortcut_name.startswith("Key(") or shortcut_name.startswith("0x"):
            try:
                from keyboard.key_detector import get_key_name
                vk = settings_manager.get("shortcut.vk_code", 0)
                if not vk:
                    m = re.search(r"0x([0-9A-Fa-f]+)", shortcut_name)
                    if m:
                        vk = int(m.group(1), 16)
                if vk:
                    shortcut_name = get_key_name(int(vk))
            except Exception:
                pass
        mode = settings_manager.get("interaction_mode", "push_to_talk")
        action = "Hold" if mode == "push_to_talk" else "Press"
        self.shortcut_hint_lbl.setText(f"{action}  {shortcut_name}  or Tap to Speak")
        if hasattr(self, "sidebar_hotkey_lbl"):
            self.sidebar_hotkey_lbl.setText(f"Hotkey: {shortcut_name} · Ready")

    def show_action_toast(self, action_text: str):
        if not action_text or not hasattr(self, "conn_pill"):
            return
        self._action_toast_active = True
        self.conn_pill.setText(f"⚡ {action_text}")
        self.conn_pill.setStyleSheet("""
            background-color: rgba(0, 230, 118, 0.18); color: #00E676; font-size: 11px; font-weight: 700;
            padding: 4px 11px; border-radius: 11px; border: 1px solid rgba(0, 230, 118, 0.45);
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
        is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
        if is_local:
            try:
                from ai.local_engine import local_engine
                tier = getattr(local_engine, "_loaded_llm_tier", "") or "1.5B"
                gpu = getattr(local_engine, "_active_gpu_name", "CPU") or "CPU"
                short_gpu = "RTX 5050" if "nvidia" in gpu.lower() or "vulkan" in gpu.lower() else "CPU"
                engine_tag = f"● {tier} · {short_gpu}"
            except Exception:
                engine_tag = "● Offline Engine"
        else:
            engine_tag = "● Gemini Live Ready"

        lat_val = None
        if latest and latest.keyup_to_first_audible_ms > 0:
            lat_val = f"{latest.keyup_to_first_audible_ms:.0f} ms"
            if hasattr(self, "insight_latency_lbl"):
                self.insight_latency_lbl.setText(lat_val)

        if hasattr(self, "insight_sys_lbl"):
            self.insight_sys_lbl.setText(f"CPU {metrics['cpu_percent']}% · RAM {metrics['ram_mb']} MB")

        if self._telemetry_expanded:
            lat_display = lat_val if lat_val else "-- ms"
            self.telemetry_pill.setText(
                f"{engine_tag} · Latency: {lat_display} · CPU: {metrics['cpu_percent']}% · RAM: {metrics['ram_mb']} MB"
            )
        else:
            lat_suffix = f" · {lat_val}" if lat_val else ""
            self.telemetry_pill.setText(f"{engine_tag}{lat_suffix}")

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
