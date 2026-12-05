"""Settings › Productivity: the options for the productivity features.

Each control is bound to one setting by the Settings dialog (see `bindings()`), so it applies
the moment it changes, like the rest of Settings. Secrets (the Notion token, a Google Calendar
secret address) are typed by you and go straight to Windows Credential Manager; they are never
shown again, only whether one is saved.
"""
from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from settings.settings_manager import settings_manager
from ui.ui_kit import ToggleSwitch

GROUP_QSS = """
    QGroupBox {
        background-color: #0C0D13;
        border: 1px solid #12141C;
        border-radius: 14px;
        font-size: 12px;
        font-weight: 700;
        color: #8F96A3;
        letter-spacing: 1px;
        padding-top: 24px;
        padding-bottom: 14px;
        padding-left: 14px;
        padding-right: 14px;
    }
"""
BUTTON_QSS = """
    QPushButton {
        background-color: #1A1D27; color: #ECEEF2; font-size: 12px; font-weight: 600;
        padding: 6px 12px; border-radius: 8px; border: 1px solid rgba(94, 234, 212, 0.30);
    }
    QPushButton:hover { background-color: #2A2F3F; border-color: rgba(94, 234, 212, 0.6); }
    QPushButton:disabled { color: #7C8296; border-color: rgba(94, 234, 212, 0.12); }
"""
HINT_QSS = "color: #8F96A3; font-size: 12px; border: none; background: transparent;"
LABEL_QSS = "color: #C7CBDA; font-size: 12px; border: none; background: transparent;"

LENGTH_CHOICES = [("", "Automatic (Brief for Cloud, Normal offline)"), ("brief", "Brief"),
                  ("normal", "Normal"), ("detailed", "Detailed")]
DEST_CHOICES = [("markdown", "Markdown folder"), ("obsidian", "Obsidian vault"), ("notion", "Notion page")]
CAL_CHOICES = [("auto", "Automatic (Outlook, then Google)"), ("outlook", "Outlook desktop app"),
               ("google", "Google Calendar (secret address)")]
POWER_CHOICES = [("auto", "Automatic (on battery or battery saver)"), ("on", "Always"), ("off", "Never")]
DIGEST_CHOICES = [("", "Off")] + [(f"{h:02d}:00", f"Every day at {h if h <= 12 else h - 12} {'pm' if h >= 12 else 'am'}")
                                  for h in (17, 18, 19, 20, 21)]


def _group(title: str) -> (QGroupBox, QVBoxLayout):
    box = QGroupBox(title)
    box.setStyleSheet(GROUP_QSS)
    lay = QVBoxLayout(box)
    lay.setSpacing(10)
    return box, lay


def _hint(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setStyleSheet(HINT_QSS)
    return lbl


def _combo(choices, accessible: str) -> QComboBox:
    combo = QComboBox()
    for value, label in choices:
        combo.addItem(label, value)
    combo.setAccessibleName(accessible)
    combo.setMinimumWidth(120)
    return combo


def _row(label: str, widget: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(10)
    lbl = QLabel(label)
    lbl.setStyleSheet(LABEL_QSS)
    lbl.setMinimumWidth(110)
    row.addWidget(lbl)
    row.addWidget(widget, 1)
    return row


def _button(text: str, tip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setStyleSheet(BUTTON_QSS)
    if tip:
        btn.setToolTip(tip)
    return btn


class PathField(QWidget):
    """A folder picker: the path, Browse and Clear. `changed` fires when the folder changes."""

    changed = Signal()

    def __init__(self, placeholder: str, accessible: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setReadOnly(True)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setAccessibleName(accessible)
        self.edit.setMinimumWidth(80)
        lay.addWidget(self.edit, 1)
        self.btn_browse = _button("Browse…", f"Choose the {accessible.lower()}")
        self.btn_browse.clicked.connect(self._browse)
        lay.addWidget(self.btn_browse)
        self.btn_clear = _button("Clear", "Use the default")
        self.btn_clear.clicked.connect(lambda: self.set_value("", emit=True))
        lay.addWidget(self.btn_clear)
        self._value = ""

    def value(self) -> str:
        return self._value

    def set_value(self, value, emit: bool = False):
        self._value = str(value or "")
        self.edit.setText(self._value)
        self.edit.setToolTip(self._value)
        self.btn_clear.setEnabled(bool(self._value))
        if emit:
            self.changed.emit()

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder", self._value or "")
        if folder:
            self.set_value(folder, emit=True)


class FolderList(QWidget):
    """Extra folders searched by "find the file that mentions…" (Documents, Desktop and Downloads always are)."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet(LABEL_QSS)
        lay.addWidget(self.summary)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.btn_add = _button("Add folder…", "Search this folder too")
        self.btn_add.clicked.connect(self._add)
        self.btn_reset = _button("Remove all", "Search only Documents, Desktop and Downloads")
        self.btn_reset.clicked.connect(lambda: self.set_value([], emit=True))
        row.addWidget(self.btn_add)
        row.addWidget(self.btn_reset)
        row.addStretch()
        lay.addLayout(row)
        self._folders: List[str] = []

    def value(self) -> List[str]:
        return list(self._folders)

    def set_value(self, folders, emit: bool = False):
        self._folders = [str(f) for f in (folders or []) if f]
        if self._folders:
            self.summary.setText("Also searching: " + "; ".join(self._folders))
        else:
            self.summary.setText("Searching Documents, Desktop and Downloads.")
        self.btn_reset.setEnabled(bool(self._folders))
        if emit:
            self.changed.emit()

    def _add(self):
        folder = QFileDialog.getExistingDirectory(self, "Add a folder to search")
        if folder and folder not in self._folders:
            self.set_value(self._folders + [folder], emit=True)


class SecretField(QWidget):
    """Type a secret once; it goes to Windows Credential Manager. Only "saved" / "not saved" shows."""

    def __init__(self, placeholder: str, accessible: str, save: Callable[[str], bool],
                 is_saved: Callable[[], bool], parent=None):
        super().__init__(parent)
        self._save, self._is_saved = save, is_saved
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setAccessibleName(accessible)
        self.edit.setMinimumWidth(80)
        self.edit.returnPressed.connect(self._on_save)
        row.addWidget(self.edit, 1)
        self.btn_save = _button("Save", "Keep it in Windows Credential Manager")
        self.btn_save.clicked.connect(self._on_save)
        row.addWidget(self.btn_save)
        self.btn_remove = _button("Remove", "Delete the saved one")
        self.btn_remove.clicked.connect(self._on_remove)
        row.addWidget(self.btn_remove)
        lay.addLayout(row)
        self.status = QLabel()
        self.status.setStyleSheet(HINT_QSS)
        lay.addWidget(self.status)
        self.refresh()

    def refresh(self, note: str = ""):
        try:
            saved = bool(self._is_saved())
        except Exception:
            saved = False
        self.btn_remove.setEnabled(saved)
        self.status.setText(note or ("✓ Saved in Windows Credential Manager" if saved else "Not set"))

    def _on_save(self):
        text = self.edit.text().strip()
        if not text:
            self.refresh("Paste it in the box first.")
            return
        ok = False
        try:
            ok = bool(self._save(text))
        except Exception:
            ok = False
        self.edit.clear()
        self.refresh("" if ok else "Couldn't save that. Check it and try again.")

    def _on_remove(self):
        try:
            self._save("")
        except Exception:
            pass
        self.refresh()


def _notion_saved() -> bool:
    from productivity.notes_export import _notion_token
    return bool(_notion_token())


def _save_notion(token: str) -> bool:
    from productivity.notes_export import set_notion_token
    return set_notion_token(token)


def _google_saved() -> bool:
    from productivity.calendar_mail import google_configured
    return google_configured()


def _save_google(url: str) -> bool:
    from productivity.calendar_mail import set_google_ical_url
    return set_google_ical_url(url)


class ProductivitySettingsWidget(QWidget):
    def __init__(self, parent=None, secrets: bool = True):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setSpacing(14)
        root.setContentsMargins(14, 14, 14, 14)

        # Assistant
        box, lay = _group("ANSWERS && LISTENING")
        self.combo_length = _combo(LENGTH_CHOICES, "Answer length")
        lay.addLayout(_row("Answer length", self.combo_length))
        lay.addWidget(_hint("Say “shorter” after any answer for a quick summary, or “be more detailed”."))
        self.chk_follow_up = ToggleSwitch("Keep listening for about 5 seconds after a spoken answer (for a follow-up)")
        lay.addWidget(self.chk_follow_up)
        self.chk_app_suggestions = ToggleSwitch("Suggest actions for the app you're using (VS Code, a browser, Word…)")
        lay.addWidget(self.chk_app_suggestions)
        self.chk_confirm = ToggleSwitch("Ask before risky actions (closing windows, shutting down)")
        lay.addWidget(self.chk_confirm)
        root.addWidget(box)

        # Hotkeys
        box, lay = _group("HOTKEYS")
        self.chk_dictation = ToggleSwitch("Voice typing: Ctrl+Alt+Space (hold and speak, or tap to start and stop)")
        lay.addWidget(self.chk_dictation)
        self.chk_rewrite = ToggleSwitch("Rewrite menu: Ctrl+Alt+R on any selected text")
        lay.addWidget(self.chk_rewrite)
        self.chk_region = ToggleSwitch("Explain this: Ctrl+Alt+E, then drag over an area or click a window")
        lay.addWidget(self.chk_region)
        root.addWidget(box)

        # Clipboard and files
        box, lay = _group("CLIPBOARD && FILES")
        self.chk_clipboard = ToggleSwitch("Keep a clipboard history (text only, cleared when AURA closes)")
        lay.addWidget(self.chk_clipboard)
        lay.addWidget(_hint("Passwords copied from password managers are never kept."))
        self.search_folders = FolderList()
        lay.addWidget(self.search_folders)
        root.addWidget(box)

        # Notes
        box, lay = _group("NOTES && DAILY DIGEST")
        self.combo_dest = _combo(DEST_CHOICES, "Save notes to")
        lay.addLayout(_row("Save notes to", self.combo_dest))
        self.notes_folder = PathField("Documents\\AURA_Notes", "Notes folder")
        lay.addLayout(_row("Notes folder", self.notes_folder))
        self.obsidian_vault = PathField("Choose your vault folder", "Obsidian vault")
        lay.addLayout(_row("Obsidian vault", self.obsidian_vault))
        self.obsidian_folder = QLineEdit()
        self.obsidian_folder.setPlaceholderText("AURA")
        self.obsidian_folder.setAccessibleName("Folder inside the vault")
        lay.addLayout(_row("Vault folder", self.obsidian_folder))
        self.notion_page = QLineEdit()
        self.notion_page.setPlaceholderText("Page ID from the page's link (32 characters)")
        self.notion_page.setAccessibleName("Notion page ID")
        lay.addLayout(_row("Notion page", self.notion_page))
        self.notion_token = None
        if secrets:
            self.notion_token = SecretField("Paste your integration token", "Notion token", _save_notion, _notion_saved)
            lay.addLayout(_row("Notion token", self.notion_token))
        lay.addWidget(_hint("Notion: create an integration at notion.so/my-integrations, then share the page with it."))
        self.combo_digest = _combo(DIGEST_CHOICES, "Daily digest")
        lay.addLayout(_row("Daily digest", self.combo_digest))
        lay.addWidget(_hint("Saves a note of what you asked, finished and have coming up. Say “daily digest” any time."))
        self.combo_dest.currentIndexChanged.connect(self._sync_dest)
        root.addWidget(box)

        # Meetings
        box, lay = _group("MEETING && LECTURE NOTES")
        self.chk_meeting_cloud = ToggleSwitch("Let Cloud write the summary (sends the transcript to Gemini; "
                                              "off: written on this PC)")
        lay.addWidget(self.chk_meeting_cloud)
        self.chk_meeting_audio = ToggleSwitch("Keep the recording next to the note")
        lay.addWidget(self.chk_meeting_audio)
        lay.addWidget(_hint("Only your microphone is recorded. Tell others you're taking notes."))
        root.addWidget(box)

        # Calendar and mail
        box, lay = _group("CALENDAR && MAIL")
        self.chk_calendar = ToggleSwitch("Answer “what's next today?” and draft email replies")
        lay.addWidget(self.chk_calendar)
        self.combo_calendar = _combo(CAL_CHOICES, "Calendar")
        lay.addLayout(_row("Calendar", self.combo_calendar))
        self.google_ical = None
        if secrets:
            self.google_ical = SecretField("Secret address in iCal format (https://…)", "Google Calendar address",
                                           _save_google, _google_saved)
            lay.addLayout(_row("Google Calendar", self.google_ical))
        lay.addWidget(_hint("Outlook needs the classic desktop app. Gmail can't be read: select an email's "
                            "text and say “draft a reply”."))
        root.addWidget(box)

        # Power
        box, lay = _group("SPEED && BATTERY")
        self.combo_power = _combo(POWER_CHOICES, "Low-power mode")
        lay.addLayout(_row("Low-power mode", self.combo_power))
        lay.addWidget(_hint("Checks the hotkey less often, slows the dashboard meters and unloads an idle offline model."))
        self.chk_lazy_model = ToggleSwitch("Faster start: load the offline model after AURA opens, not during start-up")
        lay.addWidget(self.chk_lazy_model)
        root.addWidget(box)
        root.addStretch()

        self.load()

    # ------------------------------------------------------------------ values
    def load(self):
        g = settings_manager.get

        def pick(combo, value):
            for i in range(combo.count()):
                if combo.itemData(i) == value:
                    combo.setCurrentIndex(i)
                    return
        pick(self.combo_length, g("ai.answer_length", "") or "")
        self.chk_follow_up.setChecked(bool(g("assistant.follow_up_listening", True)))
        self.chk_app_suggestions.setChecked(bool(g("assistant.app_suggestions", True)))
        self.chk_confirm.setChecked(bool(g("productivity.confirm_risky", True)))
        self.chk_dictation.setChecked(bool(g("dictation.enabled", True)))
        self.chk_rewrite.setChecked(bool(g("productivity.rewrite_hotkey_enabled", True)))
        self.chk_region.setChecked(bool(g("productivity.region_hotkey_enabled", True)))
        self.chk_clipboard.setChecked(bool(g("productivity.clipboard_history", True)))
        self.search_folders.set_value(g("productivity.search_folders", []) or [])
        pick(self.combo_dest, g("productivity.notes_destination", "markdown"))
        self.notes_folder.set_value(g("productivity.notes_folder", ""))
        self.obsidian_vault.set_value(g("productivity.obsidian_vault", ""))
        self.obsidian_folder.setText(g("productivity.obsidian_folder", "AURA") or "")
        self.notion_page.setText(g("productivity.notion_page_id", "") or "")
        pick(self.combo_digest, g("productivity.daily_digest_time", "") or "")
        self.chk_meeting_cloud.setChecked(bool(g("productivity.meeting_cloud_summary", False)))
        self.chk_meeting_audio.setChecked(bool(g("productivity.keep_meeting_audio", False)))
        self.chk_calendar.setChecked(bool(g("productivity.calendar_enabled", False)))
        pick(self.combo_calendar, g("productivity.calendar_source", "auto"))
        pick(self.combo_power, g("system.low_power_mode", "auto"))
        self.chk_lazy_model.setChecked(bool(g("system.lazy_offline_model", True)))
        self._sync_dest()

    def _sync_dest(self, *_):
        dest = self.combo_dest.currentData()
        self.obsidian_vault.setEnabled(dest == "obsidian")
        self.obsidian_folder.setEnabled(dest == "obsidian")
        self.notion_page.setEnabled(dest == "notion")
        if self.notion_token is not None:
            self.notion_token.setEnabled(dest == "notion")

    def bindings(self):
        """(key, widget, read, write, signal) for the Settings dialog's instant apply."""
        def toggle(chk):
            return (chk, chk.isChecked, lambda v: chk.setChecked(bool(v)), chk.toggled)

        def combo(c, default):
            def read():
                data = c.currentData()
                return default if data is None else data

            def write(value):
                for i in range(c.count()):
                    if c.itemData(i) == (value or default):
                        c.setCurrentIndex(i)
                        return
            return (c, read, write, c.currentIndexChanged)

        def line(edit, default=""):
            return (edit, lambda: edit.text().strip() or default, lambda v: edit.setText(str(v or "")),
                    edit.editingFinished)

        def custom(w):
            return (w, w.value, w.set_value, w.changed)

        return [
            ("ai.answer_length", *combo(self.combo_length, "")),
            ("assistant.follow_up_listening", *toggle(self.chk_follow_up)),
            ("assistant.app_suggestions", *toggle(self.chk_app_suggestions)),
            ("productivity.confirm_risky", *toggle(self.chk_confirm)),
            ("dictation.enabled", *toggle(self.chk_dictation)),
            ("productivity.rewrite_hotkey_enabled", *toggle(self.chk_rewrite)),
            ("productivity.region_hotkey_enabled", *toggle(self.chk_region)),
            ("productivity.clipboard_history", *toggle(self.chk_clipboard)),
            ("productivity.search_folders", *custom(self.search_folders)),
            ("productivity.notes_destination", *combo(self.combo_dest, "markdown")),
            ("productivity.notes_folder", *custom(self.notes_folder)),
            ("productivity.obsidian_vault", *custom(self.obsidian_vault)),
            ("productivity.obsidian_folder", *line(self.obsidian_folder, "AURA")),
            ("productivity.notion_page_id", *line(self.notion_page)),
            ("productivity.daily_digest_time", *combo(self.combo_digest, "")),
            ("productivity.meeting_cloud_summary", *toggle(self.chk_meeting_cloud)),
            ("productivity.keep_meeting_audio", *toggle(self.chk_meeting_audio)),
            ("productivity.calendar_enabled", *toggle(self.chk_calendar)),
            ("productivity.calendar_source", *combo(self.combo_calendar, "auto")),
            ("system.low_power_mode", *combo(self.combo_power, "auto")),
            ("system.lazy_offline_model", *toggle(self.chk_lazy_model)),
        ]
