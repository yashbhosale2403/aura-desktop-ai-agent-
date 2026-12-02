"""
Custom Voice Macros & Routines Manager for AURA.
Stores user-editable multi-step automation workflows in %APPDATA%\\AURA\\macros.json.
"""

import re
import json
import logging
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from settings.database import get_config_dir

logger = logging.getLogger("AURA.Macros")

DEFAULT_MACROS: Dict[str, Dict[str, Any]] = {
    "work mode": {
        "name": "work mode",
        "triggers": ["start work mode", "work mode", "coding mode"],
        "steps": [
            {"tool": "open_application", "args": {"app_name": "vscode"}},
            {"tool": "system_control", "args": {"action": "brightness", "value": "80"}},
        ],
    },
    "focus mode": {
        "name": "focus mode",
        "triggers": ["start focus mode", "focus mode", "pomodoro mode"],
        "steps": [
            {"tool": "system_control", "args": {"action": "minimize_all"}},
            {"tool": "set_timer", "args": {"duration_seconds": 1500, "label": "Focus Session"}},
        ],
    },
    "end work": {
        "name": "end work",
        "triggers": ["end work", "finish work", "wrap up work"],
        "steps": [
            {"tool": "system_control", "args": {"action": "minimize_all"}},
            {"tool": "system_control", "args": {"action": "lock"}},
        ],
    },
}


def get_macros_file_path() -> Path:
    return get_config_dir() / "macros.json"


class MacroManager:
    """Loads, stores, matches, and executes custom multi-step voice macros."""

    def __init__(self, file_path: Optional[Path] = None):
        self.file_path = Path(file_path) if file_path else get_macros_file_path()
        self._lock = threading.Lock()
        self._macros: Dict[str, Dict[str, Any]] = {}
        self.load()

    def load(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            if self.file_path.exists():
                try:
                    data = json.loads(self.file_path.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and data:
                        self._macros = {str(k).lower(): v for k, v in data.items() if isinstance(v, dict)}
                        return dict(self._macros)
                except Exception as e:
                    logger.warning("Failed reading macros file (%s): %s", self.file_path, e)

            self._macros = {k: dict(v) for k, v in DEFAULT_MACROS.items()}
            self._save_locked()
            return dict(self._macros)

    def _save_locked(self) -> bool:
        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._macros, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.file_path)
            return True
        except Exception as e:
            logger.error("Failed saving macros (%s): %s", self.file_path, e)
            return False

    def list_macros(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(v) for v in self._macros.values()]

    def save_macro(self, name: str, triggers: List[str], steps: List[Dict[str, Any]]) -> bool:
        clean_name = (name or "").strip().lower()
        if not clean_name or not steps:
            return False
        norm_triggers = [t.strip().lower() for t in (triggers or [clean_name]) if t and t.strip()]
        if clean_name not in norm_triggers:
            norm_triggers.insert(0, clean_name)
        with self._lock:
            self._macros[clean_name] = {
                "name": clean_name,
                "triggers": norm_triggers,
                "steps": list(steps),
            }
            return self._save_locked()

    def delete_macro(self, name: str) -> bool:
        clean_name = (name or "").strip().lower()
        with self._lock:
            if clean_name in self._macros:
                del self._macros[clean_name]
                return self._save_locked()
        return False

    def match_macro(self, user_text: str) -> Optional[Dict[str, Any]]:
        clean = re.sub(r"[.!?,]+$", "", (user_text or "").strip().lower())
        explicit = re.match(r"^(?:run|start|trigger|execute)\s+(?:macro|routine)\s+(.+)$", clean)
        target = explicit.group(1).strip() if explicit else clean

        with self._lock:
            if target in self._macros:
                return dict(self._macros[target])
            for macro in self._macros.values():
                for trig in macro.get("triggers", []):
                    t_clean = trig.strip().lower()
                    if target == t_clean or (len(t_clean) >= 6 and t_clean in clean):
                        return dict(macro)
        return None

    def run_macro_by_name(self, name: str, dispatcher: Any) -> Tuple[bool, str]:
        macro = self.match_macro(name)
        if not macro:
            return False, f"No custom macro found matching '{name}'."
        results: List[str] = []
        for step in macro.get("steps", []):
            tool = str(step.get("tool") or "").strip()
            args = step.get("args") or {}
            if not tool:
                continue
            out = dispatcher.execute_tool_call(tool, args)
            msg = out.get("message") if isinstance(out, dict) else str(out)
            if msg:
                results.append(msg)
        if not results:
            return False, f"Macro '{macro['name']}' had no runnable steps."
        dispatcher._notify_action(f"Macro: {macro['name'].title()}")
        return True, f"Ran macro '{macro['name']}': " + " ".join(results)

    def try_run_macro(self, user_text: str, dispatcher: Any) -> Optional[str]:
        macro = self.match_macro(user_text)
        if not macro:
            return None
        ok, msg = self.run_macro_by_name(macro["name"], dispatcher)
        return msg if ok else None


macro_manager = MacroManager()
