"""
The "Keep audio" and "Close the microphone between questions" privacy switches,
and the idle-audio feed the "Hey AURA" wake word listens to.
No real microphone is opened: sounddevice's input stream is replaced with a fake.
"""

from unittest.mock import patch

import pytest

import audio.microphone as micmod
from audio.audio_player import AudioPlayer
from audio.wake_word import WakeWordDetector

FRAME = b"\x00\x10" * 400  # 25 ms of 16 kHz mono PCM
ANSWER = b"\x10\x00" * 2400


class _FakeStream:
    last = None

    def __init__(self, *_a, callback=None, **_k):
        self.callback = callback
        self.active = False
        _FakeStream.last = self

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        pass


@pytest.fixture
def fake_mic_device():
    with patch.object(micmod.sd, "RawInputStream", _FakeStream), \
         patch.object(micmod.sd, "query_devices", return_value={"default_samplerate": 16000}):
        yield


def test_keep_audio_on_keeps_last_answer_for_replay():
    player = AudioPlayer(retain_replay=True)
    player.play_chunk(ANSWER)
    player.mark_stream_complete()
    assert player.has_replay_audio() is True


def test_keep_audio_off_holds_no_answer_audio():
    player = AudioPlayer(retain_replay=False)
    player.play_chunk(ANSWER)
    player.mark_stream_complete()
    assert player.has_replay_audio() is False
    assert player.replay_last_audio() is False
    assert len(player._current_turn_audio) == 0


def test_turning_keep_audio_off_forgets_the_kept_answer():
    player = AudioPlayer(retain_replay=True)
    player.play_chunk(ANSWER)
    player.mark_stream_complete()
    player.set_retain_replay(False)
    assert player.has_replay_audio() is False


def test_close_mic_switch_releases_and_reopens_the_device(fake_mic_device):
    mic = micmod.MicrophoneManager(strict_privacy_mode=False)
    mic.start()
    _FakeStream.last.callback(FRAME, 400, None, None)
    assert mic.stream_buffer._pre_roll_total_bytes > 0

    mic.set_strict_privacy_mode(True)
    assert mic._stream is None
    assert mic.stream_buffer._pre_roll_total_bytes == 0

    # Strict: the device opens for a turn and closes when it ends
    mic.start_recording_turn()
    assert mic._stream is not None
    _FakeStream.last.callback(FRAME, 400, None, None)
    assert len(mic.end_recording_turn()) == len(FRAME)
    assert mic._stream is None

    mic.set_strict_privacy_mode(False)
    assert mic._stream is not None
    mic.stop()


def test_wake_word_hears_idle_audio_only_when_the_mic_may_listen(fake_mic_device):
    mic = micmod.MicrophoneManager(strict_privacy_mode=False)
    detector = WakeWordDetector(microphone_manager=mic, is_busy_fn=lambda: False)
    detector.start()
    mic.start()
    _FakeStream.last.callback(FRAME, 400, None, None)
    assert len(detector._buffer) == len(FRAME)

    detector._buffer.clear()
    mic.strict_privacy_mode = True
    mic._input_callback(FRAME, 400, None, None)
    assert len(detector._buffer) == 0
    detector.stop()
    mic.stop()
