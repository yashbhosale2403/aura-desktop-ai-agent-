"""
Translucent Top-Center Spotlight Overlay for AURA Voice Intelligence.
Summoned globally via Ctrl+Shift+Space, Tray menu, or Main Window without covering active apps.
"""

import html
import re

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QLabel, QTextEdit, QFrame, QGraphicsDropShadowEffect, QListWidget, QListWidgetItem
)
from PySide6.QtCore import Qt, Signal, QPropertyAnimation, QEasingCurve, QSize, QEvent
from PySide6.QtGui import QKeyEvent, QGuiApplication, QColor

from ui.theme import primary_button_qss, ghost_button_qss, danger_button_qss
from ui.ui_kit import vector_icon

# (command id, label, hint, icon). The app handles the ids in Application._on_palette_command.
DEFAULT_COMMANDS = [
    ("region", "Explain part of the screen", "Ctrl+Alt+E", "crop"),
    ("rewrite", "Rewrite selected text", "Ctrl+Alt+R", "edit"),
    ("dictation", "Voice typing", "Ctrl+Alt+Space", "keyboard"),
    ("page:tasks", "Open Tasks", "Reminders and to-dos", "check"),
    ("whats_next", "What's next today", "Calendar", "calendar"),
    ("page:routines", "Open Routines", "Steps under one phrase", "repeat"),
    ("page:notes", "Open Notes & Meetings", "Record, summarise, save", "note"),
    ("page:memory", "Open Memory", "View, edit, forget", "brain"),
    ("page:workspace", "Open Workspace", "Clipboard, layouts, file search", "grid"),
    ("page:conversations", "Open Conversations", "Past questions", "history"),
    ("page:home", "Go to Home", "Dashboard", "home"),
    ("page:settings", "Open Settings", "", "settings"),
    ("meeting", "Start or stop meeting notes", "", "record"),
    ("save_note", "Save last answer to notes", "", "note"),
    ("digest", "Today's digest", "", "calendar"),
    ("length:brief", "Answer length: Brief", "", "minimize"),
    ("length:normal", "Answer length: Normal", "", "sparkles"),
    ("length:detailed", "Answer length: Detailed", "", "sparkles"),
    ("undo", "Undo last action", "", "undo"),
    ("search_files", "Search inside files", "Workspace", "search"),
]
MAX_ROWS = 6


def match_score(query: str, label: str, hint: str = "") -> int:
    """0 = no match; 3 = the label starts with the query; 2 = a word of the label does; 1 = all words appear."""
    q = " ".join(query.lower().lstrip(">").split())
    if not q:
        return 1
    lab = label.lower()
    text = f"{lab} {hint.lower()}"
    words = q.split()
    if not all(w in text for w in words):
        return 0
    if lab.startswith(q):
        return 3
    if any(part.startswith(words[0]) for part in re.split(r"[\s:&,]+", lab)):
        return 2
    return 1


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
            r"<span style=\"background-color:#23263A; color:#99F6E4; padding:1px 5px; "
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
            f"<div style='margin:6px 0; padding:8px 10px; background-color:#0A0B10; "
            f"border:1px solid #30364A; border-radius:8px;'>"
            f"<div style='color:#8F96A3; font-size:12px; font-weight:700; "
            f"margin-bottom:3px; text-transform:uppercase;'>{lang}</div>"
            f"<pre style='margin:0; font-family:Consolas, monospace; font-size:12px; "
            f"color:#ECEEF2; white-space:pre-wrap;'>{code_body}</pre></div>"
        )
        pos = m.end()

    if pos < len(raw):
        parts.append(_fmt_inline(raw[pos:]))

    return (
        "<div style='color:#ECEEF2; font-size:13px; line-height:1.48; "
        "font-family:\"Segoe UI\", sans-serif;'>"
        + "".join(parts)
        + "</div>"
    )


class SpotlightOverlay(QWidget):
    """Minimalist floating Spotlight command bar with streaming response card."""

    query_submitted = Signal(str, bool)  # (query_text, speak)
    mic_requested = Signal()
    open_full_requested = Signal()
    command_chosen = Signal(str)  # a command id from DEFAULT_COMMANDS or the provider

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(640)
        self._last_answer = ""
        self._fade_anim = None
        self._command_provider = None
        self._commands = list(DEFAULT_COMMANDS)
        self._picked_by_keys = False
        self._init_ui()

    def _init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        self.card = QFrame()
        self.card.setObjectName("SpotlightCard")
        self.card.setStyleSheet("""
            QFrame#SpotlightCard {
                background-color: rgba(10, 11, 16, 246);
                border: 1px solid rgba(94, 234, 212, 0.45);
                border-top: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 16px;
            }
        """)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 160))
        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 14, 16, 12)
        card_layout.setSpacing(10)

        bar_row = QHBoxLayout()
        bar_row.setSpacing(10)

        self.logo_lbl = QLabel()
        self.logo_lbl.setFixedSize(26, 26)
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        self.logo_lbl.setPixmap(vector_icon("sparkles", "#99F6E4", 18).pixmap(18, 18))
        self.logo_lbl.setStyleSheet(
            "background-color: rgba(94, 234, 212, 0.13); "
            "border: 1px solid rgba(94, 234, 212, 0.35); border-radius: 8px;"
        )
        bar_row.addWidget(self.logo_lbl)

        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Ask anything, or type a command: tasks, rewrite, layout…")
        self.input_box.setAccessibleName("Ask AURA or run a command")
        self.input_box.setStyleSheet("""
            QLineEdit {
                background-color: transparent;
                color: #ECEEF2;
                font-size: 14px;
                font-weight: 500;
                border: none;
                padding: 4px 2px;
            }
        """)
        self.input_box.returnPressed.connect(self._on_submit)
        self.input_box.textChanged.connect(self._refresh_commands)
        self.input_box.installEventFilter(self)
        bar_row.addWidget(self.input_box, 1)

        btn_style = """
            QPushButton {
                background-color: #1C1F2B;
                color: #ECEEF2;
                border: 1px solid rgba(94, 234, 212, 0.30);
                border-radius: 9px;
                padding: 5px 10px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2A2F3F;
                border-color: rgba(94, 234, 212, 0.65);
                color: #FFFFFF;
            }
        """

        self.btn_mic = QPushButton("")
        self.btn_mic.setIcon(vector_icon("mic", "#99F6E4", 15))
        self.btn_mic.setIconSize(QSize(15, 15))
        self.btn_mic.setFixedSize(32, 30)
        self.btn_mic.setToolTip("Speak turn")
        self.btn_mic.setCursor(Qt.PointingHandCursor)
        self.btn_mic.setStyleSheet(btn_style)
        self.btn_mic.clicked.connect(self.mic_requested.emit)
        bar_row.addWidget(self.btn_mic)

        self.btn_send = QPushButton("Ask")
        self.btn_send.setIcon(vector_icon("send", "#05201B", 13))
        self.btn_send.setIconSize(QSize(13, 13))
        self.btn_send.setCursor(Qt.PointingHandCursor)
        self.btn_send.setStyleSheet(primary_button_qss(font_px=12, pad="6px 14px", radius=9))
        self.btn_send.clicked.connect(self._on_submit)
        bar_row.addWidget(self.btn_send)

        card_layout.addLayout(bar_row)

        # Quick Prefix / Command Hint Chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        self.command_chips = []
        chip_style = """
            QPushButton {
                background-color: rgba(22, 25, 34, 0.85);
                color: #C7CBDA;
                border: 1px solid rgba(94, 234, 212, 0.18);
                border-radius: 7px;
                padding: 2px 8px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(94, 234, 212, 0.15);
                color: #FFFFFF;
                border-color: rgba(94, 234, 212, 0.50);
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
        self.hint_legend_lbl = QLabel("↵ Ask  ·  ↑↓ Commands  ·  Esc Close")
        self.hint_legend_lbl.setStyleSheet(
            "color: #8F96A3; font-size: 12px; font-weight: 500; border: none;"
        )
        chips_row.addWidget(self.hint_legend_lbl)
        card_layout.addLayout(chips_row)

        # Command list (the palette): matches what you type; Enter runs the highlighted one.
        self.command_list = QListWidget()
        self.command_list.setObjectName("SpotlightCommands")
        self.command_list.setAccessibleName("Commands")
        self.command_list.setFocusPolicy(Qt.NoFocus)
        self.command_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.command_list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.command_list.setIconSize(QSize(15, 15))
        self.command_list.setStyleSheet("""
            QListWidget#SpotlightCommands {
                background: transparent; border: none; outline: none;
                color: #ECEEF2; font-size: 13px;
            }
            QListWidget#SpotlightCommands::item {
                padding: 5px 8px; border-radius: 8px; border: 1px solid transparent;
            }
            QListWidget#SpotlightCommands::item:hover { background-color: rgba(255, 255, 255, 0.05); }
            QListWidget#SpotlightCommands::item:selected {
                background-color: rgba(94, 234, 212, 0.14); color: #FFFFFF;
                border: 1px solid rgba(94, 234, 212, 0.40);
            }
        """)
        self.command_list.itemClicked.connect(lambda item: self._run_command_item(item))
        self.command_list.hide()
        card_layout.addWidget(self.command_list)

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
                background-color: rgba(14, 16, 22, 225);
                color: #ECEEF2;
                border: 1px solid rgba(94, 234, 212, 0.22);
                border-radius: 10px;
                padding: 10px 12px;
                font-size: 13px;
            }
        """)
        ans_layout.addWidget(self.answer_view)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.status_lbl = QLabel("Ready")
        self.status_lbl.setStyleSheet("color: #A3A9B4; font-size: 12px; border: none;")
        footer.addWidget(self.status_lbl, 1)

        self.btn_copy = QPushButton(" Copy")
        self.btn_copy.setIcon(vector_icon("copy", "#C7CBDA", 13))
        self.btn_copy.setIconSize(QSize(13, 13))
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setStyleSheet(btn_style)
        self.btn_copy.clicked.connect(self._copy_answer)
        footer.addWidget(self.btn_copy)

        self.btn_open = QPushButton("Full View")
        self.btn_open.setIcon(vector_icon("zen", "#C7CBDA", 13))
        self.btn_open.setIconSize(QSize(13, 13))
        self.btn_open.setCursor(Qt.PointingHandCursor)
        self.btn_open.setStyleSheet(btn_style)
        self.btn_open.clicked.connect(self._open_full)
        footer.addWidget(self.btn_open)

        ans_layout.addLayout(footer)
        self.answer_container.hide()
        card_layout.addWidget(self.answer_container)

        outer.addWidget(self.card)

    # ------------------------------------------------------------------ command palette
    def set_command_provider(self, provider):
        """provider() -> list of (id, label, hint, icon), added after the built-in commands each
        time Spotlight opens (saved layouts, routines...)."""
        self._command_provider = provider

    def _load_commands(self):
        cmds = list(DEFAULT_COMMANDS)
        if self._command_provider is not None:
            try:
                extra = list(self._command_provider() or [])
            except Exception:
                extra = []
            seen = {c[0] for c in cmds}
            cmds += [tuple(c) for c in extra if c and c[0] not in seen]
        self._commands = cmds

    def matching_commands(self, query: str):
        scored = []
        for i, cmd in enumerate(self._commands):
            s = match_score(query, cmd[1], cmd[2])
            if s:
                scored.append((-s, i, cmd))
        scored.sort()
        return [(-neg, cmd) for neg, _i, cmd in scored]

    def _refresh_commands(self, *_args):
        text = self.input_box.text()
        query = text.strip()
        self._picked_by_keys = False
        self.command_list.clear()
        explicit = query.startswith(">")
        if query.startswith("@"):
            matches = []
        elif not query:
            matches = [] if self.answer_container.isVisible() else [(1, c) for c in self._commands[:MAX_ROWS]]
        else:
            matches = self.matching_commands(query)
            # A long sentence is a question: only offer commands that clearly match it.
            if not explicit and len(query.split()) > 3:
                matches = [m for m in matches if m[0] >= 3]
        matches = matches[:MAX_ROWS]
        for _score, (cid, label, hint, icon) in matches:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, cid)
            item.setSizeHint(QSize(0, 32))
            item.setToolTip(hint or label)
            self.command_list.addItem(item)
            row = QWidget()
            row.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            row.setStyleSheet("background: transparent; border: none;")
            lay = QHBoxLayout(row)
            lay.setContentsMargins(8, 0, 10, 0)
            lay.setSpacing(9)
            ico = QLabel()
            ico.setPixmap(vector_icon(icon or "sparkles", "#99F6E4", 15).pixmap(15, 15))
            lay.addWidget(ico)
            name = QLabel(label)
            name.setStyleSheet("color: #ECEEF2; font-size: 13px; font-weight: 600;")
            lay.addWidget(name, 1)
            if hint:
                h = QLabel(hint)
                h.setStyleSheet("color: #8F96A3; font-size: 12px;")
                lay.addWidget(h)
            self.command_list.setItemWidget(item, row)
        # Highlight the top match only when it is clearly a command; otherwise Enter asks AURA.
        one_word = len(query.split()) == 1 and len(query) >= 3
        top_is_command = bool(matches) and (explicit or (matches[0][0] >= 3 and len(query) >= 2)
                                            or (matches[0][0] >= 2 and one_word))
        self.command_list.setCurrentRow(0 if top_is_command else -1)
        if not top_is_command:
            self.command_list.clearSelection()
        self.command_list.setFixedHeight(len(matches) * 33 + (4 if matches else 0))
        self.command_list.setVisible(bool(matches))
        self._sync_legend()
        if self.isVisible():
            self.adjustSize()

    def _highlighted_command(self):
        item = self.command_list.currentItem()
        if item is None or not self.command_list.isVisible() or not item.isSelected():
            return None
        return item

    def _sync_legend(self):
        if self._highlighted_command() is not None:
            self.hint_legend_lbl.setText("↵ Run  ·  Esc Close")
        else:
            self.hint_legend_lbl.setText("↵ Ask  ·  ↑↓ Commands  ·  Esc Close")

    def _move_selection(self, step: int):
        n = self.command_list.count()
        if not n:
            return
        row = self.command_list.currentRow()
        if row < 0 or not self.command_list.currentItem().isSelected():
            row = 0 if step > 0 else n - 1
        else:
            row = (row + step) % n
        self.command_list.setCurrentRow(row)
        self._picked_by_keys = True
        self._sync_legend()

    def eventFilter(self, obj, event):
        if obj is self.input_box and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Down and self.command_list.isVisible():
                self._move_selection(1)
                return True
            if event.key() == Qt.Key_Up and self.command_list.isVisible():
                self._move_selection(-1)
                return True
        return super().eventFilter(obj, event)

    def _run_command_item(self, item):
        cid = item.data(Qt.UserRole) if item is not None else None
        if not cid:
            return
        self.input_box.blockSignals(True)
        self.input_box.clear()
        self.input_box.blockSignals(False)
        self.command_list.hide()
        self.hide()
        self.command_chosen.emit(str(cid))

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

        self._load_commands()
        self._refresh_commands()
        self.setWindowOpacity(0.0)
        self.show()
        self.adjustSize()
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
        item = self._highlighted_command()
        if item is not None:
            self._run_command_item(item)
            return
        txt = self.input_box.text().strip()
        if txt.startswith(">"):
            return  # a command search with no match
        if not txt:
            return
        self.command_list.hide()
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
            self.command_list.hide()
            self.answer_container.show()
            self.adjustSize()

    def set_final_answer(self, text: str):
        self._last_answer = text or ""
        self.answer_view.setHtml(_format_spotlight_html(self._last_answer))
        self.status_lbl.setText("Done")
        if self.isVisible():
            self.command_list.hide()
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
