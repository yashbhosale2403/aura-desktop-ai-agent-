"""
Unit Tests for Audio Engine: Resampling, Level Metering, Filtering,
Pre-roll Buffering, and Instant Interruption Playback.
"""

import pytest
import numpy as np
from unittest.mock import MagicMock
from audio.audio_processor import AudioProcessor, TARGET_SAMPLE_RATE
from audio.noise_suppression import NoiseSuppressor
from audio.audio_stream import AudioStreamBuffer
from audio.audio_player import AudioPlayer


def test_audio_processor_48k_to_16k_resample():
    """Verify exact 3:1 integer decimation from 48kHz to 16kHz."""
    proc = AudioProcessor(source_sample_rate=48000)
    samples_48k = np.random.randint(-10000, 10000, size=2400, dtype=np.int16)
    out_bytes, dbfs, clip = proc.process_input_frame(samples_48k.tobytes(), gain=1.0)
    out_samples = np.frombuffer(out_bytes, dtype=np.int16)

    assert len(out_samples) == 800  # 2400 / 3 = 800
    assert clip is False
    assert -60.0 <= dbfs <= 0.0


def test_audio_processor_gain_and_clipping():
    proc = AudioProcessor(source_sample_rate=16000)
    # 20,000 amplitude with 2.0x gain should clip to 32767
    samples = np.full(100, 20000, dtype=np.int16)
    out_bytes, dbfs, clip = proc.process_input_frame(samples.tobytes(), gain=2.0)
    out_samples = np.frombuffer(out_bytes, dtype=np.int16)

    assert clip is True
    assert np.max(out_samples) == 32767


def test_noise_suppression_and_silence():
    suppressor = NoiseSuppressor(sample_rate=16000, gate_threshold_db=-45.0)

    # 1. Pure silence
    silent_pcm = (np.zeros(16000, dtype=np.int16)).tobytes()
    assert suppressor.is_silent_turn(silent_pcm) is True

    # 2. Loud speech simulation (amplitude 15000)
    t = np.linspace(0, 1, 16000, endpoint=False)
    speech = (np.sin(2 * np.pi * 300 * t) * 15000).astype(np.int16)
    assert suppressor.is_silent_turn(speech.tobytes()) is False

    # 3. Highpass filter should attenuate 40Hz sub-rumble significantly
    rumble = (np.sin(2 * np.pi * 40 * t) * 10000).astype(np.int16)
    filtered = suppressor.process(rumble, enable_gate=False)
    rumble_rms_before = np.sqrt(np.mean(rumble.astype(float)**2))
    rumble_rms_after = np.sqrt(np.mean(filtered.astype(float)**2))
    assert rumble_rms_after < (rumble_rms_before * 0.5), "Highpass filter should cut 40Hz rumble"


def test_audio_stream_pre_roll():
    """Verify pre-roll buffer bounds and turn draining."""
    buf = AudioStreamBuffer(pre_roll_ms=200)

    # 200ms = 6400 bytes
    chunk = b"\x01\x00" * 320  # 640 bytes (20ms)

    # Push 20 chunks (400ms)
    for _ in range(20):
        buf.push_idle_frame(chunk)

    # Max capacity should not exceed 6400 bytes
    assert buf._pre_roll_total_bytes <= 6400

    # Start turn
    buf.start_turn()
    assert buf.is_active is True

    # Pre-roll data is the first frame
    frame = buf.pop_frame()
    assert frame is not None
    assert len(frame) == 6400

    # End turn
    total = buf.end_turn()
    assert buf.is_active is False
    assert len(total) == 6400


def test_audio_player_instant_interruption():
    """Verify player clears queue instantly on interrupt."""
    player = AudioPlayer()
    try:
        # Queue some fake audio chunks
        player.play_chunk(b"\x00\x01" * 1000)
        player.play_chunk(b"\x00\x02" * 1000)

        assert len(player._queue) == 2

        # Call instant interruption
        player.interrupt()

        assert len(player._queue) == 0
        assert player.is_playing() is False
    finally:
        player.stop()


def test_microphone_on_demand_lifecycle(monkeypatch):
    """Verify microphone hardware stream is strictly closed while idle and released upon turn end."""
    from audio.microphone import MicrophoneManager
    from unittest.mock import MagicMock

    mock_stream = MagicMock()
    monkeypatch.setattr("sounddevice.RawInputStream", lambda **kwargs: mock_stream)
    monkeypatch.setattr("sounddevice.query_devices", lambda idx, kind: {"default_samplerate": 16000})

    levels_received = []
    mic = MicrophoneManager(
        strict_privacy_mode=True,
        on_level_update=lambda dbfs, clip: levels_received.append((dbfs, clip))
    )

    # 1. Initially idle - stream must NOT be active when strict_privacy_mode is True
    assert mic._stream is None
    assert mic._running is False

    # 2. Start recording turn -> stream is created and started
    mic.start_recording_turn()
    assert mic._stream is not None
    assert mic._running is True
    mock_stream.start.assert_called_once()

    # 3. End recording turn -> stream is stopped, closed, and reset to None
    mic.end_recording_turn()
    assert mic._stream is None
    assert mic._running is False
    mock_stream.stop.assert_called_once()
    mock_stream.close.assert_called_once()

    # 4. Listener should have received -60 dBFS reset
    assert (-60.0, False) in levels_received


def test_microphone_warm_stream_and_pre_roll(monkeypatch):
    """Verify warm microphone stream preserves pre-roll buffer across turns in standard mode."""
    from audio.microphone import MicrophoneManager
    mock_stream = MagicMock()
    monkeypatch.setattr("sounddevice.RawInputStream", lambda **kwargs: mock_stream)
    monkeypatch.setattr("sounddevice.query_devices", lambda idx, kind: {"default_samplerate": 16000})

    mic = MicrophoneManager(strict_privacy_mode=False)
    mic.start()
    assert mic._running is True
    assert mic._stream is not None

    # Start turn -> active
    mic.start_recording_turn()
    assert mic.stream_buffer.is_active is True

    # End turn -> stream stays warm because strict_privacy_mode is False
    mic.end_recording_turn()
    assert mic._running is True
    assert mic._stream is not None


def test_chime_player_synthesis_and_volume():
    """Verify Apple-style earcons are synthesized at 48kHz with smooth envelopes."""
    from audio.chime_player import ChimePlayer

    player = ChimePlayer(enabled=True, volume=0.5, sound_style="apple_chime", sample_rate=48000)

    # 1. Activation chime: ~170ms
    act_wave = player._activation_wave
    assert len(act_wave) > 0
    duration_ms = (len(act_wave) / 48000) * 1000
    assert 150 <= duration_ms <= 220
    assert np.max(np.abs(act_wave)) <= 1.01

    # 2. Answer ready chime: ~150ms
    ans_wave = player._answer_wave
    assert len(ans_wave) > 0
    ans_duration_ms = (len(ans_wave) / 48000) * 1000
    assert 120 <= ans_duration_ms <= 180
    assert np.max(np.abs(ans_wave)) <= 1.01

    # 3. Volume and enable/disable
    player.set_volume(0.8)
    assert player.volume == 0.8
    player.set_volume(1.5)  # clamp to 1.0
    assert player.volume == 1.0
    player.set_volume(-0.5)  # clamp to 0.0
    assert player.volume == 0.0

    player.set_enabled(False)
    assert player.enabled is False
    player.set_enabled(True)
    assert player.enabled is True


def test_chime_player_playback_dispatch(monkeypatch):
    """Verify play_activation and play_answer_ready call sounddevice without errors."""
    from audio.chime_player import ChimePlayer
    from unittest.mock import MagicMock

    mock_play = MagicMock()
    mock_stop = MagicMock()
    monkeypatch.setattr("sounddevice.play", mock_play)
    monkeypatch.setattr("sounddevice.stop", mock_stop)

    player = ChimePlayer(enabled=True, volume=0.6)
    player.play_activation()
    player.play_answer_ready()

    # Small sleep to allow background daemon thread to call sd.play
    import time
    time.sleep(0.05)

    assert mock_play.call_count == 2
    player.stop()
    mock_stop.assert_called_once()


def test_speed_modifier_passthrough_and_scaling():
    """Verify SOLA time-scale modification preserves pitch and scales duration."""
    from audio.speed_modifier import StreamingSpeedModifier

    sr = 24000
    t = np.linspace(0, 1.0, sr, endpoint=False)
    # Generate 1.0s sine wave
    sine_pcm = (np.sin(2 * np.pi * 300 * t) * 12000).astype(np.int16).tobytes()

    # 1.0x speed -> perfect identity pass-through
    mod_10 = StreamingSpeedModifier(sr, 1.0)
    out_10 = mod_10.process(sine_pcm)
    assert out_10 == sine_pcm

    # 1.25x speed -> ~0.80s output
    mod_125 = StreamingSpeedModifier(sr, 1.25)
    chunk_size = 2400
    chunks_125 = []
    for i in range(0, len(sine_pcm), chunk_size):
        chunk = mod_125.process(sine_pcm[i:i+chunk_size])
        if chunk:
            chunks_125.append(chunk)
    tail = mod_125.flush()
    if tail:
        chunks_125.append(tail)
    all_125 = b"".join(chunks_125)
    samples_125 = np.frombuffer(all_125, dtype=np.int16)
    duration_125 = len(samples_125) / sr
    assert 0.75 <= duration_125 <= 0.85

    # 1.5x speed -> ~0.67s output
    mod_15 = StreamingSpeedModifier(sr, 1.5)
    chunks_15 = []
    for i in range(0, len(sine_pcm), chunk_size):
        chunk = mod_15.process(sine_pcm[i:i+chunk_size])
        if chunk:
            chunks_15.append(chunk)
    tail15 = mod_15.flush()
    if tail15:
        chunks_15.append(tail15)
    all_15 = b"".join(chunks_15)
    samples_15 = np.frombuffer(all_15, dtype=np.int16)
    duration_15 = len(samples_15) / sr
    assert 0.60 <= duration_15 <= 0.72


def test_audio_player_playback_speed_setting():
    """Verify AudioPlayer handles speed changes and dispatches modified chunks."""
    from audio.audio_player import AudioPlayer

    player = AudioPlayer(playback_speed=1.0)
    assert player.playback_speed == 1.0

    player.set_playback_speed(1.25)
    assert player.playback_speed == 1.25
    assert player._speed_modifier.speed == 1.25

    player.set_playback_speed(1.5)
    assert player.playback_speed == 1.5

    # Test speed clamped
    player.set_playback_speed(3.0)
    assert player.playback_speed == 2.0
    player.set_playback_speed(0.1)
    assert player.playback_speed == 0.5




