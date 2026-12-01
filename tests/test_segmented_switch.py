"""
Tests for Segmented Pill Engine Switch [ Model | API Key ].
Verifies segmented switch styling, bidirectional sync, and live engine transition.
"""

import pytest
from unittest.mock import MagicMock, patch
from PySide6.QtWidgets import QApplication
from ui.segmented_switch import SegmentedEngineSwitch
from ui.main_window import MainWindow
from controllers.push_to_talk import PushToTalkController, AssistantState
from settings.settings_manager import settings_manager


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def test_segmented_switch_modes(qapp):
    """Verify segment clicks change mode, styles, and emit signal."""
    switch = SegmentedEngineSwitch(current_mode="cloud")
    assert switch.get_mode() == "cloud"

    received_modes = []
    switch.mode_changed.connect(received_modes.append)

    # Click Model segment
    switch.btn_model.click()
    assert switch.get_mode() == "local"
    assert received_modes == ["local"]

    # Click API Key segment
    switch.btn_apikey.click()
    assert switch.get_mode() == "cloud"
    assert received_modes == ["local", "cloud"]

    # Click same segment again (should not emit duplicate)
    switch.btn_apikey.click()
    assert len(received_modes) == 2


def test_segmented_switch_set_mode_and_toggle(qapp):
    """Verify programmatic set_mode and toggle."""
    switch = SegmentedEngineSwitch(current_mode="local")
    assert switch.get_mode() == "local"

    switch.toggle()
    assert switch.get_mode() == "cloud"

    switch.toggle()
    assert switch.get_mode() == "local"

    # Set mode without signal
    received = []
    switch.mode_changed.connect(received.append)
    switch.set_mode("cloud", emit_signal=False)
    assert switch.get_mode() == "cloud"
    assert len(received) == 0


def test_main_window_has_segmented_switch(qapp):
    """Verify MainWindow integrates SegmentedEngineSwitch on home screen."""
    orig_mode = settings_manager.get("ai.engine_mode", "cloud")
    settings_manager.set("ai.engine_mode", "cloud", auto_save=False)
    try:
        mock_ctrl = MagicMock(spec=PushToTalkController)
        mock_ctrl.current_state = AssistantState.IDLE
        mock_ctrl.status_message = "Ready"

        window = MainWindow(mock_ctrl)
        assert hasattr(window, "engine_switch")
        assert isinstance(window.engine_switch, SegmentedEngineSwitch)
        assert hasattr(window, "engine_pill")  # backward compatibility alias

        modes_emitted = []
        window.engine_mode_changed.connect(modes_emitted.append)

        window.engine_switch.btn_model.click()
        assert "local" in modes_emitted
        window.close()
    finally:
        settings_manager.set("ai.engine_mode", orig_mode, auto_save=False)


def test_application_engine_mode_transition(qapp):
    """Verify Application handles live mode switch cleanly."""
    from app.application import PTTApplication

    with patch("security.credential_manager.CredentialManager.is_api_key_configured", return_value=True), \
         patch("sounddevice.play"), \
         patch("sounddevice.stop"), \
         patch("ai.session_manager.GeminiSessionManager.reconnect"), \
         patch("ai.session_manager.GeminiSessionManager.stop"):
        mock_guard = MagicMock()
        mock_guard.is_already_running.return_value = False
        app_instance = PTTApplication(qapp, guard=mock_guard)
        try:
            # Switch to local
            app_instance._on_engine_mode_changed("local")
            assert settings_manager.get("ai.engine_mode") == "local"
            assert app_instance.main_window.engine_switch.get_mode() == "local"

            # Switch back to cloud
            app_instance._on_engine_mode_changed("cloud")
            assert settings_manager.get("ai.engine_mode") == "cloud"
            assert app_instance.main_window.engine_switch.get_mode() == "cloud"
        finally:
            app_instance.shutdown()
