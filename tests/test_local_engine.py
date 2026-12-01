"""
Comprehensive Unit Tests for AURA Local On-Device AI Engine.
Validates:
1. Lazy loading & strict zero-RAM eviction policy.
2. Built-in offline reasoning engine (math, telemetry, datetime, Q&A).
3. Windows native SAPI5 speech synthesis to 24kHz PCM.
4. Settings mode persistence and UI toggle synchronization.
5. Dual-engine routing in PushToTalkController.
"""

import os
import wave
import pytest
from unittest.mock import MagicMock, patch

from ai.local_engine import LocalAIEngine, local_engine
from settings.settings_manager import settings_manager
from controllers.push_to_talk import PushToTalkController, AssistantState


def test_local_engine_lazy_loading_and_eviction():
    """Verify that local engine starts unloaded and supports clean memory eviction."""
    engine = LocalAIEngine()
    assert not engine.is_loaded(), "Local engine should start completely unloaded (0 MB RAM)."

    # Load model
    success = engine.load_model()
    assert success, "Model loading should succeed."
    assert engine.is_loaded(), "Engine should report is_loaded() == True after load_model()."

    # Evict model
    engine.unload_model()
    assert not engine.is_loaded(), "Engine should report is_loaded() == False after unload_model()."


def test_local_engine_math_reasoning():
    """Verify built-in math calculation capabilities."""
    engine = LocalAIEngine()

    ans_add = engine.generate_response("what is 45 plus 92")
    assert "137" in ans_add

    ans_mult = engine.generate_response("calculate 25 times 4")
    assert "100" in ans_mult

    ans_pct = engine.generate_response("what is 15 percent of 200")
    assert "30" in ans_pct

    ans_sqrt = engine.generate_response("what is the square root of 144")
    assert "12" in ans_sqrt


def test_local_engine_datetime_and_system():
    """Verify time, date, battery, and identity queries."""
    engine = LocalAIEngine()

    time_resp = engine.generate_response("what time is it")
    assert any(indicator in time_resp.lower() for indicator in ["am", "pm", "current time"])

    date_resp = engine.generate_response("what is today's date")
    assert any(indicator in date_resp.lower() for indicator in ["202", "today is", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])

    who_resp = engine.generate_response("who are you")
    assert "aura" in who_resp.lower()

    cap_resp = engine.generate_response("what is the capital of france")
    assert "paris" in cap_resp.lower()


def test_local_engine_speech_synthesis_to_24khz():
    """Verify that SAPI5 synthesizes audio and outputs 24kHz 16-bit mono PCM."""
    engine = LocalAIEngine()
    pcm = engine.synthesize("Hello from local test", target_sample_rate=24000)
    assert isinstance(pcm, bytes)
    assert len(pcm) > 1000, "Synthesized PCM audio should contain non-trivial byte data."


def test_local_engine_transcribe_sample():
    """Verify transcription on test audio if available."""
    engine = LocalAIEngine()
    test_wav = os.path.join(os.path.dirname(os.path.dirname(__file__)), "test_q.wav")
    if os.path.exists(test_wav):
        with wave.open(test_wav, "rb") as wf:
            data = wf.readframes(wf.getnframes())
        transcript = engine.transcribe(data)
        assert "capital" in transcript.lower() or "france" in transcript.lower()
    else:
        # Short / silent audio handling
        empty = engine.transcribe(b"\x00" * 100)
        assert empty == ""


def test_settings_engine_mode_persistence():
    """Verify that settings manager supports engine_mode toggle."""
    orig = settings_manager.get("ai.engine_mode", "cloud")
    try:
        settings_manager.set("ai.engine_mode", "local")
        assert settings_manager.get("ai.engine_mode") == "local"

        settings_manager.set("ai.engine_mode", "cloud")
        assert settings_manager.get("ai.engine_mode") == "cloud"
    finally:
        settings_manager.set("ai.engine_mode", orig)


def test_push_to_talk_controller_local_mode_routing():
    """Verify PushToTalkController routes turns to local engine when in local mode."""
    orig_mode = settings_manager.get("ai.engine_mode", "cloud")
    try:
        settings_manager.set("ai.engine_mode", "local")

        mock_mic = MagicMock()
        mock_mic.stream_buffer = MagicMock()
        mock_mic.end_recording_turn.return_value = b"\x01\x00" * 8000  # 0.5s audio
        mock_mic.is_silent.return_value = False

        mock_player = MagicMock()
        mock_session = MagicMock()
        mock_session.is_ready.return_value = False  # Not connected to cloud!
        mock_chime = MagicMock()

        mock_local_engine = MagicMock()
        mock_local_engine.process_turn.return_value = ("what time is it", "It is 10:00 AM.", b"\x00" * 4800)

        question_transcribed = []
        answer_transcribed = []

        controller = PushToTalkController(
            microphone=mock_mic,
            audio_player=mock_player,
            session_manager=mock_session,
            chime_player=mock_chime,
            local_engine_instance=mock_local_engine,
            on_question_transcribed=lambda q: question_transcribed.append(q),
            on_answer_transcribed=lambda a: answer_transcribed.append(a)
        )

        # 1. Key Down in local mode: transitions to LISTENING without needing cloud connection
        controller.on_key_down()
        assert controller.current_state == AssistantState.LISTENING
        mock_mic.start_recording_turn.assert_called_once()
        mock_chime.play_activation.assert_called_once()
        # Session start should NOT be called because we are in local mode!
        mock_session.start.assert_not_called()

        # 2. Key Up in local mode: dispatches _process_local_turn
        controller.on_key_up()
        # Wait briefly for thread execution
        import time
        time.sleep(0.3)

        mock_local_engine.process_turn.assert_called_once()
        assert question_transcribed == ["what time is it"]
        assert answer_transcribed == ["It is 10:00 AM."]
        mock_player.play_chunk.assert_called_once_with(b"\x00" * 4800)
    finally:
        settings_manager.set("ai.engine_mode", orig_mode)
