"""
Unit and Integration Tests for Keyboard and Copilot Key Detection.
"""

import pytest
import time
from keyboard.key_detector import get_key_name, VK_F23, VK_LWIN, VK_RWIN
from keyboard.shortcut_capture import CapturedShortcut
from keyboard.shortcut_manager import ShortcutManager
from keyboard.keyboard_recovery import KeyboardRecoveryWatchdog


class MockListener:
    """Mock keyboard listener for controlled event injection."""
    def __init__(self):
        self.callback = None
        self.started = False
        self.stopped = False

    def set_callback(self, cb):
        self.callback = cb

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True

    def inject_event(self, event_type: str, vk: int, sc: int, mods: dict):
        if self.callback:
            self.callback(event_type, vk, sc, mods)


def test_key_name_resolution():
    assert get_key_name(0x70) == "F1"
    assert get_key_name(0x77) == "F8"
    assert get_key_name(0x86) == "Copilot Key (F23)"
    assert get_key_name(0x1B) == "Escape"
    assert get_key_name(0xA3) == "Right Ctrl"


def test_copilot_key_detection():
    listener = MockListener()
    pressed = []
    released = []

    manager = ShortcutManager(
        on_press_start=lambda: pressed.append(time.time()),
        on_press_end=lambda: released.append(time.time()),
        listener=listener
    )
    # Configure for Copilot Key (VK_F23)
    copilot_sc = CapturedShortcut("Copilot Key", 0x86, 0x00, [], is_copilot=True)
    manager._shortcut = copilot_sc

    # Simulate Copilot Key Down (often sent as Win+Shift+F23 on Windows Copilot+ PCs)
    mods_with_win_shift = {"ctrl": False, "alt": False, "shift": True, "win": True}
    listener.inject_event("down", VK_F23, 0x6E, mods_with_win_shift)

    assert len(pressed) == 1, "Should detect Copilot key down"

    # Simulate Copilot Key Up
    listener.inject_event("up", VK_F23, 0x6E, mods_with_win_shift)
    assert len(released) == 1, "Should detect Copilot key up"


def test_autorepeat_suppression():
    """Ensure holding the key down generates only ONE press start, filtering repeated WM_KEYDOWN."""
    listener = MockListener()
    pressed = []
    released = []

    manager = ShortcutManager(
        on_press_start=lambda: pressed.append(1),
        on_press_end=lambda: released.append(1),
        listener=listener
    )
    manager._shortcut = CapturedShortcut("F8", 0x77, 0x42, [])

    mods = {"ctrl": False, "alt": False, "shift": False, "win": False}

    # Simulate initial key down
    listener.inject_event("down", 0x77, 0x42, mods)
    assert len(pressed) == 1

    # Simulate 5 auto-repeated key-down events from Windows while key is held
    for _ in range(5):
        listener.inject_event("down", 0x77, 0x42, mods)

    # Must STILL be only 1 press event!
    assert len(pressed) == 1, "Autorepeat should be suppressed"

    # Key up
    listener.inject_event("up", 0x77, 0x42, mods)
    assert len(released) == 1


def test_modifier_combination_matching():
    """Test shortcut with Ctrl + Shift + F8."""
    listener = MockListener()
    pressed = []
    manager = ShortcutManager(
        on_press_start=lambda: pressed.append(1),
        listener=listener
    )
    manager._shortcut = CapturedShortcut("F8", 0x77, 0x42, ["Ctrl", "Shift"])

    # Wrong modifiers: Alt + F8
    listener.inject_event("down", 0x77, 0x42, {"ctrl": False, "alt": True, "shift": False, "win": False})
    assert len(pressed) == 0

    # Correct modifiers: Ctrl + Shift + F8
    listener.inject_event("down", 0x77, 0x42, {"ctrl": True, "alt": False, "shift": True, "win": False})
    assert len(pressed) == 1


def test_force_release_and_watchdog():
    listener = MockListener()
    released = []
    manager = ShortcutManager(
        on_press_end=lambda: released.append(1),
        listener=listener
    )
    manager._shortcut = CapturedShortcut("F8", 0x77, 0x42, [])
    manager._is_physically_held = True

    manager.force_release()
    assert manager._is_physically_held is False
    assert len(released) == 1

