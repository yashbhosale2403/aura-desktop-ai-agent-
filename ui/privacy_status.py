"""
Plain-language privacy status built from the real settings.

The tray panel and the Settings > Privacy page both describe what the microphone
is doing; they take their wording from here so it always matches what AURA
actually does with the current switches.
"""

from typing import Callable, List, Optional, Tuple

from settings.settings_manager import settings_manager


def _get(key: str, default):
    return settings_manager.get(key, default)


def mic_status(
    strict: Optional[bool] = None,
    wake_word: Optional[bool] = None,
    engine_mode: Optional[str] = None,
    pre_roll_ms: Optional[int] = None,
    get: Callable = _get,
    say_where: bool = True,
) -> Tuple[str, str]:
    """(headline, detail) for what the microphone does between questions.

    Any argument left as None is read from the saved settings, so a dialog can
    pass the values it is about to save and preview the result. With
    say_where=False the detail leaves out where questions are answered.
    """
    if strict is None:
        strict = bool(get("privacy.strict_zero_listen_idle", False))
    if wake_word is None:
        wake_word = bool(get("ai.wake_word_enabled", False))
    if engine_mode is None:
        engine_mode = get("ai.engine_mode", "cloud")
    if pre_roll_ms is None:
        try:
            pre_roll_ms = int(get("audio.pre_roll_ms", 180))
        except (TypeError, ValueError):
            pre_roll_ms = 180

    where = " Questions are " + (
        "answered on this PC." if engine_mode == "local"
        else "turned into text on this PC; only web and general questions go to Google Gemini."
        if engine_mode == "hybrid"
        else "sent to Google Gemini."
    )
    if not say_where:
        where = ""

    if strict:
        return (
            "Mic closed between questions",
            f"It opens only while you hold your shortcut.{where}",
        )
    if wake_word:
        return (
            "Listening for \"Hey AURA\"",
            "The mic stays open and is checked on this PC for the wake word. "
            f"Nothing leaves this PC until you say it or hold your shortcut.{where}",
        )
    return (
        "Mic ready between questions",
        f"The mic stays open so your first word isn't cut off; only the last {pre_roll_ms} ms is kept, "
        f"in memory. Nothing leaves this PC until you hold your shortcut.{where}",
    )


def privacy_points(
    strict: Optional[bool] = None,
    wake_word: Optional[bool] = None,
    engine_mode: Optional[str] = None,
    retain_transcripts: Optional[bool] = None,
    get: Callable = _get,
) -> List[str]:
    """Bullet points for the Settings > Privacy page, matching the given (or saved) switches."""
    if engine_mode is None:
        engine_mode = get("ai.engine_mode", "cloud")
    if retain_transcripts is None:
        retain_transcripts = bool(get("privacy.retain_transcripts", True))

    headline, detail = mic_status(strict=strict, wake_word=wake_word, engine_mode=engine_mode, get=get, say_where=False)
    points = [f"Microphone: {headline[:1].lower()}{headline[1:]}. {detail}"]

    if engine_mode == "local":
        points.append(
            "Offline mode: speech recognition, answers and voice all run on this PC. "
            "Nothing is sent, except web searches if you turn them on.")
    elif engine_mode == "hybrid":
        points.append(
            "Hybrid mode: your voice is turned into text on this PC. Commands, screen reading, "
            "your selection, clipboard and files are handled on this PC. Only the text of web and "
            "general questions is sent to Google Gemini, over an encrypted connection. Say \"@cloud\" "
            "to send something else on purpose.")
    else:
        points.append(
            "Cloud mode: your question, and any screen or file you ask AURA to read, "
            "is sent to Google Gemini over an encrypted connection.")

    points.append("Your voice is never saved to disk.")
    points.append(
        "Conversation text is saved on this PC so History works." if retain_transcripts
        else "Conversation text is not saved: History stays empty.")
    points.append("Your Gemini key is stored in Windows Credential Manager, protected by your Windows sign-in.")
    return points
