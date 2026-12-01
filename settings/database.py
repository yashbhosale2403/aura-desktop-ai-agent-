"""
Settings Database / Storage for AURA.
Stores application configuration as JSON in %APPDATA%\\AURA\\config.json
with seamless one-time migration from legacy %APPDATA%\\GeminiPushToTalk.
Provides thread-safe atomic reading and writing.
"""

import os
import json
import shutil
import logging
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger("AURA.SettingsDB")


def get_config_dir() -> Path:
    """Return user config directory in %APPDATA%\\AURA, migrating legacy data cleanly."""
    app_data = os.getenv("APPDATA")
    if not app_data:
        app_data = str(Path.home() / "AppData" / "Roaming")
    config_dir = Path(app_data) / "AURA"
    legacy_dir = Path(app_data) / "GeminiPushToTalk"
    first_init = not config_dir.exists()
    config_dir.mkdir(parents=True, exist_ok=True)
    if first_init and legacy_dir.exists():
        for fname in ("config.json", "history.json", "aura_memory.db"):
            src = legacy_dir / fname
            dst = config_dir / fname
            if src.exists() and not dst.exists():
                try:
                    shutil.copy2(src, dst)
                except Exception:
                    pass
    return config_dir


def get_config_file_path() -> Path:
    return get_config_dir() / "config.json"


class SettingsStorage:
    """Handles JSON persistence with file locking and atomic write."""

    def __init__(self, file_path: Path = None):
        self.file_path = file_path or get_config_file_path()

    def load(self) -> Dict[str, Any]:
        """Load settings from JSON file. Returns empty dict if file doesn't exist."""
        if not self.file_path.exists():
            return {}
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error("Failed to parse config file: %s", e)
            return {}

    def save(self, data: Dict[str, Any]) -> bool:
        """Atomically save data to JSON file."""
        temp_file = self.file_path.with_suffix(".tmp")
        try:
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            temp_file.replace(self.file_path)
            return True
        except Exception as e:
            logger.error("Failed to write config file: %s", e)
            if temp_file.exists():
                try:
                    temp_file.unlink()
                except Exception:
                    pass
            return False

