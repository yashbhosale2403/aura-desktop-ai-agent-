"""
Apple macOS / iPadOS Style Settings Window for AURA Voice Intelligence.
Features:
- Two-pane layout with modern left sidebar category navigation and live search bar.
- Interactive Voice Persona Previews (▶ Preview audio button playing 2-second voice samples).
- 5 Organized Category Panes (Shortcut, Audio & Hardware, Intelligence, System, Privacy).
- Every control applies the moment it changes (no Save / Cancel), like the dashboard switches.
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
from ui.privacy_status import privacy_points
from ai.prompt_config import VOICE_PROFILES, AVAILABLE_VOICES, DEFAULT_MODEL, DEFAULT_VOICE
from ui.theme import primary_button_qss, ghost_button_qss, danger_button_qss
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
    api_key_changed = Signal()            # a key was saved or removed: the app reconnects
    _external_setting = Signal(str, object)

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
        self.setMinimumSize(760, 500)

        self._sidebar_buttons: List[QPushButton] = []
        self._category_keywords: Dict[int, List[str]] = {
            0: ["shortcut", "key", "hardware", "hook", "f8", "copilot", "polling", "keyboard", "dual", "debounce", "win32"],
            1: ["audio", "mic", "microphone", "input", "output", "speaker", "gain", "gate", "led", "test", "record", "filter", "chime", "earcon", "speed"],
            2: ["ai", "api", "key", "model", "voice", "persona", "preview", "gemini", "concise", "language", "vault", "credential", "intelligence"],
            3: ["system", "startup", "boot", "tray", "minimize", "notification", "indicator", "floating", "island"],
            4: ["privacy", "retention", "security", "dpapi", "local", "zero", "encryption"],
            5: ["productivity", "notes", "obsidian", "notion", "calendar", "outlook", "google", "mail", "email",
                "meeting", "lecture", "digest", "clipboard", "dictation", "voice typing", "rewrite", "battery",
                "power", "length", "brief", "detailed", "follow", "search folders", "reminder"],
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
                border: 1px solid rgba(94, 234, 212, 0.22);
                border-radius: 9px;
                padding: 7px 11px;
                font-size: 12px;
                selection-background-color: {COLOR_AURA_VIOLET};
            }}
            QLineEdit:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
                background-color: #12141C;
            }}
            QSpinBox {{
                background-color: {COLOR_BG_INPUT};
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(94, 234, 212, 0.22);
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
                border: 1px solid rgba(94, 234, 212, 0.22);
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
                image: url({ensure_chevron_png("#A3A9B4")});
                width: 12px;
                height: 12px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #161922;
                color: {COLOR_TEXT_PRIMARY};
                selection-background-color: {COLOR_AURA_VIOLET};
                border: 1px solid rgba(94, 234, 212, 0.35);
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
                border: 1px solid rgba(94, 234, 212, 0.30);
                background-color: #11131A;
            }}
            QCheckBox::indicator:checked {{
                background-color: #5EEAD4;
                border: 1px solid #5EEAD4;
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
                border: 1px solid rgba(94, 234, 212, 0.30);
                background-color: #11131A;
            }}
            QRadioButton::indicator:checked {{
                background-color: #5EEAD4;
                border: 4px solid #17463C;
            }}
        """)

        self._init_ui()
        self._setup_instant_apply()

    def _wrap_in_scroll(self, widget: QWidget) -> QScrollArea:
        """Wrap category content in a clean, frameless scroll area."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Long drop-down entries (device names, model names) must not push the page wider
        for combo in widget.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(14)
        scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
            QWidget#qt_scrollarea_viewport, QWidget#SettingsPage {
                background: transparent;
            }
            QScrollBar:vertical {
                background: #0C0D13;
                width: 8px;
                border-radius: 4px;
                margin: 4px 0px 4px 0px;
            }
            QScrollBar::handle:vertical {
                background: #1C1F2B;
                border-radius: 4px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover {
                background: #2A2F3F;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar:horizontal {
                height: 0px;
            }
        """)
        # The page shows the dark panel behind it (the light default palette would show otherwise)
        if not widget.objectName():
            widget.setObjectName("SettingsPage")
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(widget)
        return scroll

    def center_on_screen(self):
        """Center the window on the primary screen.

        The first time it opens it gets a size that fits every page; after that it
        keeps whatever size the user gave it.
        """
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if not getattr(self, "_sized_once", False):
            self._sized_once = True
            self.resize(min(860, int(screen.width() * 0.92)), min(640, int(screen.height() * 0.88)))
        width, height = self.width(), self.height()
        x = screen.x() + (screen.width() - width) // 2
        y = screen.y() + (screen.height() - height) // 2
        self.move(x, y)

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_dwm_frame(self)
        self.center_on_screen()
        self.refresh_from_settings()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if hasattr(self, "tab_shortcut") and self.tab_shortcut and self.tab_shortcut._is_capturing:
                self.tab_shortcut._cancel_capture()
                return
            self.reject()
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            # Enter belongs to the focused field (e.g. Save key); never close the window by accident
            event.accept()
            return
        super().keyPressEvent(event)

    def done(self, result: int):
        # Every change is already applied; just make sure a half-typed field is kept too
        self.flush_pending()
        super().done(result)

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
        lbl_sub = QLabel("Preferences")
        lbl_sub.setStyleSheet("font-size: 12px; color: #8F96A3;")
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
                background-color: #11131A;
                color: #8F96A3;
                font-size: 12px;
                font-weight: bold;
                border: 1px solid #1C1F2B;
                border-radius: 14px;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
                border: 1px solid #2A2F3F;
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
        sidebar_frame.setObjectName("SettingsSidebar")
        sidebar_frame.setFixedWidth(200)
        sidebar_frame.setStyleSheet(f"""
            QFrame#SettingsSidebar {{
                background-color: {COLOR_BG_SIDEBAR};
                border: 1px solid rgba(94, 234, 212, 0.18);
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
                background-color: #12141C;
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(94, 234, 212, 0.22);
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
                background-color: #1A1D27;
            }}
        """)
        self.txt_search.textChanged.connect(self._on_search_text_changed)
        sidebar_layout.addWidget(self.txt_search)

        sidebar_layout.addSpacing(4)

        # Navigation Category Buttons
        categories = [
            ("⌨️", "Shortcut"),
            ("🎙️", "Audio && Mic"),
            ("🧠", "Intelligence"),
            ("⚙️", "System"),
            ("🛡️", "Privacy"),
            ("✅", "Productivity"),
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
        # Says whether a Gemini key is actually saved (see _key_badge_text)
        vault_badge = QLabel(self._key_badge_text())
        self.vault_badge = vault_badge
        vault_badge.setAlignment(Qt.AlignCenter)
        vault_badge.setStyleSheet(f"""
            color: {COLOR_TEXT_SECONDARY};
            font-size: 12px;
            padding: 6px;
            background-color: #12141C;
            border-radius: 8px;
            border: 1px solid rgba(94, 234, 212, 0.18);
        """)
        sidebar_layout.addWidget(vault_badge)

        body_layout.addWidget(sidebar_frame)

        # Right Content Area (QStackedWidget inside a container)
        content_container = QFrame()
        content_container.setObjectName("SettingsContent")  # the style must not reach the frames inside
        content_container.setStyleSheet(f"""
            QFrame#SettingsContent {{
                background-color: {COLOR_BG_INPUT};
                border: 1px solid rgba(94, 234, 212, 0.18);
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

        # Tab 5: Productivity (notes, calendar, hotkeys, battery...)
        from ui.productivity_settings import ProductivitySettingsWidget
        self.tab_productivity = ProductivitySettingsWidget()
        self.tabs.addWidget(self._wrap_in_scroll(self.tab_productivity))

        content_layout.addWidget(self.tabs)
        body_layout.addWidget(content_container, 1)

        main_layout.addLayout(body_layout, 1)

        # Refresh sidebar active button styling
        self._update_sidebar_styling(0)

        # 3. Bottom Pinned Buttons Bar
        btn_bar = QHBoxLayout()
        btn_bar.setContentsMargins(4, 4, 4, 0)
        btn_bar.setSpacing(10)

        # Every control applies the moment it changes (see _setup_instant_apply), the same
        # way the dashboard switches do, so there is nothing to Save or Cancel.
        self.lbl_applied = QLabel("✓ Changes apply right away")
        self.lbl_applied.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 12px;")
        self.lbl_applied.setAccessibleName("Changes apply right away")

        btn_save = QPushButton("Done")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setToolTip("Close Settings (Esc). Your changes are already saved.")
        btn_save.setAccessibleName("Done, close Settings")
        self.btn_done = btn_save
        btn_save.setStyleSheet(primary_button_qss(font_px=13, pad="8px 26px", radius=16))
        btn_save.clicked.connect(self.accept)

        btn_bar.addWidget(self.lbl_applied)
        btn_bar.addStretch()
        btn_bar.addWidget(btn_save)

        main_layout.addLayout(btn_bar)

    def _select_category(self, index: int):
        """Switch active settings category tab."""
        self.tabs.setCurrentIndex(index)
        self._update_sidebar_styling(index)

    SECTIONS = {"shortcut": 0, "audio": 1, "ai": 2, "intelligence": 2, "system": 3, "privacy": 4,
                "productivity": 5, "notes": 5, "calendar": 5, "meetings": 5, "power": 5}

    def show_section(self, name: str):
        """Open a page by name (the dashboard's "Change" links use this)."""
        idx = self.SECTIONS.get((name or "").strip().lower())
        if idx is not None:
            self._select_category(idx)

    def _update_sidebar_styling(self, active_index: int):
        """Highlight the open page in the sidebar."""
        active_style = f"""
            QPushButton {{
                background-color: #17463C;
                color: #5EEAD4;
                font-size: 12px;
                font-weight: 600;
                text-align: left;
                padding: 9px 12px;
                border-radius: 9px;
                border: 1px solid rgba(94, 234, 212, 0.28);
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
                background-color: #1A1D27;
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
        engine_box = QGroupBox("WHERE ANSWERS COME FROM")
        engine_box.setStyleSheet(f"""
            QGroupBox {{
                background-color: #0C0D13;
                border: 1px solid rgba(94, 234, 212, 0.25);
                border-radius: 14px;
                font-size: 12px;
                font-weight: 700;
                color: #5EEAD4;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 12px;
                padding-left: 14px;
                padding-right: 14px;
            }}
        """)
        engine_layout = QVBoxLayout(engine_box)
        engine_layout.setSpacing(10)

        lbl_engine_desc = QLabel("Choose where answers come from: this PC, Google Gemini, or both (Hybrid):")
        lbl_engine_desc.setStyleSheet("color: #A3A9B4; font-size: 12px;")
        lbl_engine_desc.setWordWrap(True)
        engine_layout.addWidget(lbl_engine_desc)

        # Segmented Button Row
        toggle_row = QHBoxLayout()
        toggle_row.setSpacing(12)

        self.btn_engine_cloud = QPushButton("☁️ Cloud")
        self.btn_engine_cloud.setCursor(Qt.PointingHandCursor)
        self.btn_engine_cloud.setCheckable(True)
        self.btn_engine_cloud.setFixedHeight(38)

        self.btn_engine_local = QPushButton("💻 Offline")
        self.btn_engine_local.setCursor(Qt.PointingHandCursor)
        self.btn_engine_local.setCheckable(True)
        self.btn_engine_local.setFixedHeight(38)

        self.btn_engine_hybrid = QPushButton("🔀 Hybrid")
        self.btn_engine_hybrid.setCursor(Qt.PointingHandCursor)
        self.btn_engine_hybrid.setCheckable(True)
        self.btn_engine_hybrid.setFixedHeight(38)

        # Same order as the home screen switch: Offline | Hybrid | Cloud
        toggle_row.addWidget(self.btn_engine_local, 1)
        toggle_row.addWidget(self.btn_engine_hybrid, 1)
        toggle_row.addWidget(self.btn_engine_cloud, 1)
        engine_layout.addLayout(toggle_row)

        self.lbl_engine_status = QLabel("")
        self.lbl_engine_status.setStyleSheet("font-size: 12px; line-height: 1.4;")
        self.lbl_engine_status.setWordWrap(True)
        engine_layout.addWidget(self.lbl_engine_status)

        # Where each task runs in each mode (the same chart as the "i" on the home screen)
        self.lbl_engine_chart = QLabel("")
        self.lbl_engine_chart.setTextFormat(Qt.RichText)
        self.lbl_engine_chart.setWordWrap(True)  # the summary line wraps instead of widening the page
        self.lbl_engine_chart.setStyleSheet(
            "background-color: #0A0B10; border: 1px solid #12141C; border-radius: 10px; padding: 8px 10px;"
        )
        self.lbl_engine_chart.setAccessibleName("Where each task runs")
        engine_layout.addWidget(self.lbl_engine_chart)

        layout.addWidget(engine_box)

        # 2. API Key Card
        self.key_box = QGroupBox("AURA INTELLIGENCE CREDENTIALS")
        self.key_box.setStyleSheet("""
            QGroupBox {
                background-color: #0C0D13;
                border: 1px solid #12141C;
                border-radius: 14px;
                font-size: 12px;
                font-weight: 700;
                color: #8F96A3;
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
        lbl_api.setStyleSheet("color: #ECEEF2; font-weight: 600;")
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
                background-color: #11131A;
                color: #A3A9B4;
                border: 1px solid #1C1F2B;
                border-radius: 8px;
                padding: 6px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
            }
        """)
        self.btn_toggle_echo.clicked.connect(lambda: self._toggle_echo(self.btn_toggle_echo))
        self.btn_toggle_echo.setAccessibleName("Show or hide the API key")
        key_row.addWidget(self.btn_toggle_echo)

        key_layout.addLayout(key_row)

        # A key is applied only when you choose to: a half-pasted key must never replace a working one
        key_btn_row = QHBoxLayout()
        key_btn_row.setSpacing(8)
        self.btn_save_key = QPushButton("Save key")
        self.btn_save_key.setCursor(Qt.PointingHandCursor)
        self.btn_save_key.setToolTip("Save this key and reconnect (Enter)")
        self.btn_save_key.setStyleSheet(primary_button_qss(font_px=12, pad="6px 16px", radius=10))
        self.btn_save_key.clicked.connect(self._save_api_key)
        key_btn_row.addWidget(self.btn_save_key)
        self.btn_remove_key = QPushButton("Remove key")
        self.btn_remove_key.setCursor(Qt.PointingHandCursor)
        self.btn_remove_key.setToolTip("Delete the saved key from this PC")
        self.btn_remove_key.setStyleSheet("""
            QPushButton {
                background-color: #11131A; color: #FCA5A5; border: 1px solid #1C1F2B;
                border-radius: 8px; padding: 6px 14px; font-size: 12px; font-weight: 600;
            }
            QPushButton:hover { background-color: rgba(248, 113, 113, 0.15); border-color: rgba(248, 113, 113, 0.4); }
            QPushButton:disabled { color: #A3A9B4; }
        """)
        self.btn_remove_key.clicked.connect(self._remove_api_key)
        key_btn_row.addWidget(self.btn_remove_key)
        key_btn_row.addStretch()
        key_layout.addLayout(key_btn_row)
        self.txt_api_key.textChanged.connect(self._update_key_buttons)
        self.txt_api_key.returnPressed.connect(self._save_api_key)

        self.key_status_label = QLabel(
            ("Key stored securely" if self.cred_manager.is_api_key_configured() else "No key saved yet")
        )
        self.key_status_label.setStyleSheet(
            f"color: {'#4ADE80' if self.cred_manager.is_api_key_configured() else '#F87171'}; font-size: 12px; font-weight: 600;"
        )
        key_layout.addWidget(self.key_status_label)

        sec_notice = QLabel(
            "🔒 Your key is kept in Windows Credential Manager, protected by your Windows sign-in. "
            "It is only sent to Google, to answer your questions."
        )
        sec_notice.setStyleSheet("color: #A3A9B4; font-size: 12px; line-height: 1.3;")
        sec_notice.setWordWrap(True)
        key_layout.addWidget(sec_notice)

        layout.addWidget(self.key_box)

        # Wire toggle events
        self.current_engine_mode = settings_manager.get("ai.engine_mode", "cloud")
        # Clicks are wired in _setup_instant_apply (they save the mode right away)
        self._set_engine_mode_ui(self.current_engine_mode)

        # AI Voice & Model Box
        voice_box = QGroupBox("CLOUD VOICE && MODEL")
        voice_box.setStyleSheet("""
            QGroupBox {
                background-color: #0C0D13;
                border: 1px solid #12141C;
                border-radius: 14px;
                font-size: 12px;
                font-weight: 700;
                color: #8F96A3;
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
        lbl_mod.setStyleSheet("color: #ECEEF2;")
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
        lbl_v = QLabel("Voice:")
        lbl_v.setStyleSheet("color: #ECEEF2;")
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
                background-color: #161922;
                color: {COLOR_AURA_LAVENDER};
                border: 1px solid rgba(94, 234, 212, 0.40);
                border-radius: 9px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: rgba(94, 234, 212, 0.15);
                color: #FFFFFF;
                border: 1px solid rgba(94, 234, 212, 0.70);
            }}
        """)
        self.btn_preview_voice.clicked.connect(self._preview_selected_voice)
        voice_row.addWidget(self.btn_preview_voice)

        voice_layout.addLayout(voice_row)

        # Language
        lang_row = QHBoxLayout()
        lbl_lang = QLabel("Language:")
        lbl_lang.setStyleSheet("color: #ECEEF2;")
        lang_row.addWidget(lbl_lang)
        self.txt_language = QLineEdit()
        self.txt_language.setText(settings_manager.get("ai.language", "Indian English"))
        lang_row.addWidget(self.txt_language)
        voice_layout.addLayout(lang_row)

        layout.addWidget(voice_box)

        # Offline Model & Voice (Local Engine)
        local_box = QGroupBox("OFFLINE MODEL && VOICE")
        local_box.setStyleSheet(voice_box.styleSheet())
        local_layout = QVBoxLayout(local_box)
        local_layout.setSpacing(10)

        # One-Click Optimization Presets
        # The label sits above the three buttons so the row fits the narrowest window
        lbl_preset = QLabel("Quick setup:")
        lbl_preset.setStyleSheet("color: #ECEEF2;")
        local_layout.addWidget(lbl_preset)
        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        btn_fast = QPushButton("⚡ Balanced (4B)")
        btn_max = QPushButton("🧠 Max quality (7B)")
        btn_low = QPushButton("🪶 Low RAM (0.5B)")
        for b in (btn_fast, btn_max, btn_low):
            b.setStyleSheet(
                "QPushButton { background-color: #161922; color: #ECEEF2; border: 1px solid rgba(94, 234, 212, 0.28); "
                "border-radius: 7px; padding: 4px 10px; font-size: 12px; } "
                "QPushButton:hover { background-color: #2A2F3F; border-color: rgba(94, 234, 212, 0.6); }"
            )
            preset_row.addWidget(b)
        preset_row.addStretch()
        local_layout.addLayout(preset_row)

        llm_row = QHBoxLayout()
        lbl_llm = QLabel("Offline model:")
        lbl_llm.setStyleSheet("color: #ECEEF2;")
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
        lbl_wh = QLabel("Speech recognition:")
        lbl_wh.setStyleSheet("color: #ECEEF2;")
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

        self.chk_offline_web = ToggleSwitch("Let the offline model search the web when you are online")
        self.chk_offline_web.setChecked(bool(settings_manager.get("ai.offline_web_search", False)))
        local_layout.addWidget(self.chk_offline_web)

        self.chk_wake_word = ToggleSwitch("Hands-Free Wake Word ('Hey AURA') — optional, off by default for zero-listen privacy")
        self.chk_wake_word.setChecked(bool(settings_manager.get("ai.wake_word_enabled", False)))
        local_layout.addWidget(self.chk_wake_word)

        mgr_row = QHBoxLayout()
        self.btn_manage_models = QPushButton("📦 Manage offline models")
        self.btn_manage_macros = QPushButton("⚡ Voice Macros && Routines")
        for mb in (self.btn_manage_models, self.btn_manage_macros):
            mb.setStyleSheet(
                "QPushButton { background-color: #161922; color: #ECEEF2; border: 1px solid rgba(94, 234, 212, 0.32); "
                "border-radius: 8px; padding: 6px 12px; font-size: 12px; font-weight: 600; } "
                "QPushButton:hover { background-color: #2A2F3F; border-color: rgba(94, 234, 212, 0.65); }"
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
        lbl_gpu.setStyleSheet("color: #A3A9B4; font-size: 12px;")
        lbl_gpu.setWordWrap(True)  # GPU names can be long
        local_layout.addWidget(lbl_gpu)

        pvoice_row = QHBoxLayout()
        lbl_pv = QLabel("Offline voice:")
        lbl_pv.setStyleSheet("color: #ECEEF2;")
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
                background-color: #0C0D13;
                border: 1px solid #12141C;
                border-radius: 14px;
                font-size: 12px;
                font-weight: 700;
                color: #8F96A3;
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
        c_info.setStyleSheet("color: #8F96A3; font-size: 12px; line-height: 1.4;")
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
                background-color: rgba(248, 113, 113, 0.20);
                color: #F87171;
                border: 1px solid #F87171;
                border-radius: 9px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(248, 113, 113, 0.35);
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
                background-color: #11131A;
                color: #5EEAD4;
                border: 1px solid rgba(94, 234, 212, 0.4);
                border-radius: 9px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(94, 234, 212, 0.15);
                color: #7DD3FC;
                border: 1px solid rgba(94, 234, 212, 0.6);
            }
        """)

    def _create_system_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(14, 14, 14, 14)

        box = QGroupBox("STARTUP && WINDOW")
        box.setStyleSheet("""
            QGroupBox {
                background-color: #0C0D13;
                border: 1px solid #12141C;
                border-radius: 14px;
                font-size: 12px;
                font-weight: 700;
                color: #8F96A3;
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

        self.chk_notifs = ToggleSwitch("Show Windows desktop notifications (errors and tips; reminders always show)")
        self.chk_notifs.setChecked(settings_manager.get("system.notifications_enabled", True))
        b_layout.addWidget(self.chk_notifs)

        self.chk_single_instance = ToggleSwitch("Only allow one AURA window")
        self.chk_single_instance.setChecked(settings_manager.get("system.prevent_duplicate_instances", True))
        b_layout.addWidget(self.chk_single_instance)

        self.chk_floating = ToggleSwitch("Show a floating status bubble on the desktop")
        self.chk_floating.setChecked(settings_manager.get("ui.show_floating_indicator", False))
        b_layout.addWidget(self.chk_floating)

        layout.addWidget(box)

        layout.addStretch()

        return widget

    def _create_privacy_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(14, 14, 14, 14)

        box = QGroupBox("WHAT HAPPENS TO YOUR DATA")
        box.setStyleSheet("""
            QGroupBox {
                background-color: #0C0D13;
                border: 1px solid #12141C;
                border-radius: 14px;
                font-size: 12px;
                font-weight: 700;
                color: #8F96A3;
                letter-spacing: 1px;
                padding-top: 24px;
                padding-bottom: 14px;
                padding-left: 14px;
                padding-right: 14px;
            }
        """)
        b_layout = QVBoxLayout(box)
        b_layout.setSpacing(10)

        # Filled from the switches on this page (see _refresh_privacy_info), so it never
        # claims more than AURA does with the settings you are about to save.
        self.privacy_info = QLabel()
        self.privacy_info.setStyleSheet("color: #A3A9B4; font-size: 12px; line-height: 1.5;")
        self.privacy_info.setWordWrap(True)
        b_layout.addWidget(self.privacy_info)

        layout.addWidget(box)

        # Privacy Preferences Box
        pref_box = QGroupBox("WHAT AURA KEEPS")
        pref_box.setStyleSheet("""
            QGroupBox {
                background-color: #0C0D13;
                border: 1px solid #12141C;
                border-radius: 14px;
                font-size: 12px;
                font-weight: 700;
                color: #8F96A3;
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

        self.chk_retain_audio = ToggleSwitch("Keep the last spoken answer in memory so Replay (Ctrl+R) works")
        self.chk_retain_audio.setToolTip("Only the most recent answer is kept, in memory only, never on disk.")
        self.chk_retain_audio.setChecked(settings_manager.get("privacy.retain_audio", True))
        pref_layout.addWidget(self.chk_retain_audio)

        self.chk_strict_idle = ToggleSwitch("Close the microphone between questions (turns off 'Hey AURA')")
        self.chk_strict_idle.setToolTip(
            "The microphone opens only while you hold your shortcut. "
            "The first moment of a question may be clipped, and the 'Hey AURA' wake word can't listen.")
        self.chk_strict_idle.setChecked(settings_manager.get("privacy.strict_zero_listen_idle", False))
        pref_layout.addWidget(self.chk_strict_idle)

        layout.addWidget(pref_box)

        for chk in (self.chk_strict_idle, self.chk_retain_transcripts):
            chk.toggled.connect(self._refresh_privacy_info)
        if hasattr(self, "chk_wake_word"):
            self.chk_wake_word.toggled.connect(self._refresh_privacy_info)
        self._refresh_privacy_info()

        layout.addStretch()

        return widget

    def _refresh_privacy_info(self, *_):
        """Rewrite the Privacy page summary from the switches as they are set on screen now."""
        if not hasattr(self, "privacy_info"):
            return
        points = privacy_points(
            strict=self.chk_strict_idle.isChecked() if hasattr(self, "chk_strict_idle") else None,
            wake_word=self.chk_wake_word.isChecked() if hasattr(self, "chk_wake_word") else None,
            engine_mode=getattr(self, "current_engine_mode", None),
            retain_transcripts=self.chk_retain_transcripts.isChecked() if hasattr(self, "chk_retain_transcripts") else None,
        )
        self.privacy_info.setText("\n\n".join(f"• {p}" for p in points))

    def _set_engine_mode_ui(self, mode: str):
        """Update UI appearance and state for the Offline / Hybrid / Cloud engine mode."""
        if mode not in ("local", "hybrid", "cloud"):
            mode = "cloud"
        self.current_engine_mode = mode
        self._refresh_privacy_info()
        if hasattr(self, "lbl_engine_chart"):
            from ai.hybrid_router import chart_html
            self.lbl_engine_chart.setText(chart_html(mode))
        if hasattr(self, "btn_engine_hybrid"):
            self.btn_engine_hybrid.setChecked(mode == "hybrid")

        active_style = """
            QPushButton {
                background-color: #17463C;
                color: #5EEAD4;
                font-size: 12px;
                font-weight: 700;
                border-radius: 9px;
                border: 1px solid rgba(94, 234, 212, 0.55);
                padding: 6px 14px;
            }
        """
        inactive_style = """
            QPushButton {
                background-color: #12141C;
                color: #8F96A3;
                font-size: 12px;
                font-weight: 500;
                border-radius: 9px;
                border: 1px solid rgba(94, 234, 212, 0.20);
                padding: 6px 14px;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #ECEEF2;
                border: 1px solid rgba(94, 234, 212, 0.40);
            }
        """

        if hasattr(self, "btn_engine_hybrid"):
            self.btn_engine_hybrid.setStyleSheet(active_style if mode == "hybrid" else inactive_style)

        if mode in ("cloud", "hybrid"):
            self.btn_engine_cloud.setChecked(mode == "cloud")
            self.btn_engine_local.setChecked(False)
            self.btn_engine_cloud.setStyleSheet(active_style if mode == "cloud" else inactive_style)
            self.btn_engine_local.setStyleSheet(inactive_style)
            self.txt_api_key.setEnabled(True)
            if mode == "hybrid":
                self.lbl_engine_status.setText(
                    "🔀 Hybrid: commands, screen reading, selection, files and history stay on this PC. "
                    "Web searches and general questions go to Gemini as text. If the internet or key "
                    "fails, or Gemini is slow, this PC answers instead. Needs a Gemini key."
                )
                self.lbl_engine_status.setStyleSheet("color: #5EEAD4; font-size: 12px;")
            else:
                self.lbl_engine_status.setText(
                    "☁️ Cloud: answers come from Google Gemini. Needs a Gemini key and an internet connection."
                )
                self.lbl_engine_status.setStyleSheet("color: #5EEAD4; font-size: 12px;")
            self._refresh_key_badge()
            self.key_status_label.setText(
                ("Key stored securely" if self.cred_manager.is_api_key_configured() else "No key saved yet")
            )
            self.key_status_label.setStyleSheet(
                f"color: {'#4ADE80' if self.cred_manager.is_api_key_configured() else '#F87171'}; font-size: 12px; font-weight: 600;"
            )
        else:
            self.btn_engine_cloud.setChecked(False)
            self.btn_engine_local.setChecked(True)
            self.btn_engine_cloud.setStyleSheet(inactive_style)
            self.btn_engine_local.setStyleSheet(active_style)
            # The key field stays usable: you can add a key now and switch to Cloud later
            self.lbl_engine_status.setText(
                "💻 Offline: speech recognition, answers and voice all run on this PC. No key or internet needed."
            )
            self.lbl_engine_status.setStyleSheet("color: #4ADE80; font-size: 12px;")
            self.key_status_label.setText("🟢 Offline mode: no key needed")
            self.key_status_label.setStyleSheet("color: #4ADE80; font-size: 12px; font-weight: 700;")

    def _key_badge_text(self) -> str:
        try:
            saved = bool(self.cred_manager and self.cred_manager.is_api_key_configured())
        except Exception:
            saved = False
        return "🔒 Key stored securely" if saved else "🔑 No key saved yet"

    def _refresh_key_badge(self):
        if hasattr(self, "vault_badge"):
            self.vault_badge.setText(self._key_badge_text())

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

    # ------------------------------------------------------------------
    # Instant apply: every control writes its own setting the moment it changes
    # ------------------------------------------------------------------
    def _setup_instant_apply(self):
        """Bind each control to its setting.

        A change writes only that one setting (so it can never undo a change made on the
        dashboard meanwhile), runs its live side effect, and tells the app to re-apply.
        When something else changes a setting (the dashboard, the tray, the welcome
        screen), the control here follows it.
        """
        self._bindings: Dict[str, tuple] = {}
        self._pending_keys: List[str] = []
        self._writing_key: Optional[str] = None

        self._commit_timer = QTimer(self)
        self._commit_timer.setSingleShot(True)
        self._commit_timer.setInterval(180)
        self._commit_timer.timeout.connect(self.flush_pending)

        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.setInterval(250)
        self._apply_timer.timeout.connect(self.settings_applied.emit)

        self._unflash_timer = QTimer(self)
        self._unflash_timer.setSingleShot(True)
        self._unflash_timer.setInterval(1400)
        self._unflash_timer.timeout.connect(self._unflash_applied)

        self._external_setting.connect(self._on_setting_changed_elsewhere, Qt.QueuedConnection)

        def toggle(chk):
            return (chk, chk.isChecked, lambda v: chk.setChecked(bool(v)), chk.toggled)

        def combo_data(combo, default=None):
            def read():
                data = combo.currentData()
                return default if data is None else data

            def write(value):
                for i in range(combo.count()):
                    if combo.itemData(i) == value:
                        combo.setCurrentIndex(i)
                        return
            return (combo, read, write, combo.currentIndexChanged)

        def combo_float(combo, default=1.0):
            def write(value):
                try:
                    target = float(value)
                except (TypeError, ValueError):
                    return
                for i in range(combo.count()):
                    data = combo.itemData(i)
                    if data is not None and abs(float(data) - target) < 0.02:
                        combo.setCurrentIndex(i)
                        return
                # Set elsewhere to a speed this list doesn't offer: show it rather than a wrong one
                combo.addItem(f"{target:g}x", target)
                combo.setCurrentIndex(combo.count() - 1)
            return (combo, lambda: float(combo.currentData() or default), write, combo.currentIndexChanged)

        def slider(sl, scale, label_fn=None):
            def write(value):
                try:
                    sl.setValue(int(round(float(value) * scale)))
                except (TypeError, ValueError):
                    return
                if label_fn:
                    label_fn(sl.value())
            return (sl, lambda: sl.value() / scale, write, sl.valueChanged)

        def voice_combo(combo):
            def read():
                profile = combo.currentData()
                if isinstance(profile, dict):
                    return profile.get("id", profile.get("voice_name"))
                return combo.currentText()

            def write(value):
                for i in range(combo.count()):
                    p = combo.itemData(i)
                    if value == combo.itemText(i) or (isinstance(p, dict) and value in (p.get("id"), p.get("voice_name"))):
                        combo.setCurrentIndex(i)
                        return
            return (combo, read, write, combo.currentIndexChanged)

        b = self._bind
        # Shortcut page
        kb = getattr(self, "tab_shortcut", None)
        if kb is not None:
            b("shortcut.enabled", *toggle(kb.chk_enabled),
              after=lambda v: self.shortcut_manager.set_enabled(bool(v)))
            b("shortcut.dual_layer_polling_enabled", *toggle(kb.cb_dual_layer),
              after=lambda v: self.shortcut_manager.set_dual_layer_enabled(bool(v)))
            b("interaction_mode", *combo_data(kb.combo_interaction_mode, "push_to_talk"))  # app applies it

        # Audio page
        au = getattr(self, "tab_audio", None)
        if au is not None:
            b("audio.input_device_index", *combo_data(au.combo_inputs),
              after=lambda v: self._apply_device("input", v))
            b("audio.output_device_index", *combo_data(au.combo_outputs),
              after=lambda v: self._apply_device("output", v))
            b("audio.noise_gate_enabled", *toggle(au.chk_gate))
            b("audio.noise_gate_threshold_db", *slider(au.gate_slider, 1.0, lambda val: au.gate_label.setText(f"{val} dB")))
            b("audio.input_gain", *slider(au.gain_slider, 10.0, lambda val: au.gain_label.setText(f"{val / 10.0:.1f}x")))
            b("audio.playback_speed", *combo_float(au.combo_speed, 1.0),
              after=lambda v: self.audio_player.set_playback_speed(float(v)) if self.audio_player else None)
            b("audio.pre_roll_ms", *combo_data(au.combo_preroll, 180), after=self._apply_preroll)
            b("audio.chimes_enabled", *toggle(au.chk_chimes_enabled))
            b("audio.startup_sound_enabled", *toggle(au.chk_startup_sound))
            b("audio.chime_style", *combo_data(au.combo_chime_style, "subtle_beep"))
            b("audio.chimes_volume", *slider(au.chime_vol_slider, 100.0, lambda val: au.chime_vol_label.setText(f"{val}%")))

        # Intelligence page (engine mode and the key have their own handlers below)
        def _write_model(v):
            idx = self.combo_model.findText(str(v))
            if idx >= 0:
                self.combo_model.setCurrentIndex(idx)
        b("ai.model", self.combo_model, self.combo_model.currentText, _write_model,
          self.combo_model.currentIndexChanged)
        b("ai.voice", *voice_combo(self.combo_voice))
        b("ai.language", self.txt_language, lambda: self.txt_language.text().strip(),
          lambda v: self.txt_language.setText(str(v or "")), self.txt_language.editingFinished)
        # The app reloads these offline parts itself when they change (app._on_live_setting_changed)
        b("ai.local_llm_size", *combo_data(self.combo_local_llm, "auto"))
        b("ai.local_whisper_model", *combo_data(self.combo_local_whisper, "base.en"))
        b("ai.local_voice", *combo_data(self.combo_local_voice, "en_US-amy-medium"))
        b("ai.offline_web_search", *toggle(self.chk_offline_web))
        b("ai.wake_word_enabled", *toggle(self.chk_wake_word))

        # System page
        b("system.start_with_windows", *toggle(self.chk_startup), after=self._apply_startup)
        b("ui.start_minimized", *toggle(self.chk_start_minimized))
        b("system.minimize_to_tray", *toggle(self.chk_tray))
        b("system.notifications_enabled", *toggle(self.chk_notifs))
        b("system.prevent_duplicate_instances", *toggle(self.chk_single_instance))
        b("ui.show_floating_indicator", *toggle(self.chk_floating))

        # Privacy page
        b("privacy.retain_transcripts", *toggle(self.chk_retain_transcripts))
        b("privacy.retain_audio", *toggle(self.chk_retain_audio))
        b("privacy.strict_zero_listen_idle", *toggle(self.chk_strict_idle))

        # Productivity page
        prod = getattr(self, "tab_productivity", None)
        if prod is not None:
            for key, *binding in prod.bindings():
                b(key, *binding)

        # Engine mode: the two big buttons on the Intelligence page
        self.btn_engine_cloud.clicked.connect(lambda: self._on_engine_clicked("cloud"))
        self.btn_engine_local.clicked.connect(lambda: self._on_engine_clicked("local"))
        self.btn_engine_hybrid.clicked.connect(lambda: self._on_engine_clicked("hybrid"))

        # Follow changes made anywhere else while this window exists
        import weakref
        ref = weakref.ref(self)

        def _listener(key, value):
            dlg = ref()
            if dlg is None:
                settings_manager.remove_listener(_listener)
                return
            try:
                dlg._on_setting_changed_elsewhere(key, value)
            except RuntimeError:
                # The window was destroyed under us (tests create many); stop listening
                settings_manager.remove_listener(_listener)

        self._settings_listener = _listener
        settings_manager.add_listener(_listener)
        self.destroyed.connect(lambda *_: settings_manager.remove_listener(_listener))
        self._update_key_buttons()

    def _bind(self, key: str, widget, read, write, signal, after=None):
        self._bindings[key] = (widget, read, write, after)
        signal.connect(lambda *_a, k=key: self._queue_key(k))

    def _queue_key(self, key: str):
        if self._writing_key is not None:
            return  # a value we are writing into the control ourselves
        if key not in self._pending_keys:
            self._pending_keys.append(key)
        self._commit_timer.start()

    def flush_pending(self):
        """Write every control that changed since the last write (also used on close)."""
        if not hasattr(self, "_bindings"):
            return
        self._commit_timer.stop()
        # A typed field only reports when you leave it; keep it even if you close with Esc
        if "ai.language" in self._bindings and "ai.language" not in self._pending_keys:
            self._pending_keys.append("ai.language")
        keys, self._pending_keys = self._pending_keys, []
        touched = False
        for key in keys:
            widget, read, _write, after = self._bindings[key]
            try:
                value = read()
            except RuntimeError:
                continue
            if key == "ai.language" and not value:
                continue  # an empty language would confuse the model; keep the last one
            differs = settings_manager.get(key, None) != value
            if not differs and key == "ai.language":
                continue  # only re-checked on close; nothing typed
            if differs:
                self._writing_key = key
                try:
                    settings_manager.set(key, value)
                finally:
                    self._writing_key = None
                logger.info("Setting applied: %s", key)
            # Some pages already save their own control; the live side effect still runs
            if after is not None:
                try:
                    after(value)
                except Exception as e:
                    logger.warning("Applying %s failed: %s", key, e)
            touched = True
        if touched:
            self._flash_applied()
            self._refresh_privacy_info()
            self._apply_timer.start()

    def _flash_applied(self):
        if hasattr(self, "lbl_applied"):
            self.lbl_applied.setText("✓ Saved")
            self.lbl_applied.setStyleSheet("color: #4ADE80; font-size: 12px; font-weight: 600;")
            self._unflash_timer.start()

    def _unflash_applied(self):
        try:
            self.lbl_applied.setText("✓ Changes apply right away")
            self.lbl_applied.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 12px;")
        except RuntimeError:
            pass

    def _on_setting_changed_elsewhere(self, key: str, value):
        from PySide6.QtCore import QThread
        if QThread.currentThread() != self.thread():
            # Settings can change on a worker thread; touch widgets only on the UI thread
            self._external_setting.emit(key, value)
            return
        if key == self._writing_key:
            return
        if key == "ai.engine_mode":
            self._set_engine_mode_ui(str(value or "cloud"))
            return
        binding = self._bindings.get(key)
        if binding is None or key in self._pending_keys:
            return  # unknown here, or you just changed it in this window (yours wins)
        widget, read, write, _after = binding
        try:
            if read() == value:
                return
            widget.blockSignals(True)
            try:
                write(value)
            finally:
                widget.blockSignals(False)
        except RuntimeError:
            return
        if key.startswith("privacy.") or key == "ai.wake_word_enabled":
            self._refresh_privacy_info()

    def refresh_from_settings(self):
        """Show the current saved values (called whenever the window opens)."""
        if not hasattr(self, "_bindings"):
            return
        for key, (widget, read, write, _after) in self._bindings.items():
            if key in self._pending_keys:
                continue
            value = settings_manager.get(key, None)
            if key == "system.start_with_windows":
                try:
                    value = WindowsStartupManager.is_startup_enabled()
                except Exception:
                    pass
            if value is None:
                continue
            try:
                if read() != value:
                    widget.blockSignals(True)
                    try:
                        write(value)
                    finally:
                        widget.blockSignals(False)
            except RuntimeError:
                continue
        self._set_engine_mode_ui(settings_manager.get("ai.engine_mode", "cloud"))
        self._refresh_key_badge()
        self._update_key_buttons()

    # Side effects that the app's re-apply doesn't cover --------------------------
    def _apply_device(self, kind: str, value):
        au = self.tab_audio
        if kind == "input":
            settings_manager.set("audio.input_device_name", au.combo_inputs.currentText())
            if self.microphone:
                self.microphone.set_device(value)
        else:
            settings_manager.set("audio.output_device_name", au.combo_outputs.currentText())
            if self.audio_player:
                self.audio_player.set_device(value)
            if self.chime_player:
                self.chime_player.set_device(value)

    def _apply_preroll(self, value):
        buf = getattr(self.microphone, "stream_buffer", None)
        if buf is not None:
            buf.set_pre_roll_ms(int(value))

    def _apply_startup(self, value):
        try:
            WindowsStartupManager.set_startup_enabled(bool(value), start_minimized=True)
        except Exception as e:
            logger.warning("Could not change Start with Windows: %s", e)

    # Engine mode and key -------------------------------------------------------
    def _on_engine_clicked(self, mode: str):
        self._set_engine_mode_ui(mode)
        if mode in ("cloud", "hybrid") and not self._key_saved():
            # Same rule as the dashboard switch: Cloud and Hybrid need a key first
            label = "Cloud" if mode == "cloud" else "Hybrid"
            self.key_status_label.setText(f"Paste your Gemini key above and click Save key to switch to {label}.")
            self.key_status_label.setStyleSheet("color: #FBBF77; font-size: 12px; font-weight: 600;")
            self.txt_api_key.setFocus()
            return
        self._commit_engine_mode(mode)

    def _commit_engine_mode(self, mode: str):
        if settings_manager.get("ai.engine_mode", "cloud") == mode:
            return
        self._writing_key = "ai.engine_mode"
        try:
            settings_manager.set("ai.engine_mode", mode)
        finally:
            self._writing_key = None
        self._flash_applied()
        self._apply_timer.start()

    def _key_saved(self) -> bool:
        try:
            return bool(self.cred_manager and self.cred_manager.is_api_key_configured())
        except Exception:
            return False

    def _update_key_buttons(self, *_):
        if not hasattr(self, "btn_save_key"):
            return
        text = self.txt_api_key.text().strip()
        try:
            stored = self.cred_manager.get_api_key() if self.cred_manager else None
        except Exception:
            stored = None
        self.btn_save_key.setEnabled(bool(text) and text != (stored or ""))
        self.btn_remove_key.setEnabled(bool(stored))

    def _show_key_status(self):
        saved = self._key_saved()
        self.key_status_label.setText("Key stored securely" if saved else "No key saved yet")
        self.key_status_label.setStyleSheet(
            f"color: {'#4ADE80' if saved else '#F87171'}; font-size: 12px; font-weight: 600;")
        self._refresh_key_badge()
        self._update_key_buttons()

    def _save_api_key(self):
        key = self.txt_api_key.text().strip()
        if not key or not self.btn_save_key.isEnabled():
            return
        if hasattr(self.cred_manager, "set_api_key"):
            saved = self.cred_manager.set_api_key(key)
        else:
            saved = self.cred_manager.save_api_key(key)
        if not saved:
            self.key_status_label.setText(
                "That doesn't look like a Gemini API key (they start with \"AIza\" or \"AQ.\"). "
                "Your previous key was kept.")
            self.key_status_label.setStyleSheet("color: #F87171; font-size: 12px; font-weight: 600;")
            return
        self._show_key_status()
        self._flash_applied()
        self.api_key_changed.emit()
        if self.current_engine_mode in ("cloud", "hybrid"):
            self._commit_engine_mode(self.current_engine_mode)  # finishes a switch that waited for the key

    def _remove_api_key(self):
        if not self._key_saved():
            return
        answer = QMessageBox.question(
            self, "Remove API key?",
            "Remove the saved Gemini API key from this PC? Cloud answers stop until you add a key again.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.cred_manager.delete_api_key()
        self.txt_api_key.clear()
        self._show_key_status()
        self.api_key_changed.emit()
