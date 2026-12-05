"""
First-run welcome for AURA.

AURA ships in Cloud mode, which needs a Gemini key. Without this screen a new user's
first sight is a red "API Key Missing" error. Instead they pick one of two ways to start:
  1. Offline: no key, everything stays on this PC.
  2. Gemini: paste a key (with a link to get a free one).
Then a short microphone check shows that AURA can hear them and which key to hold.
"""

import logging
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from settings.settings_manager import settings_manager
from ui.shortcut_label import shortcut_display_name
from ui.theme import (
    COLOR_AURA_CYAN, COLOR_BG_ROOT, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    FONT_FAMILY_PRIMARY,
)
from ui.ui_kit import apply_dark_dwm_frame

logger = logging.getLogger("AURA.Welcome")

GET_KEY_URL = "https://aistudio.google.com/apikey"
WELCOME_DONE_KEY = "ui.welcome_done"

# A sound this loud (dBFS) counts as "AURA heard you" in the mic check
HEARD_THRESHOLD_DB = -42.0
# How long to wait before suggesting the user checks their microphone
NOTHING_HEARD_MS = 7000


def welcome_needed(cred_manager) -> bool:
    """Only people who would otherwise land on the missing-key error see the welcome."""
    if settings_manager.get(WELCOME_DONE_KEY, False):
        return False
    if settings_manager.get("ai.engine_mode", "cloud") == "local":
        return False
    try:
        return not cred_manager.is_api_key_configured()
    except Exception:
        return True


def mark_welcome_done():
    settings_manager.set(WELCOME_DONE_KEY, True)


_CARD_QSS = """
    QFrame#ChoiceCard {
        background-color: #11131A;
        border: 1px solid rgba(143, 150, 163, 0.18);
        border-radius: 14px;
    }
"""

_PRIMARY_BTN = f"""
    QPushButton {{
        background-color: {COLOR_AURA_CYAN}; color: #0A0B10;
        font-size: 13px; font-weight: 700; padding: 9px 18px;
        border-radius: 10px; border: none;
    }}
    QPushButton:hover {{ background-color: #99F6E4; }}
    QPushButton:disabled {{ background-color: #23263A; color: #8F96A3; }}
"""

_SECONDARY_BTN = """
    QPushButton {
        background-color: #1A1D27; color: #ECEEF2;
        font-size: 13px; font-weight: 600; padding: 9px 18px;
        border-radius: 10px; border: 1px solid rgba(143, 150, 163, 0.28);
    }
    QPushButton:hover { background-color: #2A2F3F; color: #FFFFFF; border-color: rgba(94, 234, 212, 0.55); }
"""

_LINK_BTN = f"""
    QPushButton {{
        background: transparent; color: {COLOR_AURA_CYAN}; border: none;
        font-size: 13px; font-weight: 600; padding: 2px 0; text-align: left;
    }}
    QPushButton:hover {{ color: #99F6E4; text-decoration: underline; }}
"""


def _label(text: str, size: int = 13, color: str = COLOR_TEXT_SECONDARY, bold: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    weight = 700 if bold else 400
    lbl.setStyleSheet(f"font-size: {size}px; font-weight: {weight}; color: {color}; background: transparent; border: none;")
    return lbl


class WelcomeDialog(QDialog):
    """Two-choice start (offline or Gemini key), then a quick microphone check."""

    mode_chosen = Signal(str)  # "local" or "cloud"
    _level_signal = Signal(float, bool)

    PAGE_CHOICE = 0
    PAGE_MIC = 1

    def __init__(self, cred_manager, microphone=None, parent=None):
        super().__init__(parent)
        self.cred_manager = cred_manager
        self.microphone = microphone
        self.chosen_mode: Optional[str] = None
        self._mic_started_by_us = False
        self._heard = False
        self._listening = False

        self.setWindowTitle("Welcome to AURA")
        try:
            from ui.app_icon import get_app_icon
            self.setWindowIcon(get_app_icon())
        except Exception:
            pass
        self.setModal(True)
        self.setMinimumWidth(560)
        self.setStyleSheet(f"""
            QDialog {{ background-color: {COLOR_BG_ROOT}; color: {COLOR_TEXT_PRIMARY}; font-family: {FONT_FAMILY_PRIMARY}; }}
            QLineEdit {{
                background-color: #0E1016; color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(143, 150, 163, 0.28); border-radius: 9px;
                padding: 8px 10px; font-size: 13px;
            }}
            QLineEdit:focus {{ border: 1px solid {COLOR_AURA_CYAN}; }}
        """)
        apply_dark_dwm_frame(self)

        self._level_signal.connect(self._on_level, Qt.QueuedConnection)
        self._level_listener = lambda dbfs, clip: self._level_signal.emit(dbfs, clip)
        self._quiet_timer = QTimer(self)
        self._quiet_timer.setSingleShot(True)
        self._quiet_timer.timeout.connect(self._on_nothing_heard)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 22)
        root.setSpacing(0)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_choice_page())
        self.pages.addWidget(self._build_mic_page())
        root.addWidget(self.pages)

    # ------------------------------------------------------------------ page 1
    def _build_choice_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        lay.addWidget(_label("Welcome to AURA", 22, "#FFFFFF", bold=True))
        lay.addWidget(_label(
            "Choose how AURA answers you. You can switch at any time with the "
            "Offline / Cloud switch on the dashboard."))

        # Choice 1: offline
        off_card = QFrame()
        off_card.setObjectName("ChoiceCard")
        off_card.setStyleSheet(_CARD_QSS)
        off_lay = QVBoxLayout(off_card)
        off_lay.setContentsMargins(16, 14, 16, 14)
        off_lay.setSpacing(6)
        off_lay.addWidget(_label("Use offline", 15, "#FFFFFF", bold=True))
        off_lay.addWidget(_label(
            "No key and no account. Your voice and questions stay on this PC. "
            "Answers are simpler, and the first one can take a moment while the model loads."))
        self.btn_offline = QPushButton("Use offline")
        self.btn_offline.setCursor(Qt.PointingHandCursor)
        self.btn_offline.setStyleSheet(_SECONDARY_BTN)
        self.btn_offline.setAccessibleName("Use offline: no key, private")
        self.btn_offline.clicked.connect(self._choose_offline)
        off_row = QHBoxLayout()
        off_row.addWidget(self.btn_offline)
        off_row.addStretch()
        off_lay.addLayout(off_row)
        lay.addWidget(off_card)

        # Choice 2: Gemini key
        key_card = QFrame()
        key_card.setObjectName("ChoiceCard")
        key_card.setStyleSheet(_CARD_QSS)
        key_lay = QVBoxLayout(key_card)
        key_lay.setContentsMargins(16, 14, 16, 14)
        key_lay.setSpacing(8)
        key_lay.addWidget(_label("Use Gemini (cloud)", 15, "#FFFFFF", bold=True))
        key_lay.addWidget(_label(
            "Faster, smarter answers and natural voices. Paste a Gemini API key; "
            "it is kept in Windows Credential Manager, not in a file."))

        self.btn_get_key = QPushButton("Get a free key at Google AI Studio ↗")
        self.btn_get_key.setCursor(Qt.PointingHandCursor)
        self.btn_get_key.setStyleSheet(_LINK_BTN)
        self.btn_get_key.setToolTip(GET_KEY_URL)
        self.btn_get_key.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GET_KEY_URL)))
        key_lay.addWidget(self.btn_get_key)

        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self.txt_key = QLineEdit()
        self.txt_key.setEchoMode(QLineEdit.Password)
        self.txt_key.setPlaceholderText("Paste your Gemini API key")
        self.txt_key.setAccessibleName("Gemini API key")
        self.txt_key.textChanged.connect(self._on_key_text_changed)
        self.txt_key.returnPressed.connect(self._choose_cloud)
        key_row.addWidget(self.txt_key, 1)
        self.btn_use_key = QPushButton("Use this key")
        self.btn_use_key.setCursor(Qt.PointingHandCursor)
        self.btn_use_key.setStyleSheet(_PRIMARY_BTN)
        self.btn_use_key.setEnabled(False)
        self.btn_use_key.clicked.connect(self._choose_cloud)
        key_row.addWidget(self.btn_use_key)
        key_lay.addLayout(key_row)

        self.key_error_lbl = _label("", 12, "#FCA5A5")
        self.key_error_lbl.hide()
        key_lay.addWidget(self.key_error_lbl)
        lay.addWidget(key_card)

        foot = QHBoxLayout()
        foot.addStretch()
        self.btn_later = QPushButton("Decide later")
        self.btn_later.setCursor(Qt.PointingHandCursor)
        self.btn_later.setStyleSheet(_LINK_BTN.replace(COLOR_AURA_CYAN, COLOR_TEXT_SECONDARY, 1))
        self.btn_later.setToolTip("Close for now. AURA asks again next time it starts.")
        self.btn_later.clicked.connect(self.reject)
        foot.addWidget(self.btn_later)
        lay.addLayout(foot)
        return page

    def _on_key_text_changed(self, text: str):
        self.btn_use_key.setEnabled(bool(text.strip()))
        self.key_error_lbl.hide()

    def _choose_offline(self):
        self.chosen_mode = "local"
        self.mode_chosen.emit("local")
        self._go_to_mic_page()

    def _choose_cloud(self):
        key = self.txt_key.text().strip()
        if not key:
            return
        saved = False
        try:
            saved = bool(self.cred_manager.set_api_key(key))
        except Exception as e:
            logger.warning("Saving the key failed: %s", type(e).__name__)
        if not saved:
            self.key_error_lbl.setText(
                "That doesn't look like a Gemini API key. Keys start with \"AIza\"; "
                "copy it again from Google AI Studio.")
            self.key_error_lbl.show()
            self.txt_key.setFocus()
            return
        self.txt_key.clear()
        self.chosen_mode = "cloud"
        self.mode_chosen.emit("cloud")
        self._go_to_mic_page()

    # ------------------------------------------------------------------ page 2
    def _build_mic_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        self.mic_title_lbl = _label("Quick microphone check", 22, "#FFFFFF", bold=True)
        lay.addWidget(self.mic_title_lbl)
        self.mic_intro_lbl = _label("Say something, like \"Hello AURA\". The bar moves when AURA hears you.")
        lay.addWidget(self.mic_intro_lbl)

        self.level_bar = QProgressBar()
        self.level_bar.setRange(0, 100)
        self.level_bar.setValue(0)
        self.level_bar.setTextVisible(False)
        self.level_bar.setFixedHeight(14)
        self.level_bar.setAccessibleName("Microphone level")
        self.level_bar.setStyleSheet(f"""
            QProgressBar {{ background-color: #0E1016; border: 1px solid rgba(143, 150, 163, 0.25); border-radius: 7px; }}
            QProgressBar::chunk {{ background-color: {COLOR_AURA_CYAN}; border-radius: 6px; }}
        """)
        lay.addWidget(self.level_bar)

        self.mic_status_lbl = _label("Listening for your voice…", 14, COLOR_TEXT_PRIMARY, bold=True)
        self.mic_status_lbl.setAccessibleName("Microphone check result")
        lay.addWidget(self.mic_status_lbl)

        tip = QFrame()
        tip.setObjectName("ChoiceCard")
        tip.setStyleSheet(_CARD_QSS)
        tip_lay = QVBoxLayout(tip)
        tip_lay.setContentsMargins(16, 12, 16, 12)
        tip_lay.setSpacing(4)
        tip_lay.addWidget(_label("How to ask", 14, "#FFFFFF", bold=True))
        self.how_to_lbl = _label("")
        tip_lay.addWidget(self.how_to_lbl)
        lay.addWidget(tip)
        lay.addStretch()

        foot = QHBoxLayout()
        self.btn_back = QPushButton("Back")
        self.btn_back.setCursor(Qt.PointingHandCursor)
        self.btn_back.setStyleSheet(_SECONDARY_BTN)
        self.btn_back.clicked.connect(self._go_to_choice_page)
        foot.addWidget(self.btn_back)
        foot.addStretch()
        self.btn_finish = QPushButton("Start using AURA")
        self.btn_finish.setCursor(Qt.PointingHandCursor)
        self.btn_finish.setStyleSheet(_PRIMARY_BTN)
        self.btn_finish.setDefault(True)
        self.btn_finish.clicked.connect(self.accept)
        foot.addWidget(self.btn_finish)
        lay.addLayout(foot)
        return page

    def _how_to_text(self) -> str:
        key = shortcut_display_name()
        mode = settings_manager.get("interaction_mode", "push_to_talk")
        if mode == "push_to_talk":
            how = f"Hold {key} anywhere in Windows, ask your question, then let go."
        else:
            how = f"Press {key} anywhere in Windows, ask your question, then press it again."
        return how + " You can also click the mic on the dashboard or type a question."

    def _go_to_mic_page(self):
        self.how_to_lbl.setText(self._how_to_text())
        self.mic_status_lbl.setText("Listening for your voice…")
        self.mic_status_lbl.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {COLOR_TEXT_PRIMARY}; background: transparent; border: none;")
        self.level_bar.setValue(0)
        self._heard = False
        self.pages.setCurrentIndex(self.PAGE_MIC)
        self.btn_finish.setFocus()
        self._start_listening()

    def _go_to_choice_page(self):
        self._stop_listening()
        self.pages.setCurrentIndex(self.PAGE_CHOICE)

    # ------------------------------------------------------------------ mic check
    def _start_listening(self):
        if self._listening or self.microphone is None:
            if self.microphone is None:
                self.mic_status_lbl.setText("The microphone isn't available right now. You can test it later in Settings → Audio.")
            return
        try:
            self.microphone.add_level_listener(self._level_listener)
            # Strict privacy keeps the mic closed between turns: open it only for this check
            if not bool(getattr(self.microphone, "_running", False)):
                self._mic_started_by_us = bool(self.microphone.start())
            self._listening = True
            self._quiet_timer.start(NOTHING_HEARD_MS)
        except Exception as e:
            logger.warning("Microphone check could not start: %s", e)
            self.mic_status_lbl.setText("Couldn't open the microphone. Check it in Settings → Audio.")

    def _stop_listening(self):
        self._quiet_timer.stop()
        if not self._listening or self.microphone is None:
            return
        self._listening = False
        try:
            self.microphone.remove_level_listener(self._level_listener)
            if self._mic_started_by_us:
                self.microphone.stop()
        except Exception as e:
            logger.debug("Microphone check stop: %s", e)
        self._mic_started_by_us = False

    def _on_level(self, dbfs: float, _clip: bool):
        if not self._listening:
            return
        self.level_bar.setValue(int(max(0.0, min(100.0, (dbfs + 60.0) / 60.0 * 100.0))))
        if not self._heard and dbfs >= HEARD_THRESHOLD_DB:
            self._heard = True
            self._quiet_timer.stop()
            self.mic_status_lbl.setText("✓ AURA can hear you.")
            self.mic_status_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #4ADE80; background: transparent; border: none;")

    def _on_nothing_heard(self):
        if self._heard:
            return
        self.mic_status_lbl.setText(
            "Nothing heard yet. Check that the right microphone is picked in Settings → Audio, "
            "and that Windows lets apps use it.")
        self.mic_status_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #FBBF77; background: transparent; border: none;")

    # ------------------------------------------------------------------ closing
    def done(self, result: int):
        self._stop_listening()
        if self.chosen_mode:
            mark_welcome_done()
        super().done(result)
