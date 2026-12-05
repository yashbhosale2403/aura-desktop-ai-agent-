"""Polish and accessibility: first-run welcome, Windows text size, screen-reader names,
the keyboard focus outline, Windows fonts everywhere, and a greeting with no made-up name."""
import pathlib
import re
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider, QVBoxLayout, QWidget

from settings.settings_manager import settings_manager

REPO = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture
def saved_settings():
    original = {}

    def change(key, value):
        if key not in original:
            original[key] = settings_manager.get(key, None)
        settings_manager.set(key, value, auto_save=False)

    yield change
    for key, value in original.items():
        settings_manager.set(key, value, auto_save=False)


# ---------------------------------------------------------------- first-run welcome

def test_welcome_only_for_people_who_would_hit_the_missing_key_error(saved_settings):
    from ui.welcome_dialog import WELCOME_DONE_KEY, welcome_needed
    cred = MagicMock()
    cred.is_api_key_configured.return_value = False
    saved_settings(WELCOME_DONE_KEY, False)
    saved_settings("ai.engine_mode", "cloud")
    assert welcome_needed(cred) is True
    saved_settings("ai.engine_mode", "local")
    assert welcome_needed(cred) is False  # offline needs no key
    saved_settings("ai.engine_mode", "cloud")
    cred.is_api_key_configured.return_value = True
    assert welcome_needed(cred) is False
    cred.is_api_key_configured.return_value = False
    saved_settings(WELCOME_DONE_KEY, True)
    assert welcome_needed(cred) is False


def test_welcome_offline_choice_checks_the_mic_and_closes_it_again(qapp, saved_settings):
    from ui.welcome_dialog import WELCOME_DONE_KEY, WelcomeDialog
    saved_settings(WELCOME_DONE_KEY, False)
    mic = MagicMock()  # never the real microphone
    mic._running = False
    mic.start.return_value = True
    dlg = WelcomeDialog(MagicMock(), microphone=mic)
    chosen = []
    dlg.mode_chosen.connect(chosen.append)
    dlg.btn_offline.click()
    assert chosen == ["local"]
    assert dlg.pages.currentIndex() == dlg.PAGE_MIC
    mic.add_level_listener.assert_called_once()
    mic.start.assert_called_once()  # opened only for the check
    dlg._on_level(-20.0, False)
    assert "can hear you" in dlg.mic_status_lbl.text()
    dlg.done(0)
    mic.remove_level_listener.assert_called_once()
    mic.stop.assert_called_once()  # and closed again
    assert settings_manager.get(WELCOME_DONE_KEY) is True


def test_welcome_rejects_a_bad_key_and_accepts_a_good_one(qapp, saved_settings):
    from ui.welcome_dialog import WELCOME_DONE_KEY, WelcomeDialog
    saved_settings(WELCOME_DONE_KEY, False)
    cred = MagicMock()
    cred.set_api_key.return_value = False
    dlg = WelcomeDialog(cred, microphone=None)
    assert not dlg.btn_use_key.isEnabled()
    dlg.txt_key.setText("not-a-key")
    assert dlg.btn_use_key.isEnabled()
    dlg.btn_use_key.click()
    assert dlg.chosen_mode is None
    assert not dlg.key_error_lbl.isHidden()
    cred.set_api_key.return_value = True
    dlg.txt_key.setText("test-key-value")
    dlg.btn_use_key.click()
    assert dlg.chosen_mode == "cloud"
    assert dlg.txt_key.text() == ""  # the key isn't left sitting in the field
    assert "Settings" in dlg.mic_status_lbl.text()  # no mic: says where to test it later
    dlg.done(0)


# ---------------------------------------------------------------- Windows text size

def test_text_scale_override_and_limits(monkeypatch):
    from ui.text_scale import windows_text_scale
    monkeypatch.setenv("AURA_TEXT_SCALE", "1.5")
    assert windows_text_scale() == 1.5
    monkeypatch.setenv("AURA_TEXT_SCALE", "9")
    assert windows_text_scale() == 2.25
    monkeypatch.setenv("AURA_TEXT_SCALE", "0.5")
    assert windows_text_scale() == 1.0


def test_stylesheet_font_sizes_scale_and_nothing_else():
    from ui.text_scale import scale_stylesheet
    qss = "QLabel { font-size: 12px; padding: 12px; } QPushButton { font-size:13px; }"
    out = scale_stylesheet(qss, 1.5)
    assert "font-size: 18px" in out and "font-size:20px" in out
    assert "padding: 12px" in out
    assert scale_stylesheet(qss, 1.0) == qss


def test_no_text_smaller_than_12px():
    small = []
    for path in list((REPO / "ui").glob("*.py")) + [REPO / "app" / "application.py"]:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for m in re.finditer(r"font-size:\s*(\d+(?:\.\d+)?)px", line):
                if float(m.group(1)) < 12:
                    small.append(f"{path.name}:{n}: {m.group(0)}")
    assert small == []


# ---------------------------------------------------------------- fonts

def test_windows_fonts_everywhere_no_apple_stacks():
    offenders = []
    for path in list((REPO / "ui").glob("*.py")) + [REPO / "app" / "application.py"]:
        text = path.read_text(encoding="utf-8")
        for bad in ("-apple-system", "BlinkMacSystemFont", "SF Pro", "SF Mono", "Helvetica Neue", "Menlo"):
            if bad in text:
                offenders.append(f"{path.name}: {bad}")
    assert offenders == []
    from ui.theme import FONT_FAMILY_MONO, FONT_FAMILY_PRIMARY
    assert FONT_FAMILY_PRIMARY.startswith("'Segoe UI Variable")
    assert "Cascadia" in FONT_FAMILY_MONO


# ---------------------------------------------------------------- screen-reader names

@pytest.fixture
def a11y(qapp):
    from ui.a11y import install_accessibility
    return install_accessibility(qapp)


def test_install_is_idempotent(qapp, a11y):
    from ui.a11y import install_accessibility
    assert install_accessibility(qapp) is a11y


def test_icon_buttons_get_names_from_tooltips_and_symbols(qapp, a11y):
    from ui.a11y import ensure_accessible_name, name_from_tooltip
    assert name_from_tooltip("<b>Open History</b> (Ctrl+H)\nmore") == "Open History"

    tip = QPushButton("⚙")
    tip.setToolTip("Settings (Ctrl+,)")
    ensure_accessible_name(tip)
    assert tip.accessibleName() == "Settings"

    close = QPushButton("✕")
    ensure_accessible_name(close)
    assert close.accessibleName() == "Close"

    worded = QPushButton("Save key")
    ensure_accessible_name(worded)
    assert worded.accessibleName() == ""  # Qt already reads its text

    named = QPushButton("⚙")
    named.setAccessibleName("Open settings")
    named.setToolTip("Something else")
    ensure_accessible_name(named)
    assert named.accessibleName() == "Open settings"  # a name set in code wins


def test_names_follow_tooltip_changes(qapp, a11y):
    btn = QPushButton("🔊")
    btn.setToolTip("Read aloud")
    QPushButton().ensurePolished()
    btn.ensurePolished()
    assert btn.accessibleName() == "Read aloud"
    btn.setToolTip("Stop reading")
    qapp.processEvents()
    assert btn.accessibleName() == "Stop reading"


def test_unlabelled_inputs_take_the_label_beside_or_above_them(qapp, a11y):
    from ui.a11y import ensure_accessible_name
    page = QWidget()
    outer = QVBoxLayout(page)
    row = QHBoxLayout()
    row.addWidget(QLabel("Input gain:"))
    slider = QSlider(Qt.Horizontal)
    row.addWidget(slider)
    outer.addLayout(row)
    outer.addWidget(QLabel("Search history"))
    line = QLineEdit()
    outer.addWidget(line)
    only_placeholder = QLineEdit()
    only_placeholder.setPlaceholderText("Type a question")
    outer.addWidget(QPushButton("Go"))
    outer.addWidget(only_placeholder)
    for w in (slider, line, only_placeholder):
        ensure_accessible_name(w)
    assert slider.accessibleName() == "Input gain"
    assert line.accessibleName() == "Search history"
    assert only_placeholder.accessibleName() == "Type a question"


# ---------------------------------------------------------------- focus outline

def _focus(widget, reason):
    from PySide6.QtWidgets import QApplication
    QApplication.sendEvent(widget, QFocusEvent(QEvent.FocusIn, reason))


def test_focus_outline_for_keyboard_only(qapp, a11y):
    from ui.a11y import FocusRing
    win = QWidget()
    lay = QVBoxLayout(win)
    lay.setContentsMargins(20, 20, 20, 20)
    first, second = QPushButton("One"), QPushButton("Two")
    lay.addWidget(first)
    lay.addWidget(second)
    win.resize(300, 200)
    win.show()
    qapp.processEvents()
    try:
        _focus(first, Qt.TabFocusReason)
        ring = a11y.ring
        assert isinstance(ring, FocusRing) and ring.isVisible() and ring.target is first
        assert ring.geometry().contains(first.geometry())  # drawn around it

        _focus(second, Qt.BacktabFocusReason)
        assert ring.target is second

        _focus(first, Qt.MouseFocusReason)
        assert not ring.isVisible()  # the mouse doesn't get an outline

        _focus(second, Qt.TabFocusReason)
        assert ring.isVisible()
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QPointF
        press = QMouseEvent(QEvent.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt.LeftButton,
                            Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(win, press)
        assert not ring.isVisible()
    finally:
        win.hide()
        win.deleteLater()


def test_focus_outline_fits_a_control_that_fills_its_parent(qapp, a11y):
    win = QWidget()
    lay = QVBoxLayout(win)
    lay.setContentsMargins(0, 0, 0, 0)
    edit = QLineEdit()
    lay.addWidget(edit)
    win.resize(200, 30)
    win.show()
    qapp.processEvents()
    try:
        _focus(edit, Qt.TabFocusReason)
        ring = a11y.ring
        assert ring.isVisible()
        assert win.rect().contains(ring.geometry())  # on the edge, not clipped away
    finally:
        win.hide()
        win.deleteLater()


# ---------------------------------------------------------------- the dashboard mic and greeting

def test_mic_card_works_from_the_keyboard(qapp):
    from ui.main_window import ClickableHeroCard
    pressed, released = [], []
    card = ClickableHeroCard(on_press=lambda: pressed.append(1), on_release=released.append)
    assert card.focusPolicy() == Qt.StrongFocus
    assert card.accessibleName() == "Microphone"
    card.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
    assert pressed == [1] and released == [0.0]
    card.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, "", True))  # held key repeat
    assert pressed == [1]


@pytest.mark.parametrize("account, expected", [
    ("sam.k", "Sam"),
    ("Administrator", ""),
    ("user", ""),
    ("PC", ""),
    ("x1", ""),
    ("", ""),
])
def test_greeting_never_makes_up_a_name(monkeypatch, account, expected):
    import ui.main_window as mw
    monkeypatch.setenv("USERNAME", account)
    monkeypatch.delenv("USER", raising=False)
    assert mw._resolve_user_first_name() == expected
    greeting = mw._greeting_text()
    if expected:
        assert greeting.endswith(f", {expected}.")
        assert mw._greeting_options()[-1] == f"Hi, {expected}."
    else:
        assert re.fullmatch(r"Good (morning|afternoon|evening)\.", greeting)
        assert mw._greeting_options() == [greeting]
