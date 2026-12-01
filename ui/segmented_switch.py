"""
Segmented Pill Toggle Switch for AURA Home Screen.
Allows instantaneous switching between On-Device Local Model and Cloud API Key.
Styled after the segmented capsule control (vibrant neon-green accent with dark obsidian contrast).
"""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton
from PySide6.QtCore import Qt, Signal

COLOR_ACCENT_GREEN = "#00E676"  # Vibrant neon green matching user reference
COLOR_DARK_TEXT = "#0B0F19"
COLOR_BG_DARK = "#140F22"


class SegmentedEngineSwitch(QFrame):
    """
    Two-segment pill switch: [ Model | API Key ].
    Emits mode_changed(str) with 'local' or 'cloud'.
    """

    mode_changed = Signal(str)

    def __init__(self, current_mode: str = "cloud", parent=None):
        super().__init__(parent)
        self._current_mode = current_mode if current_mode in ("local", "cloud") else "cloud"

        self.setFixedHeight(30)
        self.setFixedWidth(150)
        self.setCursor(Qt.PointingHandCursor)

        self.setStyleSheet(f"""
            QFrame {{
                background-color: {COLOR_BG_DARK};
                border: 2px solid {COLOR_ACCENT_GREEN};
                border-radius: 15px;
            }}
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Left segment: Model (Local Offline)
        self.btn_model = QPushButton("Model", self)
        self.btn_model.setFixedHeight(26)
        self.btn_model.setCursor(Qt.PointingHandCursor)
        self.btn_model.setToolTip("Model: 100% On-Device Offline AI (Whisper STT + Local Reasoning, No API Key)")
        self.btn_model.clicked.connect(lambda: self._on_segment_clicked("local"))

        # Right segment: API Key (Gemini Cloud)
        self.btn_apikey = QPushButton("API Key", self)
        self.btn_apikey.setFixedHeight(26)
        self.btn_apikey.setCursor(Qt.PointingHandCursor)
        self.btn_apikey.setToolTip("API Key: Google Gemini Live Cloud Intelligence via Real-Time WebSocket")
        self.btn_apikey.clicked.connect(lambda: self._on_segment_clicked("cloud"))

        layout.addWidget(self.btn_model, 1)
        layout.addWidget(self.btn_apikey, 1)

        self._update_styles()

    def get_mode(self) -> str:
        """Return currently active mode ('local' or 'cloud')."""
        return self._current_mode

    def set_mode(self, mode: str, emit_signal: bool = False):
        """Set the active mode and update visual styling."""
        if mode not in ("local", "cloud"):
            return
        if self._current_mode != mode:
            self._current_mode = mode
            self._update_styles()
            if emit_signal:
                self.mode_changed.emit(mode)
        else:
            self._update_styles()

    def toggle(self):
        """Toggle to the opposite engine mode."""
        target = "cloud" if self._current_mode == "local" else "local"
        self._on_segment_clicked(target)

    def _on_segment_clicked(self, target_mode: str):
        if self._current_mode != target_mode:
            self._current_mode = target_mode
            self._update_styles()
            self.mode_changed.emit(target_mode)

    def _update_styles(self):
        """Apply active and inactive QSS states matching the reference design."""
        active_left_qss = f"""
            QPushButton {{
                background-color: {COLOR_ACCENT_GREEN};
                color: {COLOR_DARK_TEXT};
                font-family: -apple-system, 'SF Pro Text', 'Segoe UI', system-ui, sans-serif;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.3px;
                border: none;
                border-top-left-radius: 13px;
                border-bottom-left-radius: 13px;
                border-top-right-radius: 0px;
                border-bottom-right-radius: 0px;
                padding: 0px 8px;
            }}
        """
        inactive_left_qss = f"""
            QPushButton {{
                background-color: transparent;
                color: {COLOR_ACCENT_GREEN};
                font-family: -apple-system, 'SF Pro Text', 'Segoe UI', system-ui, sans-serif;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.3px;
                border: none;
                border-top-left-radius: 13px;
                border-bottom-left-radius: 13px;
                border-top-right-radius: 0px;
                border-bottom-right-radius: 0px;
                padding: 0px 8px;
            }}
            QPushButton:hover {{
                background-color: rgba(0, 230, 118, 0.15);
            }}
        """

        active_right_qss = f"""
            QPushButton {{
                background-color: {COLOR_ACCENT_GREEN};
                color: {COLOR_DARK_TEXT};
                font-family: -apple-system, 'SF Pro Text', 'Segoe UI', system-ui, sans-serif;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.3px;
                border: none;
                border-top-right-radius: 13px;
                border-bottom-right-radius: 13px;
                border-top-left-radius: 0px;
                border-bottom-left-radius: 0px;
                padding: 0px 8px;
            }}
        """
        inactive_right_qss = f"""
            QPushButton {{
                background-color: transparent;
                color: {COLOR_ACCENT_GREEN};
                font-family: -apple-system, 'SF Pro Text', 'Segoe UI', system-ui, sans-serif;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.3px;
                border: none;
                border-top-right-radius: 13px;
                border-bottom-right-radius: 13px;
                border-top-left-radius: 0px;
                border-bottom-left-radius: 0px;
                padding: 0px 8px;
            }}
            QPushButton:hover {{
                background-color: rgba(0, 230, 118, 0.15);
            }}
        """

        if self._current_mode == "local":
            self.btn_model.setStyleSheet(active_left_qss)
            self.btn_apikey.setStyleSheet(inactive_right_qss)
        else:
            self.btn_model.setStyleSheet(inactive_left_qss)
            self.btn_apikey.setStyleSheet(active_right_qss)
