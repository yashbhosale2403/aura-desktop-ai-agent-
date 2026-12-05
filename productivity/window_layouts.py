"""Window layouts: "save this layout as coding", then "coding layout" puts every window back.

A layout is a list of windows (matched by program and, loosely, by title) with their position
and state. Saved in %APPDATA%\\AURA\\layouts.json. Windows uses ctypes only; nothing is launched
unless the layout says to open a program that isn't running.
"""
from __future__ import annotations

import ctypes
import os
import re
from ctypes import wintypes
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from productivity.jsonstore import JsonStore, config_path

SW_RESTORE, SW_MAXIMIZE, SW_MINIMIZE = 9, 3, 6
_IGNORED_PROCESSES = {"aura.exe", "python.exe", "pythonw.exe", "textinputhost.exe", "shellexperiencehost.exe",
                      "searchhost.exe", "startmenuexperiencehost.exe", "applicationframehost.exe",
                      "systemsettings.exe", "lockapp.exe"}
_IGNORED_TITLES = {"", "Program Manager", "AURA", "Windows Input Experience"}


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                ("rcNormalPosition", wintypes.RECT)]


def _process_path(hwnd: int) -> str:
    try:
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return buf.value
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        pass
    return ""


def list_windows() -> List[Dict]:
    """Visible, titled top-level windows, front to back."""
    user32 = ctypes.windll.user32
    out: List[Dict] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER: skip dialogs
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            if title in _IGNORED_TITLES:
                return True
            exe = _process_path(hwnd)
            if os.path.basename(exe).lower() in _IGNORED_PROCESSES:
                return True
            wp = WINDOWPLACEMENT()
            wp.length = ctypes.sizeof(WINDOWPLACEMENT)
            user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
            r = wp.rcNormalPosition
            state = "max" if wp.showCmd == SW_MAXIMIZE else ("min" if wp.showCmd in (2, SW_MINIMIZE) else "normal")
            out.append({"hwnd": int(hwnd), "title": title, "exe": exe,
                        "rect": [r.left, r.top, r.right, r.bottom], "state": state})
        except Exception:
            pass
        return True

    user32.EnumWindows(_cb, 0)
    return out


def _title_key(title: str) -> str:
    """The stable part of a title: 'main.py - project - Visual Studio Code' -> 'visual studio code'."""
    parts = [p.strip() for p in re.split(r"\s[-—|]\s", title) if p.strip()]
    return (parts[-1] if parts else title).lower()


class LayoutStore:
    def __init__(self, path: Optional[Path] = None):
        self._store = JsonStore(path or config_path("layouts.json"), dict)

    def names(self) -> List[str]:
        return sorted(self._store.load().keys())

    def get(self, name: str) -> Optional[List[Dict]]:
        return self._store.load().get(name.strip().lower())

    def save_current(self, name: str, windows: Optional[List[Dict]] = None) -> Tuple[bool, str]:
        key = name.strip().lower()
        if not key:
            return False, "Give the layout a name, like 'save this layout as coding'."
        wins = windows if windows is not None else list_windows()
        wins = [w for w in wins if w.get("state") != "min"][:12]
        if not wins:
            return False, "There are no open windows to save."
        data = self._store.load()
        # Live windows carry a "title"; a layout saved earlier (restored after Undo) already has "title_key"
        data[key] = [{"exe": w["exe"], "title_key": w.get("title_key") or _title_key(w.get("title", "")),
                      "rect": w["rect"], "state": w["state"]} for w in wins]
        self._store.save(data)
        return True, f"Saved the {key} layout with {len(wins)} window{'s' if len(wins) != 1 else ''}."

    def delete(self, name: str) -> bool:
        data = self._store.load()
        if data.pop(name.strip().lower(), None) is None:
            return False
        return self._store.save(data)

    def apply(self, name: str, launch_missing: bool = True) -> Tuple[bool, str]:
        layout = self.get(name)
        if not layout:
            names = self.names()
            hint = f" Saved layouts: {', '.join(names)}." if names else " Save one first: 'save this layout as coding'."
            return False, f"There's no layout called {name}.{hint}"
        current = list_windows()
        used = set()
        moved, launched = 0, 0
        user32 = ctypes.windll.user32
        for spec in layout:
            match = None
            for w in current:
                if w["hwnd"] in used or os.path.normcase(w["exe"]) != os.path.normcase(spec["exe"]):
                    continue
                if _title_key(w["title"]) == spec.get("title_key") or match is None:
                    match = w
                    if _title_key(w["title"]) == spec.get("title_key"):
                        break
            if match is None:
                if launch_missing and spec.get("exe") and os.path.exists(spec["exe"]):
                    try:
                        os.startfile(spec["exe"])
                        launched += 1
                    except Exception:
                        pass
                continue
            used.add(match["hwnd"])
            l, t, r, b = spec["rect"]
            user32.ShowWindow(match["hwnd"], SW_RESTORE)
            user32.SetWindowPos(match["hwnd"], 0, l, t, r - l, b - t, 0x0004 | 0x0010)  # NOZORDER|NOACTIVATE
            if spec.get("state") == "max":
                user32.ShowWindow(match["hwnd"], SW_MAXIMIZE)
            moved += 1
        msg = f"Arranged {moved} window{'s' if moved != 1 else ''} for {name.strip().lower()}."
        if launched:
            msg += f" Opened {launched} that weren't running; run the layout again once they've loaded."
        return moved > 0 or launched > 0, msg


_SAVE_RX = re.compile(r"^(?:please\s+)?(?:save|remember|store)\s+(?:this|the\s+current|my|current)?\s*"
                      r"(?:window\s+)?layout\s+(?:as|called|named)\s+(?:the\s+|my\s+)?(.+?)(?:\s+layout)?$")
_APPLY_RX = re.compile(r"^(?:please\s+)?(?:(?:apply|use|load|switch\s+to|restore|open|set\s+up)\s+)?"
                       r"(?:the\s+|my\s+)?(.+?)\s+(?:window\s+)?layout$")


def parse_layout_command(text: str) -> Optional[Tuple[str, str]]:
    clean = " ".join(re.sub(r"[.!?,]+", " ", (text or "").lower()).split())
    clean = re.sub(r"^(?:hey\s+)?(?:aura\s+)?(?:can you\s+)?", "", clean)
    m = _SAVE_RX.match(clean)
    if m:
        return "save", m.group(1).strip()
    m = _APPLY_RX.match(clean)
    if m and m.group(1) not in ("this", "the", "a", "my", "window", "save", "what is", "what's"):
        return "apply", m.group(1).strip()
    return None


layout_store = LayoutStore()
