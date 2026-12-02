"""
Settings Manager for AURA.
Provides validated access to application preferences, default values,
and change notification callbacks.
"""

import logging
from typing import Dict, Any, List, Optional, Callable
from settings.database import SettingsStorage

logger = logging.getLogger("AURA.Settings")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "shortcut": {
        "key_name": "F8",
        "vk_code": 0x77,  # VK_F8
        "scan_code": 0x42,
        "modifiers": [],
        "is_copilot": False,
        "enabled": True,
        "dual_layer_polling_enabled": True,
    },
    "interaction_mode": "push_to_talk",  # or "toggle_to_talk"
    "audio": {
        "input_device_index": None,
        "input_device_name": "Default Microphone",
        "output_device_index": None,
        "output_device_name": "Default Speakers",
        "input_gain": 1.2,
        "noise_gate_enabled": True,
        "noise_gate_threshold_db": -54.0,
        "pre_roll_ms": 180,
        "chimes_enabled": True,
        "chimes_volume": 0.6,
        "chime_style": "subtle_beep",
        "startup_sound_enabled": True,
        "playback_speed": 1.0,
    },
    "ai": {
        "engine_mode": "cloud",  # "cloud" (Gemini Live API) or "local" (On-Device Offline)
        "model": "gemini-2.5-flash-native-audio-latest",
        "voice": "Aoede",
        "local_voice": "en_US-amy-medium",
        "local_llm_size": "auto",  # "auto", "balanced", "pro", "vision", "vision_pro", "standard", "lite"
        "local_whisper_model": "base.en",  # "base.en", "small.en", "distil-small.en", "distil-medium.en"
        "offline_web_search": False,
        "wake_word_enabled": False,
        "language": "Indian English",
        "short_answer_strict": True,
        "max_output_tokens": 1000,
        "temperature": 0.3,
    },
    "ui": {
        "start_minimized": False,
        "show_floating_indicator": False,
        "floating_x": -1,
        "floating_y": -1,
    },
    "system": {
        "start_with_windows": False,
        "minimize_to_tray": True,
        "notifications_enabled": True,
        "prevent_duplicate_instances": True,
    },
    "privacy": {
        "retain_transcripts": False,
        "retain_audio": False,
        "strict_zero_listen_idle": False,
    }
}


class SettingsManager:
    """Manages reading, updating, and saving application settings."""

    def __init__(self, storage: Optional[SettingsStorage] = None):
        self.storage = storage or SettingsStorage()
        self._data: Dict[str, Any] = {}
        self._listeners: List[Callable[[str, Any], None]] = []
        self.load()

    def load(self):
        """Load settings from storage and merge with defaults."""
        stored = self.storage.load()
        self._data = self._deep_merge(DEFAULT_SETTINGS, stored)
        # Ensure audio token budget is never starved by legacy 60-token restriction
        curr_tokens = self.get("ai.max_output_tokens", 1000)
        if isinstance(curr_tokens, (int, float)) and curr_tokens < 800:
            self.set("ai.max_output_tokens", 1000, auto_save=True)

        # Auto-migrate deprecated Gemini 2.0 or broken tool-call 3.8 Live defaults -> supported 2.5 Native Audio Live
        curr_model = str(self.get("ai.model", "") or "").strip()
        deprecated_models = {
            "",
            "gemini-2.0-flash",
            "gemini-2.0-flash-exp",
            "gemini-2.0-flash-live-001",
            "gemini-2.0-flash-realtime-exp",
            "gemini-3.8-live",
        }
        if curr_model in deprecated_models:
            self.set("ai.model", DEFAULT_SETTINGS["ai"]["model"], auto_save=True)

    def _deep_merge(self, base: Dict[str, Any], update: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(base)
        for k, v in update.items():
            if k in result and isinstance(result[k], dict) and isinstance(v, dict):
                result[k] = self._deep_merge(result[k], v)
            else:
                result[k] = v
        return result

    def save(self) -> bool:
        """Persist current settings."""
        return self.storage.save(self._data)

    def get(self, key_path: str, default: Any = None) -> Any:
        """
        Get value using dot notation (e.g. 'shortcut.key_name').
        """
        keys = key_path.split(".")
        val = self._data
        for k in keys:
            if isinstance(val, dict) and k in val:
                val = val[k]
            else:
                return default
        return val

    def set(self, key_path: str, value: Any, auto_save: bool = True):
        """
        Set value using dot notation and trigger listeners.
        """
        keys = key_path.split(".")
        d = self._data
        for k in keys[:-1]:
            if k not in d or not isinstance(d[k], dict):
                d[k] = {}
            d = d[k]
        d[keys[-1]] = value

        if auto_save:
            self.save()

        for callback in self._listeners:
            try:
                callback(key_path, value)
            except Exception as e:
                logger.error("Error in settings listener for %s: %s", key_path, e)

    def add_listener(self, callback: Callable[[str, Any], None]):
        """Subscribe to settings changes."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[str, Any], None]):
        """Unsubscribe from settings changes."""
        if callback in self._listeners:
            self._listeners.remove(callback)

    def reset_to_defaults(self):
        """Reset all configuration to factory defaults."""
        self._data = dict(DEFAULT_SETTINGS)
        self.save()
        for callback in self._listeners:
            try:
                callback("*", self._data)
            except Exception as e:
                logger.error("Error in settings reset listener: %s", e)

    @property
    def shortcut_key_name(self) -> str:
        return self.get("shortcut.key_name", "F8")

    @property
    def shortcut_vk_code(self) -> int:
        return self.get("shortcut.vk_code", 0x77)

    @property
    def shortcut_scan_code(self) -> int:
        return self.get("shortcut.scan_code", 0x42)

    @property
    def shortcut_modifiers(self) -> List[str]:
        return self.get("shortcut.modifiers", [])

    @property
    def is_copilot_shortcut(self) -> bool:
        return self.get("shortcut.is_copilot", False)

    @property
    def shortcut_enabled(self) -> bool:
        return self.get("shortcut.enabled", True)

    @property
    def interaction_mode(self) -> str:
        return self.get("interaction_mode", "push_to_talk")


# Global singleton settings manager
settings_manager = SettingsManager()
