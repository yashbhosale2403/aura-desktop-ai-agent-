"""
Instant Startup Splash Screen for AURA Voice Intelligence.
Displays immediately on launch with a smooth, milestone-driven progress bar
while Python imports and hardware/AI subsystems initialize.
"""

from typing import Optional

from PySide6.QtCore import Qt, QEasingCurve, QPropertyAnimation, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
    QLabel, QProgressBar, QVBoxLayout, QWidget
)

from ui.ui_kit import vector_icon


class SplashWindow(QWidget):
    """Frameless Cosmic Obsidian & Luminous Violet splash popup with real progress tracking."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(412, 224)

        self._target_progress = 0
        self._bar_anim: Optional[QPropertyAnimation] = None
        self._fade_anim: Optional[QPropertyAnimation] = None
        self._init_ui()

    def _init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        self.card = QFrame()
        self.card.setObjectName("SplashCard")
        self.card.setStyleSheet("""
            QFrame#SplashCard {
                background-color: rgba(10, 11, 16, 248);
                border: 1px solid rgba(94, 234, 212, 0.42);
                border-top: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 18px;
            }
        """)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 160))
        self.card.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        # Header row: AURA crest + title + launching headline
        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        self.logo_badge = QLabel()
        self.logo_badge.setFixedSize(46, 46)
        self.logo_badge.setAlignment(Qt.AlignCenter)
        self.logo_badge.setPixmap(vector_icon("sparkles", "#99F6E4", 26).pixmap(26, 26))
        self.logo_badge.setStyleSheet(
            "background-color: rgba(94, 234, 212, 0.14); "
            "border: 1px solid rgba(94, 234, 212, 0.45); "
            "border-radius: 13px;"
        )
        top_row.addWidget(self.logo_badge)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)

        self.title_lbl = QLabel("AURA")
        self.title_lbl.setStyleSheet(
            "color: #FFFFFF; font-size: 20px; font-weight: 800; "
            "letter-spacing: 1.1px; border: none; background: transparent;"
        )
        title_col.addWidget(self.title_lbl)

        self.headline_lbl = QLabel("AURA is launching...")
        self.headline_lbl.setStyleSheet(
            "color: #5EEAD4; font-size: 13px; font-weight: 600; "
            "border: none; background: transparent;"
        )
        title_col.addWidget(self.headline_lbl)

        top_row.addLayout(title_col, 1)
        layout.addLayout(top_row)

        layout.addSpacing(4)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #1A1D27;
                border: 1px solid rgba(94, 234, 212, 0.20);
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #5EEAD4, stop:0.55 #5EEAD4, stop:1 #A78BFA
                );
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.progress_bar)

        # Bottom row: step status text + numeric %
        footer_row = QHBoxLayout()
        footer_row.setSpacing(8)

        self.status_lbl = QLabel("Initializing core subsystems...")
        self.status_lbl.setStyleSheet(
            "color: #A3A9B4; font-size: 12px; font-weight: 500; "
            "border: none; background: transparent;"
        )
        footer_row.addWidget(self.status_lbl, 1)

        self.pct_lbl = QLabel("0%")
        self.pct_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.pct_lbl.setStyleSheet(
            "color: #5EEAD4; font-size: 12px; font-weight: 700; "
            "font-family: 'Consolas', monospace; border: none; background: transparent;"
        )
        footer_row.addWidget(self.pct_lbl)

        layout.addLayout(footer_row)
        outer.addWidget(self.card)

    def show_centered(self):
        """Show centered cleanly on the primary display."""
        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + (geo.height() - self.height()) // 2
            self.move(x, y)
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        QApplication.processEvents()

    def set_progress(self, percent: int, message: Optional[str] = None):
        """Advance progress bar and status message immediately and pump events so it paints live."""
        clamped = max(0, min(100, int(percent)))
        if clamped < self._target_progress:
            clamped = self._target_progress
        self._target_progress = clamped

        if message:
            self.status_lbl.setText(message)
        self.pct_lbl.setText(f"{clamped}%")

        # Update value directly so synchronous blocking imports still show accurate real progress,
        # while driving an easing animation if the event loop continues running.
        start_val = self.progress_bar.value()
        if self._bar_anim is not None:
            self._bar_anim.stop()

        if clamped - start_val > 1 and clamped < 100:
            anim = QPropertyAnimation(self.progress_bar, b"value", self)
            anim.setDuration(120)
            anim.setStartValue(start_val)
            anim.setEndValue(clamped)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.start()
            self._bar_anim = anim
        else:
            self.progress_bar.setValue(clamped)

        # Flush event loop briefly so paint & partial animation render even during synchronous steps
        app = QApplication.instance()
        if app is not None:
            app.processEvents()
            if clamped > start_val and clamped < 100:
                # Blocking startup steps follow, so show the real value now rather than a half-run animation
                if self._bar_anim is not None:
                    self._bar_anim.stop()
                self.progress_bar.setValue(clamped)
                app.processEvents()

    def finish(self, message: str = "AURA is ready"):
        """Set bar to 100%, fade out gently, and close."""
        self.headline_lbl.setText("AURA is ready")
        self.set_progress(100, message)

        if self._fade_anim is not None:
            self._fade_anim.stop()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(150)
        anim.setStartValue(self.windowOpacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(self.close)
        anim.start()
        self._fade_anim = anim
        QTimer.singleShot(200, self.close)
