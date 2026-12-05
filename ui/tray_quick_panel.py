"""
Tray Quick Panel (Small UI) for AURA.
Accessible directly from the Windows taskbar notification area ("Show hidden icons").
Provides instant access to:
- Gemini API Key configuration with DPAPI "Remember" encryption
- Visual privacy status ("Doesn't listen to anything until button is clicked")
- Tactile on-screen Push-to-Talk button ("Hold to Speak")
- Real-time concise answer display
- Start / Full Dashboard, Settings, and Quit controls
"""

import html
import logging
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QCheckBox, QFrame, QGraphicsDropShadowEffect,
    QApplication
)
from PySide6.QtCore import Qt, Signal, QPoint, QEvent, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QGuiApplication

from security.credential_manager import CredentialManager
from controllers.push_to_talk import PushToTalkController, AssistantState
from settings.settings_manager import settings_manager
from ui.privacy_status import mic_status
from ui.shortcut_label import talk_hint
from ui.theme import primary_button_qss, ghost_button_qss, danger_button_qss
from ui.theme import (
    COLOR_BG_ROOT, COLOR_BG_CARD, COLOR_BG_INPUT,
    COLOR_AURA_VIOLET, COLOR_AURA_INDIGO, COLOR_AURA_LAVENDER,
    COLOR_AURA_MAGENTA, COLOR_AURA_PEACH, COLOR_AURA_CORAL,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, FONT_FAMILY_PRIMARY,
)
from ui.ui_kit import apply_dark_dwm_frame

logger = logging.getLogger("AURA.TrayQuickPanel")


def _engine_badge_text() -> str:
    mode = settings_manager.get("ai.engine_mode", "cloud")
    return {"local": "💻 Offline", "hybrid": "🔀 Hybrid"}.get(mode, "☁️ Cloud")


class PushToTalkTouchButton(QPushButton):
    """
    Apple-grade tactile button that triggers Push-to-Talk on press and release.
    Also handles single-click toggle if toggle mode is configured.
    """
    ptt_pressed = Signal()
    ptt_released = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setText("HOLD TO SPEAK")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(46)
        self._is_active = False
        self._update_style(False)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_active = True
            self._update_style(True)
            self.ptt_pressed.emit()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._is_active:
            self._is_active = False
            self._update_style(False)
            self.ptt_released.emit()
        super().mouseReleaseEvent(event)

    def set_external_state(self, state: AssistantState):
        """Update button appearance when activated via physical keyboard."""
        is_listening = (state == AssistantState.LISTENING)
        if is_listening != self._is_active:
            self._is_active = is_listening
            self._update_style(is_listening)

    def _update_style(self, active: bool):
        if active:
            self.setText("LISTENING... (RELEASE TO SEND)")
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: #99F6E4;
                    color: #05201B;
                    font-size: 12px;
                    font-weight: 800;
                    letter-spacing: 0.5px;
                    border: none;
                    border-radius: 10px;
                }}
            """)
        else:
            self.setText("HOLD TO SPEAK")
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: #5EEAD4;
                    color: #05201B;
                    font-size: 12px;
                    font-weight: 700;
                    letter-spacing: 0.5px;
                    border: none;
                    border-radius: 10px;
                }}
                QPushButton:hover {{ background-color: #7FF0DE; }}
                QPushButton:pressed {{ background-color: #2DD4BF; }}
            """)


class TrayQuickPanel(QWidget):
    """
    Apple Control Center style flyout anchored directly above the Windows taskbar tray.
    Allows configuring the API key, verifying privacy, speaking, and managing AURA.
    """

    open_dashboard_requested = Signal()
    open_settings_requested = Signal()
    open_history_requested = Signal()
    new_topic_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        controller: PushToTalkController,
        credential_manager: CredentialManager,
        parent=None
    ):
        super().__init__(parent)
        self.controller = controller
        self.credential_manager = credential_manager

        # Window properties: Frameless popup, stays on top, tool window
        self.setWindowFlags(
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setFixedWidth(380)
        apply_dark_dwm_frame(self)

        # Style palette: Cosmic Obsidian & Luminous Violet (matches MainWindow)
        self.setStyleSheet(f"""
            QWidget#TrayQuickPanelRoot {{
                background-color: {COLOR_BG_ROOT};
                border: 1px solid rgba(94, 234, 212, 0.28);
                border-radius: 20px;
            }}
            QLabel {{
                color: {COLOR_TEXT_PRIMARY};
                font-family: {FONT_FAMILY_PRIMARY};
            }}
            QLineEdit {{
                background-color: {COLOR_BG_INPUT};
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(94, 234, 212, 0.22);
                border-radius: 10px;
                padding: 8px 12px;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
                background-color: #161922;
            }}
            QCheckBox {{
                color: {COLOR_TEXT_SECONDARY};
                font-size: 12px;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 15px;
                height: 15px;
                border-radius: 4px;
                border: 1px solid rgba(94, 234, 212, 0.35);
                background: {COLOR_BG_CARD};
            }}
            QCheckBox::indicator:checked {{
                background: #5EEAD4;
                border: 1px solid #5EEAD4;
            }}
        """)

        # Drop shadow for depth
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 6)
        self.setGraphicsEffect(shadow)

        self._init_ui()
        self._refresh_key_status()

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        container = QFrame()
        container.setObjectName("TrayQuickPanelRoot")
        root_layout.addWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        # 1. Header Bar
        header = QHBoxLayout()
        header.setSpacing(8)

        title_layout = QVBoxLayout()
        title_layout.setSpacing(1)
        title = QLabel("AURA")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #FFFFFF; letter-spacing: 1px;")
        subtitle = QLabel("Voice Intelligence")
        subtitle.setStyleSheet("font-size: 12px; color: #8F96A3;")
        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)
        header.addLayout(title_layout)

        header.addStretch()

        # Engine mode indicator badge
        self.engine_badge = QLabel(_engine_badge_text())
        self.engine_badge.setStyleSheet(f"""
            background-color: {COLOR_BG_CARD};
            color: {COLOR_TEXT_SECONDARY};
            font-size: 12px;
            font-weight: 600;
            padding: 3px 9px;
            border-radius: 10px;
            border: 1px solid rgba(94, 234, 212, 0.22);
        """)
        header.addWidget(self.engine_badge)

        # State badge (Luminous Violet capsule pill)
        self.badge_label = QLabel("Ready")
        self.badge_label.setStyleSheet(f"""
            background-color: rgba(94, 234, 212, 0.10);
            color: {COLOR_AURA_LAVENDER};
            font-size: 12px;
            font-weight: 600;
            padding: 4px 12px;
            border-radius: 11px;
            border: 1px solid rgba(94, 234, 212, 0.35);
        """)
        header.addWidget(self.badge_label)

        # Close / Dismiss button
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(24, 24)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #8F96A3;
                font-size: 12px;
                font-weight: bold;
                border: none;
                border-radius: 12px;
            }
            QPushButton:hover {
                background: #11131A;
                color: #FFFFFF;
            }
        """)
        btn_close.clicked.connect(self.hide)
        header.addWidget(btn_close)

        layout.addLayout(header)

        # 2. Strict Privacy & Security Guarantee Banner
        privacy_card = QFrame()
        privacy_card.setObjectName("PrivacyCard")
        privacy_card.setStyleSheet(f"""
            QFrame#PrivacyCard {{
                background-color: {COLOR_BG_CARD};
                border: 1px solid rgba(94, 234, 212, 0.18);
                border-radius: 12px;
                padding: 8px 10px;
            }}
        """)
        privacy_layout = QHBoxLayout(privacy_card)
        privacy_layout.setContentsMargins(8, 6, 8, 6)
        privacy_layout.setSpacing(8)

        self.privacy_icon = QLabel("🔒")
        self.privacy_icon.setStyleSheet("font-size: 13px;")
        privacy_layout.addWidget(self.privacy_icon)

        # Filled from the real switches each time the panel opens (see _refresh_privacy_text)
        self.privacy_text = QLabel()
        self.privacy_text.setStyleSheet("font-size: 12px; color: #A3A9B4; line-height: 1.3;")
        self.privacy_text.setWordWrap(True)
        privacy_layout.addWidget(self.privacy_text, 1)
        self._refresh_privacy_text()

        layout.addWidget(privacy_card)

        # 3. Gemini API Key Configuration Section
        key_section = QVBoxLayout()
        key_section.setSpacing(6)

        key_header = QHBoxLayout()
        key_label = QLabel("AURA API Credentials")
        key_label.setStyleSheet("font-size: 12px; font-weight: 700; color: #8F96A3; letter-spacing: 0.8px;")
        key_header.addWidget(key_label)
        key_header.addStretch()

        self.key_status_label = QLabel("Checking...")
        self.key_status_label.setStyleSheet("font-size: 12px; color: #8F96A3;")
        key_header.addWidget(self.key_status_label)
        key_section.addLayout(key_header)

        # Input row with show/hide toggle
        input_row = QHBoxLayout()
        input_row.setSpacing(6)

        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("Paste Gemini API Key (AIzaSy...)")
        self.key_input.setEchoMode(QLineEdit.Password)
        input_row.addWidget(self.key_input, 1)

        self.btn_toggle_eye = QPushButton("👁")
        self.btn_toggle_eye.setFixedSize(34, 34)
        self.btn_toggle_eye.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_eye.setToolTip("Show / Hide Key")
        self.btn_toggle_eye.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_BG_CARD};
                color: {COLOR_TEXT_SECONDARY};
                border: 1px solid rgba(94, 234, 212, 0.22);
                border-radius: 8px;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: #1C1F2B;
                color: #FFFFFF;
            }}
        """)
        self.btn_toggle_eye.clicked.connect(self._toggle_eye)
        input_row.addWidget(self.btn_toggle_eye)

        self.btn_save_key = QPushButton("Save")
        self.btn_save_key.setFixedSize(54, 34)
        self.btn_save_key.setCursor(Qt.PointingHandCursor)
        self.btn_save_key.setStyleSheet(primary_button_qss(font_px=12, pad="0px 14px", radius=8))
        self.btn_save_key.clicked.connect(self._save_key)
        input_row.addWidget(self.btn_save_key)

        key_section.addLayout(input_row)

        # "Remember" Checkbox
        remember_row = QHBoxLayout()
        self.chk_remember = QCheckBox("Remember my key (stored securely by Windows)")
        self.chk_remember.setChecked(True)
        remember_row.addWidget(self.chk_remember)
        key_section.addLayout(remember_row)

        layout.addLayout(key_section)

        # Hairline Divider
        divider1 = QFrame()
        divider1.setFrameShape(QFrame.HLine)
        divider1.setStyleSheet("background-color: #12141C; max-height: 1px;")
        layout.addWidget(divider1)

        # 4. Tactile Push-to-Talk Button
        ptt_section = QVBoxLayout()
        ptt_section.setSpacing(4)

        self.ptt_button = PushToTalkTouchButton()
        self.ptt_button.ptt_pressed.connect(self.controller.on_key_down)
        self.ptt_button.ptt_released.connect(self.controller.on_key_up)
        ptt_section.addWidget(self.ptt_button)

        # Shows the shortcut actually set (refreshed each time the panel opens)
        self.shortcut_hint = QLabel(talk_hint("the button above"))
        self.shortcut_hint.setStyleSheet("font-size: 12px; color: #A3A9B4;")
        self.shortcut_hint.setAlignment(Qt.AlignCenter)
        ptt_section.addWidget(self.shortcut_hint)

        layout.addLayout(ptt_section)

        # 5. Quick Answer Card (Luminous Violet Inset Card with Copy Pill)
        self.answer_card = QFrame()
        self.answer_card.setObjectName("AnswerCard")
        self.answer_card.setStyleSheet("""
            QFrame#AnswerCard {
                background-color: #12141C;
                border: 1px solid rgba(94, 234, 212, 0.24);
                border-radius: 14px;
                padding: 12px;
            }
        """)
        answer_layout = QVBoxLayout(self.answer_card)
        answer_layout.setContentsMargins(10, 8, 10, 8)
        answer_layout.setSpacing(6)

        ans_hdr_row = QHBoxLayout()
        self.answer_header = QLabel("AURA")
        self.answer_header.setStyleSheet(f"font-size: 12px; font-weight: 800; color: {COLOR_AURA_LAVENDER}; letter-spacing: 1.1px;")
        ans_hdr_row.addWidget(self.answer_header)
        ans_hdr_row.addStretch()

        self.btn_new_topic = QPushButton("✦ New Topic")
        self.btn_new_topic.setCursor(Qt.PointingHandCursor)
        self.btn_new_topic.setToolTip("Start a new topic and flush context (zero prior bias)")
        self.btn_new_topic.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(94, 234, 212, 0.11);
                color: {COLOR_AURA_LAVENDER};
                font-size: 12px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 10px;
                border: 1px solid rgba(94, 234, 212, 0.35);
            }}
            QPushButton:hover {{
                background-color: rgba(94, 234, 212, 0.19);
                color: #FFFFFF;
                border: 1px solid rgba(94, 234, 212, 0.65);
            }}
        """)
        self.btn_new_topic.clicked.connect(self._on_new_topic)
        ans_hdr_row.addWidget(self.btn_new_topic)

        self.btn_copy_answer = QPushButton("Copy")
        self.btn_copy_answer.setCursor(Qt.PointingHandCursor)
        self.btn_copy_answer.setStyleSheet(f"""
            QPushButton {{
                background-color: #161922;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 12px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 10px;
                border: 1px solid rgba(94, 234, 212, 0.22);
            }}
            QPushButton:hover {{
                background-color: #23263A;
                color: #FFFFFF;
            }}
        """)
        self.btn_copy_answer.clicked.connect(self._copy_answer_to_clipboard)
        ans_hdr_row.addWidget(self.btn_copy_answer)
        answer_layout.addLayout(ans_hdr_row)

        self.answer_text = QLabel("Hold the button and ask anything. Answers will appear here concisely.")
        self.answer_text.setStyleSheet("font-size: 13px; color: #ECEEF2; font-weight: 500; line-height: 1.45;")
        self.answer_text.setWordWrap(True)
        self.answer_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        answer_layout.addWidget(self.answer_text)

        layout.addWidget(self.answer_card)

        # 6. Bottom Navigation Bar
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(6)

        nav_qss = f"""
            QPushButton {{
                background-color: {COLOR_BG_CARD};
                color: {COLOR_TEXT_SECONDARY};
                border: 1px solid rgba(94, 234, 212, 0.20);
                border-radius: 10px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: #1C1F2B;
                color: #FFFFFF;
                border: 1px solid rgba(94, 234, 212, 0.45);
            }}
        """

        btn_dashboard = QPushButton("Window")
        btn_dashboard.setCursor(Qt.PointingHandCursor)
        btn_dashboard.setStyleSheet(nav_qss)
        btn_dashboard.clicked.connect(self._on_open_dashboard)
        bottom_bar.addWidget(btn_dashboard)

        btn_settings = QPushButton("Settings")
        btn_settings.setCursor(Qt.PointingHandCursor)
        btn_settings.setStyleSheet(nav_qss)
        btn_settings.clicked.connect(self._on_open_settings)
        bottom_bar.addWidget(btn_settings)

        btn_history = QPushButton("History")
        btn_history.setCursor(Qt.PointingHandCursor)
        btn_history.setStyleSheet(nav_qss)
        btn_history.clicked.connect(self._on_open_history)
        bottom_bar.addWidget(btn_history)

        bottom_bar.addStretch()

        btn_quit = QPushButton("Quit")
        btn_quit.setCursor(Qt.PointingHandCursor)
        btn_quit.setStyleSheet(danger_button_qss(font_px=12, pad="6px 12px", radius=10))
        btn_quit.clicked.connect(self._on_quit)
        bottom_bar.addWidget(btn_quit)

        layout.addLayout(bottom_bar)

    def _on_new_topic(self):
        logger.info("TrayQuickPanel: New Topic clicked.")
        self.new_topic_requested.emit()

    def reset_for_new_topic(self):
        """Update Quick Panel UI when a new topic is initiated."""
        self.answer_text.setText("✦ New topic started. Context flushed and ready.")
        self.answer_text.setStyleSheet(f"font-size: 13px; color: {COLOR_AURA_LAVENDER}; font-weight: 500; line-height: 1.45;")
        orig_text = self.badge_label.text()
        orig_style = self.badge_label.styleSheet()
        self.badge_label.setText("✦ New Topic")
        self.badge_label.setStyleSheet(f"""
            background-color: rgba(94, 234, 212, 0.15);
            color: {COLOR_AURA_LAVENDER};
            font-size: 12px;
            font-weight: 700;
            padding: 4px 12px;
            border-radius: 11px;
            border: 1px solid rgba(94, 234, 212, 0.50);
        """)
        QTimer.singleShot(1800, lambda: (self.badge_label.setText(orig_text), self.badge_label.setStyleSheet(orig_style)))

    def _refresh_key_status(self):
        """Check if an API key is stored securely in Credential Manager."""
        if self.credential_manager.is_api_key_configured():
            key = self.credential_manager.get_api_key()
            masked = self.credential_manager.mask_key(key)
            self.key_status_label.setText(f"✓ Configured ({masked})")
            self.key_status_label.setStyleSheet("font-size: 12px; color: #34D399; font-weight: 600;")
            self.key_input.setText("")
            self.key_input.setPlaceholderText(f"Key configured ({masked}) — enter new to replace")
        else:
            self.key_status_label.setText("⚠️ Key Needed")
            self.key_status_label.setStyleSheet("font-size: 12px; color: #F87171; font-weight: 600;")
            self.key_input.setPlaceholderText("Paste Gemini API Key (AIzaSy...)")

    def _toggle_eye(self):
        """Toggle password visibility."""
        if self.key_input.echoMode() == QLineEdit.Password:
            self.key_input.setEchoMode(QLineEdit.Normal)
            self.btn_toggle_eye.setText("🔒")
        else:
            self.key_input.setEchoMode(QLineEdit.Password)
            self.btn_toggle_eye.setText("👁")

    def _save_key(self):
        """Save API key with 'Remember' encryption option."""
        raw_key = self.key_input.text().strip()
        if not raw_key:
            return

        from security.credential_manager import CredentialManager
        if not CredentialManager.looks_like_api_key(raw_key):
            self.key_status_label.setText("⚠️ That isn't a Gemini API key")
            self.key_status_label.setStyleSheet("font-size: 12px; color: #F87171; font-weight: 600;")
            return

        if self.chk_remember.isChecked():
            # Encrypt and store in Windows Credential Manager DPAPI vault
            success = self.credential_manager.set_api_key(raw_key)
            if success:
                logger.info("API key saved to Windows Credential Manager via Tray Quick Panel.")
        else:
            # Temporary in-process storage
            import os
            os.environ["GEMINI_API_KEY"] = raw_key

        self._refresh_key_status()
        self.key_input.clear()

        # Reconnect Gemini session immediately
        self.controller.session_manager.reconnect()

    def _refresh_privacy_text(self):
        """Describe what the microphone really does with the current settings."""
        headline, detail = mic_status()
        strict = bool(settings_manager.get("privacy.strict_zero_listen_idle", False))
        self.privacy_icon.setText("🔒" if strict else "🎙️")
        self.privacy_text.setText(f"<b>{html.escape(headline)}.</b> {html.escape(detail)}")

    def _fitted_height(self) -> int:
        """Height that fits the wrapped text at the panel's fixed width (Qt doesn't do this for windows)."""
        lay = self.layout()
        h = 0
        if lay is not None and lay.hasHeightForWidth():
            h = lay.totalHeightForWidth(self.width())
        h = max(h, self.minimumSizeHint().height(), 430)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            h = min(h, screen.availableGeometry().height() - 24)
        return h

    def showEvent(self, event):
        self._refresh_privacy_text()
        if hasattr(self, "shortcut_hint"):
            self.shortcut_hint.setText(talk_hint("the button above"))
        self.resize(self.width(), self._fitted_height())
        super().showEvent(event)

    def refresh_engine_mode(self):
        if hasattr(self, "engine_badge"):
            self.engine_badge.setText(_engine_badge_text())

    def update_state(self, state: AssistantState, message: str = ""):
        """Update live status badge and button."""
        self.ptt_button.set_external_state(state)
        self.refresh_engine_mode()

        badge_styles = {
            AssistantState.IDLE: ("Ready", "rgba(94, 234, 212, 0.08)", COLOR_AURA_LAVENDER, "rgba(94, 234, 212, 0.30)"),
            AssistantState.LISTENING: ("Listening...", "rgba(153, 246, 228, 0.12)", "#99F6E4", "rgba(153, 246, 228, 0.40)"),
            AssistantState.PROCESSING: ("Thinking...", "rgba(167, 139, 250, 0.18)", COLOR_AURA_MAGENTA, "rgba(167, 139, 250, 0.40)"),
            AssistantState.SPEAKING: ("Speaking...", "rgba(45, 212, 191, 0.12)", COLOR_AURA_LAVENDER, "rgba(45, 212, 191, 0.45)"),
            AssistantState.RECONNECTING: ("Connecting...", "rgba(251, 191, 119, 0.18)", COLOR_AURA_PEACH, "rgba(251, 191, 119, 0.40)"),
            AssistantState.ERROR: ("Error", "rgba(248, 113, 113, 0.18)", "#F87171", "rgba(248, 113, 113, 0.40)"),
        }

        text, bg, fg, border = badge_styles.get(
            state,
            (state.value, COLOR_BG_CARD, COLOR_TEXT_SECONDARY, "#2A2F3F")
        )
        self.badge_label.setText(text)
        self.badge_label.setStyleSheet(f"""
            background-color: {bg};
            color: {fg};
            font-size: 12px;
            font-weight: 600;
            padding: 4px 12px;
            border-radius: 11px;
            border: 1px solid {border};
        """)

    def set_answer_text(self, text: str):
        """Display model answer directly inside the small tray panel."""
        if text and text.strip():
            self.answer_text.setText(text.strip())

    def _copy_answer_to_clipboard(self):
        text = self.answer_text.text().strip()
        if text:
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            self.btn_copy_answer.setText("✓ Copied!")
            self.btn_copy_answer.setStyleSheet(f"""
                QPushButton {{
                    background-color: rgba(94, 234, 212, 0.13);
                    color: {COLOR_AURA_LAVENDER};
                    font-size: 12px;
                    font-weight: 600;
                    padding: 3px 10px;
                    border-radius: 10px;
                    border: 1px solid rgba(94, 234, 212, 0.45);
                }}
            """)
            QTimer.singleShot(1500, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self.btn_copy_answer.setText("Copy")
        self.btn_copy_answer.setStyleSheet(f"""
            QPushButton {{
                background-color: #161922;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 12px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 10px;
                border: 1px solid rgba(94, 234, 212, 0.22);
            }}
            QPushButton:hover {{
                background-color: #23263A;
                color: #FFFFFF;
            }}
        """)

    def changeEvent(self, event):
        """Auto-dismiss quick panel when user clicks anywhere outside or switches apps."""
        if event.type() == QEvent.ActivationChange:
            if not self.isActiveWindow():
                self.hide()
        super().changeEvent(event)

    def show_near_tray(self, tray_geometry=None):
        """
        Position the flyout cleanly in the bottom-right corner of the primary screen,
        just above the Windows taskbar and 'Show hidden icons' tray area.
        """
        screen = QGuiApplication.primaryScreen().availableGeometry()
        panel_width = self.width()
        panel_height = self._fitted_height()
        self.resize(panel_width, panel_height)

        # Place 12px from right edge, 12px above taskbar
        pos_x = screen.right() - panel_width - 12
        pos_y = screen.bottom() - panel_height - 12

        self.move(pos_x, pos_y)
        self.show()
        self.activateWindow()
        self.raise_()

    def _on_open_dashboard(self):
        self.hide()
        self.open_dashboard_requested.emit()

    def _on_open_settings(self):
        self.hide()
        self.open_settings_requested.emit()

    def _on_open_history(self):
        self.hide()
        self.open_history_requested.emit()

    def _on_quit(self):
        self.hide()
        self.quit_requested.emit()

