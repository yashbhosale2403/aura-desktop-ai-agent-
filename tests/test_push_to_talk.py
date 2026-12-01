"""
Unit Tests for Push-to-Talk State Machine and Interruption Handling.
"""

import pytest
from unittest.mock import MagicMock
from controllers.push_to_talk import PushToTalkController, AssistantState


@pytest.fixture
def mock_ptt():
    mic = MagicMock()
    mic.stream_buffer.pop_frame.return_value = None
    player = MagicMock()
    session = MagicMock()
    session.is_ready.return_value = True

    states = []
    controller = PushToTalkController(
        microphone=mic,
        audio_player=player,
        session_manager=session,
        on_state_changed=lambda st, msg: states.append(st)
    )
    return controller, mic, player, session, states


def test_ptt_happy_path_turn(mock_ptt):
    controller, mic, player, session, states = mock_ptt

    # 1. Key Down -> LISTENING
    controller.on_key_down()
    assert controller.current_state == AssistantState.LISTENING
    assert states[-1] == AssistantState.LISTENING
    mic.start_recording_turn.assert_called_once()
    session.start_new_turn.assert_called_once()

    # 2. Key Up (non-silent) -> PROCESSING
    mic.end_recording_turn.return_value = b"\x01\x00" * 3200  # non-empty
    mic.is_silent.return_value = False

    controller.on_key_up()
    assert controller.current_state == AssistantState.PROCESSING
    assert states[-1] == AssistantState.PROCESSING
    session.enable_response_acceptance.assert_called_once()
    session.signal_end_of_turn.assert_called_once()

    # 3. Audio arrives & starts playing -> SPEAKING
    controller._on_playback_started()
    assert controller.current_state == AssistantState.SPEAKING
    assert states[-1] == AssistantState.SPEAKING

    # 4. Playback finishes -> IDLE
    controller._on_playback_finished()
    assert controller.current_state == AssistantState.IDLE
    assert states[-1] == AssistantState.IDLE


def test_ptt_instant_interruption_while_speaking(mock_ptt):
    controller, mic, player, session, states = mock_ptt

    # Put into SPEAKING state
    controller._state = AssistantState.SPEAKING

    # User presses key down to interrupt!
    controller.on_key_down()

    # Audio player must be interrupted and session cancelled immediately
    player.interrupt.assert_called_once()
    session.cancel_turn.assert_called_once()

    # Controller enters LISTENING
    assert controller.current_state == AssistantState.LISTENING
    mic.start_recording_turn.assert_called_once()


def test_ptt_empty_silent_turn_discarded(mock_ptt):
    controller, mic, player, session, states = mock_ptt

    controller.on_key_down()
    assert controller.current_state == AssistantState.LISTENING

    # User releases button without speaking (silent)
    mic.end_recording_turn.return_value = b"\x00" * 500
    mic.is_silent.return_value = True

    controller.on_key_up()

    # Should cancel turn and return to IDLE without sending to Gemini
    session.cancel_turn.assert_called_once()
    session.signal_end_of_turn.assert_not_called()
    assert controller.current_state == AssistantState.IDLE


def test_emergency_stop(mock_ptt):
    controller, mic, player, session, states = mock_ptt

    controller._state = AssistantState.SPEAKING
    controller.emergency_stop()

    player.interrupt.assert_called_once()
    session.cancel_turn.assert_called_once()
    assert controller.current_state == AssistantState.IDLE


def test_turn_completed_without_audio_transitions_to_idle(mock_ptt):
    controller, mic, player, session, states = mock_ptt

    # Put in PROCESSING state (thinking)
    controller._state = AssistantState.PROCESSING
    player.is_playing.return_value = False

    # Gemini Live signals turn_complete without generating audio
    controller.on_turn_completed()

    # Must immediately return to IDLE instead of being stuck in thinking!
    assert controller.current_state == AssistantState.IDLE
    assert states[-1] == AssistantState.IDLE


def test_processing_watchdog_resets_stuck_state(mock_ptt):
    controller, mic, player, session, states = mock_ptt

    controller._set_state(AssistantState.PROCESSING, "Thinking...")
    assert controller._processing_timer is not None

    # Simulate timeout firing
    controller._on_processing_timeout()
    assert controller.current_state == AssistantState.IDLE
    assert states[-1] == AssistantState.IDLE


def test_push_to_talk_earcons_trigger(mock_ptt):
    """Verify Apple-style earcons trigger upon PTT activation and answer ready."""
    controller, mic, player, session, states = mock_ptt
    mock_chime = MagicMock()
    controller.chime_player = mock_chime

    # 1. PTT Activation -> play_activation
    controller.on_key_down()
    mock_chime.play_activation.assert_called_once()

    # 2. Answer ready -> play_answer_ready
    controller.on_answer_ready()
    mock_chime.play_answer_ready.assert_called_once()

    # 3. Emergency stop -> stop chimes
    controller.emergency_stop()
    mock_chime.stop.assert_called()



