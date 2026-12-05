"""Answer length: Brief, Normal or Detailed, for both engines.

`ai.answer_length` is the setting. `ai.short_answer_strict` (the older on/off switch the
cloud prompt used) is kept in step: it is on exactly when the length is Brief.
"""
from __future__ import annotations

import re
from typing import Optional

LENGTHS = ("brief", "normal", "detailed")
LABELS = {"brief": "Brief", "normal": "Normal", "detailed": "Detailed"}
TIPS = {
    "brief": "One short sentence, often a single word",
    "normal": "One to three sentences",
    "detailed": "A fuller answer with steps or examples",
}

# What the offline model is told, inside the user turn (the system prompt stays fixed for its cache)
OFFLINE_INSTRUCTIONS = {
    "brief": "Answer in one short sentence.",
    "normal": "",
    "detailed": "Give a complete, well-organised answer with the key steps or examples. Up to 8 sentences or a short list.",
}


def current_length(for_cloud: bool = False) -> str:
    """The chosen length. Until someone picks one, each engine keeps what it always did:
    the cloud follows the older strict switch (on: Brief) and the offline model is Normal."""
    try:
        from settings.settings_manager import settings_manager
        value = settings_manager.get("ai.answer_length", None)
        if value in LENGTHS:
            return value
        if for_cloud:
            return "brief" if settings_manager.get("ai.short_answer_strict", True) else "normal"
    except Exception:
        pass
    return "normal"


def set_length(length: str) -> bool:
    if length not in LENGTHS:
        return False
    from settings.settings_manager import settings_manager
    settings_manager.set("ai.answer_length", length, auto_save=False)
    settings_manager.set("ai.short_answer_strict", length == "brief")
    return True


def token_budget(base: int, length: Optional[str] = None) -> int:
    """Scale the offline model's output budget to the chosen length."""
    length = length or current_length()
    if length == "brief":
        return max(48, int(base * 0.6))
    if length == "detailed":
        return min(700, max(320, base * 2))
    return base


def offline_instruction(length: Optional[str] = None) -> str:
    return OFFLINE_INSTRUCTIONS.get(length or current_length(), "")


# ------------------------------------------------------------------ voice
_SET_BRIEF = re.compile(
    r"^(?:please\s+)?(?:(?:give|keep)\s+(?:me\s+)?(?:your\s+)?answers?\s+(?:short|brief)|"
    r"(?:use\s+|switch\s+to\s+)?(?:short|brief)\s+answers?(?:\s+mode)?(?:\s+from\s+now\s+on)?|"
    r"(?:set\s+)?answer\s+length\s+(?:to\s+)?(?:short|brief)|be\s+(?:more\s+)?(?:brief|concise)|"
    r"keep\s+(?:it|them|answers?)\s+(?:short|brief)|(?:give\s+me\s+)?(?:short|brief)(?:er)?\s+answers?)\.?$"
)
_SET_NORMAL = re.compile(
    r"^(?:please\s+)?(?:(?:use\s+|switch\s+to\s+|go\s+back\s+to\s+|back\s+to\s+)?normal\s+(?:length\s+)?answers?|"
    r"(?:set\s+)?answer\s+length\s+(?:to\s+)?normal)\.?$"
)
_SET_DETAILED = re.compile(
    r"^(?:please\s+)?(?:(?:give|keep)\s+(?:me\s+)?(?:your\s+)?answers?\s+(?:detailed|longer|in\s+detail)|"
    r"(?:use\s+|switch\s+to\s+)?(?:detailed|long|longer)\s+answers?(?:\s+mode)?(?:\s+from\s+now\s+on)?|"
    r"(?:set\s+)?answer\s+length\s+(?:to\s+)?(?:detailed|long)|be\s+more\s+detailed|"
    r"(?:give\s+me\s+)?(?:more\s+)?detailed\s+answers?|go\s+into\s+(?:more\s+)?detail)\.?$"
)
# One-off: make the last answer shorter
_SHORTEN_LAST = re.compile(
    r"^(?:please\s+)?(?:(?:say|make)\s+(?:that|it)\s+shorter|shorter(?:\s+please)?|too\s+long|"
    r"(?:give\s+me\s+)?(?:the\s+)?short\s+version|in\s+short|tl;?dr|summari[sz]e\s+that(?:\s+answer)?)\.?$"
)


def parse_length_command(text: str) -> Optional[str]:
    """'brief' / 'normal' / 'detailed' to change the setting, 'shorten' for the last answer, else None."""
    clean = " ".join((text or "").strip().lower().replace(",", " ").split())
    clean = re.sub(r"^(?:hey\s+|ok\s+|okay\s+)?aura\s+", "", clean)
    clean = re.sub(r"[.!?]+$", "", clean)
    # "... please" / "... from now on" don't change what's being asked
    clean = re.sub(r"(?:\s+(?:please|from\s+now\s+on))+$", "", clean)
    if _SET_BRIEF.match(clean):
        return "brief"
    if _SET_NORMAL.match(clean):
        return "normal"
    if _SET_DETAILED.match(clean):
        return "detailed"
    if _SHORTEN_LAST.match(clean):
        return "shorten"
    return None
