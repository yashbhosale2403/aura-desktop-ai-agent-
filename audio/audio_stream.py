"""
Audio Streaming and In-Memory Pre-roll Ring Buffer.
Ensures zero word cutoff by maintaining an in-memory ring buffer (150-250 ms)
that is prepended immediately when Push-to-Talk activates.
Enforces that NO audio is transmitted while idle.
"""

import collections
import threading
import logging
from typing import Optional, List

logger = logging.getLogger("AURA.AudioStream")

BYTES_PER_SAMPLE = 2  # 16-bit PCM mono
TARGET_SAMPLE_RATE = 16000


class AudioStreamBuffer:
    """
    Manages active streaming queue and the local in-memory pre-roll ring buffer.
    """

    def __init__(self, pre_roll_ms: int = 180, chunk_duration_ms: int = 25):
        self.pre_roll_ms = pre_roll_ms
        self.chunk_duration_ms = chunk_duration_ms
        
        # Calculate pre-roll capacity in bytes
        # 16000 samples/sec * 2 bytes/sample = 32000 bytes/sec = 32 bytes/ms
        self.bytes_per_ms = (TARGET_SAMPLE_RATE * BYTES_PER_SAMPLE) // 1000
        self.max_pre_roll_bytes = self.bytes_per_ms * pre_roll_ms
        
        # Chunk size in bytes (e.g. 25ms = 800 bytes)
        self.target_chunk_bytes = self.bytes_per_ms * chunk_duration_ms

        # In-memory circular pre-roll buffer (stores recent raw chunks)
        self._pre_roll_lock = threading.Lock()
        self._pre_roll_chunks: collections.deque[bytes] = collections.deque()
        self._pre_roll_total_bytes = 0

        # Active turn streaming queue (bounded to prevent runaway memory)
        self._stream_lock = threading.Lock()
        self._active_stream: Optional[collections.deque[bytes]] = None
        self._accumulated_turn_bytes = bytearray()
        self._is_active = False

    def set_pre_roll_ms(self, pre_roll_ms: int):
        """Dynamically resize pre-roll capacity."""
        with self._pre_roll_lock:
            self.pre_roll_ms = max(50, min(1000, pre_roll_ms))
            self.max_pre_roll_bytes = self.bytes_per_ms * self.pre_roll_ms
            while self._pre_roll_total_bytes > self.max_pre_roll_bytes and self._pre_roll_chunks:
                popped = self._pre_roll_chunks.popleft()
                self._pre_roll_total_bytes -= len(popped)

    def push_idle_frame(self, pcm_bytes: bytes):
        """
        Store frame in the local circular pre-roll buffer while idle.
        NEVER transmits audio over the network.
        """
        with self._pre_roll_lock:
            self._pre_roll_chunks.append(pcm_bytes)
            self._pre_roll_total_bytes += len(pcm_bytes)

            # Evict oldest chunks when capacity is exceeded
            while self._pre_roll_total_bytes > self.max_pre_roll_bytes and self._pre_roll_chunks:
                evicted = self._pre_roll_chunks.popleft()
                self._pre_roll_total_bytes -= len(evicted)

    def start_turn(self):
        """
        Transition from idle to active speech recording.
        Drains the in-memory pre-roll buffer and prepends it to the active stream.
        """
        with self._pre_roll_lock:
            pre_roll_data = b"".join(self._pre_roll_chunks)
            self._pre_roll_chunks.clear()
            self._pre_roll_total_bytes = 0

        with self._stream_lock:
            self._is_active = True
            self._active_stream = collections.deque(maxlen=100)  # Bound queue to max 100 frames (~2.5s)
            self._accumulated_turn_bytes.clear()

            # Prepend pre-roll buffer
            if pre_roll_data:
                self._active_stream.append(pre_roll_data)
                self._accumulated_turn_bytes.extend(pre_roll_data)
                logger.debug("Prepended %d bytes (%.1f ms) of pre-roll audio.", len(pre_roll_data), len(pre_roll_data) / self.bytes_per_ms)

    def push_active_frame(self, pcm_bytes: bytes):
        """
        Push incoming microphone frame into the live transmission queue.
        """
        with self._stream_lock:
            if not self._is_active or self._active_stream is None:
                return
            self._active_stream.append(pcm_bytes)
            self._accumulated_turn_bytes.extend(pcm_bytes)

    def pop_frame(self) -> Optional[bytes]:
        """
        Pop the next available frame to be sent to Gemini Live.
        Returns None if queue is currently empty.
        """
        with self._stream_lock:
            if self._active_stream and len(self._active_stream) > 0:
                return self._active_stream.popleft()
            return None

    def end_turn(self) -> bytes:
        """
        End turn recording, clear active stream, and return total turn bytes.
        """
        with self._stream_lock:
            self._is_active = False
            total_turn_bytes = bytes(self._accumulated_turn_bytes)
            self._active_stream = None
            self._accumulated_turn_bytes.clear()

        # Clear pre-roll buffer
        with self._pre_roll_lock:
            self._pre_roll_chunks.clear()
            self._pre_roll_total_bytes = 0

        return total_turn_bytes

    def clear(self):
        """Emergency clear all buffers."""
        with self._pre_roll_lock:
            self._pre_roll_chunks.clear()
            self._pre_roll_total_bytes = 0
        with self._stream_lock:
            self._is_active = False
            self._active_stream = None
            self._accumulated_turn_bytes.clear()

    @property
    def is_active(self) -> bool:
        with self._stream_lock:
            return self._is_active

