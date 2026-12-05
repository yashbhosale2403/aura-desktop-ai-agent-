"""
Unit Tests for Database, Settings Manager, and Persistence.
"""

import pytest
import tempfile
from pathlib import Path
from settings.database import SettingsStorage
from settings.settings_manager import SettingsManager


def test_settings_storage_atomic_save_and_load():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "test_config.json"
        storage = SettingsStorage(file_path=config_path)

        data = {"shortcut": {"key_name": "F8", "vk_code": 119}}
        assert storage.save(data) is True

        loaded = storage.load()
        assert loaded == data


def test_settings_manager_dot_notation_and_listeners():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "test_config.json"
        storage = SettingsStorage(file_path=config_path)
        mgr = SettingsManager(storage=storage)

        # Get default
        assert mgr.get("shortcut.key_name") == "F8"

        # Set and test listener
        events = []
        mgr.add_listener(lambda path, val: events.append((path, val)))

        mgr.set("shortcut.key_name", "F9")
        assert mgr.get("shortcut.key_name") == "F9"
        assert len(events) == 1
        assert events[0] == ("shortcut.key_name", "F9")

        # Reload from fresh manager instance
        mgr2 = SettingsManager(storage=storage)
        assert mgr2.get("shortcut.key_name") == "F9"


def test_ai_voice_setting_persistence():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "test_config.json"
        storage = SettingsStorage(file_path=config_path)
        mgr = SettingsManager(storage=storage)

        indian_voice = "Aoede (Indian - Female, Warm & Natural Human Voice)"
        mgr.set("ai.voice", indian_voice)
        mgr.set("ai.language", "Indian English")
        assert mgr.save() is True

        mgr_reloaded = SettingsManager(storage=storage)
        assert mgr_reloaded.get("ai.voice") == indian_voice
        assert mgr_reloaded.get("ai.language") == "Indian English"


def test_audio_chimes_settings_defaults_and_updates():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "test_config.json"
        storage = SettingsStorage(file_path=config_path)
        mgr = SettingsManager(storage=storage)

        # Default chimes settings
        assert mgr.get("audio.chimes_enabled") is True
        assert mgr.get("audio.chimes_volume") == 0.6

        # Update
        mgr.set("audio.chimes_enabled", False)
        mgr.set("audio.chimes_volume", 0.8)
        assert mgr.save() is True

        mgr_reloaded = SettingsManager(storage=storage)
        assert mgr_reloaded.get("audio.chimes_enabled") is False
        assert mgr_reloaded.get("audio.chimes_volume") == 0.8


def test_playback_speed_setting_persistence():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "test_config.json"
        storage = SettingsStorage(file_path=config_path)
        mgr = SettingsManager(storage=storage)

        # Default playback speed
        assert mgr.get("audio.playback_speed") == 1.0

        # Update to 1.25x and 1.5x
        mgr.set("audio.playback_speed", 1.25)
        assert mgr.save() is True

        mgr_reloaded = SettingsManager(storage=storage)
        assert mgr_reloaded.get("audio.playback_speed") == 1.25

        mgr.set("audio.playback_speed", 1.5)
        assert mgr.save() is True
        mgr_reloaded2 = SettingsManager(storage=storage)
        assert mgr_reloaded2.get("audio.playback_speed") == 1.5






def test_settings_dialog_popup_sizing_and_scroll():
    """Verify that SettingsDialog creates a bounded popup window with scroll areas and save/cancel buttons."""
    from PySide6.QtWidgets import QApplication, QScrollArea
    from unittest.mock import MagicMock
    from ui.settings_window import SettingsDialog
    import sys

    app = QApplication.instance() or QApplication(sys.argv)

    mock_shortcut = MagicMock()
    mock_shortcut._shortcut = None
    mock_mic = MagicMock()
    mock_player = MagicMock()
    mock_cred = MagicMock()
    mock_cred.is_api_key_configured.return_value = False
    mock_cred.get_api_key.return_value = ""

    dlg = SettingsDialog(
        shortcut_manager=mock_shortcut,
        microphone=mock_mic,
        audio_player=mock_player,
        credential_manager=mock_cred,
        parent=None
    )

    # 1. Verify window properties
    assert dlg.isModal() is False
    assert dlg.windowTitle() == "AURA - Settings"

    # 2. Verify all tabs are wrapped in QScrollArea
    assert dlg.tabs.count() == 6  # Shortcut, Audio, Intelligence, System, Privacy, Productivity
    for i in range(dlg.tabs.count()):
        tab_widget = dlg.tabs.widget(i)
        assert isinstance(tab_widget, QScrollArea), f"Tab {i} must be wrapped in QScrollArea to prevent stretching"

    # 3. Verify centering logic
    # Opens wide enough for every page, but never bigger than 860x640 or the screen
    dlg.center_on_screen()
    geom = dlg.geometry()
    assert dlg.minimumWidth() <= geom.width() <= 860
    assert geom.height() <= 640

    # 4. Verify sidebar elements and search
    assert hasattr(dlg, "txt_search")
    assert len(dlg._sidebar_buttons) == 6
    assert hasattr(dlg, "btn_preview_voice")

    # Test live search switching to Audio category
    dlg.txt_search.setText("mic")
    assert dlg.tabs.currentIndex() == 1  # Audio & Mic tab

    # Test live search switching to Shortcut category
    dlg.txt_search.setText("key")
    assert dlg.tabs.currentIndex() == 0  # Shortcut tab

    dlg.close()


def test_voice_preview_synthesizer():
    """Verify that voice preview synthesizer generates valid 24kHz 16-bit PCM audio."""
    from audio.voice_preview import generate_voice_preview_pcm

    pcm = generate_voice_preview_pcm("Aoede", sample_rate=24000, duration_sec=1.0)
    assert len(pcm) == 24000 * 2  # 24,000 samples * 2 bytes/sample
    assert isinstance(pcm, bytes)

    pcm_puck = generate_voice_preview_pcm("Puck", sample_rate=24000, duration_sec=1.0)
    assert len(pcm_puck) == 24000 * 2


def test_keyboard_settings_3d_keycap_and_preset_chips():
    """Verify 3D keycap widget and quick-preset chip binding."""
    from unittest.mock import MagicMock
    from keyboard.shortcut_capture import CapturedShortcut
    from ui.keyboard_settings import KeyboardSettingsWidget

    mock_mgr = MagicMock()
    mock_mgr._shortcut = CapturedShortcut("F8", 0x77, 0x42, [])

    widget = KeyboardSettingsWidget(mock_mgr)
    assert hasattr(widget, "keycap_3d")
    assert widget.keycap_3d._key_text == "F8"

    # Apply Right Ctrl preset chip
    widget._apply_preset_chip("Right Control", 0xA3, 0x1D, [])
    assert widget._pending_shortcut.key_name == "Right Control"
    assert widget.key_label.text() == "Right Control"
    assert widget.keycap_3d._key_text == "Right Control"
    assert widget.btn_save.isEnabled() is True


def test_microphone_settings_20_segment_led_and_waveform():
    """Verify 20-segment LED VU meter and audio test waveform visualizer."""
    from unittest.mock import MagicMock
    from ui.microphone_settings import MicrophoneSettingsWidget, SegmentedLEDMeter, AudioWaveformVisualizer

    mock_mic = MagicMock()
    mock_player = MagicMock()

    widget = MicrophoneSettingsWidget(mock_mic, mock_player)
    assert hasattr(widget, "led_meter")
    assert hasattr(widget, "waveform_visualizer")
    assert isinstance(widget.led_meter, SegmentedLEDMeter)
    assert isinstance(widget.waveform_visualizer, AudioWaveformVisualizer)

    # Test LED meter sweet spot update (-15 dBFS is inside -16 to -14 dBFS target)
    widget._on_mic_level_update(-15.0, False)
    assert "Just right" in widget.clipping_indicator.text()
    assert widget.led_meter._current_dbfs == -15.0

    # Test waveform visualizer with synthetic PCM
    test_pcm = (b"\x00\x00\x20\x10" * 400)
    widget.waveform_visualizer.set_waveform_data(test_pcm)
    assert widget.waveform_visualizer._has_data is True
    assert len(widget.waveform_visualizer._peaks) == 36

