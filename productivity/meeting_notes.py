"""Meeting and lecture notes: record, transcribe in chunks while recording, then summarise with
decisions and action items into a Markdown note.

The recording uses its own microphone stream (so push-to-talk keeps working) and is
transcribed on this PC by default; the summary follows Settings (offline unless you allow cloud).
The audio itself is deleted after transcription unless "Keep meeting audio" is on.
"""
from __future__ import annotations

import queue
import threading
import time
import wave
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional

SAMPLE_RATE = 16000
CHUNK_SECONDS = 30
MAX_HOURS = 3

SUMMARY_INSTRUCTION = (
    "These are notes transcribed from a meeting or lecture. Write Markdown with exactly these sections:\n"
    "## Summary\n3-6 short bullet points.\n## Decisions\nBullets, or 'None recorded'.\n"
    "## Action items\nChecklist lines like '- [ ] Name: task (due date if said)', or 'None recorded'.\n"
    "## Questions to follow up\nBullets, or 'None'.\nUse only what the transcript says."
)


def meetings_dir() -> Path:
    from productivity.jsonstore import config_path
    return config_path("meetings")


class MeetingRecorder:
    """start() / stop(). Transcription runs while recording; stop() returns the finished note path."""

    def __init__(self, transcribe: Callable[[bytes], str], summarize: Callable[[str], str],
                 notes_dir: Optional[Path] = None, stream_factory=None,
                 on_status: Optional[Callable[[str], None]] = None):
        self.transcribe = transcribe
        self.summarize = summarize
        self.notes_dir = notes_dir
        self.stream_factory = stream_factory or _sounddevice_stream
        self.on_status = on_status or (lambda s: None)
        self._stream = None
        self._buf = bytearray()
        self._chunks: "queue.Queue[Optional[bytes]]" = queue.Queue()
        self._texts: List[str] = []
        self._worker: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._started_at: Optional[datetime] = None
        self._wav: Optional[wave.Wave_write] = None
        self.wav_path: Optional[Path] = None
        self.title = "Meeting"

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def elapsed(self) -> float:
        return (datetime.now() - self._started_at).total_seconds() if self._started_at else 0.0

    def live_text(self) -> str:
        with self._lock:
            return " ".join(self._texts)

    def start(self, title: str = "Meeting") -> bool:
        if self.recording:
            return False
        self.title = title.strip() or "Meeting"
        self._started_at = datetime.now()
        self._buf = bytearray()
        self._texts = []
        folder = meetings_dir()
        folder.mkdir(parents=True, exist_ok=True)
        self.wav_path = folder / f"{self._started_at.strftime('%Y-%m-%d_%H%M%S')}.wav"
        self._wav = wave.open(str(self.wav_path), "wb")
        self._wav.setnchannels(1)
        self._wav.setsampwidth(2)
        self._wav.setframerate(SAMPLE_RATE)
        self._worker = threading.Thread(target=self._transcribe_loop, daemon=True, name="AURA_MeetingTranscribe")
        self._worker.start()
        try:
            self._stream = self.stream_factory(self._on_audio)
        except Exception:
            self._chunks.put(None)
            self._close_wav()
            self._stream = None
            raise
        self.on_status("Recording")
        return True

    def _on_audio(self, pcm: bytes):
        if not pcm:
            return
        with self._lock:
            if self._wav:
                self._wav.writeframes(pcm)
            self._buf.extend(pcm)
            if len(self._buf) >= SAMPLE_RATE * 2 * CHUNK_SECONDS:
                self._chunks.put(bytes(self._buf))
                self._buf = bytearray()
        if self.elapsed() > MAX_HOURS * 3600:
            threading.Thread(target=self.stop, daemon=True).start()

    def _transcribe_loop(self):
        while True:
            chunk = self._chunks.get()
            if chunk is None:
                return
            try:
                text = (self.transcribe(chunk) or "").strip()
            except Exception:
                text = ""
            if text:
                with self._lock:
                    self._texts.append(text)
                self.on_status(f"Heard: {text[-80:]}")

    def _close_wav(self):
        with self._lock:
            if self._wav:
                try:
                    self._wav.close()
                except Exception:
                    pass
                self._wav = None

    def stop(self) -> Optional[Path]:
        stream, self._stream = self._stream, None
        if stream is None:
            return None
        try:
            stream.stop()
            stream.close()
        except Exception:
            pass
        with self._lock:
            if self._buf:
                self._chunks.put(bytes(self._buf))
                self._buf = bytearray()
        self._chunks.put(None)
        self.on_status("Transcribing the last part...")
        if self._worker:
            self._worker.join(timeout=600)
        self._close_wav()
        transcript = self.live_text()
        self.on_status("Writing the summary...")
        path = self._write_note(transcript)
        if not _keep_audio() and self.wav_path and self.wav_path.exists():
            try:
                self.wav_path.unlink()
            except Exception:
                pass
        self.on_status("Done")
        return path

    def _write_note(self, transcript: str) -> Path:
        from productivity.notes_export import default_notes_dir, save_markdown
        started = self._started_at or datetime.now()
        minutes = max(1, int(round(self.elapsed() / 60)))
        if transcript.strip():
            try:
                summary = (self.summarize(transcript) or "").strip()
            except Exception:
                summary = ""
        else:
            summary = ""
        if not summary:
            summary = ("## Summary\n- I couldn't summarise this one; the transcript is below."
                       if transcript.strip() else "## Summary\n- No speech was picked up.")
        md = "\n".join([
            f"# {self.title} — {started.strftime('%d %b %Y, %I:%M %p').replace(' 0', ' ')}",
            "", f"*{minutes} min · recorded with AURA*", "", summary, "",
            "## Transcript", "", transcript or "_(empty)_", "",
        ])
        folder = self.notes_dir
        if folder is None:
            try:
                from settings.settings_manager import settings_manager
                folder = settings_manager.get("productivity.notes_folder", "") or None
            except Exception:
                folder = None
        return save_markdown(f"{self.title} notes", md, Path(folder) if folder else default_notes_dir(), started)


def _keep_audio() -> bool:
    try:
        from settings.settings_manager import settings_manager
        return bool(settings_manager.get("productivity.keep_meeting_audio", False))
    except Exception:
        return False


def _sounddevice_stream(callback):
    import numpy as np
    import sounddevice as sd
    try:
        from settings.settings_manager import settings_manager
        device = settings_manager.get("audio.input_device_index", None)
    except Exception:
        device = None

    def _cb(indata, frames, t, status):
        mono = indata[:, 0] if indata.ndim > 1 else indata
        callback(np.asarray(mono, dtype=np.int16).tobytes())

    stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=1600,
                            device=device, callback=_cb)
    stream.start()
    return stream


def summarize_with(brain, private: bool = True) -> Callable[[str], str]:
    def _run(transcript: str) -> str:
        res = brain.ask(SUMMARY_INSTRUCTION, transcript[-24000:], private=private, max_tokens=700)
        return res.text if res.ok else ""
    return _run


def parse_meeting_command(text: str) -> Optional[str]:
    import re
    clean = " ".join(re.sub(r"[.!?,]+", " ", (text or "").lower()).split())
    if re.search(r"\b(?:start|begin)\s+(?:recording\s+)?(?:the\s+|a\s+|my\s+)?(?:meeting|lecture|class)(?:\s+notes|\s+recording)?\b|"
                 r"\b(?:record|take\s+notes\s+(?:of|for|in))\s+(?:this|the)\s+(?:meeting|lecture|class|call)\b", clean):
        return "start"
    if re.search(r"\bstart\s+taking\s+(?:meeting\s+|lecture\s+|class\s+)?notes\b", clean):
        return "start"
    if re.search(r"\b(?:stop|end|finish)\s+taking\s+(?:meeting\s+|lecture\s+|class\s+)?notes\b", clean):
        return "stop"
    if re.search(r"\b(?:stop|end|finish)\s+(?:the\s+)?(?:meeting|lecture|class|recording)(?:\s+notes|\s+recording)?\b", clean):
        return "stop"
    return None
