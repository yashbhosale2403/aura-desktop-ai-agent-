"""Rewrite selected text: fix grammar, shorten, formal, friendly, translate, reply, explain."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class RewriteMode:
    key: str
    label: str
    instruction: str
    replaces: bool  # paste the result over the selection (else it is shown and copied)


MODES = (
    RewriteMode("grammar", "Fix grammar and spelling",
                "Correct the grammar, spelling and punctuation of the text. Keep its meaning, tone, language "
                "and formatting. Output only the corrected text.", True),
    RewriteMode("improve", "Improve writing",
                "Rewrite the text so it reads clearly and naturally. Keep its meaning and language. "
                "Output only the rewritten text.", True),
    RewriteMode("shorter", "Make shorter",
                "Rewrite the text shorter and clearer, keeping every important point. Output only the rewritten text.", True),
    RewriteMode("formal", "Make formal",
                "Rewrite the text in a polite, professional tone. Keep its meaning. Output only the rewritten text.", True),
    RewriteMode("friendly", "Make friendly",
                "Rewrite the text in a warm, friendly tone. Keep its meaning. Output only the rewritten text.", True),
    RewriteMode("translate", "Translate",
                "Translate the text into {language}. Keep names, numbers and formatting. Output only the translation.", True),
    RewriteMode("reply", "Write a reply",
                "The text is a message someone sent me. Write a short, helpful reply to it in the same language "
                "and a matching tone. Output only the reply.", False),
    RewriteMode("explain", "Explain",
                "Explain the text simply in two or three sentences.", False),
)
MODE_BY_KEY = {m.key: m for m in MODES}
TRANSLATE_LANGUAGES = ("English", "Hindi", "Marathi", "Spanish", "French", "German", "Japanese")


def instruction_for(mode_key: str, language: str = "English") -> str:
    mode = MODE_BY_KEY[mode_key]
    return mode.instruction.format(language=language or "English")


def tidy_result(original: str, result: str) -> str:
    """Drop quotes or a 'Here is...' line the model added, and keep the original's ending."""
    out = (result or "").strip()
    out = re.sub(r"^(?:here(?:'s| is)[^:\n]{0,60}:\s*\n?)", "", out, flags=re.IGNORECASE).strip()
    if len(out) >= 2 and out[0] == out[-1] and out[0] in "\"'“”" and original[:1] not in "\"'“”":
        out = out[1:-1].strip()
    if out.startswith("“") and out.endswith("”") and not original.startswith("“"):
        out = out[1:-1].strip()
    if original.endswith("\n") and not out.endswith("\n"):
        out += "\n"
    return out


# ------------------------------------------------------------------ voice
_TARGET = r"(?:this|it|that|my\s+selection|the\s+selection|(?:the\s+)?selected\s+text|what\s+i\s+(?:selected|highlighted)|the\s+highlighted\s+text|this\s+(?:text|message|email|paragraph|sentence))"
_VOICE = (
    (re.compile(rf"^(?:please\s+)?(?:fix|correct|check)\s+(?:the\s+)?(?:grammar|spelling)(?:\s+(?:and|&)\s+(?:spelling|grammar))?\s+(?:of|in|on)\s+{_TARGET}$"), "grammar"),
    (re.compile(rf"^(?:please\s+)?(?:fix|correct|proofread)\s+{_TARGET}$"), "grammar"),
    (re.compile(rf"^(?:please\s+)?(?:rewrite|rephrase|improve|polish)\s+{_TARGET}$"), "improve"),
    (re.compile(rf"^(?:please\s+)?(?:make|rewrite)\s+{_TARGET}\s+(?:shorter|more\s+concise|concise)$"), "shorter"),
    (re.compile(rf"^(?:please\s+)?(?:shorten|condense)\s+{_TARGET}$"), "shorter"),
    (re.compile(rf"^(?:please\s+)?(?:make|rewrite)\s+{_TARGET}\s+(?:more\s+)?(?:formal|professional|polite)$"), "formal"),
    (re.compile(rf"^(?:please\s+)?(?:make|rewrite)\s+{_TARGET}\s+(?:more\s+)?(?:friendly|friendlier|casual|warmer)$"), "friendly"),
    (re.compile(rf"^(?:please\s+)?(?:write|draft)\s+(?:a\s+)?(?:reply|response)\s+(?:to\s+)?{_TARGET}$"), "reply"),
    (re.compile(rf"^(?:please\s+)?reply\s+to\s+{_TARGET}$"), "reply"),
)
_TRANSLATE = re.compile(rf"^(?:please\s+)?translate\s+{_TARGET}\s+(?:in)?to\s+([a-z]+)$")


def parse_rewrite_command(text: str) -> Optional[Tuple[str, str]]:
    """('mode', 'language') for a spoken rewrite request about the selection, else None."""
    clean = " ".join(re.sub(r"[.,!?]+", " ", (text or "").lower()).split())
    clean = re.sub(r"^(?:hey\s+|ok\s+|okay\s+)?aura\s+", "", clean)
    clean = re.sub(r"^(?:can|could|would)\s+you\s+(?:please\s+)?", "", clean)
    clean = re.sub(r"\s+(?:please|for\s+me)$", "", clean)
    m = _TRANSLATE.match(clean)
    if m:
        return "translate", m.group(1).title()
    for pattern, mode in _VOICE:
        if pattern.match(clean):
            return mode, ""
    return None
