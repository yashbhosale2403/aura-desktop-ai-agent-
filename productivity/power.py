"""Battery awareness and low-power mode.

Low-power mode (automatic on battery, or always/never in Settings) makes AURA lighter while idle:
the keyboard backup poll slows from 12 ms to 50 ms, the dashboard stops its live graphs and
glow animations, and the offline model is unloaded after a few idle minutes.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Optional, Tuple

IDLE_UNLOAD_MINUTES = 5


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", wintypes.BYTE), ("BatteryFlag", wintypes.BYTE),
                ("BatteryLifePercent", wintypes.BYTE), ("SystemStatusFlag", wintypes.BYTE),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def power_status() -> Tuple[Optional[bool], Optional[int], bool]:
    """(on_battery, percent, battery_saver_on). None when unknown (desktop PCs)."""
    try:
        s = SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return None, None, False
        if s.BatteryFlag == 128:  # no battery
            return False, None, False
        on_battery = None if s.ACLineStatus == 255 else (s.ACLineStatus == 0)
        pct = None if s.BatteryLifePercent == 255 else int(s.BatteryLifePercent)
        return on_battery, pct, bool(s.SystemStatusFlag & 1)
    except Exception:
        return None, None, False


def low_power_wanted(mode: Optional[str] = None, status=None) -> bool:
    if mode is None:
        try:
            from settings.settings_manager import settings_manager
            mode = settings_manager.get("system.low_power_mode", "auto")
        except Exception:
            mode = "auto"
    if mode == "on":
        return True
    if mode == "off":
        return False
    on_battery, _, saver = status if status is not None else power_status()
    return bool(on_battery) or saver
