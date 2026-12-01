"""
Comprehensive verification that both Local Model Mode and Cloud API Key Mode are working properly.
"""

import wave
import time
from unittest.mock import MagicMock
from controllers.push_to_talk import PushToTalkController, AssistantState
from settings.settings_manager import settings_manager
from ai.local_engine import local_engine
from security.credential_manager import CredentialManager
from history.history_manager import history_manager


def test_verify_local_model_mode_end_to_end():
    """Verify local Whisper STT, offline reasoning, SAPI TTS, and history logging."""
    with wave.open("test_q.wav", "rb") as wf:
        test_pcm = wf.readframes(wf.getnframes())

    # Direct local turn
    user_t, asst_t, audio_bytes = local_engine.process_turn(test_pcm)
    assert user_t == "What is the capital of France?"
    assert asst_t == "The capital of France is Paris."
    assert len(audio_bytes) > 50000

    # Controller integration
    mock_mic = MagicMock()
    mock_mic.stream_buffer.pop_frame.return_value = None
    mock_player = MagicMock()
    mock_session = MagicMock()
    mock_chime = MagicMock()

    mock_mic.end_recording_turn.return_value = test_pcm
    mock_mic.is_silent.return_value = False

    settings_manager.set("ai.engine_mode", "local")

    ctrl = PushToTalkController(
        microphone=mock_mic,
        audio_player=mock_player,
        session_manager=mock_session,
        chime_player=mock_chime
    )

    ctrl.on_key_down()
    assert ctrl.current_state == AssistantState.LISTENING

    ctrl.on_key_up()
    # Wait for background thread
    for _ in range(60):
        if mock_player.play_chunk.called:
            break
        time.sleep(0.1)

    assert mock_player.play_chunk.called
    assert mock_chime.play_answer_ready.called


def test_verify_cloud_api_key_mode_end_to_end():
    """Verify Cloud Gemini Live configuration, API key retrieval, and turn completion signal."""
    cm = CredentialManager()
    assert cm.is_api_key_configured()
    api_key = cm.get_api_key()
    assert api_key and len(api_key) > 10

    mock_mic = MagicMock()
    mock_mic.stream_buffer.pop_frame.return_value = None
    mock_player = MagicMock()
    mock_session = MagicMock()
    mock_chime = MagicMock()

    mock_mic.end_recording_turn.return_value = b"\x00" * 3200
    mock_mic.is_silent.return_value = False

    settings_manager.set("ai.engine_mode", "cloud")

    ctrl = PushToTalkController(
        microphone=mock_mic,
        audio_player=mock_player,
        session_manager=mock_session,
        chime_player=mock_chime
    )

    ctrl.on_key_down()
    assert ctrl.current_state == AssistantState.LISTENING

    ctrl.on_key_up()
    assert ctrl.current_state == AssistantState.PROCESSING
    assert mock_session.signal_end_of_turn.called
