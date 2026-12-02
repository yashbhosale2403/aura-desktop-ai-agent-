"""
Translucent Top-Center Spotlight Overlay for AURA Voice Intelligence.
Summoned globally via Ctrl+Shift+Space, Tray menu, or Main Window without covering active apps.
"""

import html
import re

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QLabel, QTextEdit, QFrame, QGraphicsDropShadowEffect
)
from PySide6.QtCore import Qt, Signal, QPropertyAnimation, QEasingCurve, QSize
from PySide6.QtGui import QKeyEvent, QGuiApplication, QColor

from ui.ui_kit import vector_icon


def _format_spotlight_html(text: str) -> str:
    """Render concise Markdown (fenced code blocks, inline code, bold) to styled HTML."""
    raw = text or ""
    if not raw.strip():
        return ""

    parts: list[str] = []
    pos = 0
    fence_re = re.compile(r"```([a-zA-Z0-9_+-]*)\n?(.*?)```", re.DOTALL)

    def _fmt_inline(segment: str) -> str:
        safe = html.escape(segment)
        safe = re.sub(
            r"`([^`\n]+)`",
            r"<span style=\"background-color:#261C40; color:#D8B4FE; padding:1px 5px; "
            r"font-family:'Consolas','Courier New',monospace;\">\1</span>",
            safe,
        )
        safe = re.sub(r"\*\*([^*]+)\*\*", r"<strong style='color:#FFFFFF;'>\1</strong>", safe)
        return safe.replace("\n", "<br>")

    for m in fence_re.finditer(raw):
        if m.start() > pos:
            parts.append(_fmt_inline(raw[pos:m.start()]))
        lang = html.escape(m.group(1) or "code")
        code_body = html.escape(m.group(2).strip("\r\n"))
        parts.append(
            f"<div style='margin:6px 0; padding:8px 10px; background-color:#090710; "
            f"border:1px solid #30244D; border-radius:8px;'>"
            f"<div style='color:#8E7CC3; font-size:10px; font-weight:700; "
            f"margin-bottom:3px; text-transform:uppercase;'>{lang}</div>"
            f"<pre style='margin:0; font-family:Consolas, monospace; font-size:12px; "
            f"color:#E4DCFF; white-space:pre-wrap;'>{code_body}</pre></div>"
        )
        pos = m.end()

    if pos < len(raw):
        parts.append(_fmt_inline(raw[pos:]))

    return (
        "<div style='color:#EFEBF8; font-size:13px; line-height:1.48; "
        "font-family:\"Segoe UI\", sans-serif;'>"
        + "".join(parts)
        + "</div>"
    )


class SpotlightOverlay(QWidget):
    """Minimalist floating Spotlight command bar with streaming response card."""

    query_submitted = Signal(str, bool)  # (query_text, speak)
    mic_requested = Signal()
    open_full_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(640)
        self._last_answer = ""
        self._fade_anim = None
        self._init_ui()

    def _init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        self.card = QFrame()
        self.card.setObjectName("SpotlightCard")
        self.card.setStyleSheet("""
            QFrame#SpotlightCard {
                background-color: rgba(15, 11, 25, 246);
                border: 1px solid rgba(184, 124, 248, 0.45);
                border-top: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 16px;
            }
        """)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(108, 56, 247, 115))
        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 14, 16, 12)
        card_layout.setSpacing(10)

        bar_row = QHBoxLayout()
        bar_row.setSpacing(10)

        self.logo_lbl = QLabel()
        self.logo_lbl.setFixedSize(26, 26)
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        self.logo_lbl.setPixmap(vector_icon("sparkles", "#C49BFF", 18).pixmap(18, 18))
        self.logo_lbl.setStyleSheet(
            "background-color: rgba(108, 56, 247, 0.22); "
            "border: 1px solid rgba(184, 124, 248, 0.35); border-radius: 8px;"
        )
        bar_row.addWidget(self.logo_lbl)

        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Ask AURA, inspect @screen, save @note, or run @macro...")
        self.input_box.setStyleSheet("""
            QLineEdit {
                background-color: transparent;
                color: #F5F5F7;
                font-size: 14px;
                font-weight: 500;
                border: none;
                padding: 4px 2px;
            }
        """)
        self.input_box.returnPressed.connect(self._on_submit)
        bar_row.addWidget(self.input_box, 1)

        btn_style = """
            QPushButton {
                background-color: #211936;
                color: #E4E4E7;
                border: 1px solid rgba(184, 124, 248, 0.30);
                border-radius: 9px;
                padding: 5px 10px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2F234B;
                border-color: rgba(184, 124, 248, 0.65);
                color: #FFFFFF;
            }
        """

        self.btn_mic = QPushButton("")
        self.btn_mic.setIcon(vector_icon("mic", "#D8B4FE", 15))
        self.btn_mic.setIconSize(QSize(15, 15))
        self.btn_mic.setFixedSize(32, 30)
        self.btn_mic.setToolTip("Speak turn")
        self.btn_mic.setCursor(Qt.PointingHandCursor)
        self.btn_mic.setStyleSheet(btn_style)
        self.btn_mic.clicked.connect(self.mic_requested.emit)
        bar_row.addWidget(self.btn_mic)

        self.btn_send = QPushButton("Ask")
        self.btn_send.setIcon(vector_icon("send", "#FFFFFF", 13))
        self.btn_send.setIconSize(QSize(13, 13))
        self.btn_send.setCursor(Qt.PointingHandCursor)
        self.btn_send.setStyleSheet("""
            QPushButton {
                background-color: #6C38F7;
                color: #FFFFFF;
                border: none;
                border-radius: 9px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: #7D4DF8; }
        """)
        self.btn_send.clicked.connect(self._on_submit)
        bar_row.addWidget(self.btn_send)

        card_layout.addLayout(bar_row)

        # Quick Prefix / Command Hint Chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        self.command_chips = []
        chip_style = """
            QPushButton {
                background-color: rgba(34, 26, 54, 0.85);
                color: #B4A9CF;
                border: 1px solid rgba(184, 124, 248, 0.18);
                border-radius: 7px;
                padding: 2px 8px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(108, 56, 247, 0.25);
                color: #FFFFFF;
                border-color: rgba(184, 124, 248, 0.50);
            }
        """
        for prefix, desc in (
            ("@screen ", "Analyze what is currently on my screen"),
            ("@note ", "Save quick memory note"),
            ("@macro ", "Trigger saved desktop macro"),
            ("@doc ", "Search ingested local knowledge files"),
        ):
            chip = QPushButton(prefix.strip())
            chip.setToolTip(desc)
            chip.setCursor(Qt.PointingHandCursor)
            chip.setStyleSheet(chip_style)
            chip.clicked.connect(lambda _=False, p=prefix: self._insert_prefix(p))
            chips_row.addWidget(chip)
            self.command_chips.append(chip)

        chips_row.addStretch()
        self.hint_legend_lbl = QLabel("↵ Ask  ·  Esc Close")
        self.hint_legend_lbl.setStyleSheet(
            "color: #7D7496; font-size: 11px; font-weight: 500; border: none;"
        )
        chips_row.addWidget(self.hint_legend_lbl)
        card_layout.addLayout(chips_row)

        # Answer Box (hidden until active query)
        self.answer_container = QWidget()
        self.answer_container.setStyleSheet("background: transparent; border: none;")
        ans_layout = QVBoxLayout(self.answer_container)
        ans_layout.setContentsMargins(0, 2, 0, 0)
        ans_layout.setSpacing(8)

        self.answer_view = QTextEdit()
        self.answer_view.setReadOnly(True)
        self.answer_view.setMaximumHeight(240)
        self.answer_view.setStyleSheet("""
            QTextEdit {
                background-color: rgba(22, 16, 38, 225);
                color: #EFEBF8;
                border: 1px solid rgba(184, 124, 248, 0.22);
                border-radius: 10px;
                padding: 10px 12px;
                font-size: 13px;
            }
        """)
        ans_layout.addWidget(self.answer_view)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.status_lbl = QLabel("Ready")
        self.status_lbl.setStyleSheet("color: #9D95B5; font-size: 11px; border: none;")
        footer.addWidget(self.status_lbl, 1)

        self.btn_copy = QPushButton(" Copy")
        self.btn_copy.setIcon(vector_icon("copy", "#D4D4D8", 13))
        self.btn_copy.setIconSize(QSize(13, 13))
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setStyleSheet(btn_style)
        self.btn_copy.clicked.connect(self._copy_answer)
        footer.addWidget(self.btn_copy)

        self.btn_open = QPushButton("Full View")
        self.btn_open.setIcon(vector_icon("zen", "#D4D4D8", 13))
        self.btn_open.setIconSize(QSize(13, 13))
        self.btn_open.setCursor(Qt.PointingHandCursor)
        self.btn_open.setStyleSheet(btn_style)
        self.btn_open.clicked.connect(self._open_full)
        footer.addWidget(self.btn_open)

        ans_layout.addLayout(footer)
        self.answer_container.hide()
        card_layout.addWidget(self.answer_container)

        outer.addWidget(self.card)

    def _insert_prefix(self, prefix: str):
        cur = self.input_box.text()
        if not cur.startswith(prefix):
            self.input_box.setText(prefix + cur.lstrip())
        self.input_box.setFocus()
        self.input_box.setCursorPosition(len(self.input_box.text()))

    def show_spotlight(self):
        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + max(44, int(geo.height() * 0.13))
            self.move(x, y)

        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input_box.setFocus()
        self.input_box.selectAll()

        if self._fade_anim is not None:
            self._fade_anim.stop()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(140)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        self._fade_anim = anim

    def toggle_spotlight(self):
        if self.isVisible():
            self.hide()
        else:
            self.show_spotlight()

    def _on_submit(self):
        txt = self.input_box.text().strip()
        if not txt:
            return
        self.status_lbl.setText("Thinking...")
        self.answer_view.setHtml(_format_spotlight_html("Thinking..."))
        self.answer_container.show()
        self.adjustSize()
        self.query_submitted.emit(txt, False)

    def update_streaming_answer(self, text: str):
        self._last_answer = text or ""
        self.answer_view.setHtml(_format_spotlight_html(self._last_answer))
        self.status_lbl.setText("Streaming response...")
        if self.isVisible():
            self.answer_container.show()
            self.adjustSize()

    def set_final_answer(self, text: str):
        self._last_answer = text or ""
        self.answer_view.setHtml(_format_spotlight_html(self._last_answer))
        self.status_lbl.setText("Done")
        if self.isVisible():
            self.answer_container.show()
            self.adjustSize()

    def _copy_answer(self):
        if self._last_answer:
            try:
                from ai.system_actions import action_dispatcher
                action_dispatcher.set_clipboard_text_raw(self._last_answer)
                self.status_lbl.setText("Copied to clipboard!")
            except Exception:
                pass

    def _open_full(self):
        self.hide()
        self.open_full_requested.emit()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key_Escape:
            self.hide()
            return
        if event.key() == Qt.Key_C and (event.modifiers() & Qt.ControlModifier) and not self.input_box.hasSelectedText():
            if self._last_answer:
                self._copy_answer()
                return
        super().keyPressEvent(event)
