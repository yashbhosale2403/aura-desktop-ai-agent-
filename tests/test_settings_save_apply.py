"""
Comprehensive Verification Tests for Settings Save & Apply Functionality.
Ensures every setting option across all 5 categories (Shortcut, Audio, Intelligence,
System, Privacy) is persisted to storage and immediately applied to live components.
"""

import sys
import pytest
from unittest.mock import MagicMock, patch
from PySide6.QtWidgets import QApplication

from settings.settings_manager import settings_manager
from keyboard.shortcut_manager import ShortcutManager
from keyboard.shortcut_capture import CapturedShortcut
from audio.microphone import MicrophoneManager
from audio.audio_player import AudioPlayer
from audio.chime_player import ChimePlayer
from security.credential_manager import CredentialManager
from ui.settings_window import SettingsDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    yield app


def test_shortcut_tab_save_and_apply(qapp):
    """Verify that keyboard shortcut settings are completely saved and applied."""
    mock_mgr = MagicMock(spec=ShortcutManager)
    mock_mgr._shortcut = CapturedShortcut("F8", 0x77, 0x42, [])

    from ui.keyboard_settings import KeyboardSettingsWidget
    widget = KeyboardSettingsWidget(mock_mgr)

    # Change settings
    widget.chk_enabled.setChecked(False)
    widget.cb_dual_layer.setChecked(False)
    widget.combo_interaction_mode.setCurrentIndex(1)  # toggle_to_talk

    new_sc = CapturedShortcut("F10", 0x79, 0x44, ["Ctrl"])
    widget._pending_shortcut = new_sc

    # Execute save
    widget.save()

    assert settings_manager.get("shortcut.enabled") is False
    assert settings_manager.get("shortcut.dual_layer_polling_enabled") is False
    assert settings_manager.get("interaction_mode") == "toggle_to_talk"
    mock_mgr.set_enabled.assert_called_with(False)
    mock_mgr.set_dual_layer_enabled.assert_called_with(False)
    assert mock_mgr._mode == "toggle_to_talk"

    # Reset
    settings_manager.set("shortcut.enabled", True)
    settings_manager.set("shortcut.dual_layer_polling_enabled", True)
    settings_manager.set("interaction_mode", "push_to_talk")
    settings_manager.save()


def test_audio_tab_save_and_apply(qapp):
    """Verify that all audio devices, gains, gates, speeds, and chimes are saved and applied."""
    mock_mic = MagicMock(spec=MicrophoneManager)
    mock_mic.suppressor = MagicMock()
    mock_mic.stream_buffer = MagicMock()

    mock_player = MagicMock(spec=AudioPlayer)
    mock_chime = MagicMock(spec=ChimePlayer)

    from ui.microphone_settings import MicrophoneSettingsWidget
    widget = MicrophoneSettingsWidget(mock_mic, mock_player, chime_player=mock_chime)

    # Adjust controls
    widget.gain_slider.setValue(15)  # 1.5x
    widget.chk_gate.setChecked(False)
    widget.gate_slider.setValue(-40)
    widget.combo_speed.setCurrentIndex(2)  # 1.1x
    widget.combo_preroll.setCurrentIndex(0)  # 120ms
    widget.chk_chimes_enabled.setChecked(False)
    widget.chk_startup_sound.setChecked(False)
    widget.chime_vol_slider.setValue(45)

    # Execute save
    widget.save()

    assert settings_manager.get("audio.input_gain") == 1.5
    assert settings_manager.get("audio.noise_gate_enabled") is False
    assert settings_manager.get("audio.noise_gate_threshold_db") == -40.0
    assert settings_manager.get("audio.playback_speed") == 1.1
    assert settings_manager.get("audio.pre_roll_ms") == 120
    assert settings_manager.get("audio.chimes_enabled") is False
    assert settings_manager.get("audio.startup_sound_enabled") is False
    assert settings_manager.get("audio.chimes_volume") == 0.45

    # Verify live hardware calls
    assert mock_mic.gain == 1.5
    assert mock_mic.noise_gate_enabled is False
    assert mock_mic.noise_gate_threshold_db == -40.0
    assert mock_mic.suppressor.gate_threshold_db == -40.0
    mock_mic.stream_buffer.set_pre_roll_ms.assert_called_with(120)
    mock_player.set_playback_speed.assert_called_with(1.1)
    mock_chime.set_enabled.assert_called_with(False)
    mock_chime.set_startup_sound_enabled.assert_called_with(False)
    mock_chime.set_volume.assert_called_with(0.45)

    # Reset
    settings_manager.set("audio.input_gain", 1.2)
    settings_manager.set("audio.noise_gate_enabled", True)
    settings_manager.set("audio.noise_gate_threshold_db", -54.0)
    settings_manager.set("audio.playback_speed", 1.0)
    settings_manager.set("audio.pre_roll_ms", 180)
    settings_manager.set("audio.chimes_enabled", True)
    settings_manager.set("audio.startup_sound_enabled", True)
    settings_manager.set("audio.chimes_volume", 0.6)
    settings_manager.save()


def _wait_for(qapp, condition, timeout_s=3.0):
    import time
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def test_settings_dialog_full_save_and_apply(qapp):
    """Every control applies on its own (no Save button): changes are saved right away,
    the app is told once, and closing keeps a half-typed field."""
    mock_shortcut_mgr = MagicMock(spec=ShortcutManager)
    mock_shortcut_mgr._shortcut = CapturedShortcut("F8", 0x77, 0x42, [])

    mock_mic = MagicMock(spec=MicrophoneManager)
    mock_mic.suppressor = MagicMock()
    mock_mic.stream_buffer = MagicMock()

    mock_player = MagicMock(spec=AudioPlayer)
    mock_chime = MagicMock(spec=ChimePlayer)
    mock_cred = MagicMock(spec=CredentialManager)
    mock_cred.get_api_key.return_value = "AIzaSyTestKey123"
    mock_cred.is_api_key_configured.return_value = True

    # Snapshot original values so running tests doesn't leave side effects in user settings
    keys = [
        "ai.engine_mode", "ai.model", "ai.language", "ui.start_minimized", "system.minimize_to_tray",
        "system.notifications_enabled", "system.prevent_duplicate_instances", "ui.show_floating_indicator",
        "privacy.retain_transcripts", "privacy.retain_audio", "privacy.strict_zero_listen_idle",
        "system.start_with_windows",
    ]
    orig_vals = {k: settings_manager.get(k) for k in keys}
    settings_manager.set("ai.engine_mode", "local", auto_save=False)
    settings_manager.set("ai.language", "Indian English", auto_save=False)

    with patch("app.lifecycle.WindowsStartupManager.set_startup_enabled") as mock_startup,          patch("app.lifecycle.WindowsStartupManager.is_startup_enabled", return_value=True):
        dialog = SettingsDialog(
            shortcut_manager=mock_shortcut_mgr,
            microphone=mock_mic,
            audio_player=mock_player,
            credential_manager=mock_cred,
            chime_player=mock_chime
        )
        applied_called = []
        dialog.settings_applied.connect(lambda: applied_called.append(True))
        try:
            # 1. Intelligence: the engine buttons commit on click (a key is saved)
            dialog.btn_engine_cloud.click()
            assert settings_manager.get("ai.engine_mode") == "cloud"
            dialog.combo_model.setCurrentIndex(0)

            # 2. System
            dialog.chk_startup.setChecked(not dialog.chk_startup.isChecked())
            dialog.chk_startup.setChecked(False)
            dialog.chk_start_minimized.setChecked(True)
            dialog.chk_tray.setChecked(False)
            dialog.chk_notifs.setChecked(False)
            dialog.chk_single_instance.setChecked(True)
            dialog.chk_floating.setChecked(True)

            # 3. Privacy
            dialog.chk_retain_transcripts.setChecked(True)
            dialog.chk_retain_audio.setChecked(False)
            dialog.chk_strict_idle.setChecked(True)

            # No Save button: the changes land on their own a moment later
            assert _wait_for(qapp, lambda: settings_manager.get("privacy.strict_zero_listen_idle") is True)
            assert settings_manager.get("ai.model") == dialog.combo_model.itemText(0)
            assert settings_manager.get("ui.start_minimized") is True
            assert settings_manager.get("system.minimize_to_tray") is False
            assert settings_manager.get("system.notifications_enabled") is False
            assert settings_manager.get("system.prevent_duplicate_instances") is True
            assert settings_manager.get("ui.show_floating_indicator") is True
            assert settings_manager.get("privacy.retain_transcripts") is True
            assert settings_manager.get("privacy.retain_audio") is False
            mock_startup.assert_called_with(False, start_minimized=True)

            # The app re-applies once for the whole burst of changes
            assert _wait_for(qapp, lambda: len(applied_called) >= 1)
            qapp.processEvents()
            assert len(applied_called) == 1, "settings_applied should fire once per burst of changes"
            assert "Saved" in dialog.lbl_applied.text()

            # A typed field counts when you leave it, or when the window closes
            dialog.txt_language.setText("British English")
            dialog.done(0)
            assert settings_manager.get("ai.language") == "British English"
        finally:
            for k, v in orig_vals.items():
                if v is not None:
                    settings_manager.set(k, v, auto_save=False)
            settings_manager.set("ai.language", "Indian English", auto_save=False)
            settings_manager.save()
            dialog.deleteLater()
