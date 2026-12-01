"""
Floating Status Indicator Widget.
A minimalist, frameless floating pill that displays active state
and microphone VU level.
CRITICAL REQUIREMENT: Never steals keyboard focus.
Uses Qt.WindowDoesNotAcceptFocus and Win32 WS_EX_NOACTIVATE.
"""

import ctypes
from ctypes import wintypes
import logging
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QProgressBar
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QColor, QPainter, QBrush, QPen
from ui.theme import (
    QCOLOR_BG_ROOT,
    COLOR_STATUS_IDLE, COLOR_STATUS_LISTENING, COLOR_STATUS_PROCESSING,
    COLOR_STATUS_SPEAKING, COLOR_STATUS_RECONNECTING, COLOR_STATUS_ERROR,
    COLOR_AURA_LAVENDER, COLOR_AURA_PEACH, COLOR_AURA_CORAL, FONT_FAMILY_PRIMARY,
)

logger = logging.getLogger("AURA.FloatingIndicator")

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000


class FloatingStatusIndicator(QWidget):
    """Luminous Violet floating desktop pill that never steals keyboard focus."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool |
            Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._drag_position = QPoint()
        self._current_state = "IDLE"
        self._state_colors = {
            "IDLE": COLOR_STATUS_IDLE,
            "LISTENING": COLOR_STATUS_LISTENING,
            "PROCESSING": COLOR_STATUS_PROCESSING,
            "SPEAKING": COLOR_STATUS_SPEAKING,
            "RECONNECTING": COLOR_STATUS_RECONNECTING,
            "ERROR": COLOR_STATUS_ERROR,
        }

        self._init_ui()
        self.resize(172, 40)

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 6)
        layout.setSpacing(8)

        self.dot_label = QLabel()
        self.dot_label.setFixedSize(10, 10)
        self._update_dot_color(COLOR_STATUS_IDLE)

        self.text_label = QLabel("Ready")
        self.text_label.setStyleSheet(f"color: #F5F3FA; font-weight: 600; font-size: 11px; font-family: {FONT_FAMILY_PRIMARY};")

        self.level_bar = QProgressBar()
        self.level_bar.setRange(-60, 0)
        self.level_bar.setValue(-60)
        self.level_bar.setTextVisible(False)
        self.level_bar.setFixedHeight(5)
        self.level_bar.setFixedWidth(40)
        self.level_bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: #1B152B;
                border-radius: 2px;
            }}
            QProgressBar::chunk {{
                background-color: {COLOR_AURA_CORAL};
                border-radius: 2px;
            }}
        """)
        self.level_bar.hide()

        layout.addWidget(self.dot_label)
        layout.addWidget(self.text_label)
        layout.addWidget(self.level_bar)

    def _update_dot_color(self, hex_color: str):
        self.dot_label.setStyleSheet(f"""
            background-color: {hex_color};
            border-radius: 5px;
        """)

    def set_state(self, state_name: str, message: str = ""):
        self._current_state = state_name
        color = self._state_colors.get(state_name, COLOR_STATUS_IDLE)
        self._update_dot_color(color)
        display_text = message if len(message) <= 14 else state_name
        self.text_label.setText(display_text.capitalize())

        if state_name == "LISTENING":
            self.level_bar.show()
        else:
            self.level_bar.hide()
            self.level_bar.setValue(-60)

        self.update()

    def set_mic_level(self, dbfs: float, is_clipping: bool):
        if self._current_state == "LISTENING":
            val = max(-60, min(0, int(dbfs)))
            self.level_bar.setValue(val)
            chunk_color = "#FF5252" if is_clipping else COLOR_AURA_CORAL
            self.level_bar.setStyleSheet(f"""
                QProgressBar {{
                    background-color: #1B152B;
                    border-radius: 2px;
                }}
                QProgressBar::chunk {{
                    background-color: {chunk_color};
                    border-radius: 2px;
                }}
            """)
        else:
            self.level_bar.setValue(-60)

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_no_activate_style()

    def _apply_no_activate_style(self):
        """Enforce Win32 WS_EX_NOACTIVATE extended style."""
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)
        except Exception as e:
            logger.debug("Could not apply WS_EX_NOACTIVATE: %s", e)

    def paintEvent(self, event):
        """Draw rounded translucent Luminous Violet floating pill."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QBrush(QCOLOR_BG_ROOT))
        painter.setPen(QPen(QColor(184, 124, 248, 95), 1))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 19, 19)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and not self._drag_position.isNull():
            self.move(event.globalPosition().toPoint() - self._drag_position)
            event.accept()

