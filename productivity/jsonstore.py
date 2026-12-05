"""Small JSON files in %APPDATA%\\AURA, written atomically so a crash never leaves half a file."""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger("AURA.JsonStore")


def config_path(name: str) -> Path:
    from settings.database import get_config_dir
    return get_config_dir() / name


class JsonStore:
    """A JSON document on disk with a lock; `default` builds the value for a missing or bad file."""

    def __init__(self, path: Path, default: Callable[[], Any]):
        self.path = Path(path)
        self._default = default
        self.lock = threading.RLock()

    def load(self) -> Any:
        with self.lock:
            try:
                if self.path.exists():
                    return json.loads(self.path.read_text(encoding="utf-8"))
            except Exception as e:
                logger.warning("Could not read %s (%s); starting fresh.", self.path.name, e)
            return self._default()

    def save(self, data: Any) -> bool:
        with self.lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(self.path.suffix + ".tmp")
                tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.path)
                return True
            except Exception as e:
                logger.error("Could not save %s: %s", self.path.name, e)
                return False


def store_for(name: str, default: Callable[[], Any], path: Optional[Path] = None) -> JsonStore:
    return JsonStore(path or config_path(name), default)
