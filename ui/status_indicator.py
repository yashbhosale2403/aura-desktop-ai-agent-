"""
Dynamic Island Floating Status Indicator Widget for AURA.
Smoothly expands between a compact Idle capsule and an informative active capsule
showing live state, elapsed timer, and microphone VU meter.
CRITICAL REQUIREMENT: Never steals keyboard focus (Qt.WindowDoesNotAcceptFocus + WS_EX_NOACTIVATE).
"""

import ctypes
import logging
import time
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QProgressBar
from PySide6.QtCore import Qt, QPoint, QRect, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QBrush, QPen
from ui.theme import (
    QCOLOR_BG_ROOT,
    COLOR_STATUS_IDLE, COLOR_STATUS_LISTENING, COLOR_STATUS_PROCESSING,
    COLOR_STATUS_SPEAKING, COLOR_STATUS_RECONNECTING, COLOR_STATUS_ERROR,
    COLOR_AURA_CORAL, FONT_FAMILY_PRIMARY,
)

logger = logging.getLogger("AURA.FloatingIndicator")

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000


class FloatingStatusIndicator(QWidget):
    """Dynamic Island Luminous Violet floating pill that expands on activity without stealing focus."""

    COMPACT_W, COMPACT_H = 148, 36
    EXPANDED_W, EXPANDED_H = 276, 44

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
        self._active_since = 0.0
        self._size_anim = None
        self._state_colors = {
            "IDLE": COLOR_STATUS_IDLE,
            "LISTENING": COLOR_STATUS_LISTENING,
            "PROCESSING": COLOR_STATUS_PROCESSING,
            "SPEAKING": COLOR_STATUS_SPEAKING,
            "RECONNECTING": COLOR_STATUS_RECONNECTING,
            "ERROR": COLOR_STATUS_ERROR,
        }

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.timeout.connect(self._on_elapsed_tick)

        self._init_ui()
        self.resize(self.COMPACT_W, self.COMPACT_H)

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 6)
        layout.setSpacing(8)

        self.dot_label = QLabel()
        self.dot_label.setFixedSize(10, 10)
        self._update_dot_color(COLOR_STATUS_IDLE)

        self.text_label = QLabel("Ready")
        self.text_label.setStyleSheet(
            f"color: #F5F3FA; font-weight: 600; font-size: 11px; font-family: {FONT_FAMILY_PRIMARY};"
        )

        self.elapsed_lbl = QLabel("")
        self.elapsed_lbl.setStyleSheet(
            "color: #B87CF8; font-weight: 700; font-size: 10px; font-family: 'Consolas', monospace;"
        )
        self.elapsed_lbl.hide()

        self.level_bar = QProgressBar()
        self.level_bar.setRange(-60, 0)
        self.level_bar.setValue(-60)
        self.level_bar.setTextVisible(False)
        self.level_bar.setFixedHeight(5)
        self.level_bar.setFixedWidth(56)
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
        layout.addWidget(self.text_label, 1)
        layout.addWidget(self.elapsed_lbl)
        layout.addWidget(self.level_bar)

    def _update_dot_color(self, hex_color: str):
        self.dot_label.setStyleSheet(f"""
            background-color: {hex_color};
            border-radius: 5px;
        """)

    def _animate_island_size(self, target_w: int, target_h: int):
        cur = self.geometry()
        if cur.width() == target_w and cur.height() == target_h:
            return
        # Keep horizontal center anchored smoothly
        center_x = cur.x() + cur.width() // 2
        new_x = max(0, center_x - target_w // 2)
        target_rect = QRect(new_x, cur.y(), target_w, target_h)
        if self._size_anim is not None:
            self._size_anim.stop()
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(170)
        anim.setStartValue(cur)
        anim.setEndValue(target_rect)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        self._size_anim = anim

    def set_state(self, state_name: str, message: str = ""):
        self._current_state = state_name
        color = self._state_colors.get(state_name, COLOR_STATUS_IDLE)
        self._update_dot_color(color)

        friendly_map = {
            "IDLE": "Ready",
            "LISTENING": "Listening...",
            "PROCESSING": "Thinking...",
            "SPEAKING": "Speaking...",
            "RECONNECTING": "Connecting...",
            "ERROR": "Attention",
        }
        display_text = (message or "").strip() if message and len(message.strip()) <= 20 else friendly_map.get(state_name, state_name.capitalize())
        self.text_label.setText(display_text)

        is_active = state_name in ("LISTENING", "PROCESSING", "SPEAKING", "RECONNECTING", "ERROR")
        if state_name == "LISTENING":
            self.level_bar.show()
        else:
            self.level_bar.hide()
            self.level_bar.setValue(-60)

        if state_name in ("LISTENING", "PROCESSING", "SPEAKING"):
            self._active_since = time.monotonic()
            self.elapsed_lbl.setText("0.0s")
            self.elapsed_lbl.show()
            if not self._elapsed_timer.isActive():
                self._elapsed_timer.start(100)
        else:
            if self._elapsed_timer.isActive():
                self._elapsed_timer.stop()
            self.elapsed_lbl.hide()

        if is_active:
            self._animate_island_size(self.EXPANDED_W, self.EXPANDED_H)
        else:
            self._animate_island_size(self.COMPACT_W, self.COMPACT_H)

        self.update()

    def _on_elapsed_tick(self):
        if self._active_since <= 0:
            return
        elapsed = max(0.0, time.monotonic() - self._active_since)
        self.elapsed_lbl.setText(f"{elapsed:.1f}s")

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
        """Draw rounded translucent Luminous Violet Dynamic Island capsule."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QBrush(QCOLOR_BG_ROOT))
        border_alpha = 145 if self._current_state != "IDLE" else 95
        painter.setPen(QPen(QColor(184, 124, 248, border_alpha), 1))
        radius = min(21, self.height() // 2)
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), radius, radius)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and not self._drag_position.isNull():
            self.move(event.globalPosition().toPoint() - self._drag_position)
            event.accept()
