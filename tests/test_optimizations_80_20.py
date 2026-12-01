"""
Unit and regression tests for the 80/20 Performance & Resource Optimizations:
1. Auto-Sleep WebSocket when PC is idle > 5 minutes
2. Pause telemetry & background timers when window is minimized/hidden
3. Optimize audio pre-roll buffer from 350ms to 180ms
4. PyInstaller executable module stripping
5. Clear turn audio buffers on 'New Topic'
"""

import pytest
import asyncio
from unittest.mock import MagicMock, patch
from ai.gemini_live import GeminiLiveSession, get_system_idle_seconds
from ai.session_manager import GeminiSessionManager
from audio.audio_player import AudioPlayer
from audio.audio_stream import AudioStreamBuffer
from audio.microphone import MicrophoneManager
from settings.settings_manager import settings_manager, DEFAULT_SETTINGS
from controllers.push_to_talk import PushToTalkController, AssistantState


def test_system_idle_seconds_safe():
    """Verify get_system_idle_seconds returns a non-negative float without raising."""
    idle = get_system_idle_seconds()
    assert isinstance(idle, float)
    assert idle >= 0.0


def test_gemini_live_idle_sleep_and_wake():
    """Verify idle sleep state transitions and wake trigger."""
    rc = MagicMock()
    session = GeminiLiveSession(
        api_key="test_key",
        response_controller=rc
    )
    assert session._is_sleeping is False
    assert session.idle_sleep_timeout_sec == 300.0

    # Simulate entering idle sleep
    session._is_sleeping = True
    session._wake_event.clear()
    assert not session._wake_event.is_set()

    # Wake should clear flag and set event
    session.wake()
    assert session._is_sleeping is False
    assert session._wake_event.is_set()


def test_session_manager_wake_session():
    """Verify GeminiSessionManager dispatches wake to live session."""
    rc = MagicMock()
    cm = MagicMock()
    sm = GeminiSessionManager(response_controller=rc, credential_manager=cm)
    
    mock_live = MagicMock()
    sm._live_session = mock_live
    mock_loop = MagicMock()
    sm._loop = mock_loop

    sm.wake_session()
    mock_loop.call_soon_threadsafe.assert_called_once_with(mock_live.wake)


def test_audio_preroll_defaults_to_180ms():
    """Verify pre-roll buffer is tuned to 180ms across settings and audio components."""
    # Settings default schema
    assert DEFAULT_SETTINGS["audio"]["pre_roll_ms"] == 180

    # AudioStreamBuffer default
    buf = AudioStreamBuffer()
    assert buf.pre_roll_ms == 180
    assert buf.max_pre_roll_bytes == 180 * 32  # 16000 * 2 / 1000 = 32 bytes/ms

    # MicrophoneManager default
    mic = MicrophoneManager()
    assert mic.stream_buffer.pre_roll_ms == 180


def test_audio_player_clear_turn_buffers():
    """Verify clearing turn buffers flushes replay and active caches completely."""
    player = AudioPlayer()
    player._last_turn_audio = bytearray(b"dummy_answer_pcm_data_24khz")
    player._current_turn_audio = bytearray(b"in_flight_turn_pcm")
    player._queue.append(b"queued_chunk")
    assert player.has_replay_audio() is True

    player.clear_turn_buffers()

    assert player.has_replay_audio() is False
    assert len(player._last_turn_audio) == 0
    assert len(player._current_turn_audio) == 0
    assert len(player._queue) == 0


def test_controller_reset_topic_flushes_audio_buffers():
    """Verify controller.reset_topic invokes clear_turn_buffers on audio player."""
    mock_mic = MagicMock()
    mock_player = MagicMock()
    mock_sm = MagicMock()
    mock_chime = MagicMock()

    controller = PushToTalkController(
        microphone=mock_mic,
        audio_player=mock_player,
        session_manager=mock_sm,
        chime_player=mock_chime
    )

    controller.reset_topic()

    mock_player.clear_turn_buffers.assert_called_once()
    mock_sm.wake_session.assert_called_once()
    mock_sm.reset_context.assert_called_once()
    assert controller.current_state == AssistantState.IDLE


def test_main_window_pauses_telemetry_when_hidden(qapp):
    """Verify MainWindow pauses telemetry timer when hidden and resumes when shown."""
    from ui.main_window import MainWindow

    mock_controller = MagicMock()
    mock_controller.current_state = AssistantState.IDLE
    mock_controller.status_message = "Ready"

    window = MainWindow(mock_controller)
    try:
        window.show()
        assert window.telemetry_timer.isActive() is True

        window.hide()
        assert window.telemetry_timer.isActive() is False

        window.show()
        assert window.telemetry_timer.isActive() is True
    finally:
        window.telemetry_timer.stop()
        window.close()


def test_voice_orb_pauses_animation_when_hidden(qapp):
    """Verify VoiceOrbWidget stops 33 FPS timer when hidden and resumes when shown."""
    from ui.voice_orb_widget import VoiceOrbWidget

    orb = VoiceOrbWidget()
    try:
        orb.show()
        assert orb._timer.isActive() is True

        orb.hide()
        assert orb._timer.isActive() is False

        orb.show()
        assert orb._timer.isActive() is True
    finally:
        orb._timer.stop()
        orb.close()
