"""The rewrite menu (Ctrl+Alt+R): a small menu at the mouse pointer with what AURA can do to the
text you highlighted. Choosing an entry emits `mode_chosen(mode, language)`; the app does the work
off the UI thread and pastes the result back over the selection.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QMenu, QWidget

from productivity.text_tools import MODES, TRANSLATE_LANGUAGES
from ui.theme import COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, FONT_FAMILY_PRIMARY
from ui.ui_kit import vector_icon

MENU_QSS = f"""
    QMenu {{
        background-color: #12141C;
        color: {COLOR_TEXT_PRIMARY};
        border: 1px solid rgba(143, 150, 163, 0.24);
        border-radius: 10px;
        padding: 6px;
        font-family: {FONT_FAMILY_PRIMARY};
        font-size: 13px;
    }}
    QMenu::item {{ padding: 7px 26px 7px 12px; border-radius: 6px; }}
    QMenu::item:selected {{ background-color: rgba(94, 234, 212, 0.16); color: #FFFFFF; }}
    QMenu::item:disabled {{ color: {COLOR_TEXT_SECONDARY}; font-size: 12px; }}
    QMenu::separator {{ height: 1px; background: rgba(143, 150, 163, 0.16); margin: 5px 6px; }}
"""

_ICONS = {"grammar": "check", "improve": "sparkles", "shorter": "minimize", "formal": "edit",
          "friendly": "sparkles", "translate": "repeat", "reply": "send", "explain": "info"}
_SHORTCUT_KEYS = {"grammar": "G", "improve": "I", "shorter": "S", "formal": "F",
                  "friendly": "R", "reply": "P", "explain": "E"}


class RewriteMenu(QMenu):
    mode_chosen = Signal(str, str)  # (mode key, language for "translate")

    def __init__(self, parent: Optional[QWidget] = None, preview: str = ""):
        super().__init__(parent)
        self.setObjectName("AuraRewriteMenu")
        self.setStyleSheet(MENU_QSS)
        self.setAccessibleName("Rewrite selected text")
        head = (preview or "").strip().replace("\n", " ")
        if head:
            label = f"“{head[:42]}…”" if len(head) > 42 else f"“{head}”"
            title = self.addAction(label)
            title.setEnabled(False)
            self.addSeparator()
        for mode in MODES:
            if mode.key == "translate":
                sub = self.addMenu(vector_icon("repeat", "#A3A9B4", 14), "&Translate to")
                sub.setStyleSheet(MENU_QSS)
                for lang in TRANSLATE_LANGUAGES:
                    act = sub.addAction(lang)
                    act.triggered.connect(lambda _c=False, lg=lang: self.mode_chosen.emit("translate", lg))
                continue
            if mode.key == "reply":
                self.addSeparator()
            key = _SHORTCUT_KEYS.get(mode.key, "")
            text = mode.label
            if key and key.lower() in text.lower():
                i = text.lower().index(key.lower())
                text = text[:i] + "&" + text[i:]
            act = self.addAction(vector_icon(_ICONS.get(mode.key, "sparkles"), "#A3A9B4", 14), text)
            act.setToolTip("Pastes over your selection" if mode.replaces else "Shows the result in AURA")
            act.triggered.connect(lambda _c=False, k=mode.key: self.mode_chosen.emit(k, ""))

    def popup_at_cursor(self, pos: Optional[QPoint] = None):
        self.popup(pos or QCursor.pos())
        self.activateWindow()
