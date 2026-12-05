"""
The push-to-talk shortcut as people should read it ("F8", "Right Ctrl", ...),
shared by the dashboard and the tray panel so both show the key actually set.
"""

import re

from settings.settings_manager import settings_manager


def shortcut_display_name() -> str:
    name = str(settings_manager.get("shortcut.key_name", "F8") or "F8")
    if name.startswith("Key(") or name.startswith("0x"):
        try:
            from keyboard.key_detector import get_key_name
            vk = settings_manager.get("shortcut.vk_code", 0)
            if not vk:
                m = re.search(r"0x([0-9A-Fa-f]+)", name)
                if m:
                    vk = int(m.group(1), 16)
            if vk:
                name = get_key_name(int(vk))
        except Exception:
            pass
    return name


def talk_hint(target: str = "the mic") -> str:
    """e.g. "Hold F8 or click the mic" (or "Press F8 ..." in toggle mode)."""
    mode = settings_manager.get("interaction_mode", "push_to_talk")
    action = "Hold" if mode == "push_to_talk" else "Press"
    return f"{action} {shortcut_display_name()} or click {target}"
