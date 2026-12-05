"""
Interactive Offline Model Manager & Voice Macro Editor Dialogs for AURA Settings.
"""

import json
import threading
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QProgressBar, QLineEdit, QTextEdit, QMessageBox
)
from PySide6.QtCore import Qt, Signal

from ui.ui_kit import apply_dark_dwm_frame


class ModelManagerDialog(QDialog):
    """Manage local LLM, Vision, and Whisper weights with live progress & disk cleanup."""

    _progress_signal = Signal(str, int)
    _done_signal = Signal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AURA Offline Model Manager")
        self.resize(620, 460)
        self.setStyleSheet("""
            QDialog { background-color: #0C0D13; color: #ECEEF2; }
            QListWidget { background-color: #12141C; color: #ECEEF2; border: 1px solid #2A2F3F; border-radius: 10px; padding: 6px; }
            QListWidget::item { padding: 8px; border-radius: 6px; }
            QListWidget::item:selected { background-color: #2A2F3F; color: #FFFFFF; }
            QPushButton { background-color: #1C1F2B; color: #ECEEF2; border: 1px solid rgba(94, 234, 212, 0.35); border-radius: 8px; padding: 7px 14px; font-weight: 600; }
            QPushButton:hover { background-color: #30364A; }
            QProgressBar { background-color: #161922; border: 1px solid #2A2F3F; border-radius: 6px; text-align: center; color: #FFFFFF; }
            QProgressBar::chunk { background-color: #5EEAD4; border-radius: 5px; }
        """)
        self._busy = False
        self._progress_signal.connect(self._on_progress)
        self._done_signal.connect(self._on_done)
        self._init_ui()
        self._refresh()
        apply_dark_dwm_frame(self)

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_dwm_frame(self)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        hdr = QLabel("Download or remove local HuggingFace GGUF & Whisper models:")
        hdr.setStyleSheet("color: #5EEAD4; font-size: 13px; font-weight: 600;")
        layout.addWidget(hdr)

        self.list_models = QListWidget()
        layout.addWidget(self.list_models, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.lbl_status = QLabel("Select any model to download or free disk space.")
        self.lbl_status.setStyleSheet("color: #A3A9B4; font-size: 12px;")
        layout.addWidget(self.lbl_status)

        btn_row = QHBoxLayout()
        self.btn_download = QPushButton("⬇ Download Selected")
        self.btn_delete = QPushButton("🗑️ Delete Cache")
        self.btn_close = QPushButton("Close")
        self.btn_download.clicked.connect(self._download_selected)
        self.btn_delete.clicked.connect(self._delete_selected)
        self.btn_close.clicked.connect(self.accept)
        btn_row.addWidget(self.btn_download)
        btn_row.addWidget(self.btn_delete)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_close)
        layout.addLayout(btn_row)

    def _refresh(self):
        from ai.local_engine import get_detailed_model_inventory
        self.list_models.clear()
        total_mb = 0.0
        for row in get_detailed_model_inventory():
            status = f"✅ Cached ({row['disk_mb']:.0f} MB)" if row["cached"] else f"⬇ Not Downloaded (~{row['est_mb']} MB)"
            total_mb += row["disk_mb"]
            item = QListWidgetItem(f"[{row['kind'].upper()}]  {row['label']}   |   VRAM: {row['vram']}   |   {status}")
            item.setData(Qt.UserRole, row)
            self.list_models.addItem(item)
        if not self._busy:
            self.lbl_status.setText(f"Total cached model disk footprint: {total_mb:.0f} MB")

    def _selected_row(self):
        item = self.list_models.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _download_selected(self):
        if self._busy:
            return
        row = self._selected_row()
        if not row:
            return
        self._busy = True
        self.btn_download.setEnabled(False)
        self.btn_delete.setEnabled(False)
        self.progress.setValue(5)
        self.progress.show()
        self.lbl_status.setText(f"Starting download for {row['label']}...")

        def _worker():
            from ai.local_engine import download_model_tier
            ok, msg = download_model_tier(
                row["id"],
                on_progress=lambda text, pct: self._progress_signal.emit(text, pct),
            )
            self._done_signal.emit(ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_progress(self, text: str, pct: int):
        self.lbl_status.setText(text)
        self.progress.setValue(max(0, min(100, pct)))

    def _on_done(self, ok: bool, msg: str):
        self._busy = False
        self.btn_download.setEnabled(True)
        self.btn_delete.setEnabled(True)
        self.progress.hide()
        self.lbl_status.setText(msg)
        self._refresh()

    def _delete_selected(self):
        if self._busy:
            return
        row = self._selected_row()
        if not row or not row["cached"]:
            return
        from ai.local_engine import delete_cached_model_tier
        ok, msg = delete_cached_model_tier(row["id"])
        self.lbl_status.setText(msg)
        self._refresh()


class MacroEditorDialog(QDialog):
    """Create, edit, test, and remove custom multi-step AURA voice macros."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AURA Voice Macro Editor")
        self.resize(620, 470)
        self.setStyleSheet("""
            QDialog { background-color: #0C0D13; color: #ECEEF2; }
            QListWidget, QLineEdit, QTextEdit {
                background-color: #12141C; color: #ECEEF2; border: 1px solid #2A2F3F;
                border-radius: 8px; padding: 6px; font-size: 12px;
            }
            QPushButton {
                background-color: #1C1F2B; color: #ECEEF2; border: 1px solid rgba(94, 234, 212, 0.35);
                border-radius: 8px; padding: 6px 12px; font-weight: 600;
            }
            QPushButton:hover { background-color: #30364A; }
        """)
        self._init_ui()
        self._reload_list()
        apply_dark_dwm_frame(self)

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_dwm_frame(self)

    def _init_ui(self):
        layout = QVBoxLayout(self)
        hdr = QLabel("Say any trigger phrase (or 'Run macro <name>') to execute all steps automatically:")
        hdr.setStyleSheet("color: #5EEAD4; font-size: 12px;")
        layout.addWidget(hdr)

        body = QHBoxLayout()
        self.list_macros = QListWidget()
        self.list_macros.currentItemChanged.connect(self._on_select)
        body.addWidget(self.list_macros, 1)

        right = QVBoxLayout()
        right.addWidget(QLabel("Macro Name:"))
        self.txt_name = QLineEdit()
        self.txt_name.setPlaceholderText("e.g. study mode")
        right.addWidget(self.txt_name)

        right.addWidget(QLabel("Voice Triggers (comma-separated):"))
        self.txt_triggers = QLineEdit()
        self.txt_triggers.setPlaceholderText("start study mode, study time")
        right.addWidget(self.txt_triggers)

        right.addWidget(QLabel("Steps JSON (list of {tool, args}):"))
        self.txt_steps = QTextEdit()
        self.txt_steps.setPlainText(
            json.dumps(
                [
                    {"tool": "open_application", "args": {"app_name": "edge"}},
                    {"tool": "set_timer", "args": {"duration_seconds": 1500, "label": "Study Pomodoro"}},
                ],
                indent=2,
            )
        )
        right.addWidget(self.txt_steps, 1)
        body.addLayout(right, 2)
        layout.addLayout(body, 1)

        btn_row = QHBoxLayout()
        btn_save = QPushButton("💾 Save Macro")
        btn_del = QPushButton("🗑️ Delete")
        btn_test = QPushButton("▶ Run Now")
        btn_close = QPushButton("Close")
        btn_save.clicked.connect(self._save)
        btn_del.clicked.connect(self._delete)
        btn_test.clicked.connect(self._run_test)
        btn_close.clicked.connect(self.accept)
        for b in (btn_save, btn_del, btn_test):
            btn_row.addWidget(b)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _reload_list(self):
        from ai.macros import macro_manager
        self.list_macros.clear()
        for m in macro_manager.list_macros():
            it = QListWidgetItem(m["name"])
            it.setData(Qt.UserRole, m)
            self.list_macros.addItem(it)

    def _on_select(self, current, _prev):
        if not current:
            return
        m = current.data(Qt.UserRole)
        self.txt_name.setText(m.get("name", ""))
        self.txt_triggers.setText(", ".join(m.get("triggers", [])))
        self.txt_steps.setPlainText(json.dumps(m.get("steps", []), indent=2))

    def _save(self):
        from ai.macros import macro_manager
        name = self.txt_name.text().strip()
        triggers = [t.strip() for t in self.txt_triggers.text().split(",") if t.strip()]
        try:
            steps = json.loads(self.txt_steps.toPlainText())
            if not isinstance(steps, list):
                raise ValueError("Steps must be a JSON array.")
        except Exception as e:
            QMessageBox.warning(self, "Invalid Steps JSON", str(e))
            return
        if macro_manager.save_macro(name, triggers, steps):
            self._reload_list()

    def _delete(self):
        from ai.macros import macro_manager
        name = self.txt_name.text().strip()
        if name and macro_manager.delete_macro(name):
            self._reload_list()

    def _run_test(self):
        from ai.macros import macro_manager
        from ai.system_actions import action_dispatcher
        name = self.txt_name.text().strip()
        if name:
            ok, msg = macro_manager.run_macro_by_name(name, action_dispatcher)
            QMessageBox.information(self, "Macro Result", msg)
