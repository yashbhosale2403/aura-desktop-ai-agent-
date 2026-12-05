"""
Apple-Grade Minimalist Conversation History Dialog for AURA.
Displays voice interactions organized per conversation / topic session
with live search keyword highlighting, date filter chips (All, Today, Yesterday, This Week),
inline topic title renaming on double-click, and multi-format export (Markdown, JSON, Plain Text).
"""

import html
import re
import json
import logging
from datetime import datetime
from typing import Optional, List
from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QFrame, QMessageBox,
    QFileDialog, QApplication, QSizePolicy
)
from PySide6.QtCore import Qt, QTimer, Signal, QEvent
from PySide6.QtGui import QColor, QFont, QClipboard, QCursor
from history.history_manager import HistoryManager, history_manager
from ui.theme import (
    COLOR_BG_ROOT, COLOR_BG_CARD, COLOR_BG_CARD_RGBA, COLOR_BG_INPUT,
    COLOR_BORDER_SUBTLE, COLOR_BORDER_MEDIUM, COLOR_BORDER_ACTIVE,
    COLOR_AURA_VIOLET, COLOR_AURA_INDIGO, COLOR_AURA_LAVENDER, COLOR_AURA_MAGENTA,
    COLOR_AURA_PEACH, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    FONT_FAMILY_PRIMARY, FONT_FAMILY_MONO
)
from ui.ui_kit import apply_dark_dwm_frame

logger = logging.getLogger("AURA.HistoryDialog")


def highlight_keywords(text: str, query: str) -> str:
    """
    Highlight matched search query words with a soft teal background.
    Safely escapes raw HTML and applies a radiant rounded capsule style.
    """
    if not text:
        return ""
    escaped_text = html.escape(text)
    if not query or not query.strip():
        return escaped_text

    # Extract alphanumeric and word terms from query
    raw_words = query.strip().split()
    escaped_words = [re.escape(w) for w in raw_words if w.strip()]
    if not escaped_words:
        return escaped_text

    pattern = re.compile(f"({'|'.join(escaped_words)})", re.IGNORECASE)
    highlight_span = (
        r'<span style="background-color: rgba(94, 234, 212, 0.18); '
        r'color: #99F6E4; font-weight: 700; border-radius: 4px; padding: 1px 5px; '
        r'border: 1px solid rgba(94, 234, 212, 0.45);">\1</span>'
    )
    return pattern.sub(highlight_span, escaped_text)


class EditableTopicTitle(QWidget):
    """
    Interactive topic title widget that displays rich text / keyword highlights
    and transforms seamlessly into an inline QLineEdit on double-click for direct renaming.
    """

    title_renamed = Signal(str)

    def __init__(self, initial_title: str, search_query: str = "", parent=None):
        super().__init__(parent)
        self._title = initial_title or "Topic"
        self._search_query = search_query

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # 1. Normal View: Clickable / double-clickable label
        self.label = QLabel()
        self.label.setStyleSheet("""
            QLabel {
                font-size: 14px;
                font-weight: 700;
                color: #FFFFFF;
                font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
            }
        """)
        self.label.setToolTip("Double-click to rename topic directly")
        self.label.setCursor(Qt.IBeamCursor)
        self.label.mouseDoubleClickEvent = self._on_double_click
        # Long titles wrap onto a second line instead of pushing the card wider than the window
        self.label.setWordWrap(True)
        self.label.setMinimumWidth(60)
        layout.addWidget(self.label, 1)

        # Subtle edit pencil button for discoverability
        self.btn_edit_hint = QPushButton("✎")
        self.btn_edit_hint.setToolTip("Rename topic")
        self.btn_edit_hint.setCursor(Qt.PointingHandCursor)
        self.btn_edit_hint.setFixedSize(20, 20)
        self.btn_edit_hint.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #A3A9B4;
                font-size: 12px;
                border: none;
                border-radius: 10px;
            }
            QPushButton:hover {
                background-color: #12141C;
                color: #5EEAD4;
            }
        """)
        self.btn_edit_hint.clicked.connect(self._start_edit)
        layout.addWidget(self.btn_edit_hint)

        # 2. Inline Edit Mode: QLineEdit (hidden initially)
        self.editor = QLineEdit()
        self.editor.setStyleSheet("""
            QLineEdit {
                background-color: #0A0B10;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 700;
                padding: 4px 10px;
                border: 1px solid #5EEAD4;
                border-radius: 8px;
                selection-background-color: #0F766E;
            }
        """)
        self.editor.returnPressed.connect(self._commit_edit)
        self.editor.editingFinished.connect(self._commit_edit)
        self.editor.hide()
        layout.addWidget(self.editor, 1)

        self._render_text()

    def set_title(self, new_title: str):
        self._title = new_title or "Topic"
        self._render_text()

    def get_title(self) -> str:
        return self._title

    def set_search_query(self, query: str):
        self._search_query = query
        self._render_text()

    def _render_text(self):
        if self._search_query and self._search_query.strip():
            highlighted = highlight_keywords(self._title, self._search_query)
            self.label.setText(highlighted)
            self.label.setTextFormat(Qt.RichText)
        else:
            self.label.setText(self._title)
            self.label.setTextFormat(Qt.PlainText)

    def _on_double_click(self, event):
        self._start_edit()

    def _start_edit(self):
        self.label.hide()
        self.btn_edit_hint.hide()
        self.editor.setText(self._title)
        self.editor.show()
        self.editor.setFocus()
        self.editor.selectAll()

    def keyPressEvent(self, event):
        if self.editor.isVisible() and event.key() == Qt.Key_Escape:
            # Cancel editing
            self.editor.hide()
            self.label.show()
            self.btn_edit_hint.show()
            event.accept()
            return
        super().keyPressEvent(event)

    def _commit_edit(self):
        if not self.editor.isVisible():
            return
        new_text = self.editor.text().strip()
        self.editor.hide()
        self.label.show()
        self.btn_edit_hint.show()

        if new_text and new_text != self._title:
            self._title = new_text
            self._render_text()
            self.title_renamed.emit(self._title)


class HistoryEntryCard(QFrame):
    """Minimalist Apple card representing a single Q&A interaction turn."""

    entry_deleted = Signal(str)

    def __init__(self, entry: dict, search_query: str = "", parent=None):
        super().__init__(parent)
        self.entry_id = entry.get("id", "")
        self.question_text = entry.get("question", "")
        self.answer_text = entry.get("answer", "")
        self.time_str = entry.get("time_short", entry.get("formatted_time", ""))
        self.search_query = search_query

        self.setStyleSheet("""
            HistoryEntryCard {
                background-color: #0E1016;
                border: 1px solid #161922;
                border-radius: 14px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        # 1. Header row: Timestamp + Action buttons (Copy, Delete)
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)

        time_lbl = QLabel(f"{self.time_str}")
        time_lbl.setStyleSheet("font-size: 12px; font-weight: 500; color: #8F96A3; font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;")
        hdr_row.addWidget(time_lbl)

        hdr_row.addStretch()

        # Copy button (Apple pill button)
        self.btn_copy = QPushButton("Copy")
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setStyleSheet("""
            QPushButton {
                background-color: #11131A;
                color: #A3A9B4;
                font-size: 12px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 10px;
                border: 1px solid #1C1F2B;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
                border: 1px solid #2A2F3F;
            }
        """)
        self.btn_copy.clicked.connect(self._copy_to_clipboard)
        hdr_row.addWidget(self.btn_copy)

        # Delete single entry button
        self.btn_del = QPushButton("✕")
        self.btn_del.setCursor(Qt.PointingHandCursor)
        self.btn_del.setToolTip("Delete this turn")
        self.btn_del.setFixedSize(20, 20)
        self.btn_del.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #A3A9B4;
                font-size: 12px;
                font-weight: bold;
                border: none;
                border-radius: 10px;
            }
            QPushButton:hover {
                background-color: #2C1517;
                color: #F87171;
            }
        """)
        self.btn_del.clicked.connect(self._on_delete_clicked)
        hdr_row.addWidget(self.btn_del)

        layout.addLayout(hdr_row)

        # 2. Question section
        q_header = QLabel("YOU ASKED")
        q_header.setStyleSheet("font-size: 12px; font-weight: 700; color: #8F96A3; letter-spacing: 1.2px;")
        layout.addWidget(q_header)

        self.q_val = QLabel()
        self.q_val.setWordWrap(True)
        self.q_val.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.q_val.setStyleSheet("font-size: 13px; font-weight: 400; color: #FFFFFF; line-height: 1.4;")
        layout.addWidget(self.q_val)

        # Hairline separator
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background-color: #12141C; max-height: 1px; margin-top: 2px; margin-bottom: 2px;")
        layout.addWidget(sep)

        # 3. Answer section
        a_header = QLabel("AURA")
        a_header.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {COLOR_AURA_LAVENDER}; letter-spacing: 1.2px;")
        layout.addWidget(a_header)

        self.a_val = QLabel()
        self.a_val.setWordWrap(True)
        self.a_val.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.a_val.setStyleSheet("font-size: 13px; font-weight: 400; color: #C7CBDA; line-height: 1.4;")
        layout.addWidget(self.a_val)

        self._render_texts()

    def _render_texts(self):
        if self.search_query and self.search_query.strip():
            self.q_val.setText(highlight_keywords(self.question_text, self.search_query))
            self.q_val.setTextFormat(Qt.RichText)
            self.a_val.setText(highlight_keywords(self.answer_text, self.search_query))
            self.a_val.setTextFormat(Qt.RichText)
        else:
            self.q_val.setText(self.question_text)
            self.q_val.setTextFormat(Qt.PlainText)
            self.a_val.setText(self.answer_text)
            self.a_val.setTextFormat(Qt.PlainText)

    def _copy_to_clipboard(self):
        text = f"You Asked: {self.question_text}\nAURA: {self.answer_text}"
        clipboard = QApplication.clipboard()
        clipboard.setText(text)

        self.btn_copy.setText("✓ Copied!")
        self.btn_copy.setStyleSheet("""
            QPushButton {
                background-color: rgba(74, 222, 128, 0.15);
                color: #4ADE80;
                font-size: 12px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 10px;
                border: 1px solid rgba(74, 222, 128, 0.4);
            }
        """)
        QTimer.singleShot(1500, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self.btn_copy.setText("Copy")
        self.btn_copy.setStyleSheet("""
            QPushButton {
                background-color: #11131A;
                color: #A3A9B4;
                font-size: 12px;
                font-weight: 600;
                padding: 3px 10px;
                border-radius: 10px;
                border: 1px solid #1C1F2B;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
                border: 1px solid #2A2F3F;
            }
        """)

    def _on_delete_clicked(self):
        self.entry_deleted.emit(self.entry_id)


class ConversationTopicCard(QFrame):
    """Container card representing an entire conversation / topic session with inline title editing."""

    conversation_deleted = Signal(str)
    entry_deleted = Signal(str)
    topic_renamed = Signal(str, str)  # (conv_id, new_title)

    def __init__(self, conv: dict, search_query: str = "", hm: Optional[HistoryManager] = None, parent=None):
        super().__init__(parent)
        self.hm = hm or history_manager
        self.conv_id = conv.get("id", "")
        self.conv_title = conv.get("title", "Topic")
        self.started_at = conv.get("started_at", "")
        self.turns_count = conv.get("turns_count", 0)
        self.turns = conv.get("turns", [])
        self.search_query = search_query

        self.setStyleSheet(f"""
            ConversationTopicCard {{
                background-color: {COLOR_BG_CARD_RGBA};
                border: 1px solid rgba(94, 234, 212, 0.18);
                border-radius: 18px;
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        # 1. Topic Header Row
        header_row = QHBoxLayout()
        header_row.setSpacing(8)

        # Glowing lavender topic tag
        pill_tag = QLabel("✦ TOPIC")
        pill_tag.setStyleSheet(f"""
            background-color: rgba(94, 234, 212, 0.11);
            color: {COLOR_AURA_LAVENDER};
            font-size: 12px;
            font-weight: 700;
            padding: 3px 8px;
            border-radius: 10px;
            border: 1px solid rgba(94, 234, 212, 0.35);
            letter-spacing: 0.5px;
        """)
        header_row.addWidget(pill_tag)

        # Inline Editable Topic Title
        self.title_widget = EditableTopicTitle(self.conv_title, search_query=self.search_query, parent=self)
        self.title_widget.title_renamed.connect(self._on_title_renamed)
        header_row.addWidget(self.title_widget, 1)

        # Topic Metadata: turn count & time
        self.meta_lbl = QLabel(f"{self.turns_count} turn{'s' if self.turns_count != 1 else ''} • {self.started_at}")
        self.meta_lbl.setStyleSheet("font-size: 12px; font-weight: 500; color: #8F96A3;")

        # Copy Entire Conversation Pill
        self.btn_copy_topic = QPushButton("Copy Topic")
        self.btn_copy_topic.setCursor(Qt.PointingHandCursor)
        self.btn_copy_topic.setStyleSheet("""
            QPushButton {
                background-color: #11131A;
                color: #A3A9B4;
                font-size: 12px;
                font-weight: 600;
                padding: 4px 12px;
                border-radius: 11px;
                border: 1px solid #1C1F2B;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
                border: 1px solid #2A2F3F;
            }
        """)
        self.btn_copy_topic.clicked.connect(self._copy_topic_to_clipboard)
        header_row.addWidget(self.btn_copy_topic)

        # Multi-Format Export Topic Pill
        self.btn_export_topic = QPushButton("Export Topic")
        self.btn_export_topic.setToolTip("Export topic as Markdown (.md), JSON (.json), or Plain Text (.txt)")
        self.btn_export_topic.setCursor(Qt.PointingHandCursor)
        self.btn_export_topic.setStyleSheet(f"""
            QPushButton {{
                background-color: #12141C;
                color: {COLOR_AURA_LAVENDER};
                font-size: 12px;
                font-weight: 600;
                padding: 4px 12px;
                border-radius: 11px;
                border: 1px solid rgba(94, 234, 212, 0.35);
            }}
            QPushButton:hover {{
                background-color: rgba(94, 234, 212, 0.15);
                color: #FFFFFF;
                border: 1px solid {COLOR_AURA_VIOLET};
            }}
        """)
        self.btn_export_topic.clicked.connect(self._export_topic_to_file)
        header_row.addWidget(self.btn_export_topic)

        # Delete Topic Button
        self.btn_del_topic = QPushButton("✕")
        self.btn_del_topic.setCursor(Qt.PointingHandCursor)
        self.btn_del_topic.setToolTip("Delete this conversation topic")
        self.btn_del_topic.setFixedSize(22, 22)
        self.btn_del_topic.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #A3A9B4;
                font-size: 12px;
                font-weight: bold;
                border: none;
                border-radius: 11px;
            }
            QPushButton:hover {
                background-color: #2C1517;
                color: #F87171;
            }
        """)
        self.btn_del_topic.clicked.connect(lambda: self.conversation_deleted.emit(self.conv_id))
        header_row.addWidget(self.btn_del_topic)

        layout.addLayout(header_row)
        layout.addWidget(self.meta_lbl)  # its own line, so long titles keep their room

        # Header Hairline Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background-color: #12141C; max-height: 1px; margin-top: 2px; margin-bottom: 2px;")
        layout.addWidget(sep)

        # 2. Turns List inside this Conversation Topic
        for turn in self.turns:
            turn_card = HistoryEntryCard(turn, search_query=self.search_query, parent=self)
            turn_card.entry_deleted.connect(self.entry_deleted.emit)
            layout.addWidget(turn_card)

    def _on_title_renamed(self, new_title: str):
        self.conv_title = new_title
        self.topic_renamed.emit(self.conv_id, new_title)

    def _copy_topic_to_clipboard(self):
        """Copy conversation topic to clipboard formatted as Notion & Obsidian Markdown."""
        lines = [
            f"### ✦ Topic: {self.conv_title}",
            f"> *Started: {self.started_at} • {self.turns_count} turn{'s' if self.turns_count != 1 else ''}*",
            "",
            "---",
            ""
        ]
        for idx, turn in enumerate(self.turns, 1):
            t_time = turn.get("time_short", turn.get("formatted_time", ""))
            q = turn.get("question", "").strip()
            a = turn.get("answer", "").strip()
            lines.append(f"#### Turn {idx} • {t_time}")
            lines.append("")
            lines.append("**You Asked:**")
            for ql in q.split("\n"):
                lines.append(f"> {ql}")
            lines.append("")
            lines.append("**AURA Answer:**")
            for al in a.split("\n"):
                lines.append(f"> {al}")
            lines.append("")
            lines.append("---")
            lines.append("")

        text = "\n".join(lines).strip()
        clipboard = QApplication.clipboard()
        clipboard.setText(text)

        self.btn_copy_topic.setText("✓ Copied (MD)!")
        self.btn_copy_topic.setStyleSheet("""
            QPushButton {
                background-color: rgba(74, 222, 128, 0.15);
                color: #4ADE80;
                font-size: 12px;
                font-weight: 600;
                padding: 4px 12px;
                border-radius: 11px;
                border: 1px solid rgba(74, 222, 128, 0.4);
            }
        """)
        QTimer.singleShot(1500, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self.btn_copy_topic.setText("Copy Topic")
        self.btn_copy_topic.setStyleSheet("""
            QPushButton {
                background-color: #11131A;
                color: #A3A9B4;
                font-size: 12px;
                font-weight: 600;
                padding: 4px 12px;
                border-radius: 11px;
                border: 1px solid #1C1F2B;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
                border: 1px solid #2A2F3F;
            }
        """)

    def _export_topic_to_file(self):
        """Export this specific conversation topic in Markdown (.md), JSON (.json), or Plain Text (.txt) with Name, Date, and Time."""
        now_dt = datetime.now()
        date_str = now_dt.strftime("%Y-%m-%d")
        time_str = now_dt.strftime("%H-%M-%S")
        safe_title = "".join(c for c in self.conv_title if c.isalnum() or c in (" ", "-", "_")).strip()
        title_slug = safe_title[:28].strip().replace(" ", "_") or "Topic"
        default_name = f"AURA_Topic_{title_slug}_{date_str}_{time_str}.md"

        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            f"Export Topic: {self.conv_title}",
            default_name,
            "Markdown Files (*.md);;JSON Files (*.json);;Text Files (*.txt);;All Files (*.*)"
        )
        if not file_path:
            return

        try:
            if file_path.lower().endswith(".json") or "JSON" in selected_filter:
                content = self.hm.export_topic_as_json(self.conv_id)
            elif file_path.lower().endswith(".txt") or "Text" in selected_filter:
                content = self.hm.export_topic_as_text(self.conv_id)
            else:
                # Default to Notion & Obsidian-ready Markdown
                content = self.hm.export_topic_as_markdown(self.conv_id)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)

            QMessageBox.information(
                self,
                "Export Successful",
                f"Topic exported successfully to:\n{file_path}"
            )
        except Exception as e:
            logger.error("Failed to export topic: %s", e)
            QMessageBox.critical(self, "Export Failed", f"Could not write file:\n{e}")


class HistoryDialog(QDialog):
    """
    Dedicated Conversation History window with Apple aesthetic,
    grouped per conversation topic with live search keyword highlighting,
    date filter chips (All, Today, Yesterday, This Week),
    inline double-click topic renaming, and multi-format export.
    """

    UNDO_SECONDS = 6

    def __init__(self, hm: Optional[HistoryManager] = None, parent=None):
        super().__init__(parent)
        self.hm = hm or history_manager
        self.active_date_filter = "all"  # 'all', 'today', 'yesterday', 'this_week'

        self.setWindowTitle("AURA - Conversation History")
        from ui.app_icon import get_app_icon
        self.setWindowIcon(get_app_icon())
        self.resize(660, 740)
        self.setMinimumSize(500, 540)
        apply_dark_dwm_frame(self)

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {COLOR_BG_ROOT};
                color: {COLOR_TEXT_PRIMARY};
                font-family: {FONT_FAMILY_PRIMARY};
            }}
            QLabel {{
                color: {COLOR_TEXT_PRIMARY};
            }}
            QLineEdit {{
                background-color: #0E1016;
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(94, 234, 212, 0.22);
                border-radius: 10px;
                padding: 10px 18px;
                font-size: 13px;
                selection-background-color: {COLOR_AURA_VIOLET};
            }}
            QLineEdit:focus {{
                border: 1px solid {COLOR_AURA_LAVENDER};
                background-color: #12141C;
            }}
            QScrollArea {{
                border: none;
                background-color: transparent;
            }}
            QScrollBar:vertical {{
                background-color: transparent;
                width: 6px;
                margin: 4px 0px;
            }}
            QScrollBar::handle:vertical {{
                background-color: #23263A;
                border-radius: 3px;
                min-height: 24px;
            }}
            QScrollBar::handle:vertical:hover {{
                background-color: #363C4E;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        """)

        self._init_ui()
        self.hm.add_listener(self._on_history_updated)
        self.refresh_entries()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 22, 24, 22)
        main_layout.setSpacing(14)

        # 1. Header Bar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_lbl = QLabel("AURA History")
        title_lbl.setStyleSheet("font-size: 20px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.5px;")
        subtitle_lbl = QLabel("Conversations and topics")
        subtitle_lbl.setStyleSheet("font-size: 12px; color: #8F96A3;")
        title_box.addWidget(title_lbl)
        title_box.addWidget(subtitle_lbl)
        top_bar.addLayout(title_box)

        top_bar.addStretch()

        # Total count badge (Luminous Lavender pill)
        self.badge_count = QLabel("0 turns")
        self.badge_count.setStyleSheet(f"""
            background-color: rgba(94, 234, 212, 0.10);
            color: {COLOR_AURA_LAVENDER};
            font-size: 12px;
            font-weight: 600;
            padding: 5px 12px;
            border-radius: 12px;
            border: 1px solid rgba(94, 234, 212, 0.35);
        """)
        top_bar.addWidget(self.badge_count)

        # Multi-format Export button (Apple capsule)
        btn_export = QPushButton("Export")
        btn_export.setToolTip("Export all history in Markdown (.md), JSON (.json), or Plain Text (.txt)")
        btn_export.setCursor(Qt.PointingHandCursor)
        btn_export.setStyleSheet("""
            QPushButton {
                background-color: #11131A;
                color: #ECEEF2;
                font-size: 12px;
                font-weight: 600;
                padding: 6px 14px;
                border-radius: 13px;
                border: 1px solid #1C1F2B;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
            }
        """)
        btn_export.clicked.connect(self._export_history)
        top_bar.addWidget(btn_export)

        # Clear All button (Apple capsule)
        btn_clear = QPushButton("Clear")
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.setStyleSheet("""
            QPushButton {
                background-color: #11131A;
                color: #F87171;
                font-size: 12px;
                font-weight: 600;
                padding: 6px 14px;
                border-radius: 13px;
                border: 1px solid #1C1F2B;
            }
            QPushButton:hover {
                background-color: rgba(248, 113, 113, 0.15);
                border: 1px solid rgba(248, 113, 113, 0.4);
            }
        """)
        btn_clear.clicked.connect(self._clear_all_history)
        top_bar.addWidget(btn_clear)

        main_layout.addLayout(top_bar)

        self.export_status_lbl = QLabel("")
        self.export_status_lbl.setStyleSheet(
            "background-color: rgba(94, 234, 212, 0.10); color: #99F6E4; "
            "font-size: 12px; font-weight: 600; padding: 5px 12px; "
            "border-radius: 8px; border: 1px solid rgba(94, 234, 212, 0.32);"
        )
        self.export_status_lbl.hide()
        main_layout.addWidget(self.export_status_lbl)

        # "Question deleted · Undo" strip: deletes happen at once and can be taken back for a few seconds
        self.undo_bar = QFrame()
        self.undo_bar.setObjectName("UndoBar")
        self.undo_bar.setStyleSheet(
            "QFrame#UndoBar { background-color: rgba(22, 25, 34, 0.96); border-radius: 10px; "
            "border: 1px solid rgba(143, 150, 163, 0.30); }"
        )
        ub = QHBoxLayout(self.undo_bar)
        ub.setContentsMargins(14, 6, 8, 6)
        ub.setSpacing(10)
        self.undo_lbl = QLabel("Question deleted")
        self.undo_lbl.setStyleSheet("color: #ECEEF2; font-size: 13px; font-weight: 600; background: transparent; border: none;")
        ub.addWidget(self.undo_lbl, 1)
        self.btn_undo = QPushButton("Undo")
        self.btn_undo.setCursor(Qt.PointingHandCursor)
        self.btn_undo.setAccessibleName("Undo delete")
        self.btn_undo.setStyleSheet(
            "QPushButton { background-color: rgba(94, 234, 212, 0.16); color: #5EEAD4; font-size: 13px; "
            "font-weight: 700; padding: 4px 14px; border-radius: 8px; border: 1px solid rgba(94, 234, 212, 0.45); }"
            "QPushButton:hover { background-color: rgba(94, 234, 212, 0.30); color: #FFFFFF; }"
        )
        self.btn_undo.clicked.connect(self._undo_delete)
        ub.addWidget(self.btn_undo)
        self.undo_bar.hide()
        main_layout.addWidget(self.undo_bar)
        self._undo_removed = []
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.setInterval(self.UNDO_SECONDS * 1000)
        self._undo_timer.timeout.connect(self._expire_undo)

        # 2. Search Bar Row (Apple pill search with clear button)
        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search conversations, questions, or answers...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        search_row.addWidget(self.search_input)
        main_layout.addLayout(search_row)

        # 3. Date Filter Chips Row: All, Today, Yesterday, This Week
        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)

        lbl_filter = QLabel("FILTER:")
        lbl_filter.setStyleSheet("font-size: 12px; font-weight: 700; color: #A3A9B4; letter-spacing: 1.2px;")
        chips_row.addWidget(lbl_filter)

        self.chip_all = QPushButton("All")
        self.chip_today = QPushButton("Today")
        self.chip_yesterday = QPushButton("Yesterday")
        self.chip_this_week = QPushButton("This Week")

        self.date_chips = [
            ("all", self.chip_all),
            ("today", self.chip_today),
            ("yesterday", self.chip_yesterday),
            ("this_week", self.chip_this_week),
        ]

        for filter_key, btn in self.date_chips:
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=filter_key: self._set_date_filter(k))
            chips_row.addWidget(btn)

        chips_row.addStretch()
        main_layout.addLayout(chips_row)
        self._update_chip_styles()

        # 4. Scroll Area for Conversation Cards
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background-color: transparent;")
        self.cards_layout = QVBoxLayout(self.scroll_content)
        self.cards_layout.setContentsMargins(0, 4, 0, 4)
        self.cards_layout.setSpacing(14)
        self.cards_layout.setAlignment(Qt.AlignTop)

        self.scroll_area.setWidget(self.scroll_content)
        main_layout.addWidget(self.scroll_area, 1)

        # 5. Empty State Widget (Apple Inset Card)
        self.empty_widget = QFrame()
        self.empty_widget.setObjectName("HistoryEmpty")
        self.empty_widget.setStyleSheet("""
            QFrame#HistoryEmpty {
                background-color: #0C0D13;
                border: 1px dashed #12141C;
                border-radius: 16px;
                padding: 36px;
            }
        """)
        empty_layout = QVBoxLayout(self.empty_widget)
        empty_layout.setAlignment(Qt.AlignCenter)
        empty_layout.setSpacing(10)

        empty_icon = QLabel("✦")
        empty_icon.setAlignment(Qt.AlignCenter)
        empty_icon.setStyleSheet("font-size: 32px; color: #5EEAD4;")
        empty_layout.addWidget(empty_icon)

        self.empty_title = QLabel("No Conversation History")
        self.empty_title.setAlignment(Qt.AlignCenter)
        self.empty_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #ECEEF2;")
        empty_layout.addWidget(self.empty_title)

        self.empty_desc = QLabel(
            "Questions you ask by holding your shortcut key\nwill automatically appear grouped by topic here."
        )
        self.empty_desc.setAlignment(Qt.AlignCenter)
        self.empty_desc.setStyleSheet("font-size: 12px; color: #8F96A3; line-height: 1.4;")
        empty_layout.addWidget(self.empty_desc)

        main_layout.addWidget(self.empty_widget)
        self.empty_widget.hide()

        # 6. Bottom Close Bar
        bottom_bar = QHBoxLayout()
        bottom_bar.addStretch()

        btn_close = QPushButton("Close")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #11131A;
                color: #ECEEF2;
                font-size: 12px;
                font-weight: 600;
                padding: 8px 24px;
                border-radius: 15px;
                border: 1px solid #1C1F2B;
            }
            QPushButton:hover {
                background-color: #1C1F2B;
                color: #FFFFFF;
            }
        """)
        btn_close.clicked.connect(self.accept)
        bottom_bar.addWidget(btn_close)

        main_layout.addLayout(bottom_bar)

    def _set_date_filter(self, filter_key: str):
        self.active_date_filter = filter_key
        self._update_chip_styles()
        self.refresh_entries()

    def _update_chip_styles(self):
        style_active = f"""
            QPushButton {{
                background-color: rgba(94, 234, 212, 0.15);
                color: {COLOR_AURA_LAVENDER};
                font-size: 12px;
                font-weight: 700;
                padding: 4px 14px;
                border-radius: 11px;
                border: 1px solid rgba(94, 234, 212, 0.55);
            }}
        """
        style_inactive = f"""
            QPushButton {{
                background-color: #12141C;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 12px;
                font-weight: 600;
                padding: 4px 14px;
                border-radius: 11px;
                border: 1px solid rgba(94, 234, 212, 0.18);
            }}
            QPushButton:hover {{
                background-color: #1C1F2B;
                color: {COLOR_TEXT_PRIMARY};
                border: 1px solid rgba(94, 234, 212, 0.40);
            }}
        """
        for k, btn in self.date_chips:
            btn.setStyleSheet(style_active if k == self.active_date_filter else style_inactive)

    def refresh_entries(self):
        """Re-populate list from HistoryManager grouped per conversation topic."""
        search_text = self.search_input.text().strip()
        conversations = self.hm.get_conversations(
            search_query=search_text,
            date_filter=self.active_date_filter
        )
        all_entries = self.hm.get_entries(
            search_query=search_text,
            date_filter=self.active_date_filter
        )
        total_turns = len(all_entries)

        # Clear existing cards
        while self.cards_layout.count() > 0:
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        # Update count badge
        filter_label = ""
        if self.active_date_filter != "all":
            filter_label = f" [{self.active_date_filter.replace('_', ' ').title()}]"

        turns_text = f"{total_turns} turn" + ("" if total_turns == 1 else "s")
        if search_text:
            self.badge_count.setText(f"{len(conversations)} matching{filter_label} ({turns_text})")
        else:
            topics_text = f"{len(conversations)} topic" + ("" if len(conversations) == 1 else "s")
            self.badge_count.setText(f"{topics_text}{filter_label} • {turns_text}")

        if not conversations:
            self.scroll_area.hide()
            self.empty_widget.show()
            if search_text:
                self.empty_title.setText("No Matches Found")
                self.empty_desc.setText(f"No conversations matching '{search_text}' in selected filter.")
            elif self.active_date_filter != "all":
                filter_name = self.active_date_filter.replace('_', ' ').title()
                self.empty_title.setText(f"No Conversations {filter_name}")
                self.empty_desc.setText(f"No voice conversations recorded for {filter_name.lower()}.")
            else:
                self.empty_title.setText("No Conversation History")
                self.empty_desc.setText("Questions you ask by holding your shortcut key\nwill automatically appear grouped by topic here.")
        else:
            self.empty_widget.hide()
            self.scroll_area.show()
            for conv in conversations:
                card = ConversationTopicCard(
                    conv,
                    search_query=search_text,
                    hm=self.hm,
                    parent=self.scroll_content
                )
                card.conversation_deleted.connect(self._on_conversation_deleted)
                card.entry_deleted.connect(self._on_entry_deleted)
                card.topic_renamed.connect(self._on_topic_renamed)
                self.cards_layout.addWidget(card)

    def _on_search_changed(self, text: str):
        self.refresh_entries()

    def _on_topic_renamed(self, conv_id: str, new_title: str):
        self.hm.rename_conversation(conv_id, new_title)
        # Note: listeners handle any required refreshes smoothly

    def _on_entry_deleted(self, entry_id: str):
        removed = self.hm.remove_entries(entry_id=entry_id)
        self.refresh_entries()
        if removed:
            self._offer_undo(removed, "Question deleted")

    def _on_conversation_deleted(self, conv_id: str):
        removed = self.hm.remove_entries(conversation_id=conv_id)
        self.refresh_entries()
        if removed:
            n = len(removed)
            self._offer_undo(removed, f"Topic deleted ({n} question{'s' if n != 1 else ''})")

    def _offer_undo(self, removed, text: str):
        """Show the Undo strip for a few seconds; a newer delete replaces the older offer."""
        self._undo_removed = list(removed)
        self.undo_lbl.setText(text)
        self.undo_bar.show()
        self._undo_timer.start()

    def _undo_delete(self):
        removed, self._undo_removed = self._undo_removed, []
        self._undo_timer.stop()
        self.undo_bar.hide()
        if removed and self.hm.restore_entries(removed):
            self.refresh_entries()

    def _expire_undo(self):
        self._undo_removed = []
        self.undo_bar.hide()

    def _on_history_updated(self):
        self.refresh_entries()

    def _clear_all_history(self):
        count = len(self.hm.get_entries())
        if count == 0:
            return

        reply = QMessageBox.question(
            self,
            "Clear History",
            f"Are you sure you want to delete all {count} conversation turns across all topics?\nThis action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.hm.clear_history()
            self.refresh_entries()

    def _export_history(self):
        entries = self.hm.get_entries()
        if not entries:
            QMessageBox.information(self, "Export History", "No conversation history available to export.")
            return

        now_dt = datetime.now()
        date_str = now_dt.strftime("%Y-%m-%d")
        time_str = now_dt.strftime("%H-%M-%S")
        default_filename = f"AURA_Conversation_History_{date_str}_{time_str}.md"

        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Conversation History",
            default_filename,
            "Markdown Files (*.md);;JSON Files (*.json);;Text Files (*.txt);;All Files (*.*)"
        )
        if file_path:
            try:
                self.export_status_lbl.setText(f"Exporting {len(entries)} turns...")
                self.export_status_lbl.show()
                QApplication.processEvents()
                if file_path.lower().endswith(".json") or "JSON" in selected_filter:
                    content = self.hm.export_as_json()
                elif file_path.lower().endswith(".txt") or "Text" in selected_filter:
                    content = self.hm.export_as_text()
                else:
                    # Default to Notion & Obsidian-ready Markdown
                    content = self.hm.export_as_markdown()

                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(content)
                self.export_status_lbl.setText(f"Exported {len(entries)} turns cleanly.")
                QTimer.singleShot(3500, self.export_status_lbl.hide)
                QMessageBox.information(
                    self,
                    "Export Successful",
                    f"Conversation history exported successfully to:\n{file_path}"
                )
            except Exception as e:
                logger.error("Failed to export history file: %s", e)
                QMessageBox.critical(self, "Export Failed", f"Could not write history file:\n{e}")
