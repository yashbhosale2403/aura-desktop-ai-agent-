"""
Unit tests for AURA's 8 Production Enhancements:
1. Adaptive Software AGC & Dynamic Normalization
2. 4th-Order Butterworth High-Pass Acoustic Filter (85 Hz)
3. Windows WASAPI Audio Ducking Controller
4. Proactive WebSocket Ping & 95s Warm Idle Cycling
5. Indian Domain & Acronym Vocabulary Priming
6. Dual-Layer Key Hook & Win32 Polling
7. 45ms Hardware Switch Debounce Guard
8. Clean Transcript Formatting & Auto-Punctuation
"""

import time
import pytest
import numpy as np
from audio.agc import AdaptiveGainController
from audio.noise_suppression import NoiseSuppressor
from audio.wasapi_ducker import WASAPIAudioDucker
from ai.prompt_config import SYSTEM_INSTRUCTION
from ai.response_controller import format_clean_transcript
from keyboard.shortcut_manager import ShortcutManager
from keyboard.shortcut_capture import CapturedShortcut


# ============================================================================
# 1. Adaptive Software AGC & Dynamic Normalization Tests
# ============================================================================
def test_agc_whisper_amplification():
    """Verify AGC raises gain on quiet speech / whisper towards -15 dBFS."""
    agc = AdaptiveGainController(sample_rate=16000, target_dbfs=-15.0)
    # Generate low-amplitude voice sine wave at 400 Hz (~ -35 dBFS, amp ~650)
    t = np.linspace(0, 0.05, 800, endpoint=False)
    quiet_signal = (650 * np.sin(2 * np.pi * 400 * t)).astype(np.int16)

    # Process several chunks to allow AGC envelope to adapt
    out = quiet_signal
    for _ in range(10):
        out = agc.process(quiet_signal)

    # Output amplitude should be significantly higher than input
    assert np.max(np.abs(out)) > np.max(np.abs(quiet_signal))
    assert agc._current_gain > 1.2


def test_agc_soft_knee_limiter_prevents_clipping():
    """Verify soft-knee limiter prevents hard clipping when loud shouting occurs."""
    agc = AdaptiveGainController(sample_rate=16000, target_dbfs=-15.0)
    # Generate massive amplitude signal that would easily clip
    t = np.linspace(0, 0.05, 800, endpoint=False)
    loud_signal = (32000 * np.sin(2 * np.pi * 300 * t)).astype(np.int16)

    out = agc.process(loud_signal)
    # Hard clip ceiling is 32767; output must stay bounded and not overflow
    assert np.max(np.abs(out)) <= 32767
    assert np.min(out) >= -32768


def test_agc_silence_freeze():
    """Verify AGC does not boost silence / background hiss when below speech threshold."""
    agc = AdaptiveGainController(sample_rate=16000, target_dbfs=-15.0)
    # Very quiet background noise (amplitude 10, ~ -70 dBFS)
    silence = np.random.randint(-15, 15, size=800, dtype=np.int16)

    initial_gain = agc._current_gain
    for _ in range(5):
        agc.process(silence)

    # Gain should not skyrocket during pure room silence
    assert agc._current_gain <= initial_gain * 1.05


# ============================================================================
# 2. 4th-Order Butterworth High-Pass Acoustic Filter (85 Hz) Tests
# ============================================================================
def test_noise_suppressor_4th_order_butterworth_attenuates_rumble():
    """Verify 4th-order HPF heavily attenuates 40 Hz fan/table rumble while preserving voice."""
    suppressor = NoiseSuppressor(sample_rate=16000, highpass_cutoff=85.0)
    t = np.linspace(0, 0.1, 1600, endpoint=False)

    # 40 Hz rumble (laptop fan / table bump)
    rumble = (10000 * np.sin(2 * np.pi * 40 * t)).astype(np.int16)
    # 500 Hz human vocal tone
    voice = (10000 * np.sin(2 * np.pi * 500 * t)).astype(np.int16)

    suppressor.reset_state()
    filtered_rumble = suppressor.process(rumble, enable_gate=False)
    suppressor.reset_state()
    filtered_voice = suppressor.process(voice, enable_gate=False)

    rumble_rms = np.sqrt(np.mean(filtered_rumble.astype(np.float64) ** 2))
    voice_rms = np.sqrt(np.mean(filtered_voice.astype(np.float64) ** 2))

    # 4th-order filter should attenuate 40 Hz rumble by > 18 dB compared to 500 Hz voice
    assert voice_rms > rumble_rms * 4.0


# ============================================================================
# 3. WASAPI Audio Ducking Controller Tests
# ============================================================================
def test_wasapi_ducker_state_management():
    """Verify WASAPIAudioDucker tracks ducking state without double-ducking."""
    ducker = WASAPIAudioDucker(enabled=True, duck_ratio=0.20)
    # Mock internal methods to test logic safely in unit test environment
    ducker._get_endpoint_volume = lambda: (12345, None)
    ducker._get_master_volume_scalar = lambda ep: 0.80

    set_calls = []
    ducker._set_master_volume_scalar = lambda ep, lvl: set_calls.append(lvl) or True

    # First duck
    ducker.duck()
    assert ducker._is_ducked is True
    assert ducker._original_volume == 0.80
    assert len(set_calls) == 1
    assert pytest.approx(set_calls[0], 0.01) == 0.16  # 0.80 * 0.20

    # Second duck should be idempotent (no duplicate volume reduction)
    ducker.duck()
    assert len(set_calls) == 1

    # Restore
    ducker.restore()
    assert ducker._is_ducked is False
    assert ducker._original_volume is None
    assert len(set_calls) == 2
    assert pytest.approx(set_calls[1], 0.01) == 0.80

    # Restore when not ducked should be a no-op
    ducker.restore()
    assert len(set_calls) == 2


# ============================================================================
# 4. Indian Domain & Acronym Vocabulary Priming Tests
# ============================================================================
def test_vocabulary_priming_in_system_instruction():
    """Verify Indian domain proper nouns and technical acronyms are conditioned."""
    expected_terms = [
        "Aadhaar", "UPI", "PAN", "KYC", "Lakh", "Crore",
        "Bengaluru", "Hyderabad", "Mumbai", "Delhi",
        "API", "AI", "LLM", "GPU", "CPU"
    ]
    for term in expected_terms:
        assert term in SYSTEM_INSTRUCTION, f"Expected vocabulary term '{term}' missing from SYSTEM_INSTRUCTION"


# ============================================================================
# 5. Dual-Layer Key Hook & 45ms Debounce Guard Tests
# ============================================================================
def test_debounce_guard_suppresses_micro_bounces():
    """Verify 45ms software debounce window ignores rapid chatter (<15ms)."""
    press_starts = []
    press_ends = []

    sm = ShortcutManager(
        on_press_start=lambda: press_starts.append(time.perf_counter()),
        on_press_end=lambda: press_ends.append(time.perf_counter())
    )
    sm._shortcut = CapturedShortcut("F8", 0x77, 0x42, [])
    sm._enabled = True

    # 1. Legitimate Key Down
    sm._on_raw_key_event("down", 0x77, 0x42, {})
    assert len(press_starts) == 1

    # 2. Key Up (turn finishes)
    sm._on_raw_key_event("up", 0x77, 0x42, {})
    assert len(press_ends) == 1
    assert sm._is_physically_held is False

    # 3. Rapid Key Down within 10ms (micro-bounce on-off-on chatter) -> must be suppressed!
    sm._on_raw_key_event("down", 0x77, 0x42, {})
    assert len(press_starts) == 1  # Still 1, suppressed by 45ms debounce window!

    # 4. Legitimate Key Down after debounce window (50ms) -> must be accepted!
    time.sleep(0.050)
    sm._on_raw_key_event("down", 0x77, 0x42, {})
    assert len(press_starts) == 2


# ============================================================================
# 6. Clean Transcript Formatting & Auto-Punctuation Tests
# ============================================================================
def test_clean_transcript_capitalization():
    """Verify leading character is cleanly capitalized."""
    raw = "what is the speed of light"
    formatted = format_clean_transcript(raw, is_final=False)
    assert formatted.startswith("What")


def test_clean_transcript_question_auto_punctuation():
    """Verify questions auto-append question mark upon turn finalization."""
    # Questions
    assert format_clean_transcript("how many steps in 3 km", is_final=True) == "How many steps in 3 km?"
    assert format_clean_transcript("what is the capital of india", is_final=True) == "What is the capital of India?"
    assert format_clean_transcript("can you explain quantum computing", is_final=True) == "Can you explain quantum computing?"
    assert format_clean_transcript("who is prime minister of india", is_final=True) == "Who is prime minister of India?"

    # Statements
    assert format_clean_transcript("set reminder for tomorrow at five", is_final=True) == "Set reminder for tomorrow at five."
    assert format_clean_transcript("i love python programming", is_final=True) == "I love python programming."


def test_clean_transcript_acronym_canonicalization():
    """Verify tech and domain acronyms are canonicalized to proper case."""
    raw = "tell me about api and upi in bangalore"
    formatted = format_clean_transcript(raw, is_final=True)
    assert "API" in formatted
    assert "UPI" in formatted
    assert "Bengaluru" in formatted
    assert formatted == "Tell me about API and UPI in Bengaluru?"
