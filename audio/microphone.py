"""
Microphone Manager and Low-Latency Input Stream.
Captures microphone audio via sounddevice.InputStream.
Continuously runs pre-roll buffering while idle (ZERO network transmission),
processes audio (gain, rumble filter, clipping detection, dBFS metering),
and dispatches frames during active Push-to-Talk turns.
Handles hotplugging and device recovery.
"""

import time
import threading
import logging
import sounddevice as sd
import numpy as np
from typing import Optional, List, Dict, Any, Callable, Tuple
from audio.audio_processor import AudioProcessor, TARGET_SAMPLE_RATE
from audio.noise_suppression import NoiseSuppressor
from audio.agc import AdaptiveGainController
from audio.audio_stream import AudioStreamBuffer
from diagnostics.performance_monitor import perf_monitor

logger = logging.getLogger("AURA.Microphone")


def list_audio_input_devices() -> List[Dict[str, Any]]:
    """List all available audio input devices on the system."""
    devices = []
    try:
        host_apis = sd.query_hostapis()
        device_list = sd.query_devices()
        for idx, dev in enumerate(device_list):
            if dev.get("max_input_channels", 0) > 0:
                host_api_name = host_apis[dev["hostapi"]]["name"] if dev.get("hostapi") is not None else ""
                devices.append({
                    "index": idx,
                    "name": dev["name"],
                    "host_api": host_api_name,
                    "channels": dev["max_input_channels"],
                    "default_samplerate": int(dev["default_samplerate"]),
                })
    except Exception as e:
        logger.error("Failed to query input devices: %s", e)
    return devices


def list_audio_output_devices() -> List[Dict[str, Any]]:
    """List all available audio output devices on the system."""
    devices = []
    try:
        host_apis = sd.query_hostapis()
        device_list = sd.query_devices()
        for idx, dev in enumerate(device_list):
            if dev.get("max_output_channels", 0) > 0:
                host_api_name = host_apis[dev["hostapi"]]["name"] if dev.get("hostapi") is not None else ""
                devices.append({
                    "index": idx,
                    "name": dev["name"],
                    "host_api": host_api_name,
                    "channels": dev["max_output_channels"],
                    "default_samplerate": int(dev["default_samplerate"]),
                })
    except Exception as e:
        logger.error("Failed to query output devices: %s", e)
    return devices


class MicrophoneManager:
    """Manages microphone capture stream, conditioning, and level monitoring."""

    def __init__(
        self,
        device_index: Optional[int] = None,
        gain: float = 1.0,
        noise_gate_enabled: bool = True,
        noise_gate_threshold_db: float = -54.0,
        pre_roll_ms: int = 180,
        strict_privacy_mode: bool = False,
        on_level_update: Optional[Callable[[float, bool], None]] = None
    ):
        self.device_index = device_index
        self.gain = gain
        self.noise_gate_enabled = noise_gate_enabled
        self.noise_gate_threshold_db = noise_gate_threshold_db
        self.strict_privacy_mode = strict_privacy_mode

        # Level listeners (multi-subscriber pattern prevents UI clobbering)
        self._level_listeners: List[Callable[[float, bool], None]] = []
        if on_level_update is not None:
            self._level_listeners.append(on_level_update)

        # Frame listeners for direct streaming
        self._frame_listeners: List[Callable[[bytes], None]] = []

        # Idle-audio listeners (the opt-in "Hey AURA" wake word). They get frames only between
        # turns, and never while strict privacy mode keeps the microphone closed when idle.
        self._audio_listeners: List[Callable[[bytes], None]] = []

        # Audio stream buffer (pre-roll + active turn)
        self.stream_buffer = AudioStreamBuffer(pre_roll_ms=pre_roll_ms)
        
        # Audio conditioning
        self.processor = AudioProcessor(source_sample_rate=TARGET_SAMPLE_RATE)
        self.suppressor = NoiseSuppressor(
            sample_rate=TARGET_SAMPLE_RATE,
            gate_threshold_db=noise_gate_threshold_db
        )
        self.agc = AdaptiveGainController(sample_rate=TARGET_SAMPLE_RATE)

        self._stream: Optional[sd.RawInputStream] = None
        self._running = False
        self._actual_sample_rate = TARGET_SAMPLE_RATE
        self._lock = threading.Lock()
        self._last_level_emit_time = 0.0

    @property
    def on_level_update(self) -> Optional[Callable[[float, bool], None]]:
        return self._level_listeners[0] if self._level_listeners else None

    @on_level_update.setter
    def on_level_update(self, callback: Optional[Callable[[float, bool], None]]):
        if callback is not None and callback not in self._level_listeners:
            self._level_listeners.append(callback)

    def add_level_listener(self, listener: Callable[[float, bool], None]):
        """Register a callback for live dBFS and clipping telemetry."""
        if listener not in self._level_listeners:
            self._level_listeners.append(listener)

    def remove_level_listener(self, listener: Callable[[float, bool], None]):
        """Unregister a dBFS callback."""
        if listener in self._level_listeners:
            self._level_listeners.remove(listener)

    def add_frame_listener(self, listener: Callable[[bytes], None]):
        """Register a callback for processed active-turn audio frames."""
        if listener not in self._frame_listeners:
            self._frame_listeners.append(listener)

    def remove_frame_listener(self, listener: Callable[[bytes], None]):
        """Unregister an active-turn audio frame callback."""
        if listener in self._frame_listeners:
            self._frame_listeners.remove(listener)

    def add_audio_listener(self, listener: Callable[[bytes], None]):
        """Register a callback for processed idle (between-turn) audio frames."""
        if listener not in self._audio_listeners:
            self._audio_listeners.append(listener)

    def remove_audio_listener(self, listener: Callable[[bytes], None]):
        """Unregister an idle-audio callback."""
        if listener in self._audio_listeners:
            self._audio_listeners.remove(listener)

    def set_strict_privacy_mode(self, enabled: bool):
        """Apply the "close the microphone when idle" switch while the app runs.
        On: no pre-roll buffering, and the device is released now (or when the current turn ends).
        Off: reopen the device so the instant-start buffer and the wake word work again."""
        enabled = bool(enabled)
        if enabled == self.strict_privacy_mode:
            return
        self.strict_privacy_mode = enabled
        if enabled:
            if not self.stream_buffer.is_active:
                self.stop()
            logger.info("Strict privacy on: microphone closed between turns.")
        else:
            self.start()
            logger.info("Strict privacy off: microphone kept open between turns.")

    def start(self) -> bool:
        """Start microphone input stream."""
        with self._lock:
            if self._stream is not None:
                return True

            try:
                # Query device sample rate (works for both None and specific device indices)
                sample_rate = TARGET_SAMPLE_RATE
                try:
                    dev_info = sd.query_devices(self.device_index, "input")
                    dev_rate = int(dev_info.get("default_samplerate", TARGET_SAMPLE_RATE))
                    # Prefer native rate if supported (e.g. 44.1kHz or 48kHz), else 16kHz
                    sample_rate = dev_rate if dev_rate in (16000, 48000, 44100) else TARGET_SAMPLE_RATE
                except Exception as ex:
                    logger.warning("Could not query device samplerate; defaulting to 16kHz: %s", ex)
                    sample_rate = TARGET_SAMPLE_RATE

                self._actual_sample_rate = sample_rate
                self.processor.set_source_sample_rate(sample_rate)

                # Block size: ~25ms chunks (400 samples at 16kHz, 1200 at 48kHz)
                block_size = int(sample_rate * 0.025)

                self._stream = sd.RawInputStream(
                    samplerate=sample_rate,
                    channels=1,
                    dtype="int16",
                    device=self.device_index,
                    blocksize=block_size,
                    callback=self._input_callback
                )
                self._stream.start()
                self._running = True
                logger.info(
                    "Microphone stream started (Device: %s, Rate: %d Hz, BlockSize: %d).",
                    self.device_index if self.device_index is not None else "Default",
                    sample_rate,
                    block_size
                )
                return True
            except Exception as e:
                logger.error("Failed to start microphone stream: %s", e)
                self._stream = None
                self._running = False
                return False

    def stop(self):
        """Stop and release microphone stream."""
        with self._lock:
            self._running = False
            if self._stream is not None:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception as e:
                    logger.error("Error closing microphone stream: %s", e)
                finally:
                    self._stream = None
            self.stream_buffer.clear()
            logger.info("Microphone stream stopped and hardware released.")

        # Notify level listeners that microphone is silent / idle (-60 dBFS)
        for listener in list(self._level_listeners):
            try:
                listener(-60.0, False)
            except Exception:
                pass

    def set_device(self, device_index: Optional[int]):
        """Change active microphone device."""
        if self.device_index != device_index:
            was_running = self._running
            self.stop()
            self.device_index = device_index
            if was_running:
                self.start()

    def start_recording_turn(self):
        """Called upon key-down or click: activate microphone stream and start turn."""
        if not self._running:
            self.start()
        perf_monitor.record_mic_active()
        self.suppressor.reset_state()
        self.agc.reset()
        self.stream_buffer.start_turn()
        logger.debug("Microphone recording turn started.")

    def end_recording_turn(self) -> bytes:
        """Called upon key-up or release: finish recording turn, return total PCM bytes."""
        total_bytes = self.stream_buffer.end_turn()
        if self.strict_privacy_mode:
            self.stop()
        logger.debug("Microphone recording turn ended (Total bytes: %d).", len(total_bytes))
        return total_bytes

    def is_silent(self, pcm_bytes: bytes) -> bool:
        """Check if turn audio is essentially silence."""
        return self.suppressor.is_silent_turn(pcm_bytes)

    def _input_callback(self, indata, frames, time_info, status):
        """Real-time sounddevice input callback."""
        if status:
            logger.debug("Microphone stream status: %s", status)

        raw_bytes = bytes(indata)
        if not raw_bytes:
            return

        # 1. Process chunk: Gain, clipping detection, RMS dBFS, and resample to 16kHz
        processed_bytes, dbfs, is_clipping = self.processor.process_input_frame(
            raw_bytes,
            gain=self.gain
        )

        # 2. Filter & Gate
        arr = np.frombuffer(processed_bytes, dtype=np.int16)
        cleaned_arr = self.suppressor.process(arr, enable_gate=self.noise_gate_enabled)

        # 3. Adaptive AGC & Dynamic Normalization
        normalized_arr = self.agc.process(cleaned_arr)
        cleaned_bytes = normalized_arr.tobytes()

        # 4. Buffer routing: STRICT PRIVACY ENFORCED
        if self.stream_buffer.is_active:
            self.stream_buffer.push_active_frame(cleaned_bytes)
            # Notify registered frame listeners (e.g. streaming to Gemini Live)
            for listener in list(self._frame_listeners):
                try:
                    listener(cleaned_bytes)
                except Exception as ex:
                    logger.error("Error in frame listener: %s", ex)
        else:
            # Idle: if strict privacy mode is on, zero buffering occurs while idle
            if not self.strict_privacy_mode:
                self.stream_buffer.push_idle_frame(cleaned_bytes)
                for listener in list(self._audio_listeners):
                    try:
                        listener(cleaned_bytes)
                    except Exception as ex:
                        logger.debug("Idle audio listener note: %s", ex)

        # 4. Notify UI of live audio levels (throttled to ~30 fps)
        now = time.perf_counter()
        if (now - self._last_level_emit_time) >= 0.033:
            self._last_level_emit_time = now
            for listener in list(self._level_listeners):
                try:
                    listener(dbfs, is_clipping)
                except Exception:
                    pass
