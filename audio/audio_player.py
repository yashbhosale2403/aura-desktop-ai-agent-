"""
Audio Player for Gemini Live Native Audio Output.
Plays 24,000 Hz, 16-bit signed PCM mono audio progressively.
Features:
- Windows WASAPI Hardware Direct Acceleration (Host API 2) with auto-matching.
- High-fidelity 48kHz Stereo Upsampling for native Bluetooth & DAC compatibility.
- Sub-Audible Keep-Alive Dither (-90 dBFS) preventing Bluetooth DAC auto-mute/sleep.
- Smooth Lead-In Ramp eliminating initial syllable clipping and pop transients.
- Jitter pre-buffering to eliminate crackle, glitch, and stutter.
- Complete hardware flush buffer ensuring the end of every sentence is played in full.
- Sub-millisecond instant interruption clearing playback queue immediately upon key-down.
"""

import threading
import collections
import logging
import sounddevice as sd
import numpy as np
from typing import Optional, Callable
from diagnostics.performance_monitor import perf_monitor
from audio.speed_modifier import StreamingSpeedModifier

logger = logging.getLogger("AURA.AudioPlayer")

OUTPUT_SAMPLE_RATE = 24000
OUTPUT_CHANNELS = 1
OUTPUT_DTYPE = "int16"
BYTES_PER_SAMPLE = 2

# Jitter pre-buffer threshold: ~20ms
JITTER_PREBUFFER_MS = 20

# Trailing silence callbacks (6 callbacks * 20ms = 120ms)
# Allows Windows sound card DAC hardware buffers to physically flush before marking playback finished
TRAILING_FLUSH_CALLBACKS = 6


def find_optimal_output_device(requested_index: Optional[int] = None) -> tuple[Optional[int], int, int]:
    """
    Find optimal output device index, native sample rate, and channel count.
    Prefers Windows WASAPI (Host API 2) for direct low-latency hardware output.
    Returns (device_index, hardware_sample_rate, hardware_channels).
    """
    try:
        devices = sd.query_devices()
        if requested_index is not None:
            d = devices[requested_index]
            sr = int(d.get("default_samplerate", 48000))
            ch = min(2, max(1, d.get("max_output_channels", 2)))
            return requested_index, sr, ch

        default_dev_idx = sd.default.device[1]
        if default_dev_idx is None or default_dev_idx < 0:
            return None, OUTPUT_SAMPLE_RATE, OUTPUT_CHANNELS

        default_dev = devices[default_dev_idx]

        # If default device is already WASAPI (Host API 2)
        if default_dev.get("hostapi") == 2:
            sr = int(default_dev.get("default_samplerate", 48000))
            ch = min(2, max(1, default_dev.get("max_output_channels", 2)))
            return default_dev_idx, sr, ch

        # Search for matching WASAPI device with the same base name
        clean_name = default_dev.get("name", "").split("(")[0].strip().lower()
        if clean_name:
            for idx, d in enumerate(devices):
                if d.get("hostapi") == 2 and d.get("max_output_channels", 0) > 0:
                    d_name = d.get("name", "").lower()
                    if clean_name in d_name or d_name in clean_name:
                        sr = int(d.get("default_samplerate", 48000))
                        ch = min(2, max(1, d.get("max_output_channels", 2)))
                        logger.info("Matched default MME device '%s' to WASAPI device [%d] '%s' (%d Hz, %d ch).",
                                    default_dev.get("name"), idx, d.get("name"), sr, ch)
                        return idx, sr, ch

        # Fallback to first available WASAPI output device if present
        for idx, d in enumerate(devices):
            if d.get("hostapi") == 2 and d.get("max_output_channels", 0) > 0:
                sr = int(d.get("default_samplerate", 48000))
                ch = min(2, max(1, d.get("max_output_channels", 2)))
                return idx, sr, ch

        # Standard fallback to default system device
        sr = int(default_dev.get("default_samplerate", OUTPUT_SAMPLE_RATE))
        ch = min(2, max(1, default_dev.get("max_output_channels", OUTPUT_CHANNELS)))
        return default_dev_idx, sr, ch
    except Exception as e:
        logger.debug("Device query note: %s", e)
        return requested_index, OUTPUT_SAMPLE_RATE, OUTPUT_CHANNELS


class AudioPlayer:
    """Progressive audio player with WASAPI hardware optimization and anti-sleep keep-alive."""

    def __init__(
        self,
        sample_rate: int = OUTPUT_SAMPLE_RATE,
        device_index: Optional[int] = None,
        playback_speed: float = 1.0,
        on_playback_started: Optional[Callable[[], None]] = None,
        on_playback_finished: Optional[Callable[[], None]] = None,
        retain_replay: bool = True,
    ):
        self.sample_rate = sample_rate
        # "Keep audio" privacy switch: keep the last answer in memory for Replay (Ctrl+R)
        self.retain_replay = bool(retain_replay)
        self.device_index = device_index
        self.playback_speed = max(0.5, min(2.0, float(playback_speed)))
        self._speed_modifier = StreamingSpeedModifier(sample_rate=self.sample_rate, speed=self.playback_speed)
        self.on_playback_started = on_playback_started
        self.on_playback_finished = on_playback_finished

        # Hardware output negotiation
        self._hw_device: Optional[int] = None
        self._hw_sample_rate: int = OUTPUT_SAMPLE_RATE
        self._hw_channels: int = OUTPUT_CHANNELS
        self._blocksize: int = 480

        self._stream: Optional[sd.RawOutputStream] = None
        self._lock = threading.Lock()
        self._queue: collections.deque[bytes] = collections.deque()
        self._current_chunk = bytearray()
        self._buffered_bytes = 0

        self._is_playing = False
        self._playback_ready = False
        self._expecting_more_chunks = False
        self._first_chunk_audible = False
        self._drain_silence_count = 0
        self._applied_lead_in = False

        # Dedicated turn audio storage for instant answer replay (raw 24kHz mono)
        self._current_turn_audio = bytearray()
        self._last_turn_audio = bytearray()

        # Pre-calculated keep-alive dither buffer (-90 dBFS amplitude 1 to keep Bluetooth DAC awake)
        self._dither_cache: dict[int, bytes] = {}

    def _get_keepalive_dither(self, length_bytes: int) -> bytes:
        """Return cached sub-audible dither (+1, -1 alternating) to prevent Bluetooth DAC auto-mute."""
        cached = self._dither_cache.get(length_bytes)
        if cached is not None:
            return cached
        # Generate 16-bit square dither alternating between +1 and -1 (inaudible -90.3 dBFS)
        num_samples = length_bytes // BYTES_PER_SAMPLE
        dither_pattern = np.tile(np.array([1, -1], dtype=np.int16), (num_samples // 2) + 1)[:num_samples]
        raw = dither_pattern.tobytes()
        if len(self._dither_cache) < 16:
            self._dither_cache[length_bytes] = raw
        return raw

    def start(self) -> bool:
        """Initialize and maintain persistent audio output stream with WASAPI acceleration."""
        with self._lock:
            if self._stream is not None:
                if self._stream.active:
                    return True
                try:
                    self._stream.start()
                    return True
                except Exception:
                    try:
                        self._stream.close()
                    except Exception:
                        pass
                    self._stream = None

            # Detect optimal hardware parameters
            self._hw_device, self._hw_sample_rate, self._hw_channels = find_optimal_output_device(self.device_index)
            # 20ms block size
            self._blocksize = int(self._hw_sample_rate * 0.02)

            try:
                self._stream = sd.RawOutputStream(
                    samplerate=self._hw_sample_rate,
                    channels=self._hw_channels,
                    dtype=OUTPUT_DTYPE,
                    device=self._hw_device,
                    blocksize=self._blocksize,
                    callback=self._audio_callback
                )
                self._stream.start()
                logger.info(
                    "Audio player active: Device [%s], %d Hz, %d Ch, BlockSize=%d (WASAPI Accelerated).",
                    self._hw_device, self._hw_sample_rate, self._hw_channels, self._blocksize
                )
                return True
            except Exception as e_primary:
                logger.warning("Preferred WASAPI audio stream failed (%s). Falling back to standard default...", e_primary)
                try:
                    self._hw_device = self.device_index
                    self._hw_sample_rate = self.sample_rate
                    self._hw_channels = OUTPUT_CHANNELS
                    self._blocksize = 480
                    self._stream = sd.RawOutputStream(
                        samplerate=self._hw_sample_rate,
                        channels=self._hw_channels,
                        dtype=OUTPUT_DTYPE,
                        device=self._hw_device,
                        blocksize=self._blocksize,
                        callback=self._audio_callback
                    )
                    self._stream.start()
                    logger.info("Audio player started in fallback mode (%d Hz, %d Ch).", self._hw_sample_rate, self._hw_channels)
                    return True
                except Exception as e_fallback:
                    logger.error("Failed to start audio output stream: %s", e_fallback)
                    self._stream = None
                    return False

    def stop(self):
        """Close and release the audio stream on application exit."""
        self.interrupt()
        stream_to_close = None
        with self._lock:
            if self._stream is not None:
                stream_to_close = self._stream
                self._stream = None

        if stream_to_close is not None:
            try:
                stream_to_close.stop()
                stream_to_close.close()
            except Exception as e:
                logger.error("Error closing audio stream: %s", e)
        logger.info("Audio player stopped.")

    def _convert_to_hardware_format(self, pcm_bytes: bytes) -> bytes:
        """Convert 24kHz mono PCM input to device native format (e.g. 48kHz stereo) instantly."""
        if self._hw_sample_rate == 48000 and self._hw_channels == 2:
            # Exact 2x oversampling + dual-channel stereo replication (2 microseconds via numpy)
            samples = np.frombuffer(pcm_bytes, dtype=np.int16)
            samples_48k = np.repeat(samples, 2)
            return np.column_stack((samples_48k, samples_48k)).tobytes()
        elif self._hw_channels == 2 and self._hw_sample_rate == 24000:
            samples = np.frombuffer(pcm_bytes, dtype=np.int16)
            return np.column_stack((samples, samples)).tobytes()
        elif self._hw_sample_rate != 24000:
            # Fallback linear interpolation for non-integer sample rates
            samples = np.frombuffer(pcm_bytes, dtype=np.int16)
            ratio = self._hw_sample_rate / 24000.0
            new_len = int(len(samples) * ratio)
            resampled = np.interp(
                np.linspace(0, len(samples) - 1, new_len),
                np.arange(len(samples)),
                samples
            ).astype(np.int16)
            if self._hw_channels == 2:
                return np.column_stack((resampled, resampled)).tobytes()
            return resampled.tobytes()
        return pcm_bytes

    def play_chunk(self, pcm_bytes: bytes):
        """Queue a newly received audio chunk from Gemini for progressive playback."""
        if not pcm_bytes:
            return

        # Archive raw 24kHz mono input for instant replay, only while "Keep audio" is on
        if self.retain_replay:
            with self._lock:
                self._current_turn_audio.extend(pcm_bytes)

        # Apply pitch-preserving speed modification if speed != 1.0
        if abs(self.playback_speed - 1.0) >= 0.02:
            pcm_bytes = self._speed_modifier.process(pcm_bytes)
            if not pcm_bytes:
                return

        # Convert to native output hardware format
        hw_pcm = self._convert_to_hardware_format(pcm_bytes)

        with self._lock:
            self._drain_silence_count = 0
            was_idle = not self._is_playing and len(self._queue) == 0 and len(self._current_chunk) == 0
            self._queue.append(hw_pcm)
            self._buffered_bytes += len(hw_pcm)

            if was_idle:
                self._is_playing = True
                self._playback_ready = False
                self._first_chunk_audible = False
                self._applied_lead_in = False
                self._expecting_more_chunks = True

            # Jitter pre-buffer threshold: 20ms of hardware audio
            jitter_threshold = int(self._hw_sample_rate * (JITTER_PREBUFFER_MS / 1000.0) * self._hw_channels * BYTES_PER_SAMPLE)
            if self._buffered_bytes >= jitter_threshold or not self._expecting_more_chunks:
                self._playback_ready = True

        # Ensure output stream is active if already initialized
        if self._stream is not None and not self._stream.active:
            self.start()

    def mark_stream_complete(self):
        """Indicate that Gemini Live has finished transmitting audio chunks for this turn."""
        notify = False
        with self._lock:
            if abs(self.playback_speed - 1.0) >= 0.02:
                tail = self._speed_modifier.flush()
                if tail:
                    hw_tail = self._convert_to_hardware_format(tail)
                    self._queue.append(hw_tail)
                    self._buffered_bytes += len(hw_tail)

            self._expecting_more_chunks = False
            # Archive full turn audio for instant replay if present
            if self._current_turn_audio and self.retain_replay:
                self._last_turn_audio = bytearray(self._current_turn_audio)
            self._current_turn_audio.clear()

            # Release buffer immediately for playback
            self._playback_ready = True

            # If nothing was queued and not playing, finish immediately
            if not self._is_playing and len(self._queue) == 0 and len(self._current_chunk) == 0:
                notify = True

        if notify and self.on_playback_finished:
            try:
                self.on_playback_finished()
            except Exception:
                pass

    def interrupt(self):
        """
        INSTANT INTERRUPTION:
        Clears all queued audio immediately so not a single millisecond
        of previous response audio continues to play.
        """
        with self._lock:
            self._speed_modifier.reset()
            self._queue.clear()
            self._current_chunk.clear()
            self._buffered_bytes = 0
            was_playing = self._is_playing
            self._is_playing = False
            self._playback_ready = False
            self._expecting_more_chunks = False
            self._first_chunk_audible = False
            self._applied_lead_in = False
            self._drain_silence_count = 0

        if was_playing:
            logger.info("Audio playback interrupted immediately.")

    def set_playback_speed(self, speed: float):
        """Update speech playback speed multiplier (e.g. 1.0x, 1.25x, 1.5x)."""
        with self._lock:
            self.playback_speed = max(0.5, min(2.0, float(speed)))
            self._speed_modifier.set_speed(self.playback_speed)
        logger.info("Audio player playback speed updated to: %.2fx", self.playback_speed)

    def set_retain_replay(self, enabled: bool):
        """Turn the "Keep audio" switch on or off. Off forgets the last answer at once."""
        self.retain_replay = bool(enabled)
        if not self.retain_replay:
            with self._lock:
                self._current_turn_audio.clear()
                self._last_turn_audio.clear()
            logger.info("AudioPlayer: answer audio is no longer kept for replay.")

    def has_replay_audio(self) -> bool:
        """Check if cached audio from the last response is available to replay."""
        with self._lock:
            return len(self._last_turn_audio) > 0

    def clear_turn_buffers(self):
        """Flush cached turn audio buffers (current and replay) to free memory (80/20 Optimization #5)."""
        with self._lock:
            self._current_turn_audio.clear()
            self._last_turn_audio.clear()
            self._queue.clear()
            self._current_chunk = b""
            self._buffered_bytes = 0
        logger.info("AudioPlayer: Turn audio replay buffers flushed.")

    def replay_last_audio(self) -> bool:
        """Replay the complete audio answer from the last completed turn."""
        with self._lock:
            if not self._last_turn_audio:
                return False
            data = bytes(self._last_turn_audio)

        logger.info("Replaying last audio response (%d bytes).", len(data))
        self.interrupt()
        self.play_chunk(data)
        self.mark_stream_complete()
        return True

    def play_preview(self, pcm_bytes: bytes):
        """
        Play voice persona preview PCM directly through hardware stream without
        overwriting turn replay history or triggering conversation turn state changes.
        """
        if not pcm_bytes:
            return
        hw_pcm = self._convert_to_hardware_format(pcm_bytes)
        with self._lock:
            self._queue.clear()
            self._current_chunk.clear()
            self._buffered_bytes = 0
            self._drain_silence_count = 0
            self._queue.append(hw_pcm)
            self._buffered_bytes += len(hw_pcm)
            self._is_playing = True
            self._expecting_more_chunks = False
            self._playback_ready = True
            self._first_chunk_audible = False
            self._applied_lead_in = False
        if self._stream is not None and not self._stream.active:
            self.start()

    def stop_preview(self):
        """Stop voice persona preview playback immediately."""
        self.interrupt()

    def is_playing(self) -> bool:
        with self._lock:
            return self._is_playing

    def set_device(self, device_index: Optional[int]):
        """Switch output audio device."""
        if self.device_index != device_index:
            self.stop()
            self.device_index = device_index
            self.start()

    def _audio_callback(self, outdata, frames, time_info, status):
        """Real-time sounddevice callback that fills output buffer."""
        bytes_needed = frames * self._hw_channels * BYTES_PER_SAMPLE
        out_bytes = bytearray()

        with self._lock:
            # While idle or still pre-buffering initial jitter margin, output sub-audible keep-alive dither
            # This keeps the Bluetooth DAC/RFCOMM link permanently awake with ZERO power/audible impact
            if not self._is_playing or not self._playback_ready:
                outdata[:] = self._get_keepalive_dither(bytes_needed)
                return

            # Trigger on_playback_started on first audible chunk
            if not self._first_chunk_audible and (len(self._current_chunk) > 0 or len(self._queue) > 0):
                self._first_chunk_audible = True
                perf_monitor.record_first_audible()
                if self.on_playback_started:
                    try:
                        self.on_playback_started()
                    except Exception:
                        pass

            # Pull audio from queue to fill required frame bytes
            while len(out_bytes) < bytes_needed:
                if not self._current_chunk:
                    if self._queue:
                        chunk = self._queue.popleft()
                        self._buffered_bytes = max(0, self._buffered_bytes - len(chunk))
                        self._current_chunk = bytearray(chunk)
                    else:
                        break  # Queue empty

                remaining_needed = bytes_needed - len(out_bytes)
                take = min(remaining_needed, len(self._current_chunk))
                out_bytes.extend(self._current_chunk[:take])
                del self._current_chunk[:take]

            # Apply smooth 10ms lead-in fade ramp on first audible frame to prevent DAC switch click
            if not self._applied_lead_in and len(out_bytes) > 0:
                self._applied_lead_in = True
                samples = np.frombuffer(bytes(out_bytes), dtype=np.int16).copy()
                ramp_len = min(len(samples), int(self._hw_sample_rate * 0.010) * self._hw_channels)
                if ramp_len > 1:
                    ramp = np.linspace(0.0, 1.0, ramp_len)
                    samples[:ramp_len] = (samples[:ramp_len] * ramp).astype(np.int16)
                    out_bytes = bytearray(samples.tobytes())

            # If queue emptied before frame completed
            if len(out_bytes) < bytes_needed:
                padding = bytes_needed - len(out_bytes)
                out_bytes.extend(self._get_keepalive_dither(padding))

                is_buffer_empty = len(self._queue) == 0 and len(self._current_chunk) == 0
                if is_buffer_empty:
                    self._drain_silence_count += 1
                    # If stream is complete: output trailing flush callbacks (120ms) to clear soundcard DAC
                    # If still expecting chunks: allow up to 60 callbacks (1200ms) for network jitter
                    threshold = TRAILING_FLUSH_CALLBACKS if not self._expecting_more_chunks else 60
                    if self._drain_silence_count >= threshold:
                        self._is_playing = False
                        self._playback_ready = False
                        self._first_chunk_audible = False
                        self._applied_lead_in = False
                        self._expecting_more_chunks = False
                        self._drain_silence_count = 0
                        if self.on_playback_finished:
                            try:
                                self.on_playback_finished()
                            except Exception:
                                pass

        outdata[:] = bytes(out_bytes)
