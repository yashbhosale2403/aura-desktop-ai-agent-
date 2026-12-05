"""
Performance and Latency Monitoring for AURA.
Records high-precision hardware timestamps (time.perf_counter) for:
1. Key-down to microphone activation
2. Microphone activation to first audio transmission
3. Key-up to Gemini response initiation
4. Key-up to first received audio
5. Key-up to first audible response
6. Complete response playback duration

Also monitors real process CPU and RAM metrics without retaining audio data.
"""

import time
import os
import psutil
import logging
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

logger = logging.getLogger("AURA.Performance")


@dataclass
class TurnTimings:
    """Metrics for a single interaction turn."""
    turn_id: int
    t_keydown: float = 0.0
    t_mic_active: float = 0.0
    t_first_tx: float = 0.0
    t_keyup: float = 0.0
    t_response_init: float = 0.0
    t_first_rx_audio: float = 0.0
    t_first_audible: float = 0.0
    t_playback_start: float = 0.0
    t_playback_end: float = 0.0

    @property
    def keydown_to_mic_ms(self) -> float:
        """Key-down to microphone activation (ms)."""
        if self.t_keydown and self.t_mic_active:
            return max(0.0, (self.t_mic_active - self.t_keydown) * 1000)
        return 0.0

    @property
    def mic_to_first_tx_ms(self) -> float:
        """Microphone activation to first audio chunk transmission (ms)."""
        if self.t_mic_active and self.t_first_tx:
            return max(0.0, (self.t_first_tx - self.t_mic_active) * 1000)
        return 0.0

    @property
    def keyup_to_response_init_ms(self) -> float:
        """Key-up to Gemini response initiation signal (ms)."""
        if self.t_keyup and self.t_response_init:
            return max(0.0, (self.t_response_init - self.t_keyup) * 1000)
        return 0.0

    @property
    def keyup_to_first_rx_audio_ms(self) -> float:
        """Key-up to first received audio chunk from Gemini (ms)."""
        if self.t_keyup and self.t_first_rx_audio:
            return max(0.0, (self.t_first_rx_audio - self.t_keyup) * 1000)
        return 0.0

    @property
    def keyup_to_first_audible_ms(self) -> float:
        """Key-up to first sound played through speakers (ms)."""
        if self.t_keyup and self.t_first_audible:
            return max(0.0, (self.t_first_audible - self.t_keyup) * 1000)
        return 0.0

    @property
    def playback_duration_ms(self) -> float:
        """Total response speech duration (ms)."""
        if self.t_playback_start and self.t_playback_end:
            return max(0.0, (self.t_playback_end - self.t_playback_start) * 1000)
        return 0.0

    def summary(self) -> Dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "keydown_to_mic_ms": round(self.keydown_to_mic_ms, 1),
            "mic_to_first_tx_ms": round(self.mic_to_first_tx_ms, 1),
            "keyup_to_response_init_ms": round(self.keyup_to_response_init_ms, 1),
            "keyup_to_first_rx_audio_ms": round(self.keyup_to_first_rx_audio_ms, 1),
            "keyup_to_first_audible_ms": round(self.keyup_to_first_audible_ms, 1),
            "playback_duration_ms": round(self.playback_duration_ms, 1),
        }


class PerformanceMonitor:
    """Manages real-time latency measurements and resource telemetry."""

    def __init__(self):
        self._current_turn: Optional[TurnTimings] = None
        self._turn_counter = 0
        self._history: List[TurnTimings] = []
        self._max_history = 50
        self._process = psutil.Process(os.getpid())
        # Prime psutil cpu measurement
        try:
            self._process.cpu_percent(interval=None)
        except Exception:
            pass

    def start_turn(self) -> TurnTimings:
        """Record start of user key-down."""
        self._turn_counter += 1
        now = time.perf_counter()
        self._current_turn = TurnTimings(
            turn_id=self._turn_counter,
            t_keydown=now
        )
        return self._current_turn

    def record_mic_active(self):
        """Record when microphone capture begins."""
        if self._current_turn and not self._current_turn.t_mic_active:
            self._current_turn.t_mic_active = time.perf_counter()

    def record_first_tx(self):
        """Record when the first audio chunk is sent to Gemini Live."""
        if self._current_turn and not self._current_turn.t_first_tx:
            self._current_turn.t_first_tx = time.perf_counter()

    def record_keyup(self):
        """Record key release / end of user speech."""
        if self._current_turn and not self._current_turn.t_keyup:
            self._current_turn.t_keyup = time.perf_counter()

    def record_response_init(self):
        """Record when the server begins returning the response."""
        if self._current_turn and not self._current_turn.t_response_init:
            self._current_turn.t_response_init = time.perf_counter()

    def record_first_rx_audio(self):
        """Record when the first audio payload packet is received."""
        if self._current_turn and not self._current_turn.t_first_rx_audio:
            self._current_turn.t_first_rx_audio = time.perf_counter()

    def record_first_audible(self):
        """Record when speaker output stream starts playing audio."""
        if self._current_turn:
            now = time.perf_counter()
            if not self._current_turn.t_first_audible:
                self._current_turn.t_first_audible = now
            if not self._current_turn.t_playback_start:
                self._current_turn.t_playback_start = now

    def end_turn(self) -> Optional[TurnTimings]:
        """Finalize turn playback and log metrics."""
        if not self._current_turn:
            return None
        self._current_turn.t_playback_end = time.perf_counter()
        turn = self._current_turn
        self._history.append(turn)
        if len(self._history) > self._max_history:
            self._history.pop(0)

        summary = turn.summary()
        logger.info(
            "Turn #%d Latency: KeyDown->Mic=%.1fms | Mic->Tx=%.1fms | KeyUp->Rx=%.1fms | KeyUp->Audible=%.1fms | Playback=%.1fms",
            turn.turn_id,
            summary["keydown_to_mic_ms"],
            summary["mic_to_first_tx_ms"],
            summary["keyup_to_first_rx_audio_ms"],
            summary["keyup_to_first_audible_ms"],
            summary["playback_duration_ms"],
        )
        self._current_turn = None
        return turn

    def get_recent_latencies(self, count: int = 12) -> List[float]:
        """Time until AURA started speaking (ms) for the most recent finished answers, oldest first."""
        values = [t.keyup_to_first_audible_ms for t in list(self._history)]
        return [v for v in values if v > 0][-count:]

    def get_latest_timings(self) -> Optional[TurnTimings]:
        if self._current_turn:
            return self._current_turn
        if self._history:
            return self._history[-1]
        return None

    def get_system_metrics(self) -> Dict[str, float]:
        """Return process CPU percent and RAM usage in MB."""
        try:
            cpu = self._process.cpu_percent(interval=None)
            mem_info = self._process.memory_info()
            ram_mb = mem_info.rss / (1024 * 1024)
            return {
                "cpu_percent": round(cpu, 1),
                "ram_mb": round(ram_mb, 1),
            }
        except Exception as e:
            logger.debug("Failed to read system metrics: %s", e)
            return {"cpu_percent": 0.0, "ram_mb": 0.0}


# Global singleton instance
perf_monitor = PerformanceMonitor()

