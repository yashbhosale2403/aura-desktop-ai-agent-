"""Voice typing anywhere: press the dictation key (Ctrl+Alt+Space by default), speak, and the words
are typed into the app that has the cursor. Tap to start and tap again to stop, or hold it
while you talk. Spoken punctuation works: "comma", "full stop", "question mark", "new line",
"new paragraph". Saying "scratch that" right after removes the last dictated text.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Callable, Optional

HOLD_THRESHOLD = 0.45   # held longer than this = push-to-talk; shorter = tap to toggle
MAX_DICTATION = 120.0   # seconds

_PUNCT = [
    (r"\bnew paragraph\b", "\n\n"), (r"\bnext paragraph\b", "\n\n"),
    (r"\bnew line\b", "\n"), (r"\bnext line\b", "\n"),
    (r"\bfull stop\b", "."), (r"\bperiod\b", "."), (r"\bdot\b(?=\s*$)", "."),
    (r"\bquestion mark\b", "?"), (r"\bexclamation (?:mark|point)\b", "!"),
    (r"\bcomma\b", ","), (r"\bsemicolon\b", ";"), (r"\bcolon\b", ":"),
    (r"\bopen (?:bracket|parenthesis)\b", "("), (r"\bclose (?:bracket|parenthesis)\b", ")"),
    (r"\bopen quote\b", "“"), (r"\bclose quote\b", "”"), (r"\bdash\b", " —"),
    (r"\bhyphen\b", "-"), (r"\bsmiley face\b", ":)"),
]


def format_dictation(raw: str, previous: str = "") -> str:
    """Turn spoken words into typed text: punctuation words, spacing, capitals."""
    text = " ".join((raw or "").split())
    if not text:
        return ""
    # Whisper often adds its own full stop; drop it when the user said punctuation themselves
    for pattern, symbol in _PUNCT:
        text = re.sub(r"[,.]?\s*" + pattern + r"[,.]?", symbol, text, flags=re.I)
    text = re.sub(r"\s+([,.;:?!)”])", r"\1", text)
    text = re.sub(r"([(“])\s+", r"\1", text)
    text = re.sub(r"([,.;:?!])(?=[^\s\n,.;:?!)”\d])", r"\1 ", text)
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    # Capitalise sentence starts
    sentence_start = not previous.strip() or previous.rstrip()[-1:] in ".?!\n"
    out, cap = [], sentence_start
    for ch in text:
        if cap and ch.isalpha():
            out.append(ch.upper())
            cap = False
            continue
        out.append(ch)
        if ch in ".?!\n":
            cap = True
        elif not ch.isspace() and ch not in "“(":
            cap = False if ch.isalpha() else cap
    text = "".join(out)
    text = re.sub(r"\bi\b", "I", text)
    # A space before the new text when continuing on the same line
    if previous and not previous.endswith((" ", "\n")) and not text.startswith(("\n", ",", ".", "?", "!")):
        text = " " + text
    return text


def is_scratch_that(raw: str) -> bool:
    return bool(re.fullmatch(r"\s*(?:scratch that|delete that|undo that)[.!]?\s*", raw or "", re.I))


class DictationSession:
    """Owns one dictation at a time. UI-free: callbacks report state."""

    def __init__(self, microphone, transcribe: Callable[[bytes], str], paste: Callable[[str, Optional[int]], bool],
                 target_window: Callable[[], Optional[int]], undo: Optional[Callable[[Optional[int]], None]] = None,
                 on_state: Optional[Callable[[str, str], None]] = None, busy: Callable[[], bool] = lambda: False):
        self.mic = microphone
        self.transcribe = transcribe
        self.paste = paste
        self.target_window = target_window
        self.undo = undo
        self.on_state = on_state or (lambda state, msg: None)
        self.busy = busy
        self._active = False
        self._pressed_at = 0.0
        self._hwnd: Optional[int] = None
        self._last_typed = ""
        self._last_hwnd: Optional[int] = None
        self._lock = threading.Lock()
        self._timer: Optional[threading.Timer] = None

    @property
    def active(self) -> bool:
        return self._active

    # The hotkey: down starts (or stops a tapped session); up stops a held one.
    def key_down(self):
        if self._active:
            self.stop()  # second tap ends a tapped session
            return
        self.start()

    def key_up(self):
        if not self._active:
            return
        held = time.monotonic() - self._pressed_at
        if held >= HOLD_THRESHOLD:
            self.stop()  # push-to-talk style
        # a quick tap leaves it running until the next tap

    def start(self) -> bool:
        with self._lock:
            if self._active:
                return False
            if self.busy():
                self.on_state("error", "AURA is busy answering; try again in a moment.")
                return False
            self._hwnd = self.target_window()
            self._pressed_at = time.monotonic()
            try:
                self.mic.start_recording_turn()
            except Exception as e:
                self.on_state("error", f"The microphone didn't start: {e}")
                return False
            self._active = True
        self._timer = threading.Timer(MAX_DICTATION, self.stop)
        self._timer.daemon = True
        self._timer.start()
        self.on_state("listening", "Voice typing — speak, then press the key again")
        return True

    def stop(self):
        with self._lock:
            if not self._active:
                return
            self._active = False
            hwnd = self._hwnd
        if self._timer:
            self._timer.cancel()
        try:
            pcm = self.mic.end_recording_turn()
        except Exception:
            pcm = b""
        if not pcm or self.mic.is_silent(pcm):
            self.on_state("idle", "No speech heard")
            return
        self.on_state("processing", "Typing what you said...")
        threading.Thread(target=self._finish, args=(pcm, hwnd), daemon=True, name="AURA_Dictation").start()

    def cancel(self):
        with self._lock:
            if not self._active:
                return
            self._active = False
        if self._timer:
            self._timer.cancel()
        try:
            self.mic.end_recording_turn()
        except Exception:
            pass
        self.on_state("idle", "Voice typing cancelled")

    def _finish(self, pcm: bytes, hwnd: Optional[int]):
        try:
            raw = self.transcribe(pcm) or ""
        except Exception:
            raw = ""
        if not raw.strip():
            self.on_state("error", "I didn't catch that.")
            return
        if is_scratch_that(raw):
            if self.undo and self._last_typed:
                self.undo(self._last_hwnd)
                self._last_typed = ""
                self.on_state("idle", "Removed the last dictation")
            else:
                self.on_state("idle", "Nothing to remove")
            return
        previous = self._last_typed if hwnd == self._last_hwnd else ""
        text = format_dictation(raw, previous)
        ok = self.paste(text, hwnd)
        if ok:
            self._last_typed = (previous + text)[-200:]
            self._last_hwnd = hwnd
            self.on_state("done", text.strip())
        else:
            self.on_state("error", "I couldn't type into that window. The text is on your clipboard.")
