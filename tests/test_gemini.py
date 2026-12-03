"""
Unit Tests for Gemini Live Configuration, Prompt Brevity Enforcement,
and Response Controller Dispatch.
"""

import pytest
from unittest.mock import MagicMock
from ai.prompt_config import (
    build_live_config,
    SYSTEM_INSTRUCTION,
    VOICE_PROFILES,
    AVAILABLE_VOICES,
    get_voice_profile,
    build_system_instruction,
)
from ai.response_controller import ResponseController


def test_brevity_system_instruction():
    """Verify system instruction contains mandatory conciseness directives."""
    assert "You are an extremely concise personal voice assistant." in SYSTEM_INSTRUCTION
    assert "Use one word whenever possible." in SYSTEM_INSTRUCTION
    assert "fewer than 12 words" in SYSTEM_INSTRUCTION
    assert "Never provide lengthy explanations" in SYSTEM_INSTRUCTION


def test_voice_profiles_and_descriptions():
    """Verify rich voice profiles with bracketed descriptions and Indian voices."""
    assert len(VOICE_PROFILES) >= 10
    displays = [p["display"] for p in VOICE_PROFILES]
    
    # Check bracketed description structure
    for d in displays:
        assert "(" in d and ")" in d
        assert any(acc in d for acc in ["Indian", "American", "British"])
        assert any(gen in d for gen in ["Female", "Male"])

    # Check dedicated Indian female voice exists at the top
    first_profile = VOICE_PROFILES[0]
    assert "Indian" in first_profile["display"]
    assert "Female" in first_profile["display"]
    assert first_profile["voice_name"] == "Aoede"


def test_voice_profile_lookup_and_config():
    """Verify profile lookup works with full labels or raw voice names."""
    # Lookup by full bracketed label
    p_full = get_voice_profile("Aoede (Indian - Female, Warm & Natural Human Voice)")
    assert p_full["voice_name"] == "Aoede"
    assert "Indian" in p_full["accent"]

    # Lookup by raw name
    p_raw = get_voice_profile("Puck")
    assert p_raw["voice_name"] == "Puck"

    # Config builder strips label and outputs valid raw voice name for Live API
    cfg_indian = build_live_config(
        voice_name="Aoede (Indian - Female, Warm & Natural Human Voice)"
    )
    assert cfg_indian.speech_config.voice_config.prebuilt_voice_config.voice_name == "Aoede"

    # Verify human vocal direction is injected
    instruction_text = cfg_indian.system_instruction.parts[0].text
    assert "human voice" in instruction_text.lower()
    assert "never sound robotic" in instruction_text.lower()
    assert "indian english" in instruction_text.lower()


def test_live_config_builder():
    config = build_live_config(
        voice_name="Puck",
        max_output_tokens=60,
        temperature=0.3
    )
    assert config.response_modalities == ["AUDIO"]
    assert config.max_output_tokens == 60
    assert config.temperature == 0.3
    assert config.speech_config.voice_config.prebuilt_voice_config.voice_name == "Puck"


def test_response_controller_routing():
    player = MagicMock()
    q_texts = []
    a_texts = []
    finished = []

    controller = ResponseController(
        audio_player=player,
        on_question_transcribed=lambda q: q_texts.append(q),
        on_answer_transcribed=lambda a: a_texts.append(a),
        on_turn_finished=lambda: finished.append(1)
    )

    # 1. Output before response acceptance is enabled should be discarded (e.g. while user is speaking)
    stale_audio = b"\x99\x99"
    controller.handle_audio_chunk(stale_audio)
    player.play_chunk.assert_not_called()

    controller.handle_output_transcription("Stale answer")
    assert len(a_texts) == 0

    # User input transcription is accepted
    controller.handle_input_transcription("What is ")
    controller.handle_input_transcription("Tokyo?")
    assert q_texts[-1] == "What is Tokyo?"

    # 2. User releases key -> response acceptance enabled
    controller.enable_response_acceptance()

    # Native audio chunk routing
    fake_audio = b"\x01\x02\x03\x04"
    controller.handle_audio_chunk(fake_audio)
    player.play_chunk.assert_called_with(fake_audio)

    controller.handle_output_transcription("Capital of ")
    controller.handle_output_transcription("Japan.")
    assert a_texts[-1] == "Capital of Japan."

    # 3. Turn complete
    controller.handle_turn_complete()
    player.mark_stream_complete.assert_called_once()
    assert len(finished) == 1

    # 4. Trailing output after turn complete is discarded
    controller.handle_output_transcription("Extra trailing text")
    assert a_texts[-1] == "Capital of Japan."




def test_anti_echo_deduplication_across_turns():
    """Verify that previous turn answers leaked as prefixes or duplicates are cleanly stripped."""
    player = MagicMock()
    a_texts = []

    controller = ResponseController(
        audio_player=player,
        on_answer_transcribed=lambda a: a_texts.append(a)
    )

    # --- TURN 1 ---
    controller.reset_turn()
    controller.enable_response_acceptance()
    controller.handle_output_transcription("It is 5:08 AM UTC.")
    controller.handle_turn_complete()
    assert a_texts[-1] == "It is 5:08 AM UTC."

    # --- TURN 2 ---
    controller.reset_turn()
    controller.enable_response_acceptance()

    # 1. Stale duplicate chunk identical to Turn 1's completed answer should be discarded
    controller.handle_output_transcription("It is 5:08 AM UTC.")
    assert len(a_texts) == 1  # Not appended!

    # 2. Leaked prefix concatenation (e.g. "It is 5:08 AM UTC.New Delhi.") should be stripped
    controller.handle_output_transcription("It is 5:08 AM UTC.New Delhi.")
    assert a_texts[-1] == "New Delhi."

    controller.handle_turn_complete()
    assert controller.get_turn_texts()[1] == "New Delhi."


def test_turn_id_gating():
    """Verify that packets from mismatched turn IDs are safely discarded."""
    player = MagicMock()
    a_texts = []

    controller = ResponseController(
        audio_player=player,
        on_answer_transcribed=lambda a: a_texts.append(a)
    )

    controller.reset_turn(turn_id=5)
    controller.enable_response_acceptance(turn_id=5)

    # Stale chunk with older turn_id
    controller.handle_output_transcription("Old generation", turn_id=4)
    assert len(a_texts) == 0

    # Valid chunk matching current turn_id
    controller.handle_output_transcription("Valid answer", turn_id=5)
    assert a_texts[-1] == "Valid answer"


def test_legacy_gemini_model_auto_migration(tmp_path):
    """Verify deprecated/broken Live models automatically migrate to supported gemini-2.5-flash-native-audio-latest."""
    from settings.settings_manager import SettingsManager
    from settings.database import SettingsStorage

    cfg_path = tmp_path / "config.json"
    storage = SettingsStorage(file_path=cfg_path)
    storage.save({"ai": {"model": "gemini-2.0-flash-exp", "engine_mode": "cloud"}})

    mgr = SettingsManager(storage=storage)
    assert mgr.get("ai.model") == "gemini-2.5-flash-native-audio-latest"
    assert storage.load()["ai"]["model"] == "gemini-2.5-flash-native-audio-latest"

    storage.save({"ai": {"model": "gemini-3.8-live", "engine_mode": "cloud"}})
    mgr2 = SettingsManager(storage=storage)
    assert mgr2.get("ai.model") == "gemini-2.5-flash-native-audio-latest"


def test_cloud_manual_vad_and_fifo_turn_gating():
    """Verify manual PTT VAD config, send_client_content text dispatch, and FIFO turn-gating."""
    import asyncio
    from unittest.mock import patch, AsyncMock
    from ai.gemini_live import GeminiLiveSession
    from ai.session_manager import GeminiSessionManager
    from security.credential_manager import CredentialManager

    cfg = build_live_config()
    assert cfg.realtime_input_config is not None
    assert cfg.realtime_input_config.automatic_activity_detection is not None
    assert cfg.realtime_input_config.automatic_activity_detection.disabled is True

    # Verify GeminiSessionManager.enable_response_acceptance schedules onto the event loop in FIFO order
    player = MagicMock()
    player.is_playing.return_value = False
    rc = ResponseController(audio_player=player)
    cred = MagicMock(spec=CredentialManager)
    sm = GeminiSessionManager(rc, cred)
    loop_mock = MagicMock()
    loop_mock.is_running.return_value = True
    live_mock = MagicMock()
    sm._loop = loop_mock
    sm._live_session = live_mock

    sm.start_new_turn(is_text_query=True)
    sm.enable_response_acceptance()
    scheduled_fns = [c.args[0] for c in loop_mock.call_soon_threadsafe.call_args_list]
    assert scheduled_fns == [live_mock.start_new_turn, live_mock.enable_response_acceptance]

    # Verify text_query uses send_client_content(turn_complete=True) instead of timed-out realtime_input(text=...)
    async def _check_text_send():
        sess = GeminiLiveSession(api_key="k", response_controller=rc)
        sess._is_connected = True
        sess._running = True
        sess._current_turn_id = 1
        fake_ws = MagicMock()
        fake_ws.send_client_content = AsyncMock()
        sess._session = fake_ws
        await sess._audio_send_queue.put(("text_query", "Hello screen", 1))
        await sess._audio_send_queue.put(None)
        await sess._send_loop()
        fake_ws.send_client_content.assert_awaited_once()
        kw = fake_ws.send_client_content.call_args.kwargs
        assert kw.get("turn_complete") is True

    asyncio.run(_check_text_send())
