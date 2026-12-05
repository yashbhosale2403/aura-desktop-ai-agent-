"""
Shortcut Manager for AURA.
Matches raw keyboard hook events against configured shortcut, handles
key-down and key-up separately, enforces strict auto-repeat suppression,
and supports both Push-to-Talk and Toggle-to-Talk modes.
"""

import logging
import time
import threading
import ctypes
from typing import Callable, Optional, Dict, Any
from keyboard.key_detector import LowLevelKeyboardListener, VK_F23, get_current_modifiers
from keyboard.shortcut_capture import CapturedShortcut, ShortcutCaptureSession
from settings.settings_manager import settings_manager

logger = logging.getLogger("AURA.ShortcutManager")


class ShortcutManager:
    """Manages global shortcut detection, state tracking, and callback triggering."""

    def __init__(
        self,
        on_press_start: Optional[Callable[[], None]] = None,
        on_press_end: Optional[Callable[[], None]] = None,
        on_reset_topic: Optional[Callable[[], None]] = None,
        on_spotlight: Optional[Callable[[], None]] = None,
        listener: Optional[LowLevelKeyboardListener] = None
    ):
        self.on_press_start = on_press_start
        self.on_press_end = on_press_end
        self.on_reset_topic = on_reset_topic
        self.on_spotlight = on_spotlight
        self.listener = listener or LowLevelKeyboardListener()
        
        # Current active configured shortcut
        self._shortcut: Optional[CapturedShortcut] = None
        self._enabled = True
        self._mode = "push_to_talk"  # or "toggle_to_talk"
        
        # State tracking for auto-repeat filtering and toggle mode
        self._is_physically_held = False
        self._is_toggle_active = False
        self._last_event_time = 0.0

        # Debounce and Dual-Layer polling state
        self._debounce_window = 0.045  # 45 ms hardware switch debounce window
        self._last_down_time = 0.0
        self._last_up_time = 0.0
        self._dual_layer_enabled = True
        self._running_polling = False
        self._polling_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Capture session if user is currently configuring shortcut
        self._capture_session: Optional[ShortcutCaptureSession] = None

        # Extra global hotkeys (set by the app): voice typing, rewrite menu, explain an area
        self.on_dictation_down: Optional[Callable[[], None]] = None
        self.on_dictation_up: Optional[Callable[[], None]] = None
        self.on_rewrite: Optional[Callable[[], None]] = None
        self.on_region: Optional[Callable[[], None]] = None
        self._dictation_held = False
        self._poll_interval = 0.012  # 50 ms in low-power mode

        # Wire listener callback
        self.listener.set_callback(self._on_raw_key_event)

        # Load settings
        self.reload_from_settings()

    def reload_from_settings(self):
        """Update active configuration from settings_manager."""
        shortcut_data = settings_manager.get("shortcut", {})
        self._shortcut = CapturedShortcut.from_dict(shortcut_data)
        self._enabled = settings_manager.get("shortcut.enabled", True)
        self._mode = settings_manager.get("interaction_mode", "push_to_talk")
        self._dual_layer_enabled = settings_manager.get("shortcut.dual_layer_polling_enabled", True)
        self._debounce_window = float(settings_manager.get("shortcut.debounce_sec", 0.045))
        logger.info(
            "Shortcut loaded: %s | Enabled: %s | Mode: %s | DualLayer: %s",
            self._shortcut.display_text if self._shortcut else "None",
            self._enabled,
            self._mode,
            self._dual_layer_enabled
        )

    def save_shortcut(self, shortcut: CapturedShortcut) -> bool:
        """Save new shortcut to settings and activate immediately."""
        try:
            self._shortcut = shortcut
            settings_manager.set("shortcut.key_name", shortcut.key_name)
            settings_manager.set("shortcut.vk_code", shortcut.vk_code)
            settings_manager.set("shortcut.scan_code", shortcut.scan_code)
            settings_manager.set("shortcut.modifiers", shortcut.modifiers)
            settings_manager.set("shortcut.is_copilot", shortcut.is_copilot)
            settings_manager.save()
            logger.info("Saved and activated shortcut: %s", shortcut.display_text)
            return True
        except Exception as e:
            logger.error("Failed to save shortcut: %s", e)
            return False

    def start(self) -> bool:
        """Start listening for global keyboard shortcuts."""
        success = self.listener.start()
        if self._dual_layer_enabled and not self._running_polling:
            self._running_polling = True
            self._polling_thread = threading.Thread(
                target=self._run_dual_layer_polling,
                name="Win32DualLayerKeyPoller",
                daemon=True
            )
            self._polling_thread.start()
            logger.info("Layer 2 Win32 direct hardware key polling active.")
        return success

    def stop(self):
        """Stop listening and clean up hook and polling thread."""
        self._running_polling = False
        if self._polling_thread and self._polling_thread.is_alive():
            self._polling_thread.join(timeout=0.5)
        self._polling_thread = None
        self._is_physically_held = False
        self._is_toggle_active = False
        self.listener.stop()

    def set_dual_layer_enabled(self, enabled: bool):
        """Enable or disable Layer 2 direct Win32 polling."""
        self._dual_layer_enabled = enabled
        if enabled and not self._running_polling:
            self._running_polling = True
            self._polling_thread = threading.Thread(
                target=self._run_dual_layer_polling,
                name="Win32DualLayerKeyPoller",
                daemon=True
            )
            self._polling_thread.start()
            logger.info("Layer 2 Win32 hardware polling enabled.")
        elif not enabled and self._running_polling:
            self._running_polling = False
            logger.info("Layer 2 Win32 hardware polling disabled.")

    def start_capture(
        self,
        on_captured: Callable[[CapturedShortcut], None],
        on_cancelled: Callable[[], None]
    ):
        """Put shortcut manager into temporary capture mode for settings UI."""
        logger.info("Entering keyboard shortcut capture mode.")
        self._capture_session = ShortcutCaptureSession(
            on_captured=self._handle_capture_success(on_captured),
            on_cancelled=self._handle_capture_cancelled(on_cancelled)
        )

    def _handle_capture_success(self, callback: Callable[[CapturedShortcut], None]):
        def wrapper(shortcut: CapturedShortcut):
            self._capture_session = None
            try:
                callback(shortcut)
            except Exception as e:
                logger.error("Error in on_captured callback: %s", e)
        return wrapper

    def _handle_capture_cancelled(self, callback: Callable[[], None]):
        def wrapper():
            self._capture_session = None
            try:
                callback()
            except Exception as e:
                logger.error("Error in on_cancelled callback: %s", e)
        return wrapper

    def cancel_capture(self):
        """Cancel capture mode externally if window closes."""
        if self._capture_session:
            self._capture_session.active = False
            self._capture_session = None

    def set_enabled(self, enabled: bool):
        """Enable or disable shortcut activation."""
        self._enabled = enabled
        if not enabled and self._is_physically_held:
            self.force_release()

    def force_release(self):
        """Force reset of held state (e.g. on emergency stop or focus loss)."""
        if self._is_physically_held:
            logger.info("Forcing shortcut release.")
            self._is_physically_held = False
            if self.on_press_end:
                try:
                    self.on_press_end()
                except Exception as e:
                    logger.error("Error in on_press_end: %s", e)

    def _matches_shortcut(self, vk_code: int, scan_code: int, mods: Dict[str, bool]) -> bool:
        """Check if incoming key event matches our configured target shortcut."""
        if not self._shortcut:
            return False

        # Copilot Key Special Handling:
        # Windows Copilot keys send VK_F23 (0x86). Some models send Win+Shift+F23.
        # If user configured Copilot key, match if vk_code is VK_F23.
        if self._shortcut.is_copilot:
            return vk_code == VK_F23

        # Exact VK match
        if vk_code != self._shortcut.vk_code:
            return False

        # Modifier matching
        has_ctrl = mods.get("ctrl", False)
        has_alt = mods.get("alt", False)
        has_shift = mods.get("shift", False)
        has_win = mods.get("win", False)

        req_ctrl = "Ctrl" in self._shortcut.modifiers
        req_alt = "Alt" in self._shortcut.modifiers
        req_shift = "Shift" in self._shortcut.modifiers
        req_win = "Win" in self._shortcut.modifiers

        return (
            has_ctrl == req_ctrl and
            has_alt == req_alt and
            has_shift == req_shift and
            has_win == req_win
        )

    def _trigger_key_down(self):
        """Thread-safe key down activation with debounce protection."""
        with self._lock:
            now = time.perf_counter()
            if self._last_up_time > 0 and (now - self._last_up_time) < self._debounce_window:
                logger.debug("Debounce guard suppressed key-down micro-bounce (%.1f ms).", (now - self._last_up_time) * 1000)
                return

            if self._is_physically_held:
                return  # Already held; ignore repeat

            self._is_physically_held = True
            self._last_down_time = now
            self._last_event_time = now
            logger.debug("Shortcut KEY DOWN confirmed: %s", self._shortcut.display_text if self._shortcut else "")

            if self._mode == "toggle_to_talk":
                self._is_toggle_active = not self._is_toggle_active
                if self._is_toggle_active:
                    if self.on_press_start:
                        self.on_press_start()
                else:
                    if self.on_press_end:
                        self.on_press_end()
            else:
                if self.on_press_start:
                    self.on_press_start()

    def _trigger_key_up(self):
        """Thread-safe key up release with debounce protection."""
        with self._lock:
            now = time.perf_counter()
            if not self._is_physically_held:
                return  # Already released

            self._is_physically_held = False
            self._last_up_time = now
            self._last_event_time = now
            logger.debug("Shortcut KEY UP confirmed: %s", self._shortcut.display_text if self._shortcut else "")

            if self._mode == "push_to_talk":
                if self.on_press_end:
                    self.on_press_end()

    def _run_dual_layer_polling(self):
        """Layer 2: Direct Win32 hardware polling via GetAsyncKeyState at 12ms intervals."""
        user32 = ctypes.windll.user32
        while self._running_polling:
            time.sleep(self._poll_interval)
            if not self._enabled or not self._dual_layer_enabled or not self._shortcut or (self._capture_session and self._capture_session.active):
                continue

            vk = self._shortcut.vk_code
            if vk is None or vk <= 0:
                continue

            # Check physical hardware key state
            is_down = bool(user32.GetAsyncKeyState(vk) & 0x8000)

            # Check modifiers if shortcut requires them
            if is_down and self._shortcut.modifiers:
                mods = get_current_modifiers()
                req_ctrl = "Ctrl" in self._shortcut.modifiers
                req_alt = "Alt" in self._shortcut.modifiers
                req_shift = "Shift" in self._shortcut.modifiers
                req_win = "Win" in self._shortcut.modifiers
                if not (mods["ctrl"] == req_ctrl and mods["alt"] == req_alt and mods["shift"] == req_shift and mods["win"] == req_win):
                    is_down = False

            now = time.perf_counter()

            # Case A: Hardware says DOWN, but hook missed it
            if is_down and not self._is_physically_held:
                if (now - self._last_up_time) >= self._debounce_window:
                    logger.warning("Layer 2 Win32 Polling detected physical key-down missed by hook! Recovering state.")
                    self._trigger_key_down()

            # Case B: Hardware says UP, but hook missed key-up (stuck key recovery)
            elif not is_down and self._is_physically_held:
                if (now - self._last_down_time) >= self._debounce_window:
                    logger.warning("Layer 2 Win32 Polling detected physical key-up missed by hook! Releasing stuck key.")
                    self._trigger_key_up()

    def _on_raw_key_event(self, event_type: str, vk_code: int, scan_code: int, mods: Dict[str, bool]):
        """Internal callback invoked by LowLevelKeyboardListener for every key event."""
        # 1. Forward to capture session if active
        if self._capture_session and self._capture_session.active:
            self._capture_session.process_key_event(event_type, vk_code, scan_code, mods)
            return

        # 2. Check if shortcut is enabled
        if not self._enabled:
            return

        # Check for global New Topic / Flush hotkey (F9 / 0x78)
        if event_type == "down" and vk_code == 0x78:
            if self.on_reset_topic:
                logger.info("Global New Topic hotkey (F9) pressed.")
                self.on_reset_topic()
            return

        # Global Spotlight overlay toggle hotkey (Ctrl+Shift+Space / VK_SPACE = 0x20)
        if event_type == "down" and vk_code == 0x20 and mods.get("ctrl") and mods.get("shift") and not mods.get("alt"):
            if self.on_spotlight:
                logger.info("Global Spotlight hotkey (Ctrl+Shift+Space) pressed.")
                self.on_spotlight()
            return

        if self._handle_extra_hotkeys(event_type, vk_code, mods):
            return

        if not self._shortcut:
            return

        is_match = self._matches_shortcut(vk_code, scan_code, mods)

        # 3. Handle Key Down
        if event_type == "down":
            if is_match:
                self._trigger_key_down()

        # 4. Handle Key Up
        elif event_type == "up":
            # If the primary key was released, or if it's Copilot key
            if self._is_physically_held and (vk_code == self._shortcut.vk_code or (self._shortcut.is_copilot and vk_code == VK_F23)):
                self._trigger_key_up()

    def set_low_power(self, enabled: bool):
        """Poll the backup key check less often on battery (the hook still catches every press)."""
        self._poll_interval = 0.05 if enabled else 0.012

    @staticmethod
    def _mods_match(mods: Dict[str, bool], wanted) -> bool:
        want = {m.lower() for m in (wanted or [])}
        return all(bool(mods.get(m)) == (m in want) for m in ("ctrl", "alt", "shift", "win"))

    def _handle_extra_hotkeys(self, event_type: str, vk_code: int, mods: Dict[str, bool]) -> bool:
        """Voice typing (Ctrl+Alt+Space, hold or tap), rewrite menu (Ctrl+Alt+R), explain an area (Ctrl+Alt+E)."""
        dict_vk = int(settings_manager.get("dictation.vk_code", 0x20) or 0)
        if settings_manager.get("dictation.enabled", True) and dict_vk and vk_code == dict_vk:
            if event_type == "down" and self._mods_match(mods, settings_manager.get("dictation.modifiers", ["ctrl", "alt"])):
                if not self._dictation_held:  # ignore auto-repeat while held
                    self._dictation_held = True
                    if self.on_dictation_down:
                        self.on_dictation_down()
                return True
            if event_type == "up" and self._dictation_held:
                self._dictation_held = False
                if self.on_dictation_up:
                    self.on_dictation_up()
                return True
        if event_type != "down" or not (mods.get("ctrl") and mods.get("alt")) or mods.get("shift") or mods.get("win"):
            return False
        if vk_code == 0x52 and self.on_rewrite and settings_manager.get("productivity.rewrite_hotkey_enabled", True):
            self.on_rewrite()
            return True
        if vk_code == 0x45 and self.on_region and settings_manager.get("productivity.region_hotkey_enabled", True):
            self.on_region()
            return True
        return False
