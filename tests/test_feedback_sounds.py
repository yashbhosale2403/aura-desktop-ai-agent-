"""
Unit and regression tests for AURA Feedback Sounds & Beeps:
- Multiple sound feedback options (Modern Subtle Beep, Tech Pulse, Apple Chime, Crystal Bell, Minimal Click)
- Audio synthesis fidelity and non-blocking playback
- Preview functionality in Settings UI
- Startup sound feedback execution
"""

import pytest
import numpy as np
from unittest.mock import MagicMock, patch
from audio.chime_player import ChimePlayer, CHIME_SOUND_OPTIONS
from settings.settings_manager import settings_manager, DEFAULT_SETTINGS


def test_chime_sound_options_defined():
    """Verify all 5 sound feedback styles are registered with name and description."""
    option_ids = [opt["id"] for opt in CHIME_SOUND_OPTIONS]
    assert "subtle_beep" in option_ids
    assert "tech_pulse" in option_ids
    assert "apple_chime" in option_ids
    assert "crystal_bell" in option_ids
    assert "tactile_click" in option_ids
    assert len(option_ids) >= 5


def test_all_sounds_synthesize_clean_waveforms():
    """Verify all sound waveforms are non-empty, finite, and normalized float32 arrays."""
    player = ChimePlayer()
    
    for opt in CHIME_SOUND_OPTIONS:
        oid = opt["id"]
        wave = player._sound_waves.get(oid)
        assert wave is not None, f"Sound wave for {oid} missing"
        assert isinstance(wave, np.ndarray)
        assert wave.dtype == np.float32
        assert len(wave) > 0
        assert np.all(np.isfinite(wave))
        # Check normalized (-1.0 to 1.0)
        assert np.max(np.abs(wave)) <= 1.001

    # Verify startup wave and answer wave
    assert len(player._startup_wave) > 0
    assert np.all(np.isfinite(player._startup_wave))
    assert len(player._answer_wave) > 0


def test_chime_player_style_switching():
    """Verify changing sound style switches active waveform."""
    player = ChimePlayer(sound_style="subtle_beep")
    assert player.sound_style == "subtle_beep"
    w1 = player._activation_wave

    player.set_sound_style("crystal_bell")
    assert player.sound_style == "crystal_bell"
    w2 = player._activation_wave

    # Different styles must have distinct acoustic waveforms
    assert not np.array_equal(w1, w2)


def test_chime_preview_and_startup_dispatch():
    """Verify play_preview and play_startup invoke non-blocking sounddevice play."""
    player = ChimePlayer(enabled=True, volume=0.7)
    
    with patch("sounddevice.play") as mock_play:
        # Preview specific style
        player.play_preview("tech_pulse")
        import time
        time.sleep(0.05)
        assert mock_play.called

    with patch("sounddevice.play") as mock_play:
        # Startup sound
        player.set_startup_sound_enabled(True)
        player.play_startup()
        import time
        time.sleep(0.05)
        assert mock_play.called

    with patch("sounddevice.play") as mock_play:
        # Startup sound when disabled
        player.set_startup_sound_enabled(False)
        player.play_startup()
        import time
        time.sleep(0.05)
        assert not mock_play.called


def test_settings_schema_sound_defaults():
    """Verify settings schema includes default feedback sound options."""
    assert DEFAULT_SETTINGS["audio"]["chime_style"] == "subtle_beep"
    assert DEFAULT_SETTINGS["audio"]["startup_sound_enabled"] is True


def test_mic_settings_ui_sound_controls(qapp):
    """Verify Settings Audio tab renders sound options, preview button, and updates state."""
    from ui.microphone_settings import MicrophoneSettingsWidget
    from audio.microphone import MicrophoneManager
    from audio.audio_player import AudioPlayer

    mock_mic = MagicMock(spec=MicrophoneManager)
    mock_mic.stream_buffer = MagicMock()
    mock_player = MagicMock(spec=AudioPlayer)
    mock_chime = ChimePlayer(enabled=True, volume=0.6)

    widget = MicrophoneSettingsWidget(mock_mic, mock_player, chime_player=mock_chime)
    try:
        # Verify UI controls exist
        assert hasattr(widget, "combo_chime_style")
        assert hasattr(widget, "btn_preview_sound")
        assert hasattr(widget, "chk_chimes_enabled")
        assert hasattr(widget, "chk_startup_sound")
        assert hasattr(widget, "chime_vol_slider")

        # Verify dropdown items match registered options
        assert widget.combo_chime_style.count() >= 5

        # Test preview button triggers play_preview
        with patch.object(mock_chime, "play_preview") as mock_prev:
            widget.btn_preview_sound.click()
            mock_prev.assert_called_once()

        # Test dropdown selection updates chime player style
        widget.combo_chime_style.setCurrentIndex(1)  # tech_pulse
        assert mock_chime.sound_style == widget.combo_chime_style.currentData()
    finally:
        widget.close()
