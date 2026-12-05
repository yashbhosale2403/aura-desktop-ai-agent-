"""Undo for actions, and a yes/cancel check before risky ones.

UndoJournal keeps the last few actions that can be taken back ("undo", "undo that"):
theme switch, volume steps, minimise all, window maximise/minimise/snap, a paste or rewrite
(Ctrl+Z in that window), a saved note, a to-do or reminder, a window layout.

ConfirmationGate holds a risky action (closing a window, by default) until the user says
"yes" or presses Yes, or cancels. It expires after CONFIRM_TIMEOUT seconds.
"""
from __future__ import annotations

import ctypes
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

CONFIRM_TIMEOUT = 30.0
UNDO_KEEP = 10
UNDO_MAX_AGE = 15 * 60  # older actions can't be undone ("undo" an hour later would surprise)


@dataclass
class UndoEntry:
    label: str
    undo: Callable[[], Tuple[bool, str]]
    at: float = field(default_factory=time.time)


class UndoJournal:
    def __init__(self):
        self._entries: List[UndoEntry] = []
        self._lock = threading.Lock()
        self._listeners: List[Callable[[], None]] = []

    def add_listener(self, cb):
        if cb not in self._listeners:
            self._listeners.append(cb)

    def _changed(self):
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:
                pass

    def record(self, label: str, undo: Callable[[], Tuple[bool, str]]):
        with self._lock:
            self._entries.append(UndoEntry(label, undo))
            del self._entries[:-UNDO_KEEP]
        self._changed()

    def peek(self) -> Optional[UndoEntry]:
        with self._lock:
            while self._entries and time.time() - self._entries[-1].at > UNDO_MAX_AGE:
                self._entries.pop()
            return self._entries[-1] if self._entries else None

    def can_undo(self) -> bool:
        return self.peek() is not None

    def undo_last(self) -> Tuple[bool, str]:
        entry = self.peek()
        if entry is None:
            return False, "There's nothing I can undo right now."
        with self._lock:
            if self._entries and self._entries[-1] is entry:
                self._entries.pop()
        self._changed()
        try:
            ok, msg = entry.undo()
        except Exception as e:
            ok, msg = False, f"I couldn't undo {entry.label}: {e}"
        return ok, msg or (f"Undid {entry.label}." if ok else f"I couldn't undo {entry.label}.")

    def clear(self):
        with self._lock:
            self._entries.clear()
        self._changed()

    # ------------------------------------------------------------------ helpers for system actions
    def before_system_action(self, act: str, value=None) -> Dict:
        """Remember what's needed to undo `act` before it runs."""
        state: Dict = {}
        if act in ("dark_mode", "light_mode"):
            state["light"] = _apps_use_light_theme()
        elif act in ("maximize_window", "minimize_window", "snap_left", "snap_right"):
            try:
                from ai.system_actions import SystemActionDispatcher as D
                hwnd, title, _ = D._find_target_window(focus="active")
                if hwnd:
                    state["hwnd"], state["title"], state["rect"] = hwnd, title, _window_rect(hwnd)
            except Exception:
                pass
        return state

    def after_system_action(self, act: str, value, state: Dict):
        from ai.system_actions import SystemActionDispatcher as D
        if act in ("dark_mode", "light_mode") and state.get("light") is not None:
            back = "light_mode" if state["light"] else "dark_mode"
            if (back == "light_mode") != (act == "light_mode"):
                self.record("the theme change", lambda: D._system_control_impl(back))
        elif act in ("volume_up", "volume_down"):
            other = "volume_down" if act == "volume_up" else "volume_up"
            self.record("the volume change", lambda: D._system_control_impl(other))
        elif act == "mute":
            self.record("mute", lambda: D._system_control_impl("mute"))
        elif act in ("minimize_all", "show_desktop"):
            self.record("minimise all", _restore_minimized_windows)
        elif state.get("hwnd") and act in ("maximize_window", "minimize_window", "snap_left", "snap_right"):
            hwnd, rect, title = state["hwnd"], state.get("rect"), state.get("title", "the window")
            self.record(f"the change to {title}", lambda: _restore_window(hwnd, rect, title))


def _apps_use_light_theme() -> Optional[bool]:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key, "AppsUseLightTheme")[0])
    except Exception:
        return None


def _window_rect(hwnd: int):
    try:
        from ctypes import wintypes
        r = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
        return [r.left, r.top, r.right, r.bottom]
    except Exception:
        return None


def _restore_window(hwnd: int, rect, title: str) -> Tuple[bool, str]:
    u = ctypes.windll.user32
    if not u.IsWindow(hwnd):
        return False, f"{title} is no longer open."
    u.ShowWindow(hwnd, 9)  # SW_RESTORE
    if rect:
        l, t, r, b = rect
        u.SetWindowPos(hwnd, 0, l, t, r - l, b - t, 0x0004 | 0x0010)
    return True, f"Put {title} back."


def _restore_minimized_windows() -> Tuple[bool, str]:
    u = ctypes.windll.user32
    for vk, up in ((0x5B, 0), (0x10, 0), (0x4D, 0), (0x4D, 2), (0x10, 2), (0x5B, 2)):  # Win+Shift+M
        u.keybd_event(vk, 0, up, 0)
    return True, "Brought your windows back."


def undo_paste(hwnd: Optional[int], label: str = "the paste") -> Tuple[bool, str]:
    """Ctrl+Z in the window that was pasted into."""
    from ai.system_actions import SystemActionDispatcher as D
    try:
        if hwnd and ctypes.windll.user32.IsWindow(hwnd):
            ctypes.windll.user32.SetForegroundWindow(hwnd)
            time.sleep(0.08)
        D._send_ctrl_combo(0x5A)  # 'Z'
        return True, f"Undid {label}."
    except Exception as e:
        return False, f"I couldn't undo {label}: {e}"


# ---------------------------------------------------------------------- confirmation
RISKY_ACTIONS = {
    "close_window": "Close “{title}”? Anything unsaved there may be lost.",
    "lock": "Lock the PC now?",
}
DEFAULT_CONFIRM = ("close_window",)


@dataclass
class PendingAction:
    key: str
    question: str
    run: Callable[[], Tuple[bool, str]]
    at: float = field(default_factory=time.time)


class ConfirmationGate:
    def __init__(self):
        self._pending: Optional[PendingAction] = None
        self._lock = threading.Lock()
        self._listeners: List[Callable[[Optional[PendingAction]], None]] = []

    def add_listener(self, cb):
        if cb not in self._listeners:
            self._listeners.append(cb)

    def _notify(self):
        p = self.pending()
        for cb in list(self._listeners):
            try:
                cb(p)
            except Exception:
                pass

    @staticmethod
    def needs_confirmation(act: str) -> bool:
        try:
            from settings.settings_manager import settings_manager
            if not settings_manager.get("productivity.confirm_risky", True):
                return False
            wanted = settings_manager.get("productivity.confirm_actions", list(DEFAULT_CONFIRM)) or []
        except Exception:
            wanted = list(DEFAULT_CONFIRM)
        return act in wanted and act in RISKY_ACTIONS

    def ask(self, key: str, question: str, run: Callable[[], Tuple[bool, str]]) -> str:
        with self._lock:
            self._pending = PendingAction(key, question, run)
        self._notify()
        return f"{question} Say yes to go ahead, or cancel."

    def pending(self) -> Optional[PendingAction]:
        with self._lock:
            if self._pending and time.time() - self._pending.at > CONFIRM_TIMEOUT:
                self._pending = None
            return self._pending

    def is_pending(self, key: str) -> bool:
        p = self.pending()
        return bool(p and p.key == key)

    def confirm(self) -> Tuple[bool, str]:
        p = self.pending()
        with self._lock:
            self._pending = None
        self._notify()
        if p is None:
            return False, "There's nothing waiting for a yes."
        try:
            return p.run()
        except Exception as e:
            return False, str(e)

    def cancel(self) -> Tuple[bool, str]:
        had = self.pending() is not None
        with self._lock:
            self._pending = None
        self._notify()
        return had, ("Okay, I won't." if had else "There's nothing to cancel.")


_YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "do it", "go ahead", "confirm", "yes please",
        "yes do it", "please do", "absolutely", "of course", "haan", "ha", "go on"}
_NO = {"no", "nope", "cancel", "don't", "dont", "stop", "never mind", "nevermind", "no thanks", "nahi",
       "cancel that", "don't do it", "leave it"}
_UNDO = {"undo", "undo that", "undo it", "take that back", "revert that", "revert", "undo the last thing",
         "undo last action", "put it back", "reverse that"}


def classify_reply(text: str) -> Optional[str]:
    """'yes' / 'no' / 'undo' for short replies, else None."""
    import re
    clean = " ".join(re.sub(r"[^\w\s']+", " ", (text or "").lower()).split())
    clean = re.sub(r"^(?:hey\s+)?aura\s+", "", clean)
    clean = re.sub(r"\s+(?:please|aura)$", "", clean)
    if clean in _UNDO:
        return "undo"
    if clean in _YES:
        return "yes"
    if clean in _NO:
        return "no"
    return None


undo_journal = UndoJournal()
confirmation_gate = ConfirmationGate()
