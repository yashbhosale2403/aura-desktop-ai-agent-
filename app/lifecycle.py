"""
Application Lifecycle and Windows Integration.
Manages:
- Per-user Windows automatic startup (HKCU Run key & Task Scheduler)
- Power management (Sleep/Wake recovery)
- Device reconnection and background restoration
"""

import os
import sys
import winreg
import logging
import ctypes
from typing import Optional, Callable
from pathlib import Path

logger = logging.getLogger("AURA.Lifecycle")

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REG_NAME = "AURA"
LEGACY_REG_NAME = "GeminiPushToTalk"


class WindowsStartupManager:
    """Manages automatic startup on Windows user logon without admin rights."""

    @staticmethod
    def get_executable_path(start_minimized: bool = True) -> str:
        """Return the running executable or python script path with optional --startup flag."""
        arg = " --startup" if start_minimized else ""
        if getattr(sys, "frozen", False):
            # Running as compiled PyInstaller executable
            return f'"{sys.executable}"{arg}'
        else:
            # Check if installed executable exists in user's program folder
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                installed_exe = Path(appdata) / "Programs" / "AURA" / "AURA.exe"
                if installed_exe.exists():
                    return f'"{installed_exe}"{arg}'
            script_path = Path(__file__).resolve().parent.parent / "main.py"
            return f'"{sys.executable}" "{script_path}"{arg}'

    @classmethod
    def is_startup_enabled(cls) -> bool:
        """Check if HKCU Run entry exists."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, APP_REG_NAME)
                return bool(val)
        except FileNotFoundError:
            return False
        except Exception as e:
            logger.debug("Error checking startup registry key: %s", e)
            return False

    @classmethod
    def enable_startup(cls, start_minimized: bool = True) -> bool:
        """Register application in HKCU Run key for current user."""
        exe_path = cls.get_executable_path(start_minimized=start_minimized)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, exe_path)
                try:
                    winreg.DeleteValue(key, LEGACY_REG_NAME)
                except FileNotFoundError:
                    pass
            logger.info("Enabled startup with Windows: %s", exe_path)
            return True
        except Exception as e:
            logger.error("Failed to enable startup with Windows: %s", e)
            return False

    @classmethod
    def disable_startup(cls) -> bool:
        """Remove application from HKCU Run key."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
                try:
                    winreg.DeleteValue(key, APP_REG_NAME)
                except FileNotFoundError:
                    pass
                try:
                    winreg.DeleteValue(key, LEGACY_REG_NAME)
                except FileNotFoundError:
                    pass
            logger.info("Disabled startup with Windows.")
            return True
        except FileNotFoundError:
            return True
        except Exception as e:
            logger.error("Failed to disable startup with Windows: %s", e)
            return False

    @classmethod
    def set_startup_enabled(cls, enabled: bool, start_minimized: bool = True) -> bool:
        """Enable or disable startup with Windows."""
        if enabled:
            return cls.enable_startup(start_minimized=start_minimized)
        else:
            return cls.disable_startup()


class PowerNotificationListener:
    """Listens for Windows Sleep / Wake events to reinitialize hardware hooks."""

    def __init__(
        self,
        on_sleep: Optional[Callable[[], None]] = None,
        on_wake: Optional[Callable[[], None]] = None
    ):
        self.on_sleep = on_sleep
        self.on_wake = on_wake

    def handle_power_broadcast(self, event_type: int):
        """
        Process WM_POWERBROADCAST messages.
        PBT_APMSUSPEND = 0x0004
        PBT_APMRESUMEAUTOMATIC = 0x0012
        PBT_APMRESUMESUSPEND = 0x0007
        """
        if event_type == 0x0004:
            logger.info("System entering Sleep/Suspend.")
            if self.on_sleep:
                try:
                    self.on_sleep()
                except Exception as e:
                    logger.error("Error in on_sleep handler: %s", e)
        elif event_type in (0x0012, 0x0007):
            logger.info("System resumed from Sleep. Initiating recovery.")
            if self.on_wake:
                try:
                    self.on_wake()
                except Exception as e:
                    logger.error("Error in on_wake handler: %s", e)

