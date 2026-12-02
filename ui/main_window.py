"""
Main Application Window for AURA (AURA).
Modern Windows 11 interface:
- Tier 1: Brand title, active status capsule, circular utility buttons (History, Settings, Minimize).
- Tier 2: Dedicated Control Strip with Voice Persona dropdown (nationality flags) & New Topic button.
- Fluid Siri / Wispr Flow Animated Voice Orb inside clickable Hero Card.
- Question transcription and Ultra-Concise AI answer card with Audio Replay, Copy, and Rich Text.
- Apple-style Minimalist Telemetry diagnostic capsule and frosted Emergency Stop pill.
"""

import logging
import time
import html
import re
from typing import Callable, Optional
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QProgressBar, QGraphicsDropShadowEffect,
    QSizePolicy, QApplication, QComboBox, QLineEdit, QScrollArea
)
from PySide6.QtCore import Qt, QTimer, Signal, QEvent
from PySide6.QtGui import QColor, QFont, QCloseEvent, QShortcut, QKeySequence
from controllers.push_to_talk import PushToTalkController, AssistantState
from settings.settings_manager import settings_manager
from diagnostics.performance_monitor import perf_monitor
from ui.voice_orb_widget import VoiceOrbWidget
from ui.segmented_switch import SegmentedEngineSwitch
from ui.ui_kit import apply_dark_dwm_frame, vector_icon, ensure_chevron_png
from ui.theme import (
    COLOR_BG_ROOT, COLOR_BG_CARD, COLOR_BG_CARD_RGBA, COLOR_BG_CARD_HOVER,
    COLOR_BG_INPUT, COLOR_BORDER_SUBTLE, COLOR_BORDER_MEDIUM, COLOR_BORDER_ACTIVE,
    COLOR_AURA_VIOLET, COLOR_AURA_INDIGO, COLOR_AURA_LAVENDER, COLOR_AURA_MAGENTA,
    COLOR_AURA_PEACH, COLOR_AURA_CORAL, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_TEXT_MUTED, COLOR_STATUS_IDLE, COLOR_STATUS_LISTENING, COLOR_STATUS_PROCESSING,
    COLOR_STATUS_SPEAKING, COLOR_STATUS_RECONNECTING, COLOR_STATUS_ERROR,
    FONT_FAMILY_PRIMARY, FONT_FAMILY_MONO
)

logger = logging.getLogger("AURA.MainWindow")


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
        self._history = []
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
    """Primary desktop user interface."""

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
        self.resize(560, 700)
        self.setMinimumSize(500, 620)

        self._telemetry_expanded = False
        self._zen_mode = False
        self._session_turns = []  # List of (question, answer, action_chip)
        self._current_turn_idx = -1
        self._raw_answer_text = ""
        self._raw_answer_text_was_streamed = False
        self._typewriter_full_text = ""
        self._typewriter_idx = 0
        self._ui_timers = {}  # timer_id -> (expire_monotonic, label)

        # Typewriter timer for progressive answer display
        self._typewriter_timer = QTimer(self)
        self._typewriter_timer.timeout.connect(self._on_typewriter_tick)

        # Live 1s countdown ticker for active timers (auto-stopped when empty)
        self._timer_ui_tick = QTimer(self)
        self._timer_ui_tick.timeout.connect(self._on_timer_ui_tick)

        # Luminous Violet & Cosmic Glass aesthetic stylesheet
        self.setStyleSheet(f"""
            QMainWindow {{
                background-color: {COLOR_BG_ROOT};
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
        self.update_state(self.controller.current_state, self.controller.status_message)
        apply_dark_dwm_frame(self)

        # Performance metrics refresh timer (every 1 second)
        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.timeout.connect(self._refresh_telemetry)
        self.telemetry_timer.start(1000)

    def _init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        # =====================================================================
        # 1. Tier 1 Header: Brand, Connection Capsule, and Utility Actions
        # =====================================================================
        tier1_bar = QHBoxLayout()
        tier1_bar.setContentsMargins(0, 0, 0, 0)
        tier1_bar.setSpacing(10)

        # Brand Title & Subtitle
        brand_box = QHBoxLayout()
        brand_box.setSpacing(10)

        app_logo_badge = QLabel()
        app_logo_badge.setPixmap(vector_icon("sparkles", COLOR_AURA_LAVENDER, 20).pixmap(20, 20))
        brand_box.addWidget(app_logo_badge)

        title_vbox = QVBoxLayout()
        title_vbox.setSpacing(1)
        app_title = QLabel("AURA")
        app_title.setStyleSheet("font-size: 18px; font-weight: 800; color: #FFFFFF; letter-spacing: 1.5px;")
        sub_title = QLabel("Voice Intelligence")
        sub_title.setStyleSheet(f"font-size: 10px; font-weight: 500; color: {COLOR_TEXT_SECONDARY}; letter-spacing: 0.5px;")
        title_vbox.addWidget(app_title)
        title_vbox.addWidget(sub_title)
        brand_box.addLayout(title_vbox)

        tier1_bar.addLayout(brand_box)

        # Connection Capsule (Luminous Violet Pill)
        self.conn_pill = QLabel("● Ready")
        self.conn_pill.setStyleSheet(f"""
            background-color: rgba(108, 56, 247, 0.16);
            color: {COLOR_AURA_LAVENDER};
            font-size: 11px;
            font-weight: 600;
            padding: 5px 12px;
            border-radius: 12px;
            border: 1px solid rgba(184, 124, 248, 0.35);
        """)
        tier1_bar.addWidget(self.conn_pill)

        tier1_bar.addStretch()

        # Circular Utility Buttons (Obsidian Glass with Lavender Hover)
        btn_circle_qss = f"""
            QPushButton {{
                background-color: #161122;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 14px;
                border-radius: 17px;
                border: 1px solid rgba(184, 124, 248, 0.20);
            }}
            QPushButton:hover {{
                background-color: #231A36;
                color: #FFFFFF;
                border: 1px solid rgba(184, 124, 248, 0.50);
            }}
            QPushButton:pressed {{
                background-color: #2F224A;
            }}
        """

        # Spotlight Bar circular button
        self.btn_spotlight = QPushButton()
        self.btn_spotlight.setIcon(vector_icon("sparkles", COLOR_AURA_LAVENDER, 16))
        self.btn_spotlight.setFixedSize(34, 34)
        self.btn_spotlight.setCursor(Qt.PointingHandCursor)
        self.btn_spotlight.setToolTip("Open Floating Spotlight Bar (Ctrl+Shift+Space)")
        self.btn_spotlight.setAccessibleName("Spotlight")
        self.btn_spotlight.setStyleSheet(btn_circle_qss)
        self.btn_spotlight.clicked.connect(self.open_spotlight_requested.emit)
        tier1_bar.addWidget(self.btn_spotlight)

        # Compact / Zen Mode Toggle circular button
        self.btn_zen = QPushButton()
        self.btn_zen.setIcon(vector_icon("zen", COLOR_TEXT_SECONDARY, 15))
        self.btn_zen.setFixedSize(34, 34)
        self.btn_zen.setCursor(Qt.PointingHandCursor)
        self.btn_zen.setToolTip("Toggle Compact Zen Mode")
        self.btn_zen.setAccessibleName("Zen Mode")
        self.btn_zen.setStyleSheet(btn_circle_qss)
        self.btn_zen.clicked.connect(self.toggle_zen_mode)
        tier1_bar.addWidget(self.btn_zen)

        # History circular button
        self.btn_history = QPushButton()
        self.btn_history.setIcon(vector_icon("history", COLOR_TEXT_PRIMARY, 16))
        self.btn_history.setFixedSize(34, 34)
        self.btn_history.setCursor(Qt.PointingHandCursor)
        self.btn_history.setToolTip("Conversation History (Ctrl+H)")
        self.btn_history.setAccessibleName("History")
        self.btn_history.setStyleSheet(btn_circle_qss)
        self.btn_history.clicked.connect(self.open_history_requested.emit)
        tier1_bar.addWidget(self.btn_history)

        # Settings circular button
        self.btn_settings = QPushButton()
        self.btn_settings.setIcon(vector_icon("settings", COLOR_TEXT_PRIMARY, 16))
        self.btn_settings.setFixedSize(34, 34)
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.setToolTip("Hardware & AURA Settings (Ctrl+,)")
        self.btn_settings.setAccessibleName("Settings")
        self.btn_settings.setStyleSheet(btn_circle_qss)
        self.btn_settings.clicked.connect(self.open_settings_requested.emit)
        tier1_bar.addWidget(self.btn_settings)

        # Minimize to Tray circular button
        self.btn_minimize = QPushButton()
        self.btn_minimize.setIcon(vector_icon("minimize", COLOR_TEXT_SECONDARY, 15))
        self.btn_minimize.setFixedSize(34, 34)
        self.btn_minimize.setCursor(Qt.PointingHandCursor)
        self.btn_minimize.setToolTip("Minimize to System Tray (Esc / Ctrl+M)")
        self.btn_minimize.setStyleSheet(btn_circle_qss)
        self.btn_minimize.clicked.connect(self.hide)
        tier1_bar.addWidget(self.btn_minimize)

        main_layout.addLayout(tier1_bar)

        # =====================================================================
        # 2. Tier 2: Assistant Control Strip (Voice Persona & New Topic)
        # =====================================================================
        tier2_container = QFrame()
        tier2_container.setObjectName("Tier2Strip")
        tier2_container.setStyleSheet(f"""
            QFrame#Tier2Strip {{
                background-color: #130F1F;
                border-radius: 13px;
                border: 1px solid rgba(184, 124, 248, 0.18);
                border-top: 1px solid rgba(255, 255, 255, 0.08);
            }}
        """)
        tier2_layout = QHBoxLayout(tier2_container)
        tier2_layout.setContentsMargins(10, 5, 10, 5)
        tier2_layout.setSpacing(10)

        # Voice Persona Dropdown with Crisp Vector Chevron
        chevron_path = ensure_chevron_png("#9D95B5")
        self.combo_voice = QComboBox()
        self.combo_voice.setCursor(Qt.PointingHandCursor)
        self.combo_voice.setToolTip("Select Voice Persona & Accent directly from Front Panel")
        self.combo_voice.setStyleSheet(f"""
            QComboBox {{
                background-color: #1B152B;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 11px;
                font-weight: 600;
                padding: 5px 12px;
                border-radius: 9px;
                border: 1px solid rgba(184, 124, 248, 0.22);
            }}
            QComboBox:hover {{
                background-color: #241C38;
                color: #FFFFFF;
                border: 1px solid rgba(184, 124, 248, 0.45);
            }}
            QComboBox::drop-down {{
                border: none;
                width: 22px;
            }}
            QComboBox::down-arrow {{
                image: url({chevron_path});
                width: 12px;
                height: 12px;
                margin-right: 4px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #1B152B;
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(184, 124, 248, 0.30);
                selection-background-color: {COLOR_AURA_VIOLET};
                selection-color: #FFFFFF;
                border-radius: 8px;
                padding: 4px;
                outline: none;
            }}
        """)

        def _get_flag(accent_str: str) -> str:
            acc = accent_str.lower()
            if "india" in acc:
                return "🇮🇳"
            elif "america" in acc or "us" in acc:
                return "🇺🇸"
            elif "brit" in acc or "uk" in acc:
                return "🇬🇧"
            elif "austra" in acc:
                return "🇦🇺"
            return "🎙️"

        from ai.prompt_config import VOICE_PROFILES, DEFAULT_VOICE
        for profile in VOICE_PROFILES:
            v_name = profile.get("voice_name", profile.get("id"))
            accent = profile.get("accent", "")
            gender = profile.get("gender", "")
            flag = _get_flag(accent)
            region = accent.split()[0] if accent else ""
            desc = f"{region} {gender}".strip()
            label = f"{flag} {v_name} ({desc})" if desc else f"{flag} {v_name}"
            self.combo_voice.addItem(label, userData=profile)

        cur_voice = settings_manager.get("ai.voice", DEFAULT_VOICE)
        for i in range(self.combo_voice.count()):
            p_data = self.combo_voice.itemData(i)
            if p_data and isinstance(p_data, dict):
                if cur_voice in (p_data.get("id"), p_data.get("voice_name")):
                    self.combo_voice.setCurrentIndex(i)
                    break

        self.combo_voice.currentIndexChanged.connect(self._on_front_voice_changed)
        tier2_layout.addWidget(self.combo_voice, 1)

        # Mode-aware offline voice pill shown when Model (Local) is active
        self.local_voice_pill = QLabel("🎙️ Piper Neural (Offline)")
        self.local_voice_pill.setToolTip("Offline mode speaks using local Piper Neural ONNX voice (en_US-amy-medium)")
        self.local_voice_pill.setStyleSheet(f"""
            background-color: #1B152B;
            color: {COLOR_AURA_LAVENDER};
            font-size: 11px;
            font-weight: 600;
            padding: 5px 12px;
            border-radius: 9px;
            border: 1px solid rgba(184, 124, 248, 0.28);
        """)
        self.local_voice_pill.hide()
        tier2_layout.addWidget(self.local_voice_pill, 1)

        # Segmented Engine Switch [ Model | API Key ] (Matches reference design)
        cur_engine = settings_manager.get("ai.engine_mode", "cloud")
        self.engine_switch = SegmentedEngineSwitch(current_mode=cur_engine, parent=self)
        self.engine_switch.mode_changed.connect(self._on_engine_switch_toggled)
        self.engine_pill = self.engine_switch  # Backward-compatible alias
        tier2_layout.addWidget(self.engine_switch)

        # New Topic Button (Royal Violet Pill)
        self.btn_new_topic = QPushButton("✦ New Topic")
        self.btn_new_topic.setCursor(Qt.PointingHandCursor)
        self.btn_new_topic.setToolTip("Start a fresh topic and flush Gemini Live context (Ctrl+N)")
        self.btn_new_topic.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(108, 56, 247, 0.18);
                color: {COLOR_AURA_LAVENDER};
                font-size: 11px;
                font-weight: 600;
                padding: 5px 14px;
                border-radius: 9px;
                border: 1px solid rgba(184, 124, 248, 0.35);
            }}
            QPushButton:hover {{
                background-color: rgba(108, 56, 247, 0.32);
                color: #FFFFFF;
                border: 1px solid rgba(184, 124, 248, 0.65);
            }}
            QPushButton:pressed {{
                background-color: rgba(81, 34, 229, 0.45);
            }}
        """)
        self.btn_new_topic.clicked.connect(self._on_new_topic_clicked)
        tier2_layout.addWidget(self.btn_new_topic)

        # Shortcuts
        self.shortcut_new_topic = QShortcut(QKeySequence("Ctrl+N"), self)
        self.shortcut_new_topic.activated.connect(self._on_new_topic_clicked)

        self.shortcut_history = QShortcut(QKeySequence("Ctrl+H"), self)
        self.shortcut_history.activated.connect(self.open_history_requested.emit)

        self.shortcut_settings = QShortcut(QKeySequence("Ctrl+,"), self)
        self.shortcut_settings.activated.connect(self.open_settings_requested.emit)

        main_layout.addWidget(tier2_container)

        # =====================================================================
        # 2.5 Active Countdown Timer Capsule (Hidden unless a timer is running)
        # =====================================================================
        self.timer_badge_frame = QFrame()
        self.timer_badge_frame.setStyleSheet("""
            QFrame {
                background-color: rgba(108, 56, 247, 0.14);
                border-radius: 10px;
                border: 1px solid rgba(184, 124, 248, 0.35);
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
        self.btn_cancel_timer.setToolTip("Cancel active timer")
        self.btn_cancel_timer.setStyleSheet("""
            QPushButton {
                background-color: rgba(232, 96, 172, 0.16);
                color: #E860AC;
                font-size: 10px;
                font-weight: 700;
                padding: 2px 10px;
                border-radius: 8px;
                border: 1px solid rgba(232, 96, 172, 0.35);
            }
            QPushButton:hover {
                background-color: rgba(232, 96, 172, 0.30);
                color: #FFFFFF;
            }
        """)
        self.btn_cancel_timer.clicked.connect(self._on_cancel_timer_clicked)
        timer_row.addWidget(self.btn_cancel_timer)
        self.timer_badge_frame.hide()
        main_layout.addWidget(self.timer_badge_frame)

        # =====================================================================
        # 3. Center Hero Card with Fluid 3D Animated Voice Orb
        # =====================================================================
        self.hero_card = ClickableHeroCard(
            on_press=self._on_hero_press,
            on_release=self._on_hero_release
        )
        self.hero_card.setObjectName("HeroCard")
        self.hero_card.setFixedHeight(152)
        self.hero_card.setStyleSheet(f"""
            QFrame#HeroCard {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1A142D, stop:1 #0F0B19);
                border-radius: 20px;
                border: 1px solid rgba(184, 124, 248, 0.26);
                border-top: 1px solid rgba(255, 255, 255, 0.12);
            }}
            QFrame#HeroCard:hover {{
                background: #1F1736;
                border: 1px solid {COLOR_AURA_VIOLET};
                border-top: 1px solid rgba(255, 255, 255, 0.16);
            }}
        """)
        self.hero_glow = QGraphicsDropShadowEffect(self.hero_card)
        self.hero_glow.setBlurRadius(28)
        self.hero_glow.setOffset(0, 4)
        self.hero_glow.setColor(QColor(108, 56, 247, 70))
        self.hero_card.setGraphicsEffect(self.hero_glow)
        hero_layout = QVBoxLayout(self.hero_card)
        hero_layout.setAlignment(Qt.AlignCenter)
        hero_layout.setContentsMargins(12, 10, 12, 10)
        hero_layout.setSpacing(6)

        # Fluid 3D Animated Voice Orb
        self.voice_orb = VoiceOrbWidget(self.hero_card)
        hero_layout.addWidget(self.voice_orb, 0, Qt.AlignCenter)

        # Backward compatibility label (hidden)
        self.state_icon_lbl = QLabel("")
        self.state_icon_lbl.hide()

        self.state_title_lbl = QLabel("Ready")
        self.state_title_lbl.setAlignment(Qt.AlignCenter)
        self.state_title_lbl.setStyleSheet(f"font-size: 21px; font-weight: 700; color: {COLOR_AURA_LAVENDER}; border: none; background: transparent;")
        hero_layout.addWidget(self.state_title_lbl)

        self.shortcut_hint_lbl = QLabel("[ Hold F8 or Click to Speak ]")
        self.shortcut_hint_lbl.setAlignment(Qt.AlignCenter)
        self.shortcut_hint_lbl.setStyleSheet(f"""
            background-color: rgba(108, 56, 247, 0.16);
            color: {COLOR_AURA_LAVENDER};
            font-size: 11px;
            font-weight: 600;
            padding: 3px 14px;
            border-radius: 11px;
            border: 1px solid rgba(184, 124, 248, 0.35);
        """)
        hero_layout.addWidget(self.shortcut_hint_lbl)

        main_layout.addWidget(self.hero_card)

        # =====================================================================
        # 4. Live Microphone Activity Audio Line
        # =====================================================================
        self.meter_row_widget = QWidget()
        self.meter_row_widget.setStyleSheet("background: transparent;")
        meter_row = QHBoxLayout(self.meter_row_widget)
        meter_row.setContentsMargins(0, 0, 0, 0)
        meter_row.setSpacing(10)
        self.mic_icon = QLabel()
        self.mic_icon.setPixmap(vector_icon("mic", COLOR_TEXT_SECONDARY, 14).pixmap(14, 14))
        meter_row.addWidget(self.mic_icon)

        self.mic_vu_bar = QProgressBar()
        self.mic_vu_bar.setRange(-60, 0)
        self.mic_vu_bar.setValue(-60)
        self.mic_vu_bar.setTextVisible(False)
        self.mic_vu_bar.setFixedHeight(5)
        self.mic_vu_bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: #130F1F;
                border-radius: 2px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {COLOR_AURA_VIOLET}, stop:0.70 {COLOR_AURA_LAVENDER}, stop:0.88 {COLOR_AURA_MAGENTA}, stop:1.0 {COLOR_AURA_PEACH});
                border-radius: 2px;
            }}
        """)
        meter_row.addWidget(self.mic_vu_bar)

        self.mic_status_lbl = QLabel("Idle")
        self.mic_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px; font-weight: 500; min-width: 50px;")
        meter_row.addWidget(self.mic_status_lbl)

        main_layout.addWidget(self.meter_row_widget)

        # =====================================================================
        # 5. Transcription Cards: You Asked & AURA Answer
        # =====================================================================
        # Question Card
        self.q_card = QFrame()
        self.q_card.setObjectName("QuestionCard")
        self.q_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        self.q_card.setMinimumHeight(75)
        self.q_card.setStyleSheet(f"""
            QFrame#QuestionCard {{
                background-color: {COLOR_BG_CARD_RGBA};
                border-radius: 16px;
                border: 1px solid rgba(184, 124, 248, 0.18);
                border-top: 1px solid rgba(255, 255, 255, 0.08);
            }}
        """)
        q_layout = QVBoxLayout(self.q_card)
        q_layout.setContentsMargins(16, 14, 16, 14)
        q_layout.setSpacing(6)

        q_hdr = QLabel("YOU ASKED")
        q_hdr.setStyleSheet(f"font-size: 10px; font-weight: 700; color: {COLOR_TEXT_SECONDARY}; letter-spacing: 1.5px; border: none; background: transparent;")
        q_layout.addWidget(q_hdr)

        self.q_text_lbl = QLabel("Hold shortcut key or click card to ask a question...")
        self.q_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_PRIMARY}; padding-top: 2px; line-height: 1.4; border: none; background: transparent;")
        self.q_text_lbl.setWordWrap(True)
        self.q_text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.q_text_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        q_layout.addWidget(self.q_text_lbl)
        main_layout.addWidget(self.q_card)

        # Answer Card (AURA)
        self.a_card = QFrame()
        self.a_card.setObjectName("AnswerCard")
        self.a_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.a_card.setMinimumHeight(120)
        self.a_card.setMaximumHeight(240)
        self.a_card.setStyleSheet(f"""
            QFrame#AnswerCard {{
                background-color: rgba(24, 18, 40, 0.88);
                border-radius: 16px;
                border: 1px solid rgba(184, 124, 248, 0.28);
                border-top: 1px solid rgba(255, 255, 255, 0.10);
            }}
        """)
        a_layout = QVBoxLayout(self.a_card)
        a_layout.setContentsMargins(16, 12, 12, 12)
        a_layout.setSpacing(6)

        a_hdr_row = QHBoxLayout()
        a_hdr = QLabel("AURA")
        a_hdr.setStyleSheet(f"font-size: 10px; font-weight: 800; color: {COLOR_AURA_LAVENDER}; letter-spacing: 2px; border: none; background: transparent;")
        a_hdr_row.addWidget(a_hdr)

        # Multi-turn history stepper inside current topic
        nav_pill_qss = """
            QPushButton {
                background-color: #1C152D;
                color: #9D95B5;
                font-size: 10px;
                font-weight: 700;
                padding: 2px 7px;
                border-radius: 7px;
                border: 1px solid rgba(184, 124, 248, 0.22);
            }
            QPushButton:hover { color: #FFFFFF; border-color: rgba(184, 124, 248, 0.50); }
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

        # Audio Replay Button
        self.btn_replay_answer = QPushButton(" Replay")
        self.btn_replay_answer.setIcon(vector_icon("volume", COLOR_AURA_LAVENDER, 12))
        self.btn_replay_answer.setCursor(Qt.PointingHandCursor)
        self.btn_replay_answer.setToolTip("Replay voice answer aloud (Ctrl+R)")
        self.btn_replay_answer.setStyleSheet(f"""
            QPushButton {{
                background-color: #1C152D;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 10px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 9999px;
                border: 1px solid rgba(184, 124, 248, 0.22);
            }}
            QPushButton:hover {{
                background-color: #271E3E;
                color: {COLOR_AURA_LAVENDER};
                border: 1px solid rgba(184, 124, 248, 0.50);
            }}
        """)
        self.btn_replay_answer.clicked.connect(self._on_replay_clicked)
        a_hdr_row.addWidget(self.btn_replay_answer)

        # Copy Button
        self.btn_copy_answer = QPushButton(" Copy")
        self.btn_copy_answer.setIcon(vector_icon("copy", COLOR_TEXT_SECONDARY, 12))
        self.btn_copy_answer.setCursor(Qt.PointingHandCursor)
        self.btn_copy_answer.setToolTip("Copy answer text to clipboard")
        self.btn_copy_answer.setStyleSheet(self.btn_replay_answer.styleSheet())
        self.btn_copy_answer.clicked.connect(self._copy_answer_to_clipboard)
        a_hdr_row.addWidget(self.btn_copy_answer)

        # Paste Back / Replace Selection Button
        self.btn_paste_answer = QPushButton(" Paste")
        self.btn_paste_answer.setIcon(vector_icon("paste", COLOR_TEXT_SECONDARY, 12))
        self.btn_paste_answer.setCursor(Qt.PointingHandCursor)
        self.btn_paste_answer.setToolTip("Copy answer and paste into the active window behind AURA")
        self.btn_paste_answer.setStyleSheet(self.btn_replay_answer.styleSheet())
        self.btn_paste_answer.clicked.connect(self._paste_answer_to_selection)
        a_hdr_row.addWidget(self.btn_paste_answer)
        a_layout.addLayout(a_hdr_row)

        self.a_scroll = QScrollArea()
        self.a_scroll.setWidgetResizable(True)
        self.a_scroll.setFrameShape(QFrame.NoFrame)
        self.a_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.a_scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical {
                background: transparent;
                width: 6px;
                margin: 2px 0;
            }
            QScrollBar::handle:vertical {
                background: rgba(184, 124, 248, 0.35);
                border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(184, 124, 248, 0.65);
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

        self.a_text_lbl = QLabel("Answers will appear here concisely.")
        self.a_text_lbl.setStyleSheet(f"font-size: 15px; font-weight: 500; color: {COLOR_TEXT_PRIMARY}; padding-top: 2px; padding-right: 4px; line-height: 1.45; background: transparent;")
        self.a_text_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.a_text_lbl.setWordWrap(True)
        self.a_text_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.a_text_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.a_scroll.setWidget(self.a_text_lbl)
        a_layout.addWidget(self.a_scroll, 1)

        # Persistent inline action execution badge inside the reply card
        self.action_chip_lbl = QLabel("")
        self.action_chip_lbl.setStyleSheet(
            "background-color: rgba(0, 230, 118, 0.14); color: #34D399; "
            "font-size: 11px; font-weight: 600; padding: 3px 10px; "
            "border-radius: 8px; border: 1px solid rgba(0, 230, 118, 0.32);"
        )
        self.action_chip_lbl.hide()
        a_layout.addWidget(self.action_chip_lbl, 0, Qt.AlignLeft)

        # Inline Error Recovery CTA Row (visible when state is ERROR)
        self.error_cta_row = QWidget()
        self.error_cta_row.setStyleSheet("background: transparent;")
        cta_layout = QHBoxLayout(self.error_cta_row)
        cta_layout.setContentsMargins(0, 4, 0, 0)
        cta_layout.setSpacing(8)

        self.btn_error_settings = QPushButton("⚙ Open Settings")
        self.btn_error_settings.setCursor(Qt.PointingHandCursor)
        self.btn_error_settings.setStyleSheet("""
            QPushButton {
                background-color: rgba(108, 56, 247, 0.22);
                color: #B87CF8;
                font-size: 11px;
                font-weight: 600;
                padding: 4px 12px;
                border-radius: 9px;
                border: 1px solid rgba(184, 124, 248, 0.45);
            }
            QPushButton:hover { background-color: rgba(108, 56, 247, 0.38); color: #FFFFFF; }
        """)
        self.btn_error_settings.clicked.connect(self.open_settings_requested.emit)
        cta_layout.addWidget(self.btn_error_settings)

        self.btn_error_local = QPushButton("💻 Switch to Offline Model")
        self.btn_error_local.setCursor(Qt.PointingHandCursor)
        self.btn_error_local.setStyleSheet("""
            QPushButton {
                background-color: rgba(0, 230, 118, 0.14);
                color: #00E676;
                font-size: 11px;
                font-weight: 600;
                padding: 4px 12px;
                border-radius: 9px;
                border: 1px solid rgba(0, 230, 118, 0.40);
            }
            QPushButton:hover { background-color: rgba(0, 230, 118, 0.28); color: #FFFFFF; }
        """)
        self.btn_error_local.clicked.connect(self._on_error_switch_local)
        cta_layout.addWidget(self.btn_error_local)
        cta_layout.addStretch()
        self.error_cta_row.hide()
        a_layout.addWidget(self.error_cta_row)

        main_layout.addWidget(self.a_card, 1)

        # Shortcut for Audio Replay: Ctrl+R
        self.shortcut_replay = QShortcut(QKeySequence("Ctrl+R"), self)
        self.shortcut_replay.activated.connect(self._on_replay_clicked)

        # =====================================================================
        # 5.4 Quick Action Suggestion Chips (1-Click Prompts)
        # =====================================================================
        self.quick_chips_row = QWidget()
        chips_layout = QHBoxLayout(self.quick_chips_row)
        chips_layout.setContentsMargins(0, 0, 0, 0)
        chips_layout.setSpacing(6)

        chip_defs = [
            ("🖥 Read Screen", "What is on my screen?"),
            ("✨ Selection", "Explain my selection"),
            ("📋 Clipboard", "Summarize what I copied"),
            ("⏱ 5m Timer", "Set a 5 minute timer"),
            ("📂 Downloads", "Open downloads folder"),
        ]
        self.quick_action_chips = []
        chip_qss = f"""
            QPushButton {{
                background-color: #161122;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 10px;
                font-weight: 600;
                padding: 4px 10px;
                border-radius: 10px;
                border: 1px solid rgba(184, 124, 248, 0.20);
            }}
            QPushButton:hover {{
                background-color: #231A36;
                color: {COLOR_AURA_LAVENDER};
                border: 1px solid rgba(184, 124, 248, 0.50);
            }}
        """
        for label, prompt_cmd in chip_defs:
            btn = QPushButton(label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(f"Run: '{prompt_cmd}'")
            btn.setStyleSheet(chip_qss)
            btn.clicked.connect(lambda _checked=False, p=prompt_cmd: self._on_quick_chip_clicked(p))
            chips_layout.addWidget(btn)
            self.quick_action_chips.append(btn)
        chips_layout.addStretch()
        main_layout.addWidget(self.quick_chips_row)

        # =====================================================================
        # 5.5 Silent / Quick Type-to-Ask Input Bar (Ctrl+T)
        # =====================================================================
        input_frame = QFrame()
        input_frame.setObjectName("SilentInputFrame")
        input_frame.setStyleSheet("""
            QFrame#SilentInputFrame {
                background-color: #130F1F;
                border-radius: 13px;
                border: 1px solid rgba(184, 124, 248, 0.22);
                border-top: 1px solid rgba(255, 255, 255, 0.08);
            }
        """)
        input_row = QHBoxLayout(input_frame)
        input_row.setContentsMargins(10, 4, 6, 4)
        input_row.setSpacing(6)

        self.text_input = HistoryLineEdit()
        self.text_input.setPlaceholderText("Type a question, command, or timer silently (Ctrl+T · ↑/↓ history)...")
        self.text_input.setStyleSheet(f"""
            QLineEdit {{
                background: transparent;
                border: none;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 12px;
                padding: 4px 2px;
            }}
        """)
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
            QPushButton {
                background-color: #1B152B;
                color: #B87CF8;
                border-radius: 8px;
                border: 1px solid rgba(184, 124, 248, 0.22);
            }
            QPushButton:checked {
                background-color: rgba(0, 230, 118, 0.16);
                color: #00E676;
                border: 1px solid rgba(0, 230, 118, 0.45);
            }
        """)
        input_row.addWidget(self.btn_text_voice_toggle)

        self.btn_send_text = QPushButton()
        self.btn_send_text.setIcon(vector_icon("send", "#FFFFFF", 14))
        self.btn_send_text.setFixedSize(30, 26)
        self.btn_send_text.setCursor(Qt.PointingHandCursor)
        self.btn_send_text.setToolTip("Send typed query (Enter)")
        self.btn_send_text.clicked.connect(self._on_text_query_submit)
        self.btn_send_text.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_AURA_VIOLET};
                color: #FFFFFF;
                border-radius: 8px;
                border: none;
            }}
            QPushButton:hover {{
                background-color: #7D4DF9;
            }}
        """)
        input_row.addWidget(self.btn_send_text)
        main_layout.addWidget(input_frame)

        self.shortcut_focus_input = QShortcut(QKeySequence("Ctrl+T"), self)
        self.shortcut_focus_input.activated.connect(self.text_input.setFocus)

        self.shortcut_explain_selection = QShortcut(QKeySequence("Ctrl+Shift+S"), self)
        self.shortcut_explain_selection.activated.connect(lambda: self._on_quick_chip_clicked("Explain my selection"))

        main_layout.addStretch()

        # =====================================================================
        # 6. Bottom Minimalist Telemetry & Emergency Stop Bar
        # =====================================================================
        bottom_bar = QHBoxLayout()

        # Interactive Apple Diagnostic Capsule (Click to expand detailed breakdown)
        self.telemetry_pill = QPushButton("⚡ Latency: -- ms | CPU: 0% | RAM: -- MB")
        self.telemetry_pill.setCursor(Qt.PointingHandCursor)
        self.telemetry_pill.setToolTip("System & Latency Diagnostics (Click to toggle detailed metrics)")
        self.telemetry_pill.setStyleSheet(f"""
            QPushButton {{
                background-color: #130F1F;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 11px;
                font-weight: 500;
                padding: 5px 12px;
                border-radius: 12px;
                border: 1px solid rgba(184, 124, 248, 0.18);
                text-align: left;
            }}
            QPushButton:hover {{
                background-color: #1C152D;
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(184, 124, 248, 0.40);
            }}
        """)
        self.telemetry_pill.clicked.connect(self._toggle_telemetry_expansion)
        bottom_bar.addWidget(self.telemetry_pill)

        bottom_bar.addStretch()

        # Modernized Frosted Rose Emergency Stop Capsule with [Esc] shortcut
        self.btn_stop = QPushButton(" Stop [Esc]")
        self.btn_stop.setIcon(vector_icon("stop", "#E860AC", 12))
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setToolTip("Instantly abort speech generation and active playback (Esc)")
        self.btn_stop.setStyleSheet("""
            QPushButton {
                background-color: rgba(232, 96, 172, 0.15);
                color: #E860AC;
                font-size: 11px;
                font-weight: 600;
                padding: 6px 16px;
                border-radius: 14px;
                border: 1px solid rgba(232, 96, 172, 0.35);
            }
            QPushButton:hover {
                background-color: rgba(232, 96, 172, 0.28);
                color: #FFFFFF;
                border: 1px solid #E860AC;
            }
            QPushButton:pressed {
                background-color: rgba(232, 96, 172, 0.40);
            }
        """)
        self.btn_stop.clicked.connect(self.emergency_stop_requested.emit)
        bottom_bar.addWidget(self.btn_stop)

        # Global Escape key shortcut for Emergency Stop
        self.shortcut_esc = QShortcut(QKeySequence("Esc"), self)
        self.shortcut_esc.activated.connect(self.emergency_stop_requested.emit)

        main_layout.addLayout(bottom_bar)

    def toggle_zen_mode(self):
        """Collapse or restore secondary cards for compact docked Zen Mode."""
        self._zen_mode = not self._zen_mode
        show_full = not self._zen_mode
        for widget_name in ("meter_row_widget", "q_card", "a_card", "quick_chips_row"):
            w = getattr(self, widget_name, None)
            if w is not None:
                w.setVisible(show_full)
        if hasattr(self, "btn_zen"):
            self.btn_zen.setIcon(vector_icon("zen", COLOR_AURA_LAVENDER if self._zen_mode else COLOR_TEXT_SECONDARY, 15))
        if self._zen_mode:
            self.setMinimumSize(460, 340)
            self.resize(self.width(), 360)
        else:
            self.setMinimumSize(500, 620)
            self.resize(max(self.width(), 560), 700)

    def _toggle_telemetry_expansion(self):
        """Toggle between compact latency capsule and full diagnostic breakdown."""
        self._telemetry_expanded = not self._telemetry_expanded
        self._refresh_telemetry()

    def _on_hero_press(self):
        """User pressed or clicked the hero card."""
        if self.controller.current_state == AssistantState.LISTENING:
            self.controller.on_key_up()
        elif self.controller.current_state in (AssistantState.IDLE, AssistantState.ERROR):
            self.controller.on_key_down()

    def _on_hero_release(self, hold_duration: float):
        """User released mouse on hero card."""
        if hold_duration >= 0.35:
            if self.controller.current_state == AssistantState.LISTENING:
                self.controller.on_key_up()

    def update_state(self, state: AssistantState, message: str = ""):
        """Update hero card styling, animated orb mode, and state capsules."""
        actual_state = state() if callable(state) else state
        actual_message = message() if callable(message) else (str(message) if message else "")

        state_configs = {
            AssistantState.IDLE: ("✦", "Ready", COLOR_AURA_LAVENDER, "rgba(108, 56, 247, 0.16)", COLOR_AURA_LAVENDER, "rgba(184, 124, 248, 0.35)"),
            AssistantState.LISTENING: ("🔴", "Listening...", COLOR_AURA_PEACH, "rgba(255, 149, 117, 0.18)", COLOR_AURA_PEACH, "rgba(255, 149, 117, 0.40)"),
            AssistantState.PROCESSING: ("✨", "Thinking...", COLOR_AURA_MAGENTA, "rgba(232, 96, 172, 0.18)", COLOR_AURA_MAGENTA, "rgba(232, 96, 172, 0.40)"),
            AssistantState.SPEAKING: ("🔊", "Speaking...", COLOR_AURA_LAVENDER, "rgba(108, 56, 247, 0.22)", COLOR_AURA_LAVENDER, "rgba(108, 56, 247, 0.50)"),
            AssistantState.RECONNECTING: ("🔄", "Connecting...", COLOR_AURA_PEACH, "rgba(255, 170, 138, 0.18)", COLOR_AURA_PEACH, "rgba(255, 170, 138, 0.40)"),
            AssistantState.ERROR: ("⚠️", "Attention Required", COLOR_STATUS_ERROR, "rgba(255, 82, 82, 0.18)", COLOR_STATUS_ERROR, "rgba(255, 82, 82, 0.40)"),
        }

        icon, title, hero_color, pill_bg, pill_fg, pill_border = state_configs.get(
            actual_state, ("✦", "Ready", COLOR_AURA_LAVENDER, "rgba(108, 56, 247, 0.16)", COLOR_AURA_LAVENDER, "rgba(184, 124, 248, 0.35)")
        )

        is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
        display_title = actual_message if actual_message and actual_state != AssistantState.IDLE else title
        if is_local and actual_state == AssistantState.IDLE:
            display_title = "Ready (Offline)"

        self.state_icon_lbl.setText(icon)
        self.state_title_lbl.setText(display_title)
        self.state_title_lbl.setStyleSheet(f"font-size: 21px; font-weight: 700; color: {hero_color}; border: none; background: transparent;")

        # Sync ambient glow behind HeroCard to current state hue
        if hasattr(self, "hero_glow"):
            glow_map = {
                AssistantState.IDLE: QColor(108, 56, 247, 72),
                AssistantState.LISTENING: QColor(255, 149, 117, 115),
                AssistantState.PROCESSING: QColor(232, 96, 172, 115),
                AssistantState.SPEAKING: QColor(162, 89, 255, 120),
                AssistantState.ERROR: QColor(255, 82, 82, 110),
            }
            self.hero_glow.setColor(glow_map.get(actual_state, QColor(108, 56, 247, 72)))

        # Sync animated voice orb
        self.voice_orb.set_state(actual_state)

        conn_text = f"● {title}"
        if is_local:
            conn_text = f"● {title} (Local)" if actual_state != AssistantState.IDLE else "● Ready (Offline)"

        if not getattr(self, "_action_toast_active", False):
            self.conn_pill.setText(conn_text)
            self.conn_pill.setStyleSheet(f"""
                background-color: {pill_bg};
                color: {pill_fg};
                font-size: 11px;
                font-weight: 600;
                padding: 5px 12px;
                border-radius: 12px;
                border: 1px solid {pill_border};
            """)

        if state == AssistantState.LISTENING:
            self.mic_status_lbl.setText("Recording (Local)" if is_local else "Recording")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_AURA_PEACH}; font-weight: 600; font-size: 11px;")
            self.shortcut_hint_lbl.setText("[ Tap or Release Key to Send ]")
            self.shortcut_hint_lbl.setStyleSheet(f"""
                background-color: rgba(255, 149, 117, 0.15);
                color: {COLOR_AURA_PEACH};
                font-size: 11px;
                font-weight: 600;
                padding: 3px 14px;
                border-radius: 11px;
                border: 1px solid rgba(255, 149, 117, 0.35);
            """)
            self.q_text_lbl.setText("Listening...")
            self.q_text_lbl.setStyleSheet(f"font-size: 14px; color: {COLOR_TEXT_SECONDARY}; font-style: italic; padding-top: 4px;")
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText("...")
            self.a_text_lbl.setStyleSheet(f"font-size: 16px; font-weight: 400; color: {COLOR_TEXT_MUTED}; padding-top: 4px;")
        elif state == AssistantState.PROCESSING:
            self.mic_vu_bar.setValue(-60)
            self.mic_status_lbl.setText("Thinking (Local)" if is_local else "Thinking")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_AURA_MAGENTA}; font-weight: 600; font-size: 11px;")
            self._update_shortcut_badge()
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText("Thinking on-device..." if is_local else "Thinking...")
            self.a_text_lbl.setStyleSheet(f"font-size: 16px; font-weight: 600; color: {COLOR_AURA_MAGENTA}; padding-top: 4px;")
        elif state == AssistantState.SPEAKING:
            self.mic_vu_bar.setValue(-60)
            self.mic_status_lbl.setText("Speaking (Local)" if is_local else "Speaking")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_AURA_LAVENDER}; font-weight: 600; font-size: 11px;")
            self._update_shortcut_badge()
        else:
            self.mic_vu_bar.setValue(-60)
            self.mic_status_lbl.setText("Idle")
            self.mic_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
            self._update_shortcut_badge()

        # Inline Error Recovery CTA visibility (#7)
        if hasattr(self, "error_cta_row"):
            if actual_state == AssistantState.ERROR:
                self.btn_error_local.setVisible(not is_local)
                self.error_cta_row.show()
            else:
                self.error_cta_row.hide()

    def update_mic_level(self, dbfs: float, is_clipping: bool):
        """Update live audio levels on both the animated ribbon and progress bar."""
        self.voice_orb.set_mic_level(dbfs)
        if self.controller.current_state != AssistantState.LISTENING:
            self.mic_vu_bar.setValue(-60)
            return
        val = max(-60, min(0, int(dbfs)))
        self.mic_vu_bar.setValue(val)

    def set_question_text(self, text: str):
        if text:
            if hasattr(self, "action_chip_lbl"):
                self.action_chip_lbl.hide()
                self.action_chip_lbl.setText("")
            self.q_text_lbl.setText(text)
            self.q_text_lbl.setStyleSheet("font-size: 14px; color: #E5E5EA; font-style: normal; padding-top: 2px; line-height: 1.4; border: none; background: transparent;")
            # When user speaks a new question during active turn, immediately clear prior answer
            if self.controller.current_state in (AssistantState.LISTENING, AssistantState.PROCESSING):
                self._typewriter_timer.stop()
                self.a_text_lbl.setTextFormat(Qt.PlainText)
                self.a_text_lbl.setText("Thinking...")
                self.a_text_lbl.setStyleSheet("font-size: 16px; font-weight: 600; color: #BF5AF2; padding-top: 4px;")
            self.q_text_lbl.adjustSize()
            self.q_card.adjustSize()
            self.q_card.updateGeometry()
            self.updateGeometry()

    def _format_rich_text(self, text: str) -> str:
        """Format fenced code blocks, inline code badges, bold markdown, and line breaks."""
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
        # Format inline `code` badges
        escaped = re.sub(
            r'`([^`]+)`',
            f'<span style="background-color: #211936; color: {COLOR_AURA_LAVENDER}; padding: 1px 6px; border-radius: 4px; font-family: Consolas, monospace; font-size: 14px; border: 1px solid rgba(184, 124, 248, 0.35);">\\1</span>',
            escaped
        )
        # Format **bold** text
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
        """Display newly received AI answer with smooth typewriter entry."""
        if not text:
            return

        self._raw_answer_text = text

        # Immediate display for states / system confirmations
        if text in ("Thinking...", "...", "Answers will appear here concisely.") or text.startswith("✦"):
            self._typewriter_timer.stop()
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(text)
            if text == "Thinking...":
                self.a_text_lbl.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {COLOR_AURA_MAGENTA}; padding-top: 4px; background: transparent;")
            elif text.startswith("✦"):
                self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 500; color: {COLOR_AURA_LAVENDER}; line-height: 1.4; background: transparent;")
            else:
                self.a_text_lbl.setStyleSheet(f"font-size: 15px; font-weight: 400; color: {COLOR_TEXT_SECONDARY}; padding-top: 4px; background: transparent;")
            if hasattr(self, "a_scroll"):
                self.a_scroll.verticalScrollBar().setValue(0)
            return

        if hasattr(self, "error_cta_row") and getattr(self.controller, "current_state", None) != AssistantState.ERROR:
            self.error_cta_row.hide()

        # Smooth progressive typewriter animation for AI answers
        self._typewriter_timer.stop()
        self._typewriter_full_text = text
        self._typewriter_idx = 0
        self.a_text_lbl.setStyleSheet(f"font-size: 15px; font-weight: 500; color: {COLOR_TEXT_PRIMARY}; font-style: normal; padding-top: 2px; line-height: 1.45; background: transparent;")

        # Immediately transition out of Thinking state when answer text arrives
        if self.controller.current_state == AssistantState.PROCESSING:
            self.controller.on_answer_ready()

        # If window is hidden (unit tests) or text is very short/rich, finalize immediately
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
        """Render live streaming LLM tokens smoothly without restarting typewriter animation."""
        if not partial_text:
            return
        self._typewriter_timer.stop()
        self._raw_answer_text = partial_text
        self._typewriter_full_text = partial_text
        self._raw_answer_text_was_streamed = True
        self.a_text_lbl.setStyleSheet(f"font-size: 15px; font-weight: 500; color: {COLOR_TEXT_PRIMARY}; font-style: normal; padding-top: 2px; line-height: 1.45; background: transparent;")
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
        """Quick recovery CTA to switch to Offline Model mode directly from error card."""
        if hasattr(self, "error_cta_row"):
            self.error_cta_row.hide()
        self.set_engine_mode("local")
        self.engine_mode_changed.emit("local")

    def add_active_timer(self, timer_id: str, duration_sec: float, label: str):
        """Display a live 1s ticking countdown capsule badge in MainWindow."""
        expire_ts = time.monotonic() + max(1.0, float(duration_sec))
        self._ui_timers[timer_id] = (expire_ts, (label or "Reminder").strip())
        self._on_timer_ui_tick()
        if hasattr(self, "_timer_ui_tick") and not self._timer_ui_tick.isActive():
            self._timer_ui_tick.start(1000)

    def remove_active_timer(self, timer_id: str):
        """Remove a finished or cancelled timer from the countdown badge."""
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
        expired_ids = [tid for tid, (exp, _) in self._ui_timers.items() if exp <= now]
        for tid in expired_ids:
            self._ui_timers.pop(tid, None)

        if not self._ui_timers:
            self.timer_badge_frame.hide()
            if hasattr(self, "_timer_ui_tick") and self._timer_ui_tick.isActive():
                self._timer_ui_tick.stop()
            return

        # Display soonest-expiring timer cleanly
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
        """Progressively reveal response text characters."""
        self._typewriter_idx += 2
        if self._typewriter_idx >= len(self._typewriter_full_text):
            self._finish_typewriter()
        else:
            partial = self._typewriter_full_text[:self._typewriter_idx]
            self.a_text_lbl.setTextFormat(Qt.PlainText)
            self.a_text_lbl.setText(partial)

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
        has_rich = "`" in a or "**" in a or "```" in a
        if has_rich:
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
        """Complete streaming and apply rich formatting."""
        self._typewriter_timer.stop()
        has_rich = "`" in self._typewriter_full_text or "**" in self._typewriter_full_text or "```" in self._typewriter_full_text
        if has_rich:
            formatted = self._format_rich_text(self._typewriter_full_text)
            self.a_text_lbl.setTextFormat(Qt.RichText)
            self.a_text_lbl.setText(formatted)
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

        self.a_text_lbl.adjustSize()
        self._scroll_answer_to_bottom()
        self.a_card.updateGeometry()
        self.updateGeometry()

    def _on_replay_clicked(self):
        """Replay the most recent vocal response aloud."""
        logger.info("Replay Voice Answer button clicked.")
        if hasattr(self.controller, "replay_last_response"):
            success = self.controller.replay_last_response()
            if success:
                self.btn_replay_answer.setText(" Playing...")
                QTimer.singleShot(2200, lambda: self.btn_replay_answer.setText(" Replay"))
        self.replay_answer_requested.emit()

    def _on_new_topic_clicked(self):
        logger.info("New Topic button clicked on Main Window.")
        self.new_topic_requested.emit()

    def reset_for_new_topic(self):
        """Reset question & answer cards and display fresh topic confirmation."""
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
        self.q_text_lbl.setStyleSheet("font-size: 14px; font-weight: 400; color: #86868B; line-height: 1.4;")
        self.q_card.adjustSize()
        self.q_card.updateGeometry()

        self.a_text_lbl.setTextFormat(Qt.PlainText)
        self.a_text_lbl.setText("✦ New topic started. Context flushed and ready.")
        self.a_text_lbl.setStyleSheet(f"font-size: 14px; font-weight: 500; color: {COLOR_AURA_LAVENDER}; line-height: 1.4;")
        self.a_card.adjustSize()
        self.a_card.updateGeometry()

        orig_text = self.conn_pill.text()
        orig_style = self.conn_pill.styleSheet()
        self.conn_pill.setText("✦ New Topic")
        self.conn_pill.setStyleSheet(f"""
            background-color: rgba(108, 56, 247, 0.25);
            color: {COLOR_AURA_LAVENDER};
            font-size: 11px;
            font-weight: 700;
            padding: 5px 14px;
            border-radius: 12px;
            border: 1px solid rgba(184, 124, 248, 0.50);
        """)
        QTimer.singleShot(1800, lambda: (self.conn_pill.setText(orig_text), self.conn_pill.setStyleSheet(orig_style)))

    def _copy_answer_to_clipboard(self):
        """Copy clean plain answer text to clipboard with interactive feedback."""
        text = self._raw_answer_text or self.a_text_lbl.text()
        text = text.strip()
        if text and text not in ("Answers will appear here concisely.", "Thinking...", "..."):
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            self.btn_copy_answer.setText("✓ Copied")
            self.btn_copy_answer.setStyleSheet(f"""
                QPushButton {{
                    background-color: rgba(108, 56, 247, 0.20);
                    color: {COLOR_AURA_LAVENDER};
                    font-size: 10px;
                    font-weight: 600;
                    padding: 3px 10px;
                    border-radius: 9999px;
                    border: 1px solid rgba(184, 124, 248, 0.45);
                }}
            """)
            QTimer.singleShot(1500, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self.btn_copy_answer.setText(" Copy")
        self.btn_copy_answer.setStyleSheet(f"""
            QPushButton {{
                background-color: #1C152D;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 10px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 9999px;
                border: 1px solid rgba(184, 124, 248, 0.22);
            }}
            QPushButton:hover {{
                background-color: #271E3E;
                color: #FFFFFF;
            }}
        """)

    def _on_front_voice_changed(self, index: int):
        profile = self.combo_voice.itemData(index)
        if profile and isinstance(profile, dict):
            voice_name = profile.get("id") or profile.get("voice_name")
            logger.info("Front panel voice changed to: %s", voice_name)
            self.voice_changed_requested.emit(voice_name)

    def refresh_voice_selection(self):
        """Update front panel voice combobox to match active settings."""
        from ai.prompt_config import DEFAULT_VOICE
        cur_voice = settings_manager.get("ai.voice", DEFAULT_VOICE)
        for i in range(self.combo_voice.count()):
            p_data = self.combo_voice.itemData(i)
            if p_data and isinstance(p_data, dict):
                if cur_voice in (p_data.get("id"), p_data.get("voice_name")):
                    self.combo_voice.blockSignals(True)
                    self.combo_voice.setCurrentIndex(i)
                    self.combo_voice.blockSignals(False)
                    break

    def _on_engine_switch_toggled(self, mode: str):
        """User toggled between Model (Local) and API Key (Cloud) on the home screen."""
        logger.info("Home screen segmented switch toggled to: %s", mode)
        self._sync_voice_mode_visibility(mode)
        self.engine_mode_changed.emit(mode)

    def _paste_answer_to_selection(self):
        """Copy answer text and paste it directly into the background active app."""
        text = (self._raw_answer_text or self.a_text_lbl.text()).strip()
        if not text or text in ("Answers will appear here concisely.", "Thinking...", "..."):
            return
        try:
            from ai.system_actions import action_dispatcher
            ok = action_dispatcher.replace_selection_with_text(text)
            if ok:
                self.btn_paste_answer.setText("✓ Pasted")
                QTimer.singleShot(1500, lambda: self.btn_paste_answer.setText("↳ Paste"))
        except Exception:
            pass

    def _sync_voice_mode_visibility(self, mode: str):
        """Show Cloud Gemini voices in API Key mode, or active Piper Neural voice badge in Model mode."""
        is_local = (mode == "local")
        if hasattr(self, "local_voice_pill"):
            try:
                from ai.local_engine import get_local_piper_voice_info
                vid = settings_manager.get("ai.local_voice", "en_US-amy-medium")
                vlabel = get_local_piper_voice_info(vid).get("label", "Amy")
                short_name = vlabel.split("(")[0].strip()
                self.local_voice_pill.setText(f"🎙️ {short_name} · Piper (Offline)")
            except Exception:
                self.local_voice_pill.setText("🎙️ Piper Neural (Offline)")
        if hasattr(self, "combo_voice") and hasattr(self, "local_voice_pill"):
            self.combo_voice.setVisible(not is_local)
            self.local_voice_pill.setVisible(is_local)

    def set_engine_mode(self, mode: str):
        """Programmatically update the segmented switch without firing duplicate signals."""
        if hasattr(self, "engine_switch"):
            self.engine_switch.set_mode(mode, emit_signal=False)
        self._sync_voice_mode_visibility(mode)

    def refresh_engine_mode_ui(self):
        """Update top-bar segmented switch based on active mode."""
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
        self.shortcut_hint_lbl.setStyleSheet(f"""
            background-color: rgba(108, 56, 247, 0.16);
            color: {COLOR_AURA_LAVENDER};
            font-size: 11px;
            font-weight: 600;
            padding: 3px 14px;
            border-radius: 11px;
            border: 1px solid rgba(184, 124, 248, 0.35);
        """)

    def show_action_toast(self, action_text: str):
        """Display an emerald confirmation pill in header and persist an inline chip inside AnswerCard."""
        if not action_text or not hasattr(self, "conn_pill"):
            return
        self._action_toast_active = True
        self.conn_pill.setText(f"⚡ {action_text}")
        self.conn_pill.setStyleSheet("""
            background-color: rgba(0, 230, 118, 0.18);
            color: #00E676;
            font-size: 11px;
            font-weight: 700;
            padding: 5px 12px;
            border-radius: 12px;
            border: 1px solid rgba(0, 230, 118, 0.45);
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
        """Update bottom product status pill (clean summary by default, full diagnostics on click)."""
        metrics = perf_monitor.get_system_metrics()
        latest = perf_monitor.get_latest_timings()
        is_local = (settings_manager.get("ai.engine_mode", "cloud") == "local")
        if is_local:
            try:
                from ai.local_engine import local_engine
                tier = getattr(local_engine, "_loaded_llm_tier", "") or "1.5B"
                gpu = getattr(local_engine, "_active_gpu_name", "CPU") or "CPU"
                short_gpu = "RTX 5050 Vulkan" if "nvidia" in gpu.lower() or "vulkan" in gpu.lower() else "CPU"
                engine_tag = f"● {tier} · {short_gpu}"
            except Exception:
                engine_tag = "● Offline GPU Engine"
        else:
            engine_tag = "● Gemini Live Ready"

        lat_val = None
        if latest and latest.keyup_to_first_audible_ms > 0:
            lat_val = f"{latest.keyup_to_first_audible_ms:.0f} ms"

        if self._telemetry_expanded:
            lat_display = lat_val if lat_val else "-- ms"
            self.telemetry_pill.setText(
                f"{engine_tag}  •  Latency: {lat_display}  •  CPU: {metrics['cpu_percent']}%  •  RAM: {metrics['ram_mb']} MB"
            )
        else:
            lat_suffix = f"  •  {lat_val}" if lat_val else ""
            self.telemetry_pill.setText(f"{engine_tag}{lat_suffix}")

    def hideEvent(self, event):
        """Pause telemetry timer when window is hidden to achieve true 0.0% CPU (80/20 Optimization #2)."""
        super().hideEvent(event)
        if hasattr(self, "telemetry_timer") and self.telemetry_timer.isActive():
            logger.debug("MainWindow hidden: pausing telemetry timer to conserve battery and CPU.")
            self.telemetry_timer.stop()

    def showEvent(self, event):
        """Apply Windows 11 DWM dark frame and resume telemetry timer when window is displayed."""
        super().showEvent(event)
        apply_dark_dwm_frame(self)
        if hasattr(self, "telemetry_timer") and not self.telemetry_timer.isActive():
            logger.debug("MainWindow shown: resuming telemetry timer.")
            self._refresh_telemetry()
            self.telemetry_timer.start(1000)

    def changeEvent(self, event):
        """Monitor window minimize/restore state transitions."""
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            if self.isMinimized() or self.isHidden():
                if hasattr(self, "telemetry_timer") and self.telemetry_timer.isActive():
                    self.telemetry_timer.stop()
            elif hasattr(self, "telemetry_timer") and not self.telemetry_timer.isActive() and self.isVisible():
                self._refresh_telemetry()
                self.telemetry_timer.start(1000)

    def closeEvent(self, event: QCloseEvent):
        """Minimize to tray on window close if setting enabled."""
        if settings_manager.get("system.minimize_to_tray", True):
            event.ignore()
            self.hide()
            self.minimized_to_tray_signal.emit()
        else:
            event.accept()
