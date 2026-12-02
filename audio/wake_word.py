"""
Optional Hands-Free Wake Word ('Hey AURA') Detector.
Strictly disabled by default (`ai.wake_word_enabled = False`) to preserve zero-listen privacy.
When explicitly opted in by the user, monitors energy-gated 1.8s audio windows locally using Whisper.
"""

import re
import time
import logging
import threading
from typing import Callable, Optional

import numpy as np

logger = logging.getLogger("AURA.WakeWord")


class WakeWordDetector:
    """Energy-gated local wake-word listener matching 'Hey AURA' / 'AURA'."""

    WAKE_PATTERN = re.compile(r"\b(?:hey|hi|ok|okay|hello)?\s*aura\b", re.IGNORECASE)

    def __init__(
        self,
        microphone_manager,
        on_wake_detected: Optional[Callable[[], None]] = None,
        is_busy_fn: Optional[Callable[[], bool]] = None,
        energy_threshold: float = 0.02,
        cooldown_sec: float = 3.0,
    ):
        self.microphone = microphone_manager
        self.on_wake_detected = on_wake_detected
        self.is_busy_fn = is_busy_fn
        self.energy_threshold = energy_threshold
        self.cooldown_sec = cooldown_sec

        self._enabled = False
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self._last_check = 0.0
        self._last_trigger = 0.0
        self._checking = False
        self._listener_attached = False

    @classmethod
    def matches_wake_phrase(cls, text: str) -> bool:
        return bool(cls.WAKE_PATTERN.search((text or "").strip()))

    def start(self) -> None:
        if self._enabled:
            return
        self._enabled = True
        if not self._listener_attached and hasattr(self.microphone, "add_audio_listener"):
            self.microphone.add_audio_listener(self._on_audio_chunk)
            self._listener_attached = True
        logger.info("Opt-in 'Hey AURA' wake-word detector enabled.")

    def stop(self) -> None:
        self._enabled = False
        with self._lock:
            self._buffer.clear()
        logger.info("Wake-word detector stopped (strict zero-listen restored).")

    def set_enabled(self, enabled: bool) -> None:
        if enabled:
            self.start()
        else:
            self.stop()

    def _on_audio_chunk(self, pcm_bytes: bytes) -> None:
        if not self._enabled or not pcm_bytes:
            return
        if self.is_busy_fn and self.is_busy_fn():
            return

        now = time.monotonic()
        if (now - self._last_trigger) < self.cooldown_sec:
            return

        with self._lock:
            self._buffer.extend(pcm_bytes)
            max_bytes = 57600  # ~1.8s of 16kHz 16-bit mono PCM
            if len(self._buffer) > max_bytes:
                del self._buffer[:-max_bytes]
            if len(self._buffer) < 25600 or self._checking or (now - self._last_check) < 0.75:
                return
            snapshot = bytes(self._buffer)
            self._last_check = now
            self._checking = True

        threading.Thread(target=self._evaluate_window, args=(snapshot,), daemon=True).start()

    def _evaluate_window(self, snapshot: bytes) -> None:
        try:
            samples = np.frombuffer(snapshot, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(samples * samples)))
            if rms < self.energy_threshold:
                return

            from ai.local_engine import local_engine
            text = local_engine.transcribe(snapshot)
            if self.matches_wake_phrase(text):
                self._last_trigger = time.monotonic()
                with self._lock:
                    self._buffer.clear()
                logger.info("Wake phrase detected ('%s'). Triggering AURA.", text)
                if self.on_wake_detected:
                    self.on_wake_detected()
        except Exception as e:
            logger.debug("Wake-word window evaluation note: %s", e)
        finally:
            self._checking = False
