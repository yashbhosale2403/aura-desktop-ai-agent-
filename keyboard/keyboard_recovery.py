"""
Keyboard Watchdog and Recovery System.
Monitors the state of the low-level keyboard hook, detects stuck keys
(such as when Windows loses key-up due to UAC or focus changes),
and provides automatic recovery after system sleep or lock screen events.
"""

import time
import ctypes
import threading
import logging
from typing import Optional
from keyboard.shortcut_manager import ShortcutManager

logger = logging.getLogger("AURA.KeyboardRecovery")


class KeyboardRecoveryWatchdog:
    """Monitors active shortcut state and recovers from lost key-up events."""

    def __init__(self, shortcut_manager: ShortcutManager, max_hold_seconds: float = 45.0):
        self.manager = shortcut_manager
        self.max_hold_seconds = max_hold_seconds
        self._running = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self):
        """Start the watchdog background thread."""
        if self._running.is_set():
            return
        self._running.set()
        self._thread = threading.Thread(target=self._watchdog_loop, name="KeyboardWatchdog", daemon=True)
        self._thread.start()
        logger.info("Keyboard recovery watchdog started.")

    def stop(self):
        """Stop watchdog thread."""
        self._running.clear()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        logger.info("Keyboard recovery watchdog stopped.")

    def _watchdog_loop(self):
        """Check periodically for stuck keys."""
        while self._running.is_set():
            time.sleep(0.5)

            # Check if key is physically held
            if self.manager._is_physically_held:
                held_duration = time.perf_counter() - self.manager._last_event_time
                
                # Check 1: Exceeded maximum safe hold duration
                if held_duration > self.max_hold_seconds:
                    logger.warning("Key held for %.1f s (exceeds safety limit). Forcing release.", held_duration)
                    self.manager.force_release()
                    continue

                # Check 2: Physical hardware key state check via GetAsyncKeyState
                vk = self.manager._shortcut.vk_code if self.manager._shortcut else 0
                if vk:
                    # If high bit is not set, key is NOT physically pressed down right now
                    is_down = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
                    if not is_down and held_duration > 1.0:
                        logger.warning("Hardware key 0x%02X is no longer physically pressed. Recovering stuck state.", vk)
                        self.manager.force_release()

    def restart_hook(self):
        """Reinitialize keyboard hook (used e.g. after sleep/wake or lock screen)."""
        logger.info("Reinitializing keyboard hook for recovery.")
        self.manager.stop()
        time.sleep(0.1)
        self.manager.start()

