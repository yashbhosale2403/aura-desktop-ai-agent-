"""
Response Controller for Gemini Live.
Routes incoming native audio chunks to the AudioPlayer for progressive playback.
Captures and formats text transcriptions (both user query and AI answer) for the UI.
Tracks timing milestones with perf_monitor.
"""

import re
import logging
from typing import Optional, Callable
from audio.audio_player import AudioPlayer
from diagnostics.performance_monitor import perf_monitor

logger = logging.getLogger("AURA.ResponseController")

QUESTION_STARTERS = (
    "who", "what", "where", "when", "why", "how", "which", "whose", "whom",
    "is", "are", "am", "was", "were", "do", "does", "did",
    "can", "could", "would", "should", "will", "shall", "may", "might",
    "tell", "explain", "describe", "define", "give", "name", "show"
)

CANONICAL_TERMS = {
    "api": "API", "upi": "UPI", "ai": "AI", "ml": "ML", "llm": "LLM",
    "gpu": "GPU", "cpu": "CPU", "ram": "RAM", "sql": "SQL", "json": "JSON",
    "http": "HTTP", "https": "HTTPS", "sdk": "SDK", "ptt": "PTT", "ui": "UI",
    "ux": "UX", "os": "OS", "pc": "PC", "pan": "PAN", "gst": "GST",
    "aadhaar": "Aadhaar", "aadhar": "Aadhaar", "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru", "mumbai": "Mumbai", "delhi": "Delhi",
    "india": "India"
}


def format_clean_transcript(text: str, is_final: bool = False) -> str:
    """
    Format raw user transcription chunks:
    - Capitalize first non-whitespace character.
    - Preserve domain acronyms and proper names.
    - Normalize whitespace.
    - If is_final=True, ensure clean terminal punctuation (? or .).
    """
    if not text:
        return ""

    raw = text.strip()
    if not raw:
        return ""

    # Capitalize first character
    formatted = raw[0].upper() + raw[1:] if len(raw) > 1 else raw.upper()

    # Normalize multiple whitespace characters
    formatted = " ".join(formatted.split())

    # Replace known lowercase acronyms with canonical case
    words = formatted.split(" ")
    replaced_words = []
    for w in words:
        clean_w = w.strip(".,!?;:\"'()[]{}")
        clean_lower = clean_w.lower()
        if clean_lower in CANONICAL_TERMS:
            canonical = CANONICAL_TERMS[clean_lower]
            idx = w.find(clean_w)
            prefix = w[:idx] if idx >= 0 else ""
            suffix = w[idx + len(clean_w):] if idx >= 0 else ""
            replaced_words.append(f"{prefix}{canonical}{suffix}")
        else:
            replaced_words.append(w)
    formatted = " ".join(replaced_words)

    # For final text, enforce proper terminal punctuation
    if is_final and formatted:
        last_char = formatted[-1]
        if last_char not in (".", "?", "!", ":"):
            first_word = formatted.split()[0].lower().strip(".,!?;:\"'")
            lower_fmt = formatted.lower()
            if (
                first_word in QUESTION_STARTERS
                or "how many" in lower_fmt
                or "how much" in lower_fmt
                or "is there" in lower_fmt
                or "are there" in lower_fmt
            ):
                formatted += "?"
            else:
                formatted += "."

    return formatted


class ResponseController:
    """Dispatches Gemini Live server output to audio playback and UI display."""

    def __init__(
        self,
        audio_player: AudioPlayer,
        on_question_transcribed: Optional[Callable[[str], None]] = None,
        on_answer_transcribed: Optional[Callable[[str], None]] = None,
        on_response_started: Optional[Callable[[], None]] = None,
        on_turn_finished: Optional[Callable[[], None]] = None,
        on_turn_recorded: Optional[Callable[[str, str], None]] = None
    ):
        self.audio_player = audio_player
        self.on_question_transcribed = on_question_transcribed
        self.on_answer_transcribed = on_answer_transcribed
        self.on_response_started = on_response_started
        self.on_turn_finished = on_turn_finished
        self.on_turn_recorded = on_turn_recorded

        self._current_question_parts = []
        self._current_answer_parts = []
        self._has_received_audio = False
        self._has_triggered_response_start = False
        self._turn_completed = False
        self._turn_recorded = False
        self._is_accepting_output = False
        self._turn_id = 0
        self._last_completed_answer = ""
        self.suppress_audio: bool = False

    def reset_turn(self, turn_id: Optional[int] = None):
        """Prepare for a new interaction turn. Discards model output until user completes speaking."""
        if turn_id is not None:
            self._turn_id = turn_id
        else:
            self._turn_id += 1
        self._current_question_parts.clear()
        self._current_answer_parts.clear()
        self._has_received_audio = False
        self._has_triggered_response_start = False
        self._turn_completed = False
        self._turn_recorded = False
        self._is_accepting_output = False
        self.suppress_audio = False
        self.audio_player.interrupt()
        logger.debug("Turn reset. Turn ID=%d, accepting_output=False", self._turn_id)

    def enable_response_acceptance(self, turn_id: Optional[int] = None):
        """Enable acceptance of model output chunks and transcriptions (called when user finishes speaking)."""
        if turn_id is not None and turn_id != self._turn_id:
            logger.warning("Ignoring enable_response_acceptance for stale Turn ID %s (current: %s)", turn_id, self._turn_id)
            return
        self._is_accepting_output = True
        logger.debug("Response acceptance enabled for Turn ID=%d", self._turn_id)

    def get_turn_texts(self) -> tuple[str, str]:
        """Return the current accumulated (question, answer) texts."""
        q = format_clean_transcript("".join(self._current_question_parts).strip(), is_final=True)
        a = "".join(self._current_answer_parts).strip()
        return q, a

    def _trigger_turn_recorded(self):
        if not self._turn_recorded and self.on_turn_recorded:
            self._turn_recorded = True
            q, a = self.get_turn_texts()
            try:
                self.on_turn_recorded(q, a)
            except Exception as e:
                logger.error("Error in on_turn_recorded: %s", e)

    def handle_audio_chunk(self, audio_data: bytes, turn_id: Optional[int] = None):
        """Handle incoming native audio chunk from Gemini."""
        if turn_id is not None and turn_id != self._turn_id:
            logger.debug("Discarding audio chunk from mismatched Turn ID %s (current: %s)", turn_id, self._turn_id)
            return

        if not audio_data or not self._is_accepting_output or self._turn_completed:
            return

        if self.suppress_audio:
            return

        if not self._has_received_audio:
            self._has_received_audio = True
            self._has_triggered_response_start = True
            perf_monitor.record_first_rx_audio()
            if self.on_response_started:
                try:
                    self.on_response_started()
                except Exception:
                    pass

        self.audio_player.play_chunk(audio_data)

    def handle_input_transcription(self, text: str):
        """Handle transcription of user spoken speech."""
        if not text:
            return
        logger.info("Incoming user input transcription chunk: '%s'", text)
        clean = text.strip()
        if not clean:
            return

        current = "".join(self._current_question_parts).strip()
        if clean == current:
            return
        if current and clean.startswith(current):
            self._current_question_parts = [clean]
        elif current and current.startswith(clean):
            return
        else:
            if self._current_question_parts:
                last_part = self._current_question_parts[-1]
                if last_part and not last_part.endswith(" ") and not clean.startswith(" "):
                    clean = " " + clean
            self._current_question_parts.append(clean)

        full_text = "".join(self._current_question_parts).strip()
        formatted_text = format_clean_transcript(full_text, is_final=False)
        if self.on_question_transcribed:
            try:
                self.on_question_transcribed(formatted_text)
            except Exception as e:
                logger.error("Error in on_question_transcribed callback: %s", e)

    def handle_output_transcription(self, text: str, turn_id: Optional[int] = None):
        """Handle transcription of model speech."""
        if turn_id is not None and turn_id != self._turn_id:
            logger.debug("Discarding model transcription from mismatched Turn ID %s (current: %s)", turn_id, self._turn_id)
            return

        if not text or not self._is_accepting_output or self._turn_completed:
            return

        # Anti-echo and deduplication guard: strip previous turn's answer if leaked or repeated
        clean_text = text.strip()
        if self._last_completed_answer:
            last_ans = self._last_completed_answer.strip()
            if last_ans:
                # 1. Exact match with previous turn's complete answer
                if clean_text == last_ans:
                    logger.debug("Discarding duplicate transcription matching last turn answer: '%s'", clean_text)
                    return
                # 2. Leading prefix match (e.g. "It is 5:08 AM UTC.New Delhi." -> "New Delhi.")
                if clean_text.startswith(last_ans):
                    stripped = clean_text[len(last_ans):].lstrip(" .!,;:-")
                    if not stripped:
                        return
                    clean_text = stripped
                else:
                    # Check without trailing punctuation
                    last_ans_no_punct = last_ans.rstrip(" .!,;:-")
                    if len(last_ans_no_punct) > 3 and clean_text.startswith(last_ans_no_punct):
                        stripped = clean_text[len(last_ans_no_punct):].lstrip(" .!,;:-")
                        if stripped:
                            clean_text = stripped

        # Strip any accidental <think>...</think> or <tool_call>...</tool_call> fragments
        clean_text = re.sub(r"<think>.*?</think>", "", clean_text, flags=re.DOTALL | re.IGNORECASE)
        clean_text = re.sub(r"<tool_call>.*?</tool_call>", "", clean_text, flags=re.DOTALL | re.IGNORECASE).strip()

        if not clean_text:
            return

        if not self.suppress_audio and not self._has_received_audio and not self._has_triggered_response_start:
            self._has_triggered_response_start = True
            if self.on_response_started:
                try:
                    self.on_response_started()
                except Exception:
                    pass

        current = "".join(self._current_answer_parts).strip()
        if clean_text == current:
            return

        if not self._current_answer_parts or self._current_answer_parts[-1] != clean_text:
            if current and clean_text.startswith(current):
                self._current_answer_parts = [clean_text]
            else:
                # Ensure spacing between delta chunks if needed
                if self._current_answer_parts:
                    last_part = self._current_answer_parts[-1]
                    if last_part and not last_part.endswith(" ") and not clean_text.startswith(" "):
                        if last_part[-1].isalnum() or last_part[-1] in ".!?,;":
                            clean_text = " " + clean_text
                self._current_answer_parts.append(clean_text)

        full_text = "".join(self._current_answer_parts).strip()
        if self.on_answer_transcribed:
            try:
                self.on_answer_transcribed(full_text)
            except Exception:
                pass

    def handle_turn_complete(self, turn_id: Optional[int] = None):
        """Model has completed generating response for this turn."""
        if turn_id is not None and turn_id != self._turn_id:
            logger.debug("Ignoring handle_turn_complete for mismatched Turn ID %s (current: %s)", turn_id, self._turn_id)
            return

        if self._turn_completed:
            logger.debug("Ignoring handle_turn_complete: already completed for Turn ID %s", self._turn_id)
            return

        self._turn_completed = True
        self._is_accepting_output = False
        q, a = self.get_turn_texts()
        if a:
            self._last_completed_answer = a

        # Emit finalized punctuated question to UI
        if self.on_question_transcribed and q:
            try:
                self.on_question_transcribed(q)
            except Exception:
                pass

        self._trigger_turn_recorded()
        self.audio_player.mark_stream_complete()
        if self.on_turn_finished:
            try:
                self.on_turn_finished()
            except Exception:
                pass

    def handle_interrupted(self):
        """Server indicates the current generation was interrupted."""
        logger.info("Server generation interrupted.")
        self._is_accepting_output = False
        self._turn_completed = True
        self.audio_player.interrupt()
        if self.on_turn_finished:
            try:
                self.on_turn_finished()
            except Exception:
                pass
