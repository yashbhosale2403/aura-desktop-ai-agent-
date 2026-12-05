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
    FONT_FAMILY_PRIMARY,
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
        self._position_restored = False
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
            f"color: #ECEEF2; font-weight: 600; font-size: 12px; font-family: {FONT_FAMILY_PRIMARY};"
        )

        self.elapsed_lbl = QLabel("")
        self.elapsed_lbl.setStyleSheet(
            "color: #5EEAD4; font-weight: 700; font-size: 12px; font-family: 'Consolas', monospace;"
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
                background-color: #161922;
                border-radius: 2px;
            }}
            QProgressBar::chunk {{
                background-color: {COLOR_STATUS_IDLE};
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
            chunk_color = "#F87171" if is_clipping else COLOR_STATUS_IDLE
            self.level_bar.setStyleSheet(f"""
                QProgressBar {{
                    background-color: #161922;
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
        if not self._position_restored:
            self._position_restored = True
            self._restore_position()

    def _restore_position(self):
        """Put the pill where the user last dragged it (ui.floating_x / ui.floating_y), or top-centre
        of the main screen the first time or if that spot is no longer on any screen."""
        from PySide6.QtGui import QGuiApplication
        try:
            from settings.settings_manager import settings_manager
            x = int(settings_manager.get("ui.floating_x", -1))
            y = int(settings_manager.get("ui.floating_y", -1))
        except Exception:
            x = y = -1
        if x >= 0 and y >= 0 and QGuiApplication.screenAt(QPoint(x + self.COMPACT_W // 2, y + self.COMPACT_H // 2)):
            self.move(x - (self.width() - self.COMPACT_W) // 2, y)
            return
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.x() + (area.width() - self.width()) // 2, area.y() + 12)

    def _save_position(self):
        # Store the compact pill's top-left; the pill grows and shrinks around its centre
        geo = self.geometry()
        x = geo.x() + (geo.width() - self.COMPACT_W) // 2
        try:
            from settings.settings_manager import settings_manager
            settings_manager.set("ui.floating_x", int(x), auto_save=False)
            settings_manager.set("ui.floating_y", int(geo.y()), auto_save=True)
        except Exception as e:
            logger.debug("Could not save indicator position: %s", e)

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
        painter.setPen(QPen(QColor(94, 234, 212, border_alpha), 1))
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

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and not self._drag_position.isNull():
            self._drag_position = QPoint()
            self._save_position()
            event.accept()
