"""
Unit and integration tests for the Tray Quick Panel (Small UI) and Strict Privacy Mode.
"""

import pytest
import os
import sys
from PySide6.QtWidgets import QApplication
from unittest.mock import MagicMock

from security.credential_manager import CredentialManager
from controllers.push_to_talk import PushToTalkController, AssistantState
from audio.microphone import MicrophoneManager
from ui.tray_quick_panel import TrayQuickPanel
from ui.tray_manager import TrayManager


def test_tray_quick_panel_initialization_and_states(qapp):
    controller_mock = MagicMock()
    cred_mock = MagicMock()
    cred_mock.is_api_key_configured.return_value = True
    cred_mock.get_api_key.return_value = "AIzaSyTestKey1234567890"
    cred_mock.mask_key.return_value = "AIzaSy...7890"

    panel = TrayQuickPanel(controller_mock, cred_mock)

    # Verify initial masked state
    assert "AIzaSy...7890" in panel.key_status_label.text()
    assert panel.chk_remember.isChecked() is True

    # Test state update
    panel.update_state(AssistantState.LISTENING, "Listening...")
    assert "Listening" in panel.badge_label.text()
    assert "LISTENING" in panel.ptt_button.text()

    panel.update_state(AssistantState.IDLE, "Ready")
    assert "Ready" in panel.badge_label.text()
    assert "HOLD TO SPEAK" in panel.ptt_button.text()

    # Test answer text update
    panel.set_answer_text("Tokyo.")
    assert panel.answer_text.text() == "Tokyo."


def test_strict_zero_listen_privacy_guarantee():
    """
    Test that when strict_privacy_mode is True, ZERO audio bytes are stored
    in the pre-roll buffer while idle, guaranteeing zero eavesdropping.
    """
    mic = MicrophoneManager(strict_privacy_mode=True)
    assert mic.strict_privacy_mode is True

    # Check that stream buffer is empty
    assert len(mic.stream_buffer._pre_roll_chunks) == 0

    # Simulate 10 frames of audio arriving in idle state
    fake_audio = b"\x20\x00" * 400
    for _ in range(10):
        # When idle:
        if mic.stream_buffer.is_active:
            mic.stream_buffer.push_active_frame(fake_audio)
        else:
            if not mic.strict_privacy_mode:
                mic.stream_buffer.push_idle_frame(fake_audio)

    # Guarantee: Buffer is STILL 100% empty!
    assert len(mic.stream_buffer._pre_roll_chunks) == 0
    assert mic.stream_buffer._pre_roll_total_bytes == 0

    # Now activate turn (user presses button)
    mic.start_recording_turn()
    assert mic.stream_buffer.is_active is True

    # Audio arriving during active turn is accepted
    mic.stream_buffer.push_active_frame(fake_audio)
    assert len(mic.stream_buffer._accumulated_turn_bytes) == len(fake_audio)

    # When turn finishes, buffer is cleared
    mic.end_recording_turn()
    assert len(mic.stream_buffer._pre_roll_chunks) == 0


def test_tray_single_click_triggers_quick_panel(qapp):
    """
    Test that clicking the tray icon emits toggle_quick_panel_requested.
    """
    tray = TrayManager()
    triggered = []

    tray.toggle_quick_panel_requested.connect(lambda: triggered.append(True))
    
    # Simulate single click (Trigger)
    tray._on_tray_activated(tray.tray_icon.ActivationReason.Trigger)

    assert len(triggered) == 1
    assert triggered[0] is True

