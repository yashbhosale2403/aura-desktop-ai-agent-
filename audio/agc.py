"""
Adaptive Automatic Gain Control (AGC) and Dynamic Normalization for AURA.
Enforces real-time speech normalization targeting -16 dBFS to -14 dBFS.
Features:
- Dual-rate envelope follower (fast attack, natural smooth release)
- Noise floor freeze (prevents boosting background silence / hiss)
- Soft-knee peak limiter (prevents harsh digital clipping on loud speech)
- Whisper & distance compensation (smoothly boosts low vocal levels)
"""

import math
import numpy as np


class AdaptiveGainController:
    """
    Real-time speech AGC and soft-knee limiter for 16-bit PCM audio.
    Normalizes human vocal levels to approximately -15 dBFS.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        target_dbfs: float = -15.0,
        min_gain: float = 0.20,      # Max cut: ~ -14 dB
        max_gain: float = 8.0,       # Max boost: ~ +18 dB
        attack_sec: float = 0.015,   # 15 ms fast attack to suppress sudden peaks
        release_sec: float = 0.350,  # 350 ms natural release for smooth vocal sustain
        speech_threshold_db: float = -48.0, # Below this, audio is silence; do not boost
        limiter_threshold: float = 28000.0   # Soft-knee compression starts here
    ):
        self.sample_rate = sample_rate
        self.target_dbfs = target_dbfs
        self.min_gain = min_gain
        self.max_gain = max_gain
        self.speech_threshold_db = speech_threshold_db
        self.limiter_threshold = limiter_threshold

        # Target peak/RMS amplitude for target_dbfs
        self.attack_sec = attack_sec
        self.release_sec = release_sec
        self.target_amp = 32768.0 * (10.0 ** (self.target_dbfs / 20.0))
        self.speech_threshold_amp = 32768.0 * (10.0 ** (self.speech_threshold_db / 20.0))

        # State
        self._current_gain: float = 1.0
        self._smooth_envelope: float = self.target_amp

    def reset(self):
        """Reset AGC state between turns."""
        self._current_gain = 1.0
        self._smooth_envelope = self.target_amp

    def process(self, pcm_data: np.ndarray) -> np.ndarray:
        """
        Process an int16 numpy array chunk with adaptive gain and soft limiting.
        Returns normalized int16 array.
        """
        if len(pcm_data) == 0:
            return pcm_data

        float_data = pcm_data.astype(np.float32)
        peak_amp = float(np.max(np.abs(float_data)))
        rms_amp = float(np.sqrt(np.mean(float_data ** 2)))

        # Block-rate time constants for smooth, natural adaptation without sample-by-sample jitter
        block_sec = max(0.001, len(pcm_data) / float(self.sample_rate))
        attack_alpha = float(np.exp(-block_sec / max(0.001, self.attack_sec)))
        release_alpha = float(np.exp(-block_sec / max(0.001, self.release_sec)))

        # Speech activity detection for AGC adaptation:
        # If signal is louder than background room noise threshold, adapt gain
        if peak_amp >= self.speech_threshold_amp and rms_amp > 0:
            # Desired gain to bring RMS/peak closer to target
            desired_gain = self.target_amp / max(1.0, rms_amp * 1.414)
            desired_gain = max(self.min_gain, min(self.max_gain, desired_gain))

            # Envelope follower for gain smoothing
            if desired_gain < self._current_gain:
                # Fast attack when signal is too loud
                self._current_gain = attack_alpha * self._current_gain + (1.0 - attack_alpha) * desired_gain
            else:
                # Smooth release when signal is soft (whisper or distant speech)
                self._current_gain = release_alpha * self._current_gain + (1.0 - release_alpha) * desired_gain
        else:
            # During silence / background pauses, gently relax gain toward 1.0 to avoid noise breathing
            self._current_gain = 0.98 * self._current_gain + 0.02 * 1.0

        # Apply smoothed gain
        scaled = float_data * self._current_gain

        # Soft-knee limiter: prevents harsh clipping on explosive plosives / shouts
        # Linearly scales below limiter_threshold; uses smooth tanh compression above
        over = np.abs(scaled) > self.limiter_threshold
        if np.any(over):
            signs = np.sign(scaled[over])
            magnitudes = np.abs(scaled[over])
            excess = magnitudes - self.limiter_threshold
            headroom = 32767.0 - self.limiter_threshold
            # Tanh compression for the excess amplitude
            compressed = self.limiter_threshold + headroom * np.tanh(excess / max(1.0, headroom))
            scaled[over] = signs * compressed

        return np.clip(scaled, -32768.0, 32767.0).astype(np.int16)
