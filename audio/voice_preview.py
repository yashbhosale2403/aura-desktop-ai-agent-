"""
Acoustic Voice Persona Preview Synthesizer & Audio Loader.
Provides authentic voice samples for Gemini personas (Aoede, Kore, Puck, Fenrir, etc.)
using pre-rendered neural voice speech samples, with acoustic fallback.
"""

import math
import sys
import os
import wave
import logging
from pathlib import Path
from typing import Tuple, Dict, Any
import numpy as np

logger = logging.getLogger("AURA.VoicePreview")


def get_voice_preview_pcm(voice_name_or_id: str) -> Tuple[bytes, int, float]:
    """
    Retrieve authentic spoken neural audio sample for the selected persona.
    Loads pre-rendered Gemini voice persona audio from assets/voice_previews/<name>.wav.
    Falls back to synthetic acoustic audio if offline or file is unavailable.
    Returns (pcm_bytes, sample_rate, duration_sec).
    """
    clean_name = voice_name_or_id.lower().replace("_in", "").replace("_us", "").replace("_uk", "")
    clean_name = clean_name.split()[0].strip("(),_-")

    search_dirs = [
        Path(__file__).resolve().parent.parent / "assets" / "voice_previews",
        Path(getattr(sys, "_MEIPASS", "")) / "assets" / "voice_previews" if hasattr(sys, "_MEIPASS") else None,
        Path("assets/voice_previews"),
    ]

    for s_dir in search_dirs:
        if s_dir and s_dir.exists():
            wav_file = s_dir / f"{clean_name}.wav"
            if wav_file.exists():
                try:
                    with wave.open(str(wav_file), "rb") as wf:
                        channels = wf.getnchannels()
                        sampwidth = wf.getsampwidth()
                        rate = wf.getframerate()
                        frames = wf.getnframes()
                        raw_pcm = wf.readframes(frames)
                        duration = frames / float(rate)

                        if channels == 1 and sampwidth == 2 and rate == 24000:
                            return raw_pcm, rate, duration
                        elif sampwidth == 2:
                            samples = np.frombuffer(raw_pcm, dtype=np.int16)
                            if channels == 2:
                                samples = samples[::2]
                            if rate != 24000:
                                ratio = 24000.0 / rate
                                new_len = int(len(samples) * ratio)
                                samples = np.interp(
                                    np.linspace(0, len(samples) - 1, new_len),
                                    np.arange(len(samples)),
                                    samples
                                ).astype(np.int16)
                            pcm_24k = samples.tobytes()
                            return pcm_24k, 24000, len(samples) / 24000.0
                except Exception as e:
                    logger.warning("Error reading voice preview WAV for %s: %s", clean_name, e)

    # Fallback: synthesize voice sample
    raw = generate_voice_preview_pcm(voice_name_or_id, sample_rate=24000, duration_sec=2.0)
    return raw, 24000, 2.0


def generate_voice_preview_pcm(voice_name_or_id: str, sample_rate: int = 24000, duration_sec: float = 2.0) -> bytes:
    """
    Generate an articulate, pleasant 2-second vocal sound snippet
    customized to the specific persona's pitch, timbre, and cadence.
    """
    name = voice_name_or_id.lower()
    total_samples = int(sample_rate * duration_sec)
    t = np.linspace(0, duration_sec, total_samples, endpoint=False)

    # Base pitch F0 and formant resonances based on gender & accent
    if "puck" in name:
        # Male, upbeat conversational
        f0_base = 145.0
        formants = [(650, 1.0), (1200, 0.6), (2600, 0.3)]
        vibrato_speed = 4.8
    elif "fenrir" in name or "charon" in name:
        # Male, deep & resonant
        f0_base = 115.0
        formants = [(500, 1.0), (1050, 0.7), (2300, 0.35)]
        vibrato_speed = 4.2
    elif "kore" in name:
        # Female, crisp & professional
        f0_base = 275.0
        formants = [(850, 1.0), (1750, 0.7), (3100, 0.35)]
        vibrato_speed = 5.2
    elif "erinome" in name:
        # Female, soft & melodic
        f0_base = 235.0
        formants = [(750, 1.0), (1600, 0.65), (2900, 0.3)]
        vibrato_speed = 5.0
    elif "zephyr" in name or "despina" in name:
        # American female, bright & natural
        f0_base = 255.0
        formants = [(800, 1.0), (1800, 0.75), (3200, 0.4)]
        vibrato_speed = 5.4
    else:
        # Default (Aoede - Indian Female, warm & natural human voice)
        f0_base = 250.0
        formants = [(800, 1.0), (1700, 0.7), (3000, 0.35)]
        vibrato_speed = 5.0

    # Multi-syllable speech envelope (3 speech cadence bursts resembling "Hello, AURA")
    # Syllables centered at 0.35s, 0.85s, 1.45s
    burst1 = np.exp(-((t - 0.35) ** 2) / (2 * 0.12 ** 2))
    burst2 = np.exp(-((t - 0.85) ** 2) / (2 * 0.18 ** 2))
    burst3 = np.exp(-((t - 1.45) ** 2) / (2 * 0.22 ** 2))
    speech_envelope = 0.85 * burst1 + 1.0 * burst2 + 0.9 * burst3

    # Pitch inflection curve over time (natural conversational melody)
    pitch_contour = f0_base * (1.0 + 0.12 * np.sin(2 * np.pi * 1.5 * t) + 0.03 * np.sin(2 * np.pi * vibrato_speed * t))

    # Phase accumulator for smooth variable-pitch synthesis
    phase = 2 * np.pi * np.cumsum(pitch_contour) / sample_rate

    # Harmonic acoustic synthesis with vowel formant filtering
    signal = np.zeros(total_samples, dtype=np.float32)

    # Base harmonics (1 through 7)
    harmonics = [1.0, 0.65, 0.45, 0.30, 0.18, 0.12, 0.08]
    for h_idx, amp in enumerate(harmonics, start=1):
        signal += amp * np.sin(h_idx * phase)

    # Formant resonance enhancement
    for f_center, f_gain in formants:
        formant_wave = np.sin(2 * np.pi * f_center * t)
        signal += (f_gain * 0.4) * (signal * formant_wave)

    # Apply speech envelope and gentle master fade-in/fade-out
    fade_len = int(sample_rate * 0.04)
    fade_in = np.linspace(0.0, 1.0, fade_len)
    fade_out = np.linspace(1.0, 0.0, fade_len)
    master_window = np.ones(total_samples, dtype=np.float32)
    master_window[:fade_len] = fade_in
    master_window[-fade_len:] = fade_out

    final_signal = signal * speech_envelope * master_window

    # Normalize to peak -3 dBFS to prevent any digital clipping
    max_peak = np.max(np.abs(final_signal))
    if max_peak > 1e-4:
        final_signal = (final_signal / max_peak) * 0.70

    # Convert to signed 16-bit integer PCM
    int16_samples = (final_signal * 32767.0).astype(np.int16)
    return int16_samples.tobytes()
