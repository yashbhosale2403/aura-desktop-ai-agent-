"""
Integration test for consecutive Push-to-Talk turns, settings listener preservation,
and audio output stream lifecycle.
"""

import time
import pytest
from unittest.mock import MagicMock, patch
from audio.microphone import MicrophoneManager
from audio.audio_player import AudioPlayer
from ai.response_controller import ResponseController
from controllers.push_to_talk import PushToTalkController, AssistantState


def test_level_listener_preservation_when_settings_toggled():
    """Verify that opening/closing settings never severs application-level mic meter updates."""
    app_levels = []
    settings_levels = []

    mic = MicrophoneManager()
    
    # Application registers listener
    app_cb = lambda dbfs, clip: app_levels.append(dbfs)
    mic.add_level_listener(app_cb)

    # Settings dialog opens and registers listener
    settings_cb = lambda dbfs, clip: settings_levels.append(dbfs)
    mic.add_level_listener(settings_cb)

    # Simulate mic audio callback
    fake_frame = b"\x10\x00" * 400
    mic._input_callback(fake_frame, 400, None, None)

    assert len(app_levels) > 0, "Application should have received dBFS update"
    assert len(settings_levels) > 0, "Settings should have received dBFS update"

    # Settings dialog closes
    mic.remove_level_listener(settings_cb)

    # Force another update
    time.sleep(0.04)
    app_levels_before = len(app_levels)
    mic._input_callback(fake_frame, 400, None, None)

    assert len(app_levels) > app_levels_before, "Application listener must remain active after Settings closes"


def test_audio_player_stops_output_stream_when_idle():
    """Verify that AudioPlayer stops its stream when playback finishes to prevent AEC ducking."""
    player = AudioPlayer()
    
    with patch("sounddevice.RawOutputStream") as mock_stream_cls:
        mock_stream = MagicMock()
        mock_stream.active = True
        mock_stream_cls.return_value = mock_stream

        # 1. Start player
        player.start()
        assert player._stream is not None

        # 2. Play audio chunk
        dummy_pcm = b"\x20\x00" * 480
        player.play_chunk(dummy_pcm)
        assert player.is_playing() is True

        # 3. Complete stream and let drain
        player.mark_stream_complete()
        player._audio_callback(bytearray(960), 480, None, None)

        # 4. Drain silence
        for _ in range(8):
            player._audio_callback(bytearray(960), 480, None, None)

        assert player.is_playing() is False


def test_consecutive_turns_state_transitions():
    """Verify Turn 1 -> Speaking -> Idle -> Turn 2 -> Speaking -> Idle."""
    mic = MagicMock()
    mic.stream_buffer.pop_frame.return_value = None
    mic.is_silent.return_value = False
    mic.end_recording_turn.return_value = b"\x50\x00" * 3200

    player = MagicMock()
    player.is_playing.return_value = False

    session = MagicMock()
    session.is_ready.return_value = True

    states = []
    controller = PushToTalkController(
        microphone=mic,
        audio_player=player,
        session_manager=session,
        on_state_changed=lambda st, msg: states.append(st)
    )

    # --- TURN 1 ---
    controller.on_key_down()
    assert controller.current_state == AssistantState.LISTENING

    controller.on_key_up()
    assert controller.current_state == AssistantState.PROCESSING

    # Audio starts playing
    player.is_playing.return_value = True
    controller._on_playback_started()
    assert controller.current_state == AssistantState.SPEAKING

    # Audio finishes
    player.is_playing.return_value = False
    controller._on_playback_finished()
    assert controller.current_state == AssistantState.IDLE

    # --- TURN 2 ---
    controller.on_key_down()
    assert controller.current_state == AssistantState.LISTENING

    controller.on_key_up()
    assert controller.current_state == AssistantState.PROCESSING

    player.is_playing.return_value = True
    controller._on_playback_started()
    assert controller.current_state == AssistantState.SPEAKING

    player.is_playing.return_value = False
    controller._on_playback_finished()
    assert controller.current_state == AssistantState.IDLE



def test_consecutive_turns_no_answer_leak():
    """Verify that Turn 2 never bleeds or prepends Turn 1's answer."""
    player = MagicMock()
    player.is_playing.return_value = False
    answers = []

    resp_ctrl = ResponseController(
        audio_player=player,
        on_answer_transcribed=lambda a: answers.append(a)
    )

    # --- Turn 1 ---
    resp_ctrl.reset_turn(turn_id=1)
    resp_ctrl.enable_response_acceptance(turn_id=1)
    resp_ctrl.handle_output_transcription("It is 5:08 AM UTC.", turn_id=1)
    resp_ctrl.handle_turn_complete(turn_id=1)
    q1, a1 = resp_ctrl.get_turn_texts()
    assert a1 == "It is 5:08 AM UTC."

    # --- Turn 2 ---
    resp_ctrl.reset_turn(turn_id=2)
    resp_ctrl.enable_response_acceptance(turn_id=2)

    # Simulate model echoing Turn 1's answer as prefix
    resp_ctrl.handle_output_transcription("It is 5:08 AM UTC.New Delhi.", turn_id=2)
    resp_ctrl.handle_turn_complete(turn_id=2)
    q2, a2 = resp_ctrl.get_turn_texts()
    assert a2 == "New Delhi."
    assert "5:08" not in a2


def test_gemini_live_session_turn_isolation():
    """Verify GeminiLiveSession discards trailing turn content and isolates consecutive turns."""
    from ai.gemini_live import GeminiLiveSession

    player = MagicMock()
    player.is_playing.return_value = False
    answers = []

    resp_ctrl = ResponseController(
        audio_player=player,
        on_answer_transcribed=lambda a: answers.append(a)
    )

    session = GeminiLiveSession(
        api_key="test_key",
        response_controller=resp_ctrl
    )

    # Simulate Turn 1 was actively generating
    session.start_new_turn(turn_id=1)
    session._awaiting_turn_response = True
    session._server_is_generating = True

    # User interrupts Turn 1 by pressing PTT for Turn 2
    session.start_new_turn(turn_id=2)
    assert session._discard_until_turn_complete is True
    assert session._awaiting_turn_response is False
    assert session._current_turn_id == 2

    # Verify no answers delivered to UI
    assert len(answers) == 0
