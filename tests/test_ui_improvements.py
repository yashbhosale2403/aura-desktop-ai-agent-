"""
Unit tests for UI improvements:
- Two-Tier Header Bar layout (Brand + Utility row & Control Strip row)
- Answer card reset & synchronization upon new question transcription
"""

import pytest
from PySide6.QtWidgets import QApplication
from ui.main_window import MainWindow
from controllers.push_to_talk import PushToTalkController, AssistantState
from unittest.mock import MagicMock


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if not app:
        app = QApplication([])
    return app


def test_two_tier_header_elements(qapp):
    """Verify all Two-Tier Header elements exist and are accessible."""
    mock_controller = MagicMock(spec=PushToTalkController)
    mock_controller.current_state = AssistantState.IDLE
    mock_controller.status_message = "Ready"

    window = MainWindow(mock_controller)

    # Tier 1 elements
    assert hasattr(window, "conn_pill")
    assert hasattr(window, "btn_history")
    assert hasattr(window, "btn_settings")
    assert hasattr(window, "btn_minimize")
    assert window.conn_pill is not None
    assert "History" in (window.btn_history.text() + " " + window.btn_history.toolTip())
    assert "Settings" in (window.btn_settings.text() + " " + window.btn_settings.toolTip())

    # Tier 2 elements
    assert hasattr(window, "combo_voice")
    assert hasattr(window, "btn_new_topic")
    assert window.combo_voice.count() > 0
    assert "New Topic" in window.btn_new_topic.text()

    # Voice Orb and Answer Card upgrades
    assert hasattr(window, "voice_orb")
    assert hasattr(window, "btn_replay_answer")
    assert hasattr(window, "btn_copy_answer")
    assert hasattr(window, "telemetry_pill")
    assert hasattr(window, "btn_stop")


def test_answer_reset_on_new_question_transcribed(qapp):
    """Verify that when a user asks a new question during an active turn, stale answers are cleared."""
    mock_controller = MagicMock(spec=PushToTalkController)
    mock_controller.current_state = AssistantState.LISTENING
    mock_controller.status_message = "Listening..."

    window = MainWindow(mock_controller)

    # Simulate old answer from previous turn
    window.set_answer_text("Narendra Modi is the Prime Minister of India.")
    assert window.a_text_lbl.text() == "Narendra Modi is the Prime Minister of India."

    # User speaks a new question while listening
    window.set_question_text("What is capital of India?")
    assert window.q_text_lbl.text() == "What is capital of India?"
    # Answer label must be reset to Thinking...
    assert window.a_text_lbl.text() == "Thinking..."


def test_answer_reset_on_processing_state(qapp):
    """Verify that entering PROCESSING state always sets answer label to Thinking..."""
    from settings.settings_manager import settings_manager
    orig_mode = settings_manager.get("ai.engine_mode", "cloud")
    settings_manager.set("ai.engine_mode", "cloud", auto_save=False)
    try:
        mock_controller = MagicMock(spec=PushToTalkController)
        mock_controller.current_state = AssistantState.PROCESSING
        mock_controller.status_message = "Thinking..."

        window = MainWindow(mock_controller)
        window.set_answer_text("Previous turn answer.")

        window.update_state(AssistantState.PROCESSING, "Thinking...")
        assert window.a_text_lbl.text() == "Thinking..."
        window.close()
    finally:
        settings_manager.set("ai.engine_mode", orig_mode, auto_save=False)


def test_turn_complete_always_notifies_finish():
    """Verify that ResponseController.handle_turn_complete always marks playback and notifies turn finish."""
    from ai.response_controller import ResponseController
    from audio.audio_player import AudioPlayer

    mock_player = MagicMock(spec=AudioPlayer)
    turn_finished = False

    def on_finished():
        nonlocal turn_finished
        turn_finished = True

    rc = ResponseController(
        audio_player=mock_player,
        on_turn_finished=on_finished
    )
    rc.reset_turn(1)
    # Even if accepting_output is not manually enabled or already finished
    rc.handle_turn_complete(1)

    assert turn_finished is True
    assert mock_player.mark_stream_complete.called


def test_session_manager_enables_live_session_acceptance():
    """Verify that SessionManager.enable_response_acceptance immediately flags the live session."""
    from ai.session_manager import GeminiSessionManager
    from ai.response_controller import ResponseController
    from unittest.mock import Mock

    mock_rc = MagicMock(spec=ResponseController)
    sm = GeminiSessionManager(response_controller=mock_rc)
    mock_live = Mock()
    sm._live_session = mock_live
    sm._turn_sequence_id = 42

    sm.enable_response_acceptance()

    mock_rc.enable_response_acceptance.assert_called_with(42)
    mock_live.enable_response_acceptance.assert_called_with(42)


def test_voice_orb_widget_states(qapp):
    """Verify VoiceOrbWidget updates its animation state correctly."""
    from ui.voice_orb_widget import VoiceOrbWidget

    orb = VoiceOrbWidget()
    assert orb._state == AssistantState.IDLE

    orb.set_state(AssistantState.LISTENING)
    assert orb._state == AssistantState.LISTENING

    orb.set_mic_level(-10.0)
    assert orb._target_amp > 0.0

    orb.set_state(AssistantState.PROCESSING)
    assert orb._state == AssistantState.PROCESSING
    assert orb._target_amp == 0.0

    orb.set_state(AssistantState.SPEAKING)
    assert orb._state == AssistantState.SPEAKING


def test_audio_replay_integration(qapp):
    """Verify audio replay trigger and AudioPlayer buffer persistence."""
    from audio.audio_player import AudioPlayer

    player = AudioPlayer()
    test_pcm = b"\x01\x00\x02\x00" * 240
    player.play_chunk(test_pcm)
    player.mark_stream_complete()

    assert player.has_replay_audio() is True

    # Replaying must load the cached audio
    replayed = player.replay_last_audio()
    assert replayed is True


def test_telemetry_expansion_toggle(qapp):
    """Verify that clicking telemetry capsule toggles between compact and expanded views."""
    mock_controller = MagicMock(spec=PushToTalkController)
    mock_controller.current_state = AssistantState.IDLE
    mock_controller.status_message = "Ready"

    window = MainWindow(mock_controller)
    assert window._telemetry_expanded is False

    window._toggle_telemetry_expansion()
    assert window._telemetry_expanded is True
    assert "CPU:" in window.telemetry_pill.text()

    window._toggle_telemetry_expansion()
    assert window._telemetry_expanded is False


def test_rich_markdown_tokens_formatting(qapp):
    """Verify formatting of code spans, bold text, and plain text in answer card."""
    mock_controller = MagicMock(spec=PushToTalkController)
    mock_controller.current_state = AssistantState.IDLE
    mock_controller.status_message = "Ready"

    window = MainWindow(mock_controller)

    # Markdown bold and code
    formatted = window._format_rich_text("Use `python main.py` for **fast** execution.")
    assert "<span" in formatted
    assert "Consolas" in formatted
    assert "<strong" in formatted


def test_ui_ux_improvements_1_2_3_4_5_7(qapp):
    """Verify Scrollable Answer Card, Quick Chips, Live Timer Badge, Mode Voice Pill, Error CTA & Input History."""
    from PySide6.QtWidgets import QScrollArea
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import Qt, QEvent
    from settings.settings_manager import settings_manager
    from ui.tray_quick_panel import TrayQuickPanel
    from ui.status_indicator import FloatingStatusIndicator
    from ui.theme import COLOR_STATUS_IDLE

    mock_controller = MagicMock(spec=PushToTalkController)
    mock_controller.current_state = AssistantState.IDLE
    mock_controller.status_message = "Ready"

    window = MainWindow(mock_controller)
    try:
        # #1 Scrollable Answer Card
        assert hasattr(window, "a_scroll")
        assert isinstance(window.a_scroll, QScrollArea)
        assert window.a_scroll.widget() is window.a_text_lbl

        # #2 Quick Action Chips (Screen, Selection, Clipboard, 5m Timer, Downloads)
        assert hasattr(window, "quick_action_chips")
        assert len(window.quick_action_chips) == 5
        submitted = []
        window.text_query_submitted.connect(lambda t, s: submitted.append((t, s)))
        window.quick_action_chips[0].click()
        assert len(submitted) == 1 and "screen" in submitted[0][0].lower()
        assert hasattr(window, "btn_paste_answer")

        # #3 Live Countdown Timer Badge + Cancel
        cancelled = []
        window.timer_cancel_requested.connect(cancelled.append)
        window.add_active_timer("t1", 125.0, "Check build")
        assert not window.timer_badge_frame.isHidden()
        assert "Check build" in window.timer_countdown_lbl.text()
        window.btn_cancel_timer.click()
        assert cancelled == ["t1"]
        assert window.timer_badge_frame.isHidden()

        # #5 Mode-Aware Voice Dropdown
        window.set_engine_mode("local")
        assert window.local_voice_pill.isHidden() is False
        assert window.combo_voice.isHidden() is True
        assert window.combo_voice.count() > 0

        window.set_engine_mode("cloud")
        assert window.local_voice_pill.isHidden() is True
        assert window.combo_voice.isHidden() is False

        # #7 Error Recovery CTA + Prompt Input History (Up/Down)
        orig_mode = settings_manager.get("ai.engine_mode", "cloud")
        settings_manager.set("ai.engine_mode", "cloud")
        window.update_state(AssistantState.ERROR, "API Key Missing")
        assert window.error_cta_row.isHidden() is False
        assert window.btn_error_local.isHidden() is False
        window.update_state(AssistantState.IDLE, "Ready")
        assert window.error_cta_row.isHidden() is True
        settings_manager.set("ai.engine_mode", orig_mode)

        window.text_input.setText("first query")
        window._on_text_query_submit()
        window.text_input.setText("second query")
        window._on_text_query_submit()
        assert window.text_input.text() == ""

        up_evt = QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier)
        window.text_input.keyPressEvent(up_evt)
        assert window.text_input.text() == "second query"
        window.text_input.keyPressEvent(up_evt)
        assert window.text_input.text() == "first query"
        down_evt = QKeyEvent(QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier)
        window.text_input.keyPressEvent(down_evt)
        assert window.text_input.text() == "second query"
    finally:
        window.close()

    # #4 Unified Luminous Violet Theme on TrayQuickPanel & FloatingStatusIndicator
    cred_mock = MagicMock()
    cred_mock.is_api_key_configured.return_value = True
    cred_mock.get_api_key.return_value = "AIzaTest"
    cred_mock.mask_key.return_value = "AIza...Test"
    panel = TrayQuickPanel(mock_controller, cred_mock)
    assert hasattr(panel, "engine_badge")
    panel.close()

    pill = FloatingStatusIndicator()
    assert pill._state_colors["IDLE"] == COLOR_STATUS_IDLE
    pill.close()



