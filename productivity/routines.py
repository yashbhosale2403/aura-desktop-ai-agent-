"""Routines: macros that can also run on a schedule or at sign-in, plus suggestions from habits.

A routine is a macro from ai/macros.py (name, trigger phrases, steps). This module adds:
- when it runs by itself: daily at a time on chosen weekdays, or when AURA starts;
- a small habit log of actions run by voice (app opened, folder opened, setting changed), and
  suggestions like "You open VS Code around 9 am most weekdays. Make it a routine?".
Both live in %APPDATA%\\AURA\\routines.json; nothing leaves the PC.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from productivity.jsonstore import JsonStore, config_path

# Steps the routine editor offers, with the argument each one takes.
STEP_TOOLS: Dict[str, Dict[str, str]] = {
    "open_application": {"label": "Open an app", "arg": "app_name", "hint": "chrome, vscode, notepad, spotify..."},
    "open_folder": {"label": "Open a folder", "arg": "folder_name", "hint": "downloads, documents, desktop..."},
    "open_url_or_search": {"label": "Open a website or search", "arg": "query", "hint": "youtube.com or 'news today'"},
    "system_control": {"label": "Change a PC setting", "arg": "action",
                       "hint": "volume_up, mute, brightness, dark_mode, minimize_all, lock, screenshot"},
    "set_timer": {"label": "Start a timer", "arg": "duration_seconds", "hint": "seconds, e.g. 1500"},
    "apply_layout": {"label": "Arrange windows", "arg": "name", "hint": "a saved window layout"},
    "say": {"label": "Say something", "arg": "text", "hint": "e.g. Good morning! Here's your day."},
    "daily_digest": {"label": "Read my day (calendar, reminders, to-dos)", "arg": "", "hint": ""},
    "run_macro": {"label": "Run another routine", "arg": "name", "hint": "routine name"},
}
SYSTEM_ACTIONS = ("volume_up", "volume_down", "mute", "unmute", "brightness", "dark_mode", "light_mode",
                  "minimize_all", "screenshot", "lock", "wifi_settings", "bluetooth_settings")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# Habit suggestions: the same action, at about the same hour, on this many different days
HABIT_MIN_DAYS = 3
HABIT_WINDOW_DAYS = 14
HABIT_LOGGED_TOOLS = ("open_application", "open_folder", "open_url_or_search", "system_control", "apply_layout")


def _default():
    return {"schedules": {}, "last_run": {}, "habits": [], "dismissed": []}


class RoutineStore:
    def __init__(self, path: Optional[Path] = None):
        self._store = JsonStore(path or config_path("routines.json"), _default)
        self._lock = threading.RLock()

    def _data(self) -> Dict:
        data = self._store.load()
        if not isinstance(data, dict):
            data = _default()
        for k, v in _default().items():
            data.setdefault(k, v)
        return data

    # ------------------------------------------------------------------ schedules
    def get_schedule(self, name: str) -> Dict:
        return dict(self._data()["schedules"].get(name.strip().lower(), {"type": "off"}))

    def set_schedule(self, name: str, kind: str = "off", at: str = "09:00", days: Optional[List[int]] = None) -> bool:
        key = name.strip().lower()
        if kind not in ("off", "daily", "startup"):
            raise ValueError(kind)
        with self._lock:
            data = self._data()
            if kind == "off":
                data["schedules"].pop(key, None)
            else:
                hh, mm = _parse_hhmm(at)
                data["schedules"][key] = {"type": kind, "time": f"{hh:02d}:{mm:02d}",
                                          "days": sorted(set(days if days is not None else range(7)))}
            return self._store.save(data)

    def rename(self, old: str, new: str):
        with self._lock:
            data = self._data()
            o, n = old.strip().lower(), new.strip().lower()
            if o in data["schedules"]:
                data["schedules"][n] = data["schedules"].pop(o)
                self._store.save(data)

    def forget(self, name: str):
        self.set_schedule(name, "off")

    def startup_routines(self) -> List[str]:
        return [n for n, s in self._data()["schedules"].items() if s.get("type") == "startup"]

    def due(self, now: Optional[datetime] = None) -> List[str]:
        """Daily routines whose time has come today and that haven't run yet today.

        A routine up to 30 minutes late (PC asleep, AURA starting) still runs; later than that waits a day.
        """
        now = now or datetime.now()
        out = []
        with self._lock:
            data = self._data()
            for name, sched in data["schedules"].items():
                if sched.get("type") != "daily" or now.weekday() not in sched.get("days", range(7)):
                    continue
                hh, mm = _parse_hhmm(sched.get("time", "09:00"))
                at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
                last = data["last_run"].get(name, "")
                if at <= now <= at + timedelta(minutes=30) and not last.startswith(now.date().isoformat()):
                    out.append(name)
                    data["last_run"][name] = now.isoformat(timespec="seconds")
            if out:
                self._store.save(data)
        return out

    def describe(self, name: str) -> str:
        s = self.get_schedule(name)
        if s.get("type") == "startup":
            return "When AURA starts"
        if s.get("type") == "daily":
            days = s.get("days", list(range(7)))
            when = "Every day" if len(days) == 7 else ("Weekdays" if days == [0, 1, 2, 3, 4] else
                                                       ", ".join(WEEKDAYS[d] for d in days))
            hh, mm = _parse_hhmm(s.get("time", "09:00"))
            return f"{when} at {datetime(2000, 1, 1, hh, mm).strftime('%I:%M %p').lstrip('0')}"
        return "Only when you ask"

    # ------------------------------------------------------------------ habits
    def log_action(self, tool: str, args: Dict, when: Optional[datetime] = None):
        if tool not in HABIT_LOGGED_TOOLS:
            return
        when = when or datetime.now()
        entry = {"tool": tool, "args": {k: str(v) for k, v in (args or {}).items()},
                 "ts": when.isoformat(timespec="seconds")}
        with self._lock:
            data = self._data()
            cutoff = (when - timedelta(days=HABIT_WINDOW_DAYS)).isoformat()
            data["habits"] = [h for h in data["habits"] if h.get("ts", "") >= cutoff][-500:]
            data["habits"].append(entry)
            self._store.save(data)

    def suggestions(self, existing_steps: Optional[List[List[Dict]]] = None,
                    now: Optional[datetime] = None) -> List[Dict]:
        """Actions done at about the same hour on several days, not yet a routine or dismissed."""
        now = now or datetime.now()
        data = self._data()
        covered = set()
        for steps in existing_steps or []:
            for st in steps:
                covered.add(_step_key(st.get("tool", ""), st.get("args", {})))
        groups: Dict[str, Dict] = {}
        cutoff = now - timedelta(days=HABIT_WINDOW_DAYS)
        for h in data["habits"]:
            try:
                ts = datetime.fromisoformat(h["ts"])
            except Exception:
                continue
            if ts < cutoff:
                continue
            key = _step_key(h["tool"], h.get("args", {}))
            g = groups.setdefault(key, {"tool": h["tool"], "args": h.get("args", {}), "days": {}, "minutes": []})
            g["days"].setdefault(ts.date().isoformat(), ts.weekday())
            g["minutes"].append(ts.hour * 60 + ts.minute)
        out = []
        for key, g in groups.items():
            if key in covered or key in data["dismissed"] or len(g["days"]) < HABIT_MIN_DAYS:
                continue
            mins = sorted(g["minutes"])
            median = mins[len(mins) // 2]
            near = [m for m in mins if abs(m - median) <= 60]
            if len(near) < HABIT_MIN_DAYS:
                continue
            avg = int(sum(near) / len(near))
            hh, mm = avg // 60, (avg % 60) // 15 * 15
            weekdays = sorted(set(g["days"].values()))
            only_weekdays = all(d < 5 for d in weekdays)
            what = describe_step({"tool": g["tool"], "args": g["args"]})
            clock = datetime(2000, 1, 1, hh, mm).strftime("%I:%M %p").lstrip("0")
            out.append({
                "key": key,
                "text": f"You {what[0].lower() + what[1:]} around {clock} most {'weekdays' if only_weekdays else 'days'}.",
                "name": what.lower()[:40],
                "steps": [{"tool": g["tool"], "args": g["args"]}],
                "time": f"{hh:02d}:{mm:02d}",
                "days": [0, 1, 2, 3, 4] if only_weekdays else list(range(7)),
            })
        return out[:3]

    def dismiss_suggestion(self, key: str):
        with self._lock:
            data = self._data()
            if key not in data["dismissed"]:
                data["dismissed"].append(key)
                self._store.save(data)


def _step_key(tool: str, args: Dict) -> str:
    return tool + ":" + "|".join(f"{k}={str(v).strip().lower()}" for k, v in sorted((args or {}).items()))


def _parse_hhmm(text: str):
    try:
        hh, mm = str(text).split(":")[:2]
        hh, mm = int(hh), int(mm)
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return hh, mm
    except Exception:
        pass
    return 9, 0


# How app names are usually written, for names that .title() gets wrong
_APP_DISPLAY = {"vscode": "VS Code", "vs code": "VS Code", "code": "VS Code", "chatgpt": "ChatGPT",
                "whatsapp": "WhatsApp", "youtube": "YouTube", "onenote": "OneNote", "onedrive": "OneDrive",
                "powerpoint": "PowerPoint", "github": "GitHub", "obs": "OBS", "vlc": "VLC"}


def app_display_name(name: str) -> str:
    clean = str(name).strip()
    return _APP_DISPLAY.get(clean.lower(), clean.title())


def describe_step(step: Dict) -> str:
    tool = step.get("tool", "")
    args = step.get("args") or {}
    val = next(iter(args.values()), "") if args else ""
    if tool == "open_application":
        return f"Open {app_display_name(val)}"
    if tool == "open_folder":
        return f"Open the {val} folder"
    if tool == "open_url_or_search":
        return f"Open {val}"
    if tool == "system_control":
        extra = f" {args.get('value')}" if args.get("value") else ""
        return f"{str(args.get('action', val)).replace('_', ' ').capitalize()}{extra}"
    if tool == "set_timer":
        try:
            mins = float(args.get("duration_seconds", 60)) / 60
            return f"Start a {mins:g}-minute timer"
        except Exception:
            return "Start a timer"
    if tool == "apply_layout":
        return f"Arrange windows: {val}"
    if tool == "say":
        return f"Say “{val}”"
    if tool == "daily_digest":
        return "Read my day"
    if tool == "run_macro":
        return f"Run {val}"
    return STEP_TOOLS.get(tool, {}).get("label", tool)


class RoutineRunner:
    """Background check, once a minute, for routines whose time has come. `run(name)` runs one."""

    def __init__(self, store: RoutineStore, run):
        self.store = store
        self.run = run
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="AURA_Routines")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def run_startup(self):
        for name in self.store.startup_routines():
            self._safe_run(name)

    def tick(self, now: Optional[datetime] = None):
        for name in self.store.due(now):
            self._safe_run(name)

    def _safe_run(self, name):
        try:
            self.run(name)
        except Exception:
            pass

    def _loop(self):
        while not self._stop.wait(20.0):
            self.tick()


routine_store = RoutineStore()
