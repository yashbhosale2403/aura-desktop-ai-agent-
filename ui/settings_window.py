"""
Apple macOS / iPadOS Style Settings Window for AURA Voice Intelligence.
Features:
- Two-pane layout with modern left sidebar category navigation and live search bar.
- Interactive Voice Persona Previews (▶ Preview audio button playing 2-second voice samples).
- 5 Organized Category Panes (Shortcut, Audio & Hardware, Intelligence, System, Privacy).
- Pinned bottom action bar with Save & Apply and Cancel.
"""

import logging
from typing import Optional, List, Dict
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QStackedWidget, QWidget,
    QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox,
    QGroupBox, QSpinBox, QRadioButton, QButtonGroup, QMessageBox,
    QFrame, QScrollArea, QListWidget, QListWidgetItem
)
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QColor, QFont
from keyboard.shortcut_manager import ShortcutManager
from audio.microphone import MicrophoneManager
from audio.audio_player import AudioPlayer
from audio.chime_player import ChimePlayer, get_chime_player
from audio.voice_preview import generate_voice_preview_pcm, get_voice_preview_pcm
from security.credential_manager import CredentialManager
from settings.settings_manager import settings_manager
from app.lifecycle import WindowsStartupManager
from ui.keyboard_settings import KeyboardSettingsWidget
from ui.microphone_settings import MicrophoneSettingsWidget
from ui.ui_kit import apply_dark_dwm_frame, ensure_chevron_png, ToggleSwitch
from ai.prompt_config import VOICE_PROFILES, AVAILABLE_VOICES, DEFAULT_MODEL, DEFAULT_VOICE
from ui.theme import (
    COLOR_BG_ROOT, COLOR_BG_CARD, COLOR_BG_CARD_RGBA, COLOR_BG_SIDEBAR, COLOR_BG_INPUT,
    COLOR_BORDER_SUBTLE, COLOR_BORDER_MEDIUM, COLOR_BORDER_ACTIVE,
    COLOR_AURA_VIOLET, COLOR_AURA_INDIGO, COLOR_AURA_LAVENDER, COLOR_AURA_MAGENTA,
    COLOR_AURA_PEACH, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    FONT_FAMILY_PRIMARY, FONT_FAMILY_MONO
)

logger = logging.getLogger("AURA.SettingsWindow")


class SettingsDialog(QDialog):
    """macOS / iPadOS style two-pane settings modal dialog."""

    settings_applied = Signal()

    def __init__(
        self,
        shortcut_manager: ShortcutManager,
        microphone: MicrophoneManager,
        audio_player: AudioPlayer,
        credential_manager: CredentialManager,
        chime_player: Optional[ChimePlayer] = None,
        parent=None
    ):
        super().__init__(parent)
        self.shortcut_manager = shortcut_manager
        self.microphone = microphone
        self.audio_player = audio_player
        self.cred_manager = credential_manager
        self.chime_player = chime_player if chime_player is not None else get_chime_player()

        self.setWindowTitle("AURA - Settings")
        from ui.app_icon import get_app_icon
        self.setWindowIcon(get_app_icon())
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowCloseButtonHint | Qt.WindowMinMaxButtonsHint)
        self.setModal(False)
        self.resize(760, 620)
        self.setMinimumSize(640, 500)

        self._sidebar_buttons: List[QPushButton] = []
        self._category_keywords: Dict[int, List[str]] = {
            0: ["shortcut", "key", "hardware", "hook", "f8", "copilot", "polling", "keyboard", "dual", "debounce", "win32"],
            1: ["audio", "mic", "microphone", "input", "output", "speaker", "gain", "gate", "led", "test", "record", "filter", "chime", "earcon", "speed"],
            2: ["ai", "api", "key", "model", "voice", "persona", "preview", "gemini", "concise", "language", "vault", "credential", "intelligence"],
            3: ["system", "startup", "boot", "tray", "minimize", "notification", "indicator", "floating", "island"],
            4: ["privacy", "retention", "security", "dpapi", "local", "zero", "encryption"]
        }

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {COLOR_BG_ROOT};
                color: {COLOR_TEXT_PRIMARY};
                font-family: {FONT_FAMILY_PRIMARY};
            }}
            QLabel {{
                color: {COLOR_TEXT_SECONDARY};
                font-size: 12px;
            }}
            QLineEdit {{
                background-color: {COLOR_BG_INPUT};
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(184, 124, 248, 0.22);
                border-radius: 9px;
                padding: 7px 11px;
                font-size: 12px;
                selection-background-color: {COLOR_AURA_VIOLET};
            }}
            QLineEdit:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
                background-color: #181326;
            }}
            QSpinBox {{
                background-color: {COLOR_BG_INPUT};
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(184, 124, 248, 0.22);
                border-radius: 9px;
                padding: 6px 10px;
                font-size: 12px;
            }}
            QSpinBox:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
            }}
            QComboBox {{
                background-color: {COLOR_BG_INPUT};
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(184, 124, 248, 0.22);
                border-radius: 9px;
                padding: 7px 26px 7px 11px;
                font-size: 12px;
            }}
            QComboBox:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 24px;
            }}
            QComboBox::down-arrow {{
                image: url({ensure_chevron_png("#9D95B5")});
                width: 12px;
                height: 12px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #1A1429;
                color: {COLOR_TEXT_PRIMARY};
                selection-background-color: {COLOR_AURA_VIOLET};
                border: 1px solid rgba(184, 124, 248, 0.35);
                border-radius: 8px;
                padding: 4px;
            }}
            QCheckBox {{
                color: {COLOR_TEXT_PRIMARY};
                font-size: 12px;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 17px;
                height: 17px;
                border-radius: 5px;
                border: 1px solid rgba(184, 124, 248, 0.30);
                background-color: #141020;
            }}
            QCheckBox::indicator:checked {{
                background-color: {COLOR_AURA_VIOLET};
                border: 1px solid {COLOR_AURA_LAVENDER};
            }}
            QRadioButton {{
                color: {COLOR_TEXT_PRIMARY};
                font-size: 12px;
                spacing: 8px;
            }}
            QRadioButton::indicator {{
                width: 16px;
                height: 16px;
                border-radius: 8px;
                border: 1px solid rgba(184, 124, 248, 0.30);
                background-color: #141020;
            }}
            QRadioButton::indicator:checked {{
                background-color: {COLOR_AURA_VIOLET};
                border: 1px solid {COLOR_AURA_LAVENDER};
            }}
        """)

        self._init_ui()

    def _wrap_in_scroll(self, widget: QWidget) -> QScrollArea:
        """Wrap category content in a clean, frameless scroll area."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
            QScrollBar:vertical {
                background: #141416;
                width: 8px;
                border-radius: 4px;
                margin: 4px 0px 4px 0px;
            }
            QScrollBar::handle:vertical {
                background: #2C2C2E;
                border-radius: 4px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #3A3A3C;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar:horizontal {
                height: 0px;
            }
        """)
        scroll.setWidget(widget)
        return scroll

    def center_on_screen(self):
        """Center popup window cleanly on the primary screen."""
        screen = QGuiApplication.primaryScreen().availableGeometry()
        width = min(680, int(screen.width() * 0.90))
        height = min(580, int(screen.height() * 0.85))
        self.resize(width, height)
        x = screen.x() + (screen.width() - width) // 2
        y = screen.y() + (screen.height() - height) // 2
        self.move(x, y)

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_dwm_frame(self)
        self.center_on_screen()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if hasattr(self, "tab_shortcut") and self.tab_shortcut and self.tab_shortcut._is_capturing:
                self.tab_shortcut._cancel_capture()
                return
            self.reject()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        if getattr(self, "_is_previewing", False):
            try:
                self.audio_player.stop_preview()
            except Exception:
                pass
        if hasattr(self, "tab_shortcut") and self.tab_shortcut and self.tab_shortcut._is_capturing:
            self.tab_shortcut._cancel_capture()
        super().closeEvent(event)

    def reject(self):
        if getattr(self, "_is_previewing", False):
            try:
                self.audio_player.stop_preview()
            except Exception:
                pass
        if hasattr(self, "tab_shortcut") and self.tab_shortcut and self.tab_shortcut._is_capturing:
            self.tab_shortcut._cancel_capture()
        super().reject()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 14, 18, 14)
        main_layout.setSpacing(12)

        # 1. Top Header Bar with Title & Close button
        header_bar = QHBoxLayout()
        header_bar.setContentsMargins(4, 0, 4, 0)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        lbl_title = QLabel("AURA Settings")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: 800; color: #FFFFFF; letter-spacing: 0.5px;")
        lbl_sub = QLabel("Preferences & Hardware Configuration")
        lbl_sub.setStyleSheet("font-size: 11px; color: #86868B;")
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_sub)
        header_bar.addLayout(title_box)

        header_bar.addStretch()

        btn_header_close = QPushButton("✕")
        btn_header_close.setFixedSize(28, 28)
        btn_header_close.setCursor(Qt.PointingHandCursor)
        btn_header_close.setToolTip("Close Settings (Esc)")
        btn_header_close.setStyleSheet("""
            QPushButton {
                background-color: #1C1C1E;
                color: #86868B;
                font-size: 12px;
                font-weight: bold;
                border: 1px solid #2C2C2E;
                border-radius: 14px;
            }
            QPushButton:hover {
                background-color: #2C2C2E;
                color: #FFFFFF;
                border: 1px solid #3A3A3C;
            }
        """)
        btn_header_close.clicked.connect(self.reject)
        header_bar.addWidget(btn_header_close)

        main_layout.addLayout(header_bar)

        # 2. Main Two-Pane Body (macOS / iPadOS Style)
        body_layout = QHBoxLayout()
        body_layout.setSpacing(14)

        # Left Sidebar Frame
        sidebar_frame = QFrame()
        sidebar_frame.setFixedWidth(200)
        sidebar_frame.setStyleSheet(f"""
            QFrame {{
                background-color: {COLOR_BG_SIDEBAR};
                border: 1px solid rgba(184, 124, 248, 0.18);
                border-radius: 14px;
            }}
        """)
        sidebar_layout = QVBoxLayout(sidebar_frame)
        sidebar_layout.setContentsMargins(8, 10, 8, 10)
        sidebar_layout.setSpacing(6)

        # Live Search Bar
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Filter settings...")
        self.txt_search.setStyleSheet(f"""
            QLineEdit {{
                background-color: #181228;
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(184, 124, 248, 0.22);
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 11px;
            }}
            QLineEdit:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
                background-color: #1E1632;
            }}
        """)
        self.txt_search.textChanged.connect(self._on_search_text_changed)
        sidebar_layout.addWidget(self.txt_search)

        sidebar_layout.addSpacing(4)

        # Navigation Category Buttons
        categories = [
            ("⌨️", "Shortcut"),
            ("🎙️", "Audio & Mic"),
            ("🧠", "Intelligence"),
            ("⚙️", "System"),
            ("🛡️", "Privacy"),
        ]

        self._sidebar_buttons.clear()
        for idx, (icon, name) in enumerate(categories):
            btn_cat = QPushButton(f"{icon}  {name}")
            btn_cat.setCursor(Qt.PointingHandCursor)
            btn_cat.setCheckable(True)
            btn_cat.setChecked(idx == 0)
            btn_cat.clicked.connect(lambda _, i=idx: self._select_category(i))
            sidebar_layout.addWidget(btn_cat)
            self._sidebar_buttons.append(btn_cat)

        sidebar_layout.addStretch()

        # Vault Security Badge in Sidebar Footer
        vault_badge = QLabel("🔒 DPAPI Encrypted")
        vault_badge.setAlignment(Qt.AlignCenter)
        vault_badge.setStyleSheet(f"""
            color: {COLOR_TEXT_SECONDARY};
            font-size: 10px;
            padding: 6px;
            background-color: #161122;
            border-radius: 8px;
            border: 1px solid rgba(184, 124, 248, 0.18);
        """)
        sidebar_layout.addWidget(vault_badge)

        body_layout.addWidget(sidebar_frame)

        # Right Content Area (QStackedWidget inside a container)
        content_container = QFrame()
        content_container.setStyleSheet(f"""
            QFrame {{
                background-color: {COLOR_BG_INPUT};
                border: 1px solid rgba(184, 124, 248, 0.18);
                border-radius: 14px;
            }}
        """)
        content_layout = QVBoxLayout(content_container)
        content_layout.setContentsMargins(6, 6, 6, 6)

        self.tabs = QStackedWidget()

        # Tab 0: Shortcut
        self.tab_shortcut = KeyboardSettingsWidget(self.shortcut_manager)
        self.tabs.addWidget(self._wrap_in_scroll(self.tab_shortcut))

        # Tab 1: Audio
        self.tab_audio = MicrophoneSettingsWidget(self.microphone, self.audio_player, chime_player=self.chime_player)
        self.tabs.addWidget(self._wrap_in_scroll(self.tab_audio))

        # Tab 2: AURA Intelligence & AI
        self.tab_ai = self._create_ai_tab()
        self.tabs.addWidget(self._wrap_in_scroll(self.tab_ai))

        # Tab 3: System & Startup
        self.tab_system = self._create_system_tab()
        self.tabs.addWidget(self._wrap_in_scroll(self.tab_system))

        # Tab 4: Privacy
        self.tab_privacy = self._create_privacy_tab()
        self.tabs.addWidget(self._wrap_in_scroll(self.tab_privacy))

        content_layout.addWidget(self.tabs)
        body_layout.addWidget(content_container, 1)

        main_layout.addLayout(body_layout, 1)

        # Refresh sidebar active button styling
        self._update_sidebar_styling(0)

        # 3. Bottom Pinned Buttons Bar
        btn_bar = QHBoxLayout()
        btn_bar.setContentsMargins(4, 4, 4, 0)
        btn_bar.setSpacing(10)

        btn_close = QPushButton("Cancel")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setToolTip("Dismiss without saving changes (Esc)")
        btn_close.setStyleSheet(f"""
            QPushButton {{
                background-color: #161122;
                color: {COLOR_TEXT_PRIMARY};
                font-size: 12px;
                font-weight: 600;
                padding: 9px 22px;
                border-radius: 9999px;
                border: 1px solid rgba(184, 124, 248, 0.20);
            }}
            QPushButton:hover {{
                background-color: #231A36;
                color: #FFFFFF;
                border: 1px solid rgba(184, 124, 248, 0.45);
            }}
        """)
        btn_close.clicked.connect(self.reject)

        btn_save = QPushButton("Save & Apply")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setToolTip("Save all settings and apply changes")
        btn_save.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {COLOR_AURA_VIOLET}, stop:1 {COLOR_AURA_INDIGO});
                color: #FFFFFF;
                font-size: 12px;
                font-weight: 700;
                padding: 9px 28px;
                border-radius: 9999px;
                border: 1px solid rgba(184, 124, 248, 0.40);
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7F4DF8, stop:1 #5F2DEB);
                border: 1px solid rgba(184, 124, 248, 0.70);
            }}
            QPushButton:pressed {{
                background: #5122E5;
            }}
        """)
        btn_save.clicked.connect(self._save_all_and_close)

        btn_bar.addStretch()
        btn_bar.addWidget(btn_close)
        btn_bar.addWidget(btn_save)

        main_layout.addLayout(btn_bar)

    def _select_category(self, index: int):
        """Switch active settings category tab."""
        self.tabs.setCurrentIndex(index)
        self._update_sidebar_styling(index)

    def _update_sidebar_styling(self, active_index: int):
        """Apply modern macOS sidebar highlights to buttons."""
        active_style = f"""
            QPushButton {{
                background-color: {COLOR_AURA_VIOLET};
                color: #FFFFFF;
                font-size: 12px;
                font-weight: 700;
                text-align: left;
                padding: 9px 12px;
                border-radius: 9px;
                border: 1px solid rgba(184, 124, 248, 0.45);
            }}
        """
        inactive_style = f"""
            QPushButton {{
                background-color: transparent;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 12px;
                font-weight: 500;
                text-align: left;
                padding: 9px 12px;
                border-radius: 9px;
                border: none;
            }}
            QPushButton:hover {{
                background-color: #1F1930;
                color: {COLOR_TEXT_PRIMARY};
            }}
        """
        for i, btn in enumerate(self._sidebar_buttons):
            btn.setChecked(i == active_index)
            btn.setStyleSheet(active_style if i == active_index else inactive_style)

    def _on_search_text_changed(self, text: str):
        """Filter settings in real time and automatically select matching category."""
        query = text.strip().lower()
        if not query:
            return

        # Find best matching category
        best_match = None
        for cat_idx, keywords in self._category_keywords.items():
            if any(query in kw or kw in query for kw in keywords):
                best_match = cat_idx
                break

        if best_match is not None:
            self._select_category(best_match)

    def _create_ai_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(14, 14, 14, 14)

        # 1. Engine Mode Selection Card (Cloud API Key vs Local Offline)
        engine_box = QGroupBox("INTELLIGENCE ENGINE ARCHITECTURE")
        engine_box.setStyleSheet(f"""
            QGroupBox {{
                background-color: #141416;
                border: 1px solid rgba(184, 124, 248, 0.25);
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #B87CF8;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 12px;
                padding-left: 14px;
                padding-right: 14px;
            }}
        """)
        engine_layout = QVBoxLayout(engine_box)
        engine_layout.setSpacing(10)

        lbl_engine_desc = QLabel("Select whether AURA operates via Google Gemini Live Cloud or 100% On-Device Offline:")
        lbl_engine_desc.setStyleSheet("color: #A1A1A6; font-size: 11px;")
        lbl_engine_desc.setWordWrap(True)
        engine_layout.addWidget(lbl_engine_desc)

        # Segmented Button Row
        toggle_row = QHBoxLayout()
        toggle_row.setSpacing(12)

        self.btn_engine_cloud = QPushButton("☁️ Cloud (Gemini Live API)")
        self.btn_engine_cloud.setCursor(Qt.PointingHandCursor)
        self.btn_engine_cloud.setCheckable(True)
        self.btn_engine_cloud.setFixedHeight(38)

        self.btn_engine_local = QPushButton("💻 Local On-Device (Offline)")
        self.btn_engine_local.setCursor(Qt.PointingHandCursor)
        self.btn_engine_local.setCheckable(True)
        self.btn_engine_local.setFixedHeight(38)

        toggle_row.addWidget(self.btn_engine_cloud, 1)
        toggle_row.addWidget(self.btn_engine_local, 1)
        engine_layout.addLayout(toggle_row)

        self.lbl_engine_status = QLabel("")
        self.lbl_engine_status.setStyleSheet("font-size: 11px; line-height: 1.4;")
        self.lbl_engine_status.setWordWrap(True)
        engine_layout.addWidget(self.lbl_engine_status)

        layout.addWidget(engine_box)

        # 2. API Key Card
        self.key_box = QGroupBox("AURA INTELLIGENCE CREDENTIALS")
        self.key_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #86868B;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 12px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        key_layout = QVBoxLayout(self.key_box)
        key_layout.setSpacing(8)

        lbl_api = QLabel("Gemini Live API Key:")
        lbl_api.setStyleSheet("color: #F5F5F7; font-weight: 600;")
        key_layout.addWidget(lbl_api)

        key_row = QHBoxLayout()
        self.txt_api_key = QLineEdit()
        self.txt_api_key.setEchoMode(QLineEdit.Password)
        self.txt_api_key.setPlaceholderText("Enter your Gemini API key (AIzaSy...)")

        current_key = self.cred_manager.get_api_key()
        if current_key:
            self.txt_api_key.setText(current_key)

        key_row.addWidget(self.txt_api_key)

        self.btn_toggle_echo = QPushButton("Show")
        self.btn_toggle_echo.setFixedWidth(64)
        self.btn_toggle_echo.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_echo.setStyleSheet("""
            QPushButton {
                background-color: #1C1C1E;
                color: #A1A1A6;
                border: 1px solid #2C2C2E;
                border-radius: 8px;
                padding: 6px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2C2C2E;
                color: #FFFFFF;
            }
        """)
        self.btn_toggle_echo.clicked.connect(lambda: self._toggle_echo(self.btn_toggle_echo))
        key_row.addWidget(self.btn_toggle_echo)

        key_layout.addLayout(key_row)

        self.key_status_label = QLabel(
            f"Vault Status: {'Configured in Windows Credential Manager' if self.cred_manager.is_api_key_configured() else 'Not Configured'}"
        )
        self.key_status_label.setStyleSheet(
            f"color: {'#30D158' if self.cred_manager.is_api_key_configured() else '#FF453A'}; font-size: 11px; font-weight: 600;"
        )
        key_layout.addWidget(self.key_status_label)

        sec_notice = QLabel(
            "🔒 Security Guarantee: Your key is securely encrypted per-user in Windows Credential Manager (DPAPI). "
            "Never logged, cached in plain text, or transmitted to third parties."
        )
        sec_notice.setStyleSheet("color: #636366; font-size: 10px; line-height: 1.3;")
        sec_notice.setWordWrap(True)
        key_layout.addWidget(sec_notice)

        layout.addWidget(self.key_box)

        # Wire toggle events
        self.current_engine_mode = settings_manager.get("ai.engine_mode", "cloud")
        self.btn_engine_cloud.clicked.connect(lambda: self._set_engine_mode_ui("cloud"))
        self.btn_engine_local.clicked.connect(lambda: self._set_engine_mode_ui("local"))
        self._set_engine_mode_ui(self.current_engine_mode)

        # AI Voice & Model Box
        voice_box = QGroupBox("VOICE PERSONAS & NEURAL MODEL")
        voice_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #86868B;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 12px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        voice_layout = QVBoxLayout(voice_box)
        voice_layout.setSpacing(10)

        # Model selection
        model_row = QHBoxLayout()
        lbl_mod = QLabel("Gemini Live Model:")
        lbl_mod.setStyleSheet("color: #F5F5F7;")
        model_row.addWidget(lbl_mod)
        self.combo_model = QComboBox()
        self.combo_model.addItems([
            "gemini-2.5-flash-native-audio-latest",
            "gemini-2.5-flash-native-audio-preview-12-2025",
            "gemini-3.1-flash-live-preview",
        ])
        current_model = settings_manager.get("ai.model", DEFAULT_MODEL)
        idx = self.combo_model.findText(current_model)
        if idx >= 0:
            self.combo_model.setCurrentIndex(idx)
        model_row.addWidget(self.combo_model)
        voice_layout.addLayout(model_row)

        # Voice selection + Interactive Voice Persona Preview Button
        voice_row = QHBoxLayout()
        lbl_v = QLabel("Spoken Persona:")
        lbl_v.setStyleSheet("color: #F5F5F7;")
        voice_row.addWidget(lbl_v)

        self.combo_voice = QComboBox()
        for profile in VOICE_PROFILES:
            self.combo_voice.addItem(profile["display"], userData=profile)

        cur_voice = settings_manager.get("ai.voice", DEFAULT_VOICE)
        v_idx = -1
        for i in range(self.combo_voice.count()):
            text = self.combo_voice.itemText(i)
            p_data = self.combo_voice.itemData(i)
            if cur_voice == text:
                v_idx = i
                break
            if p_data and isinstance(p_data, dict):
                if cur_voice in (p_data.get("id"), p_data.get("voice_name")):
                    v_idx = i
                    break
        if v_idx >= 0:
            self.combo_voice.setCurrentIndex(v_idx)
        else:
            self.combo_voice.setCurrentIndex(0)

        self.combo_voice.currentIndexChanged.connect(self._on_voice_changed)
        voice_row.addWidget(self.combo_voice, 1)

        # Interactive Voice Persona Preview Button
        self.btn_preview_voice = QPushButton("▶ Preview Voice")
        self.btn_preview_voice.setCursor(Qt.PointingHandCursor)
        self.btn_preview_voice.setToolTip("Play a 2-second synthesized speech sample of this voice persona")
        self.btn_preview_voice.setStyleSheet(f"""
            QPushButton {{
                background-color: #1C152D;
                color: {COLOR_AURA_LAVENDER};
                border: 1px solid rgba(184, 124, 248, 0.40);
                border-radius: 9px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: rgba(108, 56, 247, 0.25);
                color: #FFFFFF;
                border: 1px solid rgba(184, 124, 248, 0.70);
            }}
        """)
        self.btn_preview_voice.clicked.connect(self._preview_selected_voice)
        voice_row.addWidget(self.btn_preview_voice)

        voice_layout.addLayout(voice_row)

        # Language
        lang_row = QHBoxLayout()
        lbl_lang = QLabel("Language:")
        lbl_lang.setStyleSheet("color: #F5F5F7;")
        lang_row.addWidget(lbl_lang)
        self.txt_language = QLineEdit()
        self.txt_language.setText(settings_manager.get("ai.language", "Indian English"))
        lang_row.addWidget(self.txt_language)
        voice_layout.addLayout(lang_row)

        layout.addWidget(voice_box)

        # Offline Model & Voice (Local Engine)
        local_box = QGroupBox("OFFLINE MODEL & VOICE (LOCAL ENGINE)")
        local_box.setStyleSheet(voice_box.styleSheet())
        local_layout = QVBoxLayout(local_box)
        local_layout.setSpacing(10)

        # One-Click Optimization Presets
        preset_row = QHBoxLayout()
        lbl_preset = QLabel("Quick Profile:")
        lbl_preset.setStyleSheet("color: #F5F5F7;")
        preset_row.addWidget(lbl_preset)
        btn_fast = QPushButton("⚡ Balanced (4B + Fast)")
        btn_max = QPushButton("🧠 Max RTX (7B Pro)")
        btn_low = QPushButton("🪶 Low RAM (0.5B)")
        for b in (btn_fast, btn_max, btn_low):
            b.setStyleSheet(
                "QPushButton { background-color: #1B152A; color: #E4E4E7; border: 1px solid rgba(184,124,248,0.28); "
                "border-radius: 7px; padding: 4px 10px; font-size: 11px; } "
                "QPushButton:hover { background-color: #2A2042; border-color: rgba(184,124,248,0.6); }"
            )
            preset_row.addWidget(b)
        local_layout.addLayout(preset_row)

        llm_row = QHBoxLayout()
        lbl_llm = QLabel("Offline LLM Tier:")
        lbl_llm.setStyleSheet("color: #F5F5F7;")
        llm_row.addWidget(lbl_llm)
        self.combo_local_llm = QComboBox()
        self.combo_local_llm.addItem("Auto (1.5B GPU + 3B Pixel Vision)", userData="auto")
        self.combo_local_llm.addItem("Balanced 4B (Qwen3-4B · Smart & Fast GPU)", userData="balanced")
        self.combo_local_llm.addItem("Pro 7B (Qwen2.5-7B · Max Offline Brain)", userData="pro")
        self.combo_local_llm.addItem("Vision 3B (Qwen2.5-VL · Unified Pixels & Chat)", userData="vision")
        self.combo_local_llm.addItem("Vision Pro 7B (Qwen2.5-VL-7B · Max Screen Vision)", userData="vision_pro")
        self.combo_local_llm.addItem("Standard (Qwen2.5 1.5B · Fast Tools & Chat)", userData="standard")
        self.combo_local_llm.addItem("Lite (Qwen2.5 0.5B · Low RAM)", userData="lite")
        cur_llm_size = str(settings_manager.get("ai.local_llm_size", "auto") or "auto").lower()
        for i in range(self.combo_local_llm.count()):
            if self.combo_local_llm.itemData(i) == cur_llm_size:
                self.combo_local_llm.setCurrentIndex(i)
                break
        llm_row.addWidget(self.combo_local_llm, 1)
        local_layout.addLayout(llm_row)

        whisper_row = QHBoxLayout()
        lbl_wh = QLabel("Speech Recognition (STT):")
        lbl_wh.setStyleSheet("color: #F5F5F7;")
        whisper_row.addWidget(lbl_wh)
        self.combo_local_whisper = QComboBox()
        from ai.local_engine import LOCAL_WHISPER_MODELS, DEFAULT_WHISPER_MODEL
        cur_whisper = str(settings_manager.get("ai.local_whisper_model", DEFAULT_WHISPER_MODEL) or DEFAULT_WHISPER_MODEL)
        for wid, meta in LOCAL_WHISPER_MODELS.items():
            self.combo_local_whisper.addItem(meta["label"], userData=wid)
        for i in range(self.combo_local_whisper.count()):
            if self.combo_local_whisper.itemData(i) == cur_whisper:
                self.combo_local_whisper.setCurrentIndex(i)
                break
        whisper_row.addWidget(self.combo_local_whisper, 1)
        local_layout.addLayout(whisper_row)

        def _apply_preset(llm_key: str, whisper_key: str):
            for idx in range(self.combo_local_llm.count()):
                if self.combo_local_llm.itemData(idx) == llm_key:
                    self.combo_local_llm.setCurrentIndex(idx)
                    break
            for idx in range(self.combo_local_whisper.count()):
                if self.combo_local_whisper.itemData(idx) == whisper_key:
                    self.combo_local_whisper.setCurrentIndex(idx)
                    break

        btn_fast.clicked.connect(lambda: _apply_preset("balanced", "distil-small.en"))
        btn_max.clicked.connect(lambda: _apply_preset("pro", "small.en"))
        btn_low.clicked.connect(lambda: _apply_preset("lite", "base.en"))

        self.chk_offline_web = ToggleSwitch("Allow Live Web Search in Offline Model Mode (when internet is available)")
        self.chk_offline_web.setChecked(bool(settings_manager.get("ai.offline_web_search", False)))
        local_layout.addWidget(self.chk_offline_web)

        self.chk_wake_word = ToggleSwitch("Hands-Free Wake Word ('Hey AURA') — optional, off by default for zero-listen privacy")
        self.chk_wake_word.setChecked(bool(settings_manager.get("ai.wake_word_enabled", False)))
        local_layout.addWidget(self.chk_wake_word)

        mgr_row = QHBoxLayout()
        self.btn_manage_models = QPushButton("📦 Manage Offline Models (Download / Delete)")
        self.btn_manage_macros = QPushButton("⚡ Voice Macros & Routines")
        for mb in (self.btn_manage_models, self.btn_manage_macros):
            mb.setStyleSheet(
                "QPushButton { background-color: #1B152A; color: #E4E4E7; border: 1px solid rgba(184,124,248,0.32); "
                "border-radius: 8px; padding: 6px 12px; font-size: 11px; font-weight: 600; } "
                "QPushButton:hover { background-color: #2A2042; border-color: rgba(184,124,248,0.65); }"
            )
            mgr_row.addWidget(mb)
        self.btn_manage_models.clicked.connect(self._open_model_manager)
        self.btn_manage_macros.clicked.connect(self._open_macro_editor)
        local_layout.addLayout(mgr_row)

        try:
            from ai.local_engine import _configure_vulkan_gpu, get_cached_llm_summary
            _layers, _gpu_name = _configure_vulkan_gpu()
            cache_info = get_cached_llm_summary()
            cached_mb = cache_info.get("total_mb", 0.0)
            hw_line = f"⚡ Vulkan GPU ({_gpu_name})" if _layers != 0 else "⚙️ CPU Mode"
            gpu_text = f"{hw_line}  •  Cached Offline Models: {cached_mb:.0f} MB  •  Silero VAD Active"
        except Exception:
            gpu_text = "⚙️ Hardware Acceleration: CPU Mode"
        lbl_gpu = QLabel(gpu_text)
        lbl_gpu.setStyleSheet("color: #A1A1AA; font-size: 11px;")
        local_layout.addWidget(lbl_gpu)

        pvoice_row = QHBoxLayout()
        lbl_pv = QLabel("Offline Voice (Piper):")
        lbl_pv.setStyleSheet("color: #F5F5F7;")
        pvoice_row.addWidget(lbl_pv)
        self.combo_local_voice = QComboBox()
        from ai.local_engine import LOCAL_PIPER_VOICES, PIPER_VOICE_NAME
        cur_lvoice = str(settings_manager.get("ai.local_voice", PIPER_VOICE_NAME) or PIPER_VOICE_NAME)
        for vid, meta in LOCAL_PIPER_VOICES.items():
            self.combo_local_voice.addItem(meta["label"], userData=vid)
        for i in range(self.combo_local_voice.count()):
            if self.combo_local_voice.itemData(i) == cur_lvoice:
                self.combo_local_voice.setCurrentIndex(i)
                break
        pvoice_row.addWidget(self.combo_local_voice, 1)
        local_layout.addLayout(pvoice_row)

        layout.addWidget(local_box)

        # Conciseness Enforcement Info
        concise_box = QGroupBox("ULTRA-CONCISE ANSWER POLICY")
        concise_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #86868B;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 12px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        concise_layout = QVBoxLayout(concise_box)

        c_info = QLabel(
            "AURA is tuned for zero latency and razor-sharp brevity: Answers are delivered in one word or exactly one short sentence (<12 words).\n"
            "Preambles, greetings, repeat questions, and conversational filler are strictly eliminated."
        )
        c_info.setStyleSheet("color: #86868B; font-size: 11px; line-height: 1.4;")
        c_info.setWordWrap(True)
        concise_layout.addWidget(c_info)

        layout.addWidget(concise_box)
        layout.addStretch()

        return widget

    def _preview_selected_voice(self):
        """Play authentic neural voice persona sample or synthesized acoustic preview."""
        if getattr(self, "_is_previewing", False):
            # User clicked while playing: stop immediately
            try:
                self.audio_player.stop_preview()
            except Exception:
                pass
            self._reset_preview_voice_btn()
            return

        idx = self.combo_voice.currentIndex()
        profile = self.combo_voice.itemData(idx)
        voice_name = "Aoede"
        if profile and isinstance(profile, dict):
            voice_name = profile.get("voice_name", profile.get("id", "Aoede"))
        elif self.combo_voice.currentText():
            voice_name = self.combo_voice.currentText().split()[0]

        logger.info("Playing spoken persona voice preview for: %s", voice_name)
        self._is_previewing = True
        self.btn_preview_voice.setText("⏹ Stop")
        self.btn_preview_voice.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 69, 58, 0.20);
                color: #FF453A;
                border: 1px solid #FF453A;
                border-radius: 9px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(255, 69, 58, 0.35);
            }
        """)

        # Retrieve authentic spoken audio sample
        try:
            pcm, sample_rate, duration_sec = get_voice_preview_pcm(voice_name)
            self.audio_player.play_preview(pcm)
            timeout_ms = max(1500, int(duration_sec * 1000) + 300)
        except Exception as e:
            logger.error("Error playing voice preview: %s", e)
            timeout_ms = 2000

        if hasattr(self, "_preview_timer") and self._preview_timer is not None:
            self._preview_timer.stop()
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._reset_preview_voice_btn)
        self._preview_timer.start(timeout_ms)

    def _reset_preview_voice_btn(self):
        self._is_previewing = False
        if hasattr(self, "_preview_timer") and self._preview_timer is not None:
            self._preview_timer.stop()
        self.btn_preview_voice.setText("▶ Preview Voice")
        self.btn_preview_voice.setStyleSheet("""
            QPushButton {
                background-color: #1C1C1E;
                color: #2997FF;
                border: 1px solid rgba(41, 151, 255, 0.4);
                border-radius: 9px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(41, 151, 255, 0.15);
                color: #64D2FF;
                border: 1px solid rgba(41, 151, 255, 0.6);
            }
        """)

    def _create_system_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(14, 14, 14, 14)

        box = QGroupBox("SYSTEM BEHAVIOR & INTEGRATION")
        box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #86868B;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        b_layout = QVBoxLayout(box)
        b_layout.setSpacing(12)

        self.chk_startup = ToggleSwitch("Start with Windows (Launch silently in system tray)")
        self.chk_startup.setChecked(WindowsStartupManager.is_startup_enabled())
        b_layout.addWidget(self.chk_startup)

        self.chk_start_minimized = ToggleSwitch("Start AURA minimized to system tray")
        self.chk_start_minimized.setChecked(settings_manager.get("ui.start_minimized", False))
        b_layout.addWidget(self.chk_start_minimized)

        self.chk_tray = ToggleSwitch("Minimize to system tray on window close (✕)")
        self.chk_tray.setChecked(settings_manager.get("system.minimize_to_tray", True))
        b_layout.addWidget(self.chk_tray)

        self.chk_notifs = ToggleSwitch("Show Windows desktop notifications on connection errors")
        self.chk_notifs.setChecked(settings_manager.get("system.notifications_enabled", True))
        b_layout.addWidget(self.chk_notifs)

        self.chk_single_instance = ToggleSwitch("Prevent duplicate instances (Single-Instance Mutex Guard)")
        self.chk_single_instance.setChecked(settings_manager.get("system.prevent_duplicate_instances", True))
        b_layout.addWidget(self.chk_single_instance)

        self.chk_floating = ToggleSwitch("Show Dynamic Island status pill widget on desktop")
        self.chk_floating.setChecked(settings_manager.get("ui.show_floating_indicator", False))
        b_layout.addWidget(self.chk_floating)

        layout.addWidget(box)

        # Privacy Preferences Box
        pref_box = QGroupBox("DATA RETENTION & HARDWARE PRIVACY POLICIES")
        pref_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #86868B;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        pref_layout = QVBoxLayout(pref_box)
        pref_layout.setSpacing(12)

        self.chk_retain_transcripts = ToggleSwitch("Save conversation transcripts in local history database")
        self.chk_retain_transcripts.setChecked(settings_manager.get("privacy.retain_transcripts", True))
        pref_layout.addWidget(self.chk_retain_transcripts)

        self.chk_retain_audio = ToggleSwitch("Cache audio response turns in memory for instant replay")
        self.chk_retain_audio.setChecked(settings_manager.get("privacy.retain_audio", True))
        pref_layout.addWidget(self.chk_retain_audio)

        self.chk_strict_idle = ToggleSwitch("Strict Zero-Listen Idle (Hardware mic completely closed when idle)")
        self.chk_strict_idle.setChecked(settings_manager.get("privacy.strict_zero_listen_idle", False))
        pref_layout.addWidget(self.chk_strict_idle)

        layout.addWidget(pref_box)

        layout.addStretch()

        return widget

    def _create_privacy_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(14, 14, 14, 14)

        box = QGroupBox("LOCAL PROCESSING & PRIVACY ARCHITECTURE")
        box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #86868B;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        b_layout = QVBoxLayout(box)
        b_layout.setSpacing(10)

        info = QLabel(
            "• Zero Passive Listening: Microphone hardware is only opened when Push-to-Talk is explicitly held.\n\n"
            "• Zero Telemetry Retention: Audio frames are streamed directly to your private Gemini session via secure WebSocket (TLS 1.3) and never cached to disk.\n\n"
            "• DPAPI Vault Security: API keys are encrypted at rest using Windows Credential Manager and tied to your Windows user logon account.\n\n"
            "• Local Pre-Roll Buffer: The 200ms pre-roll circular buffer exists strictly in volatile memory (RAM) and is purged after each turn."
        )
        info.setStyleSheet("color: #86868B; font-size: 11px; line-height: 1.5;")
        info.setWordWrap(True)
        b_layout.addWidget(info)

        layout.addWidget(box)

        # Privacy Preferences Box
        pref_box = QGroupBox("DATA RETENTION & HARDWARE PRIVACY POLICIES")
        pref_box.setStyleSheet("""
            QGroupBox {
                background-color: #141416;
                border: 1px solid #242426;
                border-radius: 14px;
                font-size: 11px;
                font-weight: 700;
                color: #86868B;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        pref_layout = QVBoxLayout(pref_box)
        pref_layout.setSpacing(12)

        self.chk_retain_transcripts = ToggleSwitch("Save conversation transcripts in local history database")
        self.chk_retain_transcripts.setChecked(settings_manager.get("privacy.retain_transcripts", True))
        pref_layout.addWidget(self.chk_retain_transcripts)

        self.chk_retain_audio = ToggleSwitch("Cache audio response turns in memory for instant replay")
        self.chk_retain_audio.setChecked(settings_manager.get("privacy.retain_audio", True))
        pref_layout.addWidget(self.chk_retain_audio)

        self.chk_strict_idle = ToggleSwitch("Strict Zero-Listen Idle (Hardware mic completely closed when idle)")
        self.chk_strict_idle.setChecked(settings_manager.get("privacy.strict_zero_listen_idle", False))
        pref_layout.addWidget(self.chk_strict_idle)

        layout.addWidget(pref_box)

        layout.addStretch()

        return widget

    def _set_engine_mode_ui(self, mode: str):
        """Update UI appearance and state for Cloud vs Local engine mode."""
        self.current_engine_mode = mode

        active_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7033FF, stop:1 #4F1FE2);
                color: #FFFFFF;
                font-size: 12px;
                font-weight: 700;
                border-radius: 9px;
                border: 1px solid rgba(184, 124, 248, 0.70);
                padding: 6px 14px;
            }
        """
        inactive_style = """
            QPushButton {
                background-color: #161122;
                color: #8E8E93;
                font-size: 12px;
                font-weight: 500;
                border-radius: 9px;
                border: 1px solid rgba(184, 124, 248, 0.20);
                padding: 6px 14px;
            }
            QPushButton:hover {
                background-color: #231A36;
                color: #F5F5F7;
                border: 1px solid rgba(184, 124, 248, 0.40);
            }
        """

        if mode == "cloud":
            self.btn_engine_cloud.setChecked(True)
            self.btn_engine_local.setChecked(False)
            self.btn_engine_cloud.setStyleSheet(active_style)
            self.btn_engine_local.setStyleSheet(inactive_style)
            self.txt_api_key.setEnabled(True)
            self.lbl_engine_status.setText(
                "⚡ Cloud Engine Active: Connects directly to Google Gemini Live API for low-latency duplex conversation. "
                "(Requires API key and active internet connection)."
            )
            self.lbl_engine_status.setStyleSheet("color: #B87CF8; font-size: 11px;")
            self.key_status_label.setText(
                f"Vault Status: {'Configured in Windows Credential Manager' if self.cred_manager.is_api_key_configured() else 'Not Configured'}"
            )
            self.key_status_label.setStyleSheet(
                f"color: {'#30D158' if self.cred_manager.is_api_key_configured() else '#FF453A'}; font-size: 11px; font-weight: 600;"
            )
        else:
            self.btn_engine_cloud.setChecked(False)
            self.btn_engine_local.setChecked(True)
            self.btn_engine_cloud.setStyleSheet(inactive_style)
            self.btn_engine_local.setStyleSheet(active_style)
            self.txt_api_key.setEnabled(False)
            self.lbl_engine_status.setText(
                "💻 Local Engine Active: 100% on-device Whisper STT, offline reasoning, and native SAPI voice. "
                "Zero API key required, zero internet needed, completely private."
            )
            self.lbl_engine_status.setStyleSheet("color: #30D158; font-size: 11px;")
            self.key_status_label.setText("🟢 Standalone On-Device Engine Active (Zero API Key Needed)")
            self.key_status_label.setStyleSheet("color: #30D158; font-size: 11px; font-weight: 700;")

    def _toggle_echo(self, btn: QPushButton):
        if self.txt_api_key.echoMode() == QLineEdit.Password:
            self.txt_api_key.setEchoMode(QLineEdit.Normal)
            btn.setText("Hide")
        else:
            self.txt_api_key.setEchoMode(QLineEdit.Password)
            btn.setText("Show")

    def _open_model_manager(self):
        from ui.model_manager_dialog import ModelManagerDialog
        dlg = ModelManagerDialog(self)
        dlg.exec()

    def _open_macro_editor(self):
        from ui.model_manager_dialog import MacroEditorDialog
        dlg = MacroEditorDialog(self)
        dlg.exec()

    def _on_voice_changed(self, index: int):
        profile = self.combo_voice.itemData(index)
        if profile and isinstance(profile, dict):
            accent = profile.get("accent", "")
            if accent:
                self.txt_language.setText(accent)

    def _save_all_and_close(self):
        """Save settings across all tabs and apply immediately."""
        logger.info("Executing comprehensive Save & Apply across all settings tabs...")

        # 1. Save and apply Tab 0: Shortcut & Keyboard Hardware
        try:
            if hasattr(self, "tab_shortcut") and self.tab_shortcut:
                self.tab_shortcut.save()
        except Exception as e:
            logger.error("Error saving shortcut settings: %s", e)

        # 2. Save and apply Tab 1: Audio Devices, Gain, Gate, Sounds & Latency
        try:
            if hasattr(self, "tab_audio") and self.tab_audio:
                self.tab_audio.save()
        except Exception as e:
            logger.error("Error saving audio settings: %s", e)

        # 3. Save Tab 2: Intelligence & Credentials
        key = self.txt_api_key.text().strip()
        if key:
            if hasattr(self.cred_manager, "set_api_key"):
                self.cred_manager.set_api_key(key)
            else:
                self.cred_manager.save_api_key(key)
        else:
            self.cred_manager.delete_api_key()

        settings_manager.set("ai.engine_mode", self.current_engine_mode)

        # Dynamic memory management: If Cloud mode, completely evict local models from RAM!
        if self.current_engine_mode == "cloud":
            try:
                from ai.local_engine import local_engine
                local_engine.unload_model()
            except Exception as e:
                logger.error("Error evicting local engine: %s", e)
        else:
            try:
                from ai.local_engine import local_engine
                import threading
                threading.Thread(target=local_engine.load_model, daemon=True).start()
            except Exception as e:
                logger.error("Error pre-warming local engine: %s", e)

        settings_manager.set("ai.model", self.combo_model.currentText())

        idx = self.combo_voice.currentIndex()
        profile = self.combo_voice.itemData(idx)
        if profile and isinstance(profile, dict):
            settings_manager.set("ai.voice", profile.get("id", profile.get("voice_name")))
        else:
            settings_manager.set("ai.voice", self.combo_voice.currentText())

        settings_manager.set("ai.language", self.txt_language.text().strip())

        if hasattr(self, "combo_local_llm"):
            new_llm_size = self.combo_local_llm.currentData() or "auto"
            old_llm_size = settings_manager.get("ai.local_llm_size", "auto")
            settings_manager.set("ai.local_llm_size", new_llm_size)
            if self.current_engine_mode == "local" and new_llm_size != old_llm_size:
                try:
                    from ai.local_engine import local_engine
                    import threading
                    threading.Thread(target=local_engine.load_llm, daemon=True).start()
                except Exception:
                    pass
        if hasattr(self, "combo_local_whisper"):
            new_wh = self.combo_local_whisper.currentData() or "base.en"
            old_wh = settings_manager.get("ai.local_whisper_model", "base.en")
            settings_manager.set("ai.local_whisper_model", new_wh)
            if self.current_engine_mode == "local" and new_wh != old_wh:
                try:
                    from ai.local_engine import local_engine
                    import threading
                    threading.Thread(target=local_engine.load_model, daemon=True).start()
                except Exception:
                    pass
        if hasattr(self, "chk_offline_web"):
            settings_manager.set("ai.offline_web_search", self.chk_offline_web.isChecked())
        if hasattr(self, "chk_wake_word"):
            settings_manager.set("ai.wake_word_enabled", self.chk_wake_word.isChecked())
        if hasattr(self, "combo_local_voice"):
            new_lvoice = self.combo_local_voice.currentData() or "en_US-amy-medium"
            old_lvoice = settings_manager.get("ai.local_voice", "en_US-amy-medium")
            settings_manager.set("ai.local_voice", new_lvoice)
            if self.current_engine_mode == "local" and new_lvoice != old_lvoice:
                try:
                    from ai.local_engine import local_engine
                    import threading
                    threading.Thread(target=local_engine.load_tts, daemon=True).start()
                except Exception:
                    pass

        # 4. Save Tab 3: System & Window Behavior
        is_startup = self.chk_startup.isChecked()
        settings_manager.set("system.start_with_windows", is_startup)
        settings_manager.set("ui.start_minimized", self.chk_start_minimized.isChecked())
        settings_manager.set("system.minimize_to_tray", self.chk_tray.isChecked())
        settings_manager.set("system.notifications_enabled", self.chk_notifs.isChecked())
        settings_manager.set("system.prevent_duplicate_instances", self.chk_single_instance.isChecked())
        settings_manager.set("ui.show_floating_indicator", self.chk_floating.isChecked())

        # Update Windows startup registry / autorun
        WindowsStartupManager.set_startup_enabled(is_startup, start_minimized=True)

        # 5. Save Tab 4: Privacy & Retention
        if hasattr(self, "chk_retain_transcripts"):
            settings_manager.set("privacy.retain_transcripts", self.chk_retain_transcripts.isChecked())
        if hasattr(self, "chk_retain_audio"):
            settings_manager.set("privacy.retain_audio", self.chk_retain_audio.isChecked())
        if hasattr(self, "chk_strict_idle"):
            settings_manager.set("privacy.strict_zero_listen_idle", self.chk_strict_idle.isChecked())

        # 6. Persist all updated configurations to disk
        settings_manager.save()

        logger.info("All settings saved and applied successfully across all categories.")
        self.settings_applied.emit()
        self.accept()
