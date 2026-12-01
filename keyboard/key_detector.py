"""
Windows Low-Level Keyboard Hook (WH_KEYBOARD_LL) Detector.
Uses Win32 SetWindowsHookExW in a dedicated thread with a standard message pump.
Accurately differentiates WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP,
captures scan codes, virtual-key codes, and modifier states.
"""

import ctypes
from ctypes import wintypes
import threading
import logging
from typing import Callable, Optional, Dict

logger = logging.getLogger("AURA.Keyboard")

# Win32 Constants
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012

# Common Virtual Key Codes
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LMENU = 0xA4   # Left Alt
VK_RMENU = 0xA5   # Right Alt
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_ESCAPE = 0x1B
VK_F23 = 0x86     # Physical Copilot key primary VK code on Windows 11 Copilot PCs

# Human-readable key names mapping
VK_NAMES: Dict[int, str] = {
    0x08: "Backspace",
    0x09: "Tab",
    0x0D: "Enter",
    0x13: "Pause",
    0x14: "CapsLock",
    0x1B: "Escape",
    0x20: "Space",
    0x21: "PageUp",
    0x22: "PageDown",
    0x23: "End",
    0x24: "Home",
    0x25: "Left",
    0x26: "Up",
    0x27: "Right",
    0x28: "Down",
    0x2C: "PrintScreen",
    0x2D: "Insert",
    0x2E: "Delete",
    0x5B: "Left Win",
    0x5C: "Right Win",
    0x5D: "Apps",
    0x70: "F1", 0x71: "F2", 0x72: "F3", 0x73: "F4",
    0x74: "F5", 0x75: "F6", 0x76: "F7", 0x77: "F8",
    0x78: "F9", 0x79: "F10", 0x7A: "F11", 0x7B: "F12",
    0x7C: "F13", 0x7D: "F14", 0x7E: "F15", 0x7F: "F16",
    0x80: "F17", 0x81: "F18", 0x82: "F19", 0x83: "F20",
    0x84: "F21", 0x85: "F22", 0x86: "Copilot Key (F23)",
    0x87: "F24",
    0x90: "NumLock",
    0x91: "ScrollLock",
    0xA0: "Left Shift", 0xA1: "Right Shift",
    0xA2: "Left Ctrl", 0xA3: "Right Ctrl",
    0xA4: "Left Alt", 0xA5: "Right Alt",
    0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/",
    0xC0: "`", 0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'",
}

# Add standard letters and numbers
for c in range(ord('0'), ord('9') + 1):
    VK_NAMES[c] = chr(c)
for c in range(ord('A'), ord('Z') + 1):
    VK_NAMES[c] = chr(c)

# Add Numpad
for c in range(0x60, 0x6A):
    VK_NAMES[c] = f"Num {c - 0x60}"
VK_NAMES.update({
    0x6A: "Num *",
    0x6B: "Num +",
    0x6C: "Num Enter",
    0x6D: "Num -",
    0x6E: "Num .",
    0x6F: "Num /",
    0xAD: "Volume Mute",
    0xAE: "Volume Down",
    0xAF: "Volume Up",
    0xB0: "Media Next",
    0xB1: "Media Prev",
    0xB2: "Media Stop",
    0xB3: "Media Play/Pause",
})


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else wintypes.DWORD),
    ]


# Callback type for low-level hook
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, ctypes.c_int, wintypes.WPARAM, ctypes.POINTER(KBDLLHOOKSTRUCT))


def get_key_name(vk_code: int, scan_code: int = 0) -> str:
    """Return friendly name for a virtual key code."""
    if vk_code in VK_NAMES:
        return VK_NAMES[vk_code]
    return f"Key(0x{vk_code:02X})"


def get_current_modifiers() -> Dict[str, bool]:
    """Check current physical state of modifier keys using GetAsyncKeyState."""
    user32 = ctypes.windll.user32
    return {
        "ctrl": bool(user32.GetAsyncKeyState(0x11) & 0x8000),  # VK_CONTROL
        "alt": bool(user32.GetAsyncKeyState(0x12) & 0x8000),   # VK_MENU
        "shift": bool(user32.GetAsyncKeyState(0x10) & 0x8000), # VK_SHIFT
        "win": bool((user32.GetAsyncKeyState(VK_LWIN) & 0x8000) or (user32.GetAsyncKeyState(VK_RWIN) & 0x8000)),
    }


class LowLevelKeyboardListener:
    """
    Manages a Windows WH_KEYBOARD_LL hook in a dedicated background thread.
    Dispatches raw key events safely to listeners.
    """

    def __init__(self):
        self._hook_handle = None
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._callback: Optional[Callable[[str, int, int, Dict[str, bool]], None]] = None
        self._hook_proc_ref = None  # Prevent garbage collection of ctypes callback
        self._running = threading.Event()
        self._ready_event = threading.Event()

    def set_callback(self, callback: Callable[[str, int, int, Dict[str, bool]], None]):
        """
        Set receiver for key events.
        Signature: callback(event_type: "down" | "up", vk_code: int, scan_code: int, modifiers: dict)
        """
        self._callback = callback

    def start(self) -> bool:
        """Start the keyboard hook in a background thread."""
        if self._running.is_set():
            logger.debug("Keyboard listener already running.")
            return True

        self._running.set()
        self._ready_event.clear()
        self._thread = threading.Thread(target=self._run_hook_loop, name="KeyboardHookThread", daemon=True)
        self._thread.start()

        # Wait up to 3 seconds for message pump and hook to be established
        if not self._ready_event.wait(timeout=3.0):
            logger.error("Failed to start keyboard hook thread within timeout.")
            self.stop()
            return False

        logger.info("Keyboard listener started successfully.")
        return True

    def stop(self):
        """Stop the hook and terminate the message loop thread."""
        self._running.clear()
        if self._thread_id:
            # Post WM_QUIT to break GetMessage loop
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._thread_id = None
        logger.info("Keyboard listener stopped.")

    def _run_hook_loop(self):
        """Worker thread executing the Windows message loop."""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()

        def _hook_procedure(nCode, wParam, lParam):
            if nCode >= 0 and self._callback:
                try:
                    event_type = None
                    if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        event_type = "down"
                    elif wParam in (WM_KEYUP, WM_SYSKEYUP):
                        event_type = "up"

                    if event_type:
                        kbd = lParam.contents
                        vk = kbd.vkCode
                        sc = kbd.scanCode
                        mods = get_current_modifiers()
                        self._callback(event_type, vk, sc, mods)
                except Exception as e:
                    logger.debug("Error in keyboard hook procedure: %s", e)

            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        # Retain reference to prevent ctypes callback GC
        self._hook_proc_ref = HOOKPROC(_hook_procedure)

        # Install WH_KEYBOARD_LL hook (hMod=None for thread-less global low-level hook)
        self._hook_handle = user32.SetWindowsHookExW(
            WH_KEYBOARD_LL,
            self._hook_proc_ref,
            None,
            0
        )

        if not self._hook_handle:
            err = kernel32.GetLastError()
            logger.error("SetWindowsHookExW failed with error code: %d", err)
            self._ready_event.set()
            return

        self._ready_event.set()

        # Standard Win32 Message Pump
        msg = wintypes.MSG()
        while self._running.is_set():
            bRet = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if bRet <= 0:  # WM_QUIT or error
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        # Cleanup hook on loop exit
        if self._hook_handle:
            user32.UnhookWindowsHookEx(self._hook_handle)
            self._hook_handle = None
            logger.debug("UnhookWindowsHookEx called cleanly.")
