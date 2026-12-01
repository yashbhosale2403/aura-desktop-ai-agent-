"""
Unit Tests for Interactive Shortcut Capture Engine.
"""

import pytest
from keyboard.shortcut_capture import ShortcutCaptureSession, CapturedShortcut
from keyboard.key_detector import VK_ESCAPE, VK_F23


def test_capture_single_key():
    captured = []
    cancelled = []

    session = ShortcutCaptureSession(
        on_captured=lambda sc: captured.append(sc),
        on_cancelled=lambda: cancelled.append(1)
    )

    # User presses F9 (0x78)
    mods = {"ctrl": False, "alt": False, "shift": False, "win": False}
    session.process_key_event("down", 0x78, 0x43, mods)

    assert len(captured) == 1
    assert captured[0].key_name == "F9"
    assert captured[0].vk_code == 0x78
    assert captured[0].display_text == "F9"
    assert captured[0].is_copilot is False
    assert len(cancelled) == 0


def test_capture_copilot_key():
    captured = []
    session = ShortcutCaptureSession(
        on_captured=lambda sc: captured.append(sc),
        on_cancelled=lambda: None
    )

    # Physical Copilot key event
    mods = {"ctrl": False, "alt": False, "shift": True, "win": True}
    session.process_key_event("down", VK_F23, 0x6E, mods)

    assert len(captured) == 1
    assert captured[0].is_copilot is True
    assert captured[0].display_text == "Copilot Key"


def test_escape_to_cancel():
    captured = []
    cancelled = []

    session = ShortcutCaptureSession(
        on_captured=lambda sc: captured.append(sc),
        on_cancelled=lambda: cancelled.append(1)
    )

    # User presses Escape
    mods = {"ctrl": False, "alt": False, "shift": False, "win": False}
    session.process_key_event("down", VK_ESCAPE, 0x01, mods)

    assert len(captured) == 0
    assert len(cancelled) == 1
    assert session.active is False


def test_capture_modifier_combo():
    captured = []
    session = ShortcutCaptureSession(
        on_captured=lambda sc: captured.append(sc),
        on_cancelled=lambda: None
    )

    # User presses 'K' with Ctrl and Alt active
    mods = {"ctrl": True, "alt": True, "shift": False, "win": False}
    session.process_key_event("down", ord('K'), 0x25, mods)

    assert len(captured) == 1
    assert captured[0].key_name == "K"
    assert "Ctrl" in captured[0].modifiers
    assert "Alt" in captured[0].modifiers
    assert captured[0].display_text == "Ctrl + Alt + K"


def test_keyboard_settings_widget_capture_thread_safety(qapp):
    from unittest.mock import MagicMock
    from ui.keyboard_settings import KeyboardSettingsWidget

    mock_mgr = MagicMock()
    mock_mgr._shortcut = CapturedShortcut("F8", 0x77, 0x42, [])

    widget = KeyboardSettingsWidget(mock_mgr)
    assert widget._is_capturing is False

    # Start capture
    widget._toggle_capture()
    assert widget._is_capturing is True
    assert widget.btn_detect.text() == "Listening..."
    mock_mgr.start_capture.assert_called_once()

    # Retrieve the capture callback that was passed
    args, kwargs = mock_mgr.start_capture.call_args
    on_captured = kwargs.get("on_captured")

    # Simulate key captured from background hook thread
    new_sc = CapturedShortcut("F10", 0x79, 0x44, ["Ctrl"])
    on_captured(new_sc)
    qapp.processEvents()

    assert widget._is_capturing is False
    assert widget.btn_detect.text() == "Start Detection"
    assert widget._pending_shortcut == new_sc
    assert widget.key_label.text() == "Ctrl + F10"
    assert widget.btn_save.isEnabled() is True

