"""
Segmented pill switch for the AURA home screen: [ Offline | Hybrid | Cloud ],
plus a small "i" button whose hover chart shows where each task runs in each mode.
"""

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QToolButton, QToolTip

from ai.hybrid_router import MODE_LABELS, MODE_SUMMARIES, chart_html

from ui.theme import (COLOR_ACCENT, COLOR_ACCENT_TINT, COLOR_BG_INPUT, COLOR_BORDER_PILL, COLOR_TEXT_MUTED,
                      COLOR_TEXT_PRIMARY)

MODES = ("local", "hybrid", "cloud")
MODE_TOOLTIPS = {
    "local": "Offline: everything runs on this PC. No key or internet needed.",
    "hybrid": "Hybrid: private tasks run on this PC; web and big questions go to Gemini. "
              "Falls back to this PC when the cloud is down. Needs a Gemini key.",
    "cloud": "Cloud: answers come from Google Gemini. Needs a Gemini key and internet.",
}


def _segment_qss(active: bool, position: str) -> str:
    """position ('left', 'middle' or 'right') is kept for older callers; every segment is a rounded pill
    that floats inside the track. Radius 10 stays under half the 22px segment height."""
    left = right = "10px"
    if active:
        colors = f"background-color: {COLOR_ACCENT_TINT}; color: {COLOR_ACCENT};"
        hover = ""
    else:
        colors = f"background-color: transparent; color: {COLOR_TEXT_MUTED};"
        hover = ("QPushButton:hover { background-color: rgba(94, 234, 212, 0.08); "
                 f"color: {COLOR_TEXT_PRIMARY}; }}")
    return f"""
        QPushButton {{
            {colors}
            font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
            font-size: 12px;
            font-weight: 600;
            border: none;
            border-top-left-radius: {left};
            border-bottom-left-radius: {left};
            border-top-right-radius: {right};
            border-bottom-right-radius: {right};
            padding: 0px 8px;
        }}
        {hover}
    """


class SegmentedEngineSwitch(QFrame):
    """
    Three-segment pill switch: [ Offline | Hybrid | Cloud ].
    Emits mode_changed(str) with 'local', 'hybrid' or 'cloud'.
    """

    mode_changed = Signal(str)

    def __init__(self, current_mode: str = "cloud", parent=None):
        super().__init__(parent)
        self._current_mode = current_mode if current_mode in MODES else "cloud"

        self.setFixedHeight(30)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Where answers come from")
        self.setStyleSheet(f"""
            QFrame {{
                background-color: {COLOR_BG_INPUT};
                border: 1px solid {COLOR_BORDER_PILL};
                border-radius: 15px;
            }}
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)

        self.btn_model = self._segment("local")     # Offline (name kept for older callers)
        self.btn_hybrid = self._segment("hybrid")
        self.btn_apikey = self._segment("cloud")    # Cloud (name kept for older callers)
        for btn in (self.btn_model, self.btn_hybrid, self.btn_apikey):
            layout.addWidget(btn)

        self._update_styles()
        # Wide enough for all three labels at 12px (and bigger Windows text sizes)
        # (+ 3px margins each side, 2px between segments and the 1px border)
        self.setFixedWidth(sum(b.sizeHint().width() for b in self._buttons()) + 12)

    def _segment(self, mode: str) -> QPushButton:
        btn = QPushButton(MODE_LABELS[mode], self)
        btn.setFixedHeight(22)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setCheckable(True)  # read out as "selected" / "not selected"
        btn.setToolTip(MODE_TOOLTIPS[mode])
        btn.setAccessibleName(f"{MODE_LABELS[mode]} mode")
        btn.setAccessibleDescription(MODE_SUMMARIES[mode])
        btn.clicked.connect(lambda _checked=False, m=mode: self._on_segment_clicked(m))
        return btn

    def _buttons(self):
        return (self.btn_model, self.btn_hybrid, self.btn_apikey)

    def get_mode(self) -> str:
        """Return the active mode ('local', 'hybrid' or 'cloud')."""
        return self._current_mode

    def set_mode(self, mode: str, emit_signal: bool = False):
        """Set the active mode and update visual styling."""
        if mode not in MODES:
            return
        if self._current_mode != mode:
            self._current_mode = mode
            self._update_styles()
            if emit_signal:
                self.mode_changed.emit(mode)
        else:
            self._update_styles()

    def toggle(self):
        """Flip between Offline and Cloud (Hybrid goes to Offline)."""
        self._on_segment_clicked("cloud" if self._current_mode == "local" else "local")

    def _on_segment_clicked(self, target_mode: str):
        if self._current_mode != target_mode:
            self._current_mode = target_mode
            self._update_styles()
            self.mode_changed.emit(target_mode)
        else:
            self._update_styles()  # keep the clicked segment checked

    def _update_styles(self):
        for btn, mode, position in zip(self._buttons(), MODES, ("left", "middle", "right")):
            active = mode == self._current_mode
            btn.setStyleSheet(_segment_qss(active, position))
            btn.setChecked(active)


class ModeInfoButton(QToolButton):
    """Small "i": hover (or click, or Space) shows where each task runs in each mode."""

    def __init__(self, current_mode: str = "cloud", parent=None):
        super().__init__(parent)
        from ui.ui_kit import vector_icon

        self.setIcon(vector_icon("info", "#8F96A3", 16))
        self.setIconSize(QSize(16, 16))
        self.setFixedSize(26, 26)
        self.setCursor(Qt.WhatsThisCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Where each task runs")
        self.setToolTipDuration(30000)
        self.setStyleSheet("""
            QToolButton { background: transparent; border: none; border-radius: 13px; }
            QToolButton:hover { background: rgba(94, 234, 212, 0.10); }
        """)
        self.clicked.connect(self.show_chart)
        self.set_mode(current_mode)

    def set_mode(self, mode: str):
        self._mode = mode if mode in MODES else "cloud"
        self.setToolTip(chart_html(self._mode))
        self.setAccessibleDescription(
            "Offline: all on this PC. Hybrid: commands, screen, selection, files and history on this PC; "
            "web and general questions in the cloud, answered offline if the cloud is down. "
            "Cloud: Google Gemini. " + MODE_SUMMARIES[self._mode]
        )

    def show_chart(self):
        """Show the chart now (for clicks and the keyboard, which have no hover)."""
        QToolTip.showText(self.mapToGlobal(QPoint(0, self.height() + 4)), self.toolTip(), self,
                          self.rect(), 30000)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.show_chart()
            event.accept()
            return
        super().keyPressEvent(event)
