"""
Apple-Style Audio Chimes and Feedback Sounds (Earcons) for AURA.
Synthesizes and plays gentle, high-fidelity acoustic audio tones for:
1. Push-to-Talk Activation: Multiple configurable feedback sounds (Subtle Beep, Tech Pulse, Apple Chime, Crystal Bell, Minimal Click).
2. Agent Startup: Friendly harmonic greeting chord confirming AURA is ready.
3. Answer Ready: Sparkling crystal confirmation bell signaling the vocal response is ready.

Designed for full-screen games, coding IDEs, and eyes-free voice interactions.
"""

import time
import logging
import threading
import numpy as np
import sounddevice as sd
from typing import Optional, List, Dict

logger = logging.getLogger("AURA.ChimePlayer")

SAMPLE_RATE = 48000

# Available sound feedback profiles
CHIME_SOUND_OPTIONS: List[Dict[str, str]] = [
    {
        "id": "subtle_beep",
        "name": "Modern Subtle Beep",
        "desc": "Crisp 45ms soft sine blip (clean & unobtrusive)",
    },
    {
        "id": "tech_pulse",
        "name": "Classic Tech Pulse",
        "desc": "Double staccato chirp (988Hz → 1318Hz)",
    },
    {
        "id": "apple_chime",
        "name": "Apple Acoustic Chime",
        "desc": "Warm rising two-tone chord (E5 → A5)",
    },
    {
        "id": "crystal_bell",
        "name": "Crystal Bell",
        "desc": "Resonant 1046Hz harmonic crystal chime",
    },
    {
        "id": "tactile_click",
        "name": "Minimal Tactile Click",
        "desc": "Ultra-short 22ms acoustic snap",
    },
]


class ChimePlayer:
    """Non-blocking player for high-fidelity acoustic earcons and feedback sounds."""

    def __init__(
        self,
        device_index: Optional[int] = None,
        enabled: bool = True,
        volume: float = 0.6,
        sound_style: str = "subtle_beep",
        startup_sound_enabled: bool = True,
        sample_rate: int = SAMPLE_RATE
    ):
        self.device_index = device_index
        self.enabled = enabled
        self.volume = max(0.0, min(1.0, float(volume)))
        self.sound_style = sound_style
        self.startup_sound_enabled = startup_sound_enabled
        self.sample_rate = sample_rate

        self._lock = threading.Lock()
        self._sound_waves: Dict[str, np.ndarray] = {}
        self._startup_wave: np.ndarray = np.zeros(0, dtype=np.float32)
        self._answer_wave: np.ndarray = np.zeros(0, dtype=np.float32)

        # Pre-synthesize all sounds into memory for instantaneous zero-latency playback
        self._synthesize_all_sounds()

    @property
    def _activation_wave(self) -> np.ndarray:
        """Backwards compatibility property returning the active sound style waveform."""
        return self._sound_waves.get(self.sound_style, np.zeros(0, dtype=np.float32))

    def _synthesize_all_sounds(self):
        """Synthesize pure mathematical acoustic waveforms with smooth envelopes and harmonics."""
        sr = self.sample_rate

        # -------------------------------------------------------------
        # 1. Subtle Beep (Modern, soft sine pulse, 45ms at 880Hz)
        # -------------------------------------------------------------
        d_sb = 0.045
        t_sb = np.linspace(0, d_sb, int(sr * d_sb), False)
        env_sb = np.sin(np.pi * t_sb / d_sb) ** 1.8
        w_sb = (
            np.sin(2 * np.pi * 880.0 * t_sb) +
            0.15 * np.sin(2 * np.pi * 1760.0 * t_sb)
        ) * env_sb
        w_sb = w_sb / np.max(np.abs(w_sb))
        self._sound_waves["subtle_beep"] = w_sb.astype(np.float32)

        # -------------------------------------------------------------
        # 2. Classic Tech Pulse (Double staccato chirp 988Hz -> 1318Hz)
        # -------------------------------------------------------------
        d_p = 0.024
        d_gap = 0.012
        t_p = np.linspace(0, d_p, int(sr * d_p), False)
        env_p = np.sin(np.pi * t_p / d_p) ** 1.5
        p1 = (np.sin(2 * np.pi * 987.77 * t_p) + 0.12 * np.sin(2 * np.pi * 1975.5 * t_p)) * env_p
        p2 = (np.sin(2 * np.pi * 1318.51 * t_p) + 0.16 * np.sin(2 * np.pi * 2637.0 * t_p)) * env_p
        gap = np.zeros(int(sr * d_gap), dtype=np.float32)
        w_tp = np.concatenate([p1, gap, p2])
        w_tp = w_tp / np.max(np.abs(w_tp))
        self._sound_waves["tech_pulse"] = w_tp.astype(np.float32)

        # -------------------------------------------------------------
        # 3. Apple Acoustic Chime (Rising two-tone chord E5 -> A5)
        # -------------------------------------------------------------
        d1 = 0.065
        d2 = 0.115
        overlap = 0.010
        t1 = np.linspace(0, d1, int(sr * d1), False)
        env1 = np.sin(np.pi * t1 / d1) ** 1.6
        w1 = (
            np.sin(2 * np.pi * 659.25 * t1) +
            0.20 * np.sin(2 * np.pi * 1318.50 * t1) +
            0.05 * np.sin(2 * np.pi * 1977.75 * t1)
        ) * env1

        t2 = np.linspace(0, d2, int(sr * d2), False)
        attack2 = np.minimum(t2 / 0.006, 1.0)
        decay2 = np.exp(-t2 * 24.0)
        env2 = attack2 * decay2
        w2 = (
            np.sin(2 * np.pi * 880.00 * t2) +
            0.22 * np.sin(2 * np.pi * 1760.00 * t2) +
            0.08 * np.sin(2 * np.pi * 2640.00 * t2)
        ) * env2

        offset2 = int(sr * (d1 - overlap))
        total_len = max(len(w1), offset2 + len(w2))
        act = np.zeros(total_len, dtype=np.float32)
        act[:len(w1)] += w1
        act[offset2:offset2 + len(w2)] += w2
        act = act / np.max(np.abs(act))
        self._sound_waves["apple_chime"] = act.astype(np.float32)

        # -------------------------------------------------------------
        # 4. Crystal Bell (Resonant 1046Hz harmonic crystal chime, 120ms)
        # -------------------------------------------------------------
        d_cb = 0.120
        t_cb = np.linspace(0, d_cb, int(sr * d_cb), False)
        attack_cb = np.minimum(t_cb / 0.003, 1.0)
        decay_cb = np.exp(-t_cb * 26.0)
        env_cb = attack_cb * decay_cb
        w_cb = (
            0.75 * np.sin(2 * np.pi * 1046.50 * t_cb) +
            0.25 * np.sin(2 * np.pi * 1567.98 * t_cb) +
            0.12 * np.sin(2 * np.pi * 2093.00 * t_cb)
        ) * env_cb
        w_cb = w_cb / np.max(np.abs(w_cb))
        self._sound_waves["crystal_bell"] = w_cb.astype(np.float32)

        # -------------------------------------------------------------
        # 5. Minimal Tactile Click (Ultra-short 22ms acoustic snap)
        # -------------------------------------------------------------
        d_tc = 0.022
        t_tc = np.linspace(0, d_tc, int(sr * d_tc), False)
        env_tc = np.exp(-t_tc * 160.0)
        w_tc = (
            np.sin(2 * np.pi * 1200.0 * t_tc) +
            0.40 * np.sin(2 * np.pi * 2400.0 * t_tc)
        ) * env_tc
        w_tc = w_tc / np.max(np.abs(w_tc))
        self._sound_waves["tactile_click"] = w_tc.astype(np.float32)

        # -------------------------------------------------------------
        # 6. Agent Startup Greeting Sound (Rising triad C5 -> E5 -> G5)
        # -------------------------------------------------------------
        d_st_step = 0.045
        t_st_step = np.linspace(0, d_st_step, int(sr * d_st_step), False)
        c5 = np.sin(2 * np.pi * 523.25 * t_st_step) * (np.sin(np.pi * t_st_step / d_st_step) ** 1.4)
        e5 = np.sin(2 * np.pi * 659.25 * t_st_step) * (np.sin(np.pi * t_st_step / d_st_step) ** 1.4)
        g5_dur = 0.110
        t_g5 = np.linspace(0, g5_dur, int(sr * g5_dur), False)
        g5 = (
            np.sin(2 * np.pi * 783.99 * t_g5) +
            0.20 * np.sin(2 * np.pi * 1567.98 * t_g5)
        ) * (np.minimum(t_g5 / 0.004, 1.0) * np.exp(-t_g5 * 18.0))
        w_st = np.concatenate([c5, e5, g5])
        w_st = w_st / np.max(np.abs(w_st))
        self._startup_wave = w_st.astype(np.float32)

        # -------------------------------------------------------------
        # 7. Answer Ready Chime (Sparkling crystal confirmation bell)
        # -------------------------------------------------------------
        d_ans = 0.150
        t_ans = np.linspace(0, d_ans, int(sr * d_ans), False)
        attack_ans = np.minimum(t_ans / 0.004, 1.0)
        decay_ans = np.exp(-t_ans * 22.0)
        env_ans = attack_ans * decay_ans
        ans = (
            0.75 * np.sin(2 * np.pi * 1046.50 * t_ans) +
            0.25 * np.sin(2 * np.pi * 1567.98 * t_ans) +
            0.10 * np.sin(2 * np.pi * 2093.00 * t_ans)
        ) * env_ans
        ans = ans / np.max(np.abs(ans))
        self._answer_wave = ans.astype(np.float32)

        logger.debug(
            "Synthesized %d sound options (Default: %s, Rate: %d Hz).",
            len(self._sound_waves),
            self.sound_style,
            sr
        )

    def play_activation(self):
        """Play selected activation feedback sound asynchronously."""
        if not self.enabled or self.volume <= 0.001:
            return
        wave = self._sound_waves.get(self.sound_style)
        if wave is None or len(wave) == 0:
            wave = self._sound_waves.get("subtle_beep")
        if wave is not None:
            self._play_async(wave, tag=f"Activation-{self.sound_style}")

    def play_startup(self):
        """Play gentle startup sound when agent starts and is ready."""
        if not self.enabled or not self.startup_sound_enabled or self.volume <= 0.001:
            return
        if len(self._startup_wave) > 0:
            self._play_async(self._startup_wave, tag="Startup")

    def play_answer_ready(self):
        """Play sparkling crystal confirmation earcon asynchronously."""
        if not self.enabled or self.volume <= 0.001:
            return
        self._play_async(self._answer_wave, tag="AnswerReady")

    def play_preview(self, style: Optional[str] = None):
        """Preview any sound style immediately (used in Settings preview)."""
        target_style = style or self.sound_style
        wave = self._sound_waves.get(target_style)
        if wave is not None and len(wave) > 0:
            self._play_async(wave, tag=f"Preview-{target_style}")

    def set_sound_style(self, style: str):
        """Update active sound feedback style."""
        with self._lock:
            if style in self._sound_waves:
                self.sound_style = style
                logger.info("ChimePlayer sound style set to: %s", style)

    def set_startup_sound_enabled(self, enabled: bool):
        """Enable or disable startup sound feedback."""
        with self._lock:
            self.startup_sound_enabled = bool(enabled)
        logger.info("ChimePlayer startup sound enabled: %s", self.startup_sound_enabled)

    def _play_async(self, wave: np.ndarray, tag: str = ""):
        """Scale waveform by current volume and dispatch to sounddevice in background thread."""
        with self._lock:
            vol = self.volume
            dev = self.device_index
            sr = self.sample_rate

        if len(wave) == 0:
            return

        # Scale float32 (-1.0 .. 1.0) to int16 PCM
        scaled_pcm = (wave * vol * 32767.0).astype(np.int16)

        def _worker():
            try:
                sd.play(scaled_pcm, samplerate=sr, device=dev)
            except Exception as e:
                logger.debug("Chime playback notice (%s): %s", tag, e)

        thread = threading.Thread(target=_worker, name=f"ChimePlay-{tag}", daemon=True)
        thread.start()

    def stop(self):
        """Stop any actively sounding chime immediately."""
        try:
            sd.stop()
        except Exception:
            pass

    def set_enabled(self, enabled: bool):
        """Enable or disable earcon playback."""
        with self._lock:
            self.enabled = bool(enabled)
        logger.info("ChimePlayer enabled set to: %s", self.enabled)

    def set_volume(self, volume: float):
        """Adjust chime volume level (0.0 to 1.0)."""
        with self._lock:
            self.volume = max(0.0, min(1.0, float(volume)))
        logger.info("ChimePlayer volume set to: %.2f", self.volume)

    def set_device(self, device_index: Optional[int]):
        """Update audio output device."""
        with self._lock:
            self.device_index = device_index
        logger.info("ChimePlayer output device set to: %s", device_index)


# Module-level singleton
_instance: Optional[ChimePlayer] = None


def get_chime_player() -> ChimePlayer:
    global _instance
    if _instance is None:
        _instance = ChimePlayer()
    return _instance
