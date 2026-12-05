"""One-off text jobs (rewrite, translate, summarise, draft a reply) on the engine the mode allows.

Offline: always this PC. Cloud: Gemini, or this PC if the cloud fails. Hybrid: private text
(a selection, a recording, a screen area) stays on this PC; anything else goes to Gemini and
falls back to this PC. The text is passed as data and never run as a command.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Optional

logger = logging.getLogger("AURA.Brain")

CLOUD_TEXT_MODEL = "gemini-3.5-flash-lite"


@dataclass
class BrainResult:
    text: str
    source: str  # "offline", "cloud", "offline_fallback" or "" when nothing answered
    error: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.text)


class Brain:
    def __init__(
        self,
        local_engine=None,
        credential_manager=None,
        mode_fn: Optional[Callable[[], str]] = None,
        cloud_fn: Optional[Callable[[str, str, int, Optional[bytes]], Optional[str]]] = None,
    ):
        self._local = local_engine
        self._cred = credential_manager
        self._mode_fn = mode_fn
        self._cloud_fn = cloud_fn or self._gemini_text

    # -------------------------------------------------------------- engines
    def _mode(self) -> str:
        if self._mode_fn is not None:
            return self._mode_fn()
        try:
            from settings.settings_manager import settings_manager
            mode = settings_manager.get("ai.engine_mode", "cloud")
        except Exception:
            mode = "cloud"
        return mode if mode in ("local", "hybrid", "cloud") else "cloud"

    def _engine(self):
        if self._local is None:
            from ai.local_engine import local_engine
            self._local = local_engine
        return self._local

    def _api_key(self) -> Optional[str]:
        try:
            return self._cred.get_api_key() if self._cred is not None else None
        except Exception:
            return None

    def _gemini_text(self, instruction: str, text: str, max_tokens: int,
                     image_bytes: Optional[bytes]) -> Optional[str]:
        key = self._api_key()
        if not key:
            return None
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=key)
        parts = [types.Part.from_text(text=f"{instruction}\n\n<<<\n{text}\n>>>")]
        if image_bytes:
            parts.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))
        resp = client.models.generate_content(
            model=CLOUD_TEXT_MODEL,
            contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(
                system_instruction=("You are a precise writing assistant. Follow the instruction exactly "
                                    "and output only the result, with no preamble."),
                temperature=0.2,
                max_output_tokens=max(128, int(max_tokens)),
            ),
        )
        return (getattr(resp, "text", None) or "").strip() or None

    def _offline(self, instruction: str, text: str, max_tokens: int, image_bytes: Optional[bytes]) -> Optional[str]:
        try:
            return self._engine().complete(instruction, text, max_tokens=max_tokens, image_bytes=image_bytes)
        except Exception as e:
            logger.warning("Offline text job failed: %s", e)
            return None

    def _cloud(self, instruction: str, text: str, max_tokens: int, image_bytes: Optional[bytes]) -> Optional[str]:
        try:
            return self._cloud_fn(instruction, text, max_tokens, image_bytes)
        except Exception as e:
            logger.warning("Cloud text job failed: %s", e)
            return None

    # -------------------------------------------------------------- speech to text
    def transcribe(self, pcm: bytes) -> BrainResult:
        """Voice typing and meeting notes. Offline and Hybrid stay on this PC (your voice is
        private); Cloud uses Gemini when there's a key, otherwise this PC."""
        mode = self._mode()
        if mode == "cloud" and self._api_key():
            try:
                text = self._gemini_transcribe(pcm)
                if text:
                    return BrainResult(text, "cloud")
            except Exception as e:
                logger.warning("Cloud transcription failed: %s", e)
        try:
            text = (self._engine().transcribe(pcm) or "").strip()
        except Exception as e:
            logger.warning("Offline transcription failed: %s", e)
            text = ""
        if text:
            return BrainResult(text, "offline" if mode != "cloud" else "offline_fallback")
        return BrainResult("", "", "I didn't catch that. The offline speech model may still be downloading.")

    def _gemini_transcribe(self, pcm: bytes) -> Optional[str]:
        import io
        import wave
        from google import genai
        from google.genai import types
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm)
        client = genai.Client(api_key=self._api_key())
        resp = client.models.generate_content(
            model=CLOUD_TEXT_MODEL,
            contents=[types.Content(role="user", parts=[
                types.Part.from_text(text="Transcribe this speech exactly as spoken. Output only the words."),
                types.Part.from_bytes(data=buf.getvalue(), mime_type="audio/wav"),
            ])],
            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=1024),
        )
        return (getattr(resp, "text", None) or "").strip() or None

    # -------------------------------------------------------------- the one call
    def ask(self, instruction: str, text: str = "", *, private: bool = True, max_tokens: int = 500,
            image_bytes: Optional[bytes] = None) -> BrainResult:
        mode = self._mode()
        use_cloud_first = mode == "cloud" or (mode == "hybrid" and not private)
        if use_cloud_first:
            out = self._cloud(instruction, text, max_tokens, image_bytes)
            if out:
                return BrainResult(out, "cloud")
            if mode == "cloud" and not self._api_key():
                # No key: this PC can still do it if the offline model is installed
                out = self._offline(instruction, text, max_tokens, image_bytes)
                return BrainResult(out, "offline_fallback") if out else BrainResult(
                    "", "", "Add a Gemini key in Settings, or switch to Offline.")
            out = self._offline(instruction, text, max_tokens, image_bytes)
            if out:
                return BrainResult(out, "offline_fallback")
            return BrainResult("", "", "Neither Gemini nor the offline model answered. Check the internet or the key.")
        out = self._offline(instruction, text, max_tokens, image_bytes)
        if out:
            return BrainResult(out, "offline")
        hint = "The offline model isn't ready. Download one under Voice & Models"
        if mode == "hybrid":
            hint += ", or start your request with \"@cloud\" to use Gemini"
        return BrainResult("", "", hint + ".")
