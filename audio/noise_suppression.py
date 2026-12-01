"""
Noise Suppression and Audio Conditioning.
Applies:
1. High-Pass Filter (80Hz Butterworth) to eliminate kitchen rumble, HVAC hum, and table bumps.
2. Noise Gate with hysteresis to attenuate low-level ambient kitchen noise.
3. Silence / Empty Audio detection to prevent sending empty turns to the API.
"""

import numpy as np
from scipy import signal
from typing import Tuple


class NoiseSuppressor:
    """Lightweight real-time audio filter and gate for noisy kitchen environments."""

    def __init__(
        self,
        sample_rate: int = 16000,
        highpass_cutoff: float = 85.0,
        gate_threshold_db: float = -54.0,
        gate_ratio: float = 0.20
    ):
        self.sample_rate = sample_rate
        self.gate_threshold_db = gate_threshold_db
        self.gate_ratio = gate_ratio  # Attenuation multiplier when gate is closed
        
        # Design steep 4th-order Butterworth high-pass filter (24 dB/octave rumble attenuation)
        sos = signal.butter(4, highpass_cutoff, btype='highpass', fs=sample_rate, output='sos')
        self._sos = sos
        # Initialize filter state
        self._filter_state = signal.sosfilt_zi(sos)
        
        # Gate envelope follower
        self._envelope = 0.0
        self._attack_coeff = np.exp(-1.0 / (0.005 * sample_rate))  # 5ms attack
        self._release_coeff = np.exp(-1.0 / (0.050 * sample_rate)) # 50ms release

    def reset_state(self):
        """Reset filter states between audio sessions."""
        self._filter_state = signal.sosfilt_zi(self._sos)
        self._envelope = 0.0

    def process(self, pcm_data: np.ndarray, enable_gate: bool = True) -> np.ndarray:
        """
        Apply highpass filtering and noise gating to int16 PCM numpy array.
        Returns processed int16 array.
        """
        if len(pcm_data) == 0:
            return pcm_data

        float_data = pcm_data.astype(np.float32)

        # 1. High-pass filter (removes rumble, table thumps, AC drone)
        filtered, self._filter_state = signal.sosfilt(self._sos, float_data, zi=self._filter_state)

        if not enable_gate:
            return np.clip(filtered, -32768, 32767).astype(np.int16)

        # 2. Noise Gate with smooth envelope
        threshold_amp = 32768.0 * (10.0 ** (self.gate_threshold_db / 20.0))
        output = np.empty_like(filtered)

        for i in range(len(filtered)):
            abs_val = abs(filtered[i])
            if abs_val > self._envelope:
                self._envelope = self._attack_coeff * self._envelope + (1.0 - self._attack_coeff) * abs_val
            else:
                self._envelope = self._release_coeff * self._envelope + (1.0 - self._release_coeff) * abs_val

            if self._envelope < threshold_amp:
                # Signal is below noise gate threshold; attenuate background hiss
                output[i] = filtered[i] * self.gate_ratio
            else:
                output[i] = filtered[i]

        return np.clip(output, -32768, 32767).astype(np.int16)

    @staticmethod
    def is_silent_turn(total_pcm_bytes: bytes, threshold_db: float = -65.0) -> bool:
        """
        Detect if an entire recorded user turn consists merely of silence or background noise.
        """
        if not total_pcm_bytes or len(total_pcm_bytes) < 3200:  # Less than 100ms
            return True
        arr = np.frombuffer(total_pcm_bytes, dtype=np.int16)
        rms = np.sqrt(np.mean(arr.astype(np.float64) ** 2))
        if rms <= 2.0:
            return True
        db = float(20.0 * np.log10(rms / 32768.0))
        return bool(db < threshold_db)
