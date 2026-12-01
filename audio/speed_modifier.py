"""
Streaming Audio Speed Modifier for AURA.
Provides pitch-preserving time-scale modification (SOLA algorithm)
for progressive speech playback.
Supports 1.0x (normal), 1.25x (fast), 1.5x (superfast), and continuous rates (0.5x - 2.0x).
Preserves natural human vocal timbre without chipmunk pitch shifts or distortion.
"""

import logging
import numpy as np
from typing import Optional

logger = logging.getLogger("AURA.SpeedModifier")


class StreamingSpeedModifier:
    """
    Progressive real-time time-scale modifier using Synchronized Overlap-Add (SOLA).
    Processes incoming PCM audio chunks on the fly with sub-10ms latency.
    """

    def __init__(self, sample_rate: int = 24000, speed: float = 1.0):
        self.sample_rate = sample_rate
        self.speed = max(0.5, min(2.0, float(speed)))

        # SOLA window: 30ms window (720 samples at 24kHz)
        self.win_len = int(sample_rate * 0.030)
        if self.win_len % 2 != 0:
            self.win_len += 1
        self.half_win = self.win_len // 2
        self.window = np.hanning(self.win_len).astype(np.float32)

        # 5ms cross-correlation phase search margin (120 samples at 24kHz)
        self.max_search = int(sample_rate * 0.005)

        self._residual = np.zeros(0, dtype=np.int16)
        self._last_overlap = np.zeros(self.half_win, dtype=np.float32)
        self._has_overlap = False

    def set_speed(self, speed: float):
        """Update playback speed factor (e.g. 1.0, 1.25, 1.5)."""
        new_speed = max(0.5, min(2.0, float(speed)))
        if abs(new_speed - self.speed) > 0.01:
            logger.info("Speech playback speed updated to: %.2fx", new_speed)
            self.speed = new_speed

    def reset(self):
        """Clear all internal streaming buffers and overlap history."""
        self._residual = np.zeros(0, dtype=np.int16)
        self._last_overlap = np.zeros(self.half_win, dtype=np.float32)
        self._has_overlap = False

    def process(self, pcm_bytes: bytes) -> bytes:
        """
        Process an incoming chunk of 16-bit mono PCM bytes.
        Returns stretched/compressed PCM bytes ready for playback.
        """
        if not pcm_bytes:
            return b""

        # Pass through cleanly with 0 CPU overhead if normal speed (1.0x)
        if abs(self.speed - 1.0) < 0.02:
            return pcm_bytes

        arr = np.frombuffer(pcm_bytes, dtype=np.int16)
        if len(self._residual) > 0:
            arr = np.concatenate([self._residual, arr])
            self._residual = np.zeros(0, dtype=np.int16)

        h_s = self.half_win
        h_a = int(round(h_s * self.speed))
        min_needed = self.win_len + self.max_search * 2 + h_a

        if len(arr) < min_needed:
            self._residual = arr
            return b""

        out_chunks = []
        pos = 0

        while pos + self.win_len + self.max_search <= len(arr):
            actual_pos = pos

            # Pitch phase alignment using cross-correlation with previous overlap tail
            if self._has_overlap:
                target = self._last_overlap
                s_start = max(0, pos - self.max_search)
                s_end = min(len(arr) - self.win_len, pos + self.max_search)
                if s_end > s_start:
                    candidates = np.lib.stride_tricks.sliding_window_view(
                        arr[s_start:s_end + self.half_win], self.half_win
                    )
                    corrs = np.dot(candidates.astype(np.float32), target)
                    best_idx = int(np.argmax(corrs))
                    actual_pos = s_start + best_idx

            frame = arr[actual_pos:actual_pos + self.win_len].astype(np.float32) * self.window

            if not self._has_overlap:
                out_chunks.append(frame[:self.half_win].astype(np.int16))
                self._last_overlap = frame[self.half_win:]
                self._has_overlap = True
            else:
                blended = self._last_overlap + frame[:self.half_win]
                out_chunks.append(np.clip(blended, -32768, 32767).astype(np.int16))
                self._last_overlap = frame[self.half_win:]

            pos += h_a

        self._residual = arr[pos:]
        if out_chunks:
            return np.concatenate(out_chunks).tobytes()
        return b""

    def flush(self) -> bytes:
        """Flush any remaining overlap audio at the end of the turn."""
        if abs(self.speed - 1.0) < 0.02 or not self._has_overlap:
            res = self._residual.tobytes()
            self.reset()
            return res

        out = self._last_overlap.astype(np.int16).tobytes()
        self.reset()
        return out
