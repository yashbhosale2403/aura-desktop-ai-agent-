"""
Interactive Shortcut Capture Engine for Windows.
Allows users to press any key or combination (including physical Copilot key)
and captures Virtual Key Code, Hardware Scan Code, and active modifiers.
Provides Escape-to-cancel mechanism and clean validation.
"""

import logging
from typing import Optional, Callable, Dict, Any, List
from keyboard.key_detector import get_key_name, VK_ESCAPE, VK_F23, VK_LWIN, VK_RWIN

logger = logging.getLogger("AURA.ShortcutCapture")

MODIFIER_VKS = {
    0x10, 0xA0, 0xA1,  # Shift, LShift, RShift
    0x11, 0xA2, 0xA3,  # Control, LCtrl, RCtrl
    0x12, 0xA4, 0xA5,  # Alt, LAlt, RAlt
    0x5B, 0x5C,        # LWin, RWin
}


class CapturedShortcut:
    """Represents a validated keyboard shortcut."""

    def __init__(
        self,
        key_name: str,
        vk_code: int,
        scan_code: int,
        modifiers: List[str],
        is_copilot: bool = False
    ):
        self.key_name = key_name
        self.vk_code = vk_code
        self.scan_code = scan_code
        self.modifiers = sorted(list(set(modifiers)))
        self.is_copilot = is_copilot

    @property
    def display_text(self) -> str:
        """User-friendly label (e.g. 'Copilot Key', 'Ctrl + Shift + F8', 'F8')."""
        if self.is_copilot:
            return "Copilot Key"
        parts = []
        for m in ["Ctrl", "Alt", "Shift", "Win"]:
            if m in self.modifiers:
                parts.append(m)
        parts.append(self.key_name)
        return " + ".join(parts)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key_name": self.key_name,
            "vk_code": self.vk_code,
            "scan_code": self.scan_code,
            "modifiers": self.modifiers,
            "is_copilot": self.is_copilot,
            "display_text": self.display_text,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CapturedShortcut":
        return cls(
            key_name=data.get("key_name", "F8"),
            vk_code=data.get("vk_code", 0x77),
            scan_code=data.get("scan_code", 0x42),
            modifiers=data.get("modifiers", []),
            is_copilot=data.get("is_copilot", False),
        )


class ShortcutCaptureSession:
    """
    Session object created during interactive shortcut capture in Settings.
    Translates raw hook events into a structured CapturedShortcut.
    """

    def __init__(
        self,
        on_captured: Callable[[CapturedShortcut], None],
        on_cancelled: Callable[[], None]
    ):
        self.on_captured = on_captured
        self.on_cancelled = on_cancelled
        self.active = True

    def process_key_event(
        self,
        event_type: str,
        vk_code: int,
        scan_code: int,
        mods: Dict[str, bool]
    ):
        """Analyze key event during capture mode."""
        if not self.active:
            return

        # We trigger on key-down of the primary key
        if event_type != "down":
            return

        # Check for Escape-to-cancel (only if Escape is pressed alone without modifiers)
        if vk_code == VK_ESCAPE and not any(mods.values()):
            logger.info("Shortcut capture cancelled via Escape.")
            self.active = False
            try:
                self.on_cancelled()
            except Exception as e:
                logger.error("Error dispatching cancel callback: %s", e)
            return

        # Check if the key pressed is the physical Copilot key
        # Windows Copilot keys emit VK_F23 (0x86), frequently paired with Win+Shift
        is_copilot = False
        if vk_code == VK_F23:
            is_copilot = True
            key_name = "Copilot Key"
            active_modifiers = []
        elif vk_code in MODIFIER_VKS:
            # If user pressed only a modifier key so far, we don't finish capture yet,
            # unless user specifically wants a single modifier like Right Control
            if vk_code == 0xA3:  # Right Control
                key_name = "Right Ctrl"
                active_modifiers = []
            else:
                # Still waiting for the primary key
                return
        else:
            key_name = get_key_name(vk_code, scan_code)
            active_modifiers = []
            if mods.get("ctrl"):
                active_modifiers.append("Ctrl")
            if mods.get("alt"):
                active_modifiers.append("Alt")
            if mods.get("shift"):
                active_modifiers.append("Shift")
            if mods.get("win") and vk_code not in (VK_LWIN, VK_RWIN):
                active_modifiers.append("Win")

        shortcut = CapturedShortcut(
            key_name=key_name,
            vk_code=vk_code,
            scan_code=scan_code,
            modifiers=active_modifiers,
            is_copilot=is_copilot
        )

        logger.info("Captured shortcut: %s (VK: 0x%02X, Scan: 0x%02X)", shortcut.display_text, vk_code, scan_code)
        self.active = False
        try:
            self.on_captured(shortcut)
        except Exception as e:
            logger.error("Error dispatching captured shortcut: %s", e)

