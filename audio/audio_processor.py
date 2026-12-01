"""
Audio Processing Utilities.
Handles sample rate conversion (e.g. 48kHz / 44.1kHz -> 16kHz),
RMS / dBFS level calculation, peak clipping detection, and gain scaling.
"""

import math
import numpy as np
# Guard for numpy.testing -> unittest import inside scipy.signal
try:
    import unittest
except ImportError:
    import sys
    import types
    sys.modules["unittest"] = types.ModuleType("unittest")

from scipy import signal
from typing import Tuple

TARGET_SAMPLE_RATE = 16000
CLIPPING_THRESHOLD = 32700  # Int16 max is 32767


class AudioProcessor:
    """Processes raw PCM audio frames for Gemini Live API."""

    def __init__(self, source_sample_rate: int = 16000):
        self.source_sample_rate = source_sample_rate
        self._resample_ratio = TARGET_SAMPLE_RATE / source_sample_rate if source_sample_rate != 0 else 1.0

    def set_source_sample_rate(self, rate: int):
        self.source_sample_rate = rate
        self._resample_ratio = TARGET_SAMPLE_RATE / rate if rate != 0 else 1.0

    def process_input_frame(
        self,
        raw_pcm_bytes: bytes,
        gain: float = 1.0
    ) -> Tuple[bytes, float, bool]:
        """
        Process a raw PCM chunk:
        1. Convert bytes to int16 numpy array
        2. Apply input gain
        3. Detect peak clipping
        4. Calculate RMS dBFS level
        5. Resample to 16000 Hz if needed
        6. Return (resampled_bytes, dbfs, is_clipping)
        """
        if not raw_pcm_bytes:
            return b"", -100.0, False

        # Convert to numpy array
        audio_data = np.frombuffer(raw_pcm_bytes, dtype=np.int16)
        if len(audio_data) == 0:
            return b"", -100.0, False

        # If stereo, convert to mono by averaging channels
        if len(audio_data.shape) > 1 and audio_data.shape[1] > 1:
            audio_data = audio_data.mean(axis=1).astype(np.int16)

        # Apply gain if not 1.0
        if gain != 1.0:
            float_data = audio_data.astype(np.float32) * gain
            audio_data = np.clip(float_data, -32768, 32767).astype(np.int16)

        # Detect clipping
        peak = np.max(np.abs(audio_data))
        is_clipping = bool(peak >= CLIPPING_THRESHOLD)

        # Calculate RMS in dBFS (0 dBFS is full-scale square wave, approx -3 dBFS for sine wave)
        rms = np.sqrt(np.mean(audio_data.astype(np.float64) ** 2))
        if rms > 0:
            dbfs = 20.0 * math.log10(rms / 32768.0)
        else:
            dbfs = -100.0

        # Resample to 16,000 Hz if source rate differs
        if self.source_sample_rate != TARGET_SAMPLE_RATE and len(audio_data) > 0:
            if self.source_sample_rate == 48000:
                # Exact 3:1 integer decimation
                resampled = signal.resample_poly(audio_data, 1, 3)
            elif self.source_sample_rate == 44100:
                # 160 / 441 polyphase resampling
                resampled = signal.resample_poly(audio_data, 160, 441)
            else:
                num_target_samples = int(round(len(audio_data) * self._resample_ratio))
                resampled = signal.resample(audio_data, num_target_samples)
            audio_data = np.clip(resampled, -32768, 32767).astype(np.int16)

        return audio_data.tobytes(), dbfs, is_clipping

    @staticmethod
    def calculate_dbfs(pcm_bytes: bytes) -> float:
        """Calculate dBFS level for raw 16-bit PCM bytes."""
        if not pcm_bytes:
            return -100.0
        arr = np.frombuffer(pcm_bytes, dtype=np.int16)
        if len(arr) == 0:
            return -100.0
        rms = np.sqrt(np.mean(arr.astype(np.float64) ** 2))
        if rms > 0:
            return 20.0 * math.log10(rms / 32768.0)
        return -100.0

