"""Suggestions that match the app in front: VS Code gets "Explain this error", a browser gets
"Summarise this page", Word gets "Fix grammar", and so on. Only the window title and program
name are read (no screen capture) until the user picks a suggestion.
"""
from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class Suggestion:
    label: str      # chip text
    prompt: str     # what is asked when it's picked
    kind: str = "ask"  # "ask" (send prompt), "rewrite:<mode>", "region", "window"


_CODE = ("code.exe", "devenv.exe", "pycharm64.exe", "idea64.exe", "sublime_text.exe", "notepad++.exe",
         "windowsterminal.exe", "powershell.exe", "cmd.exe", "wt.exe", "cursor.exe", "windsurf.exe")
_BROWSERS = ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "arc.exe")
_WRITING = ("winword.exe", "notepad.exe", "wordpad.exe", "obsidian.exe", "notion.exe", "onenote.exe")
_MAIL = ("outlook.exe", "olk.exe", "thunderbird.exe", "hxoutlook.exe")
_CHAT = ("slack.exe", "teams.exe", "ms-teams.exe", "discord.exe", "whatsapp.exe", "telegram.exe")
_SHEETS = ("excel.exe",)
_SLIDES = ("powerpnt.exe",)
_PDF = ("acrord32.exe", "acrobat.exe", "sumatrapdf.exe", "foxitpdfreader.exe")
_EXPLORER = ("explorer.exe",)

SUGGESTIONS = {
    "code": [Suggestion("Explain this error", "Explain the error on my screen and how to fix it.", "window"),
             Suggestion("Explain selected code", "Explain the code I have selected.", "rewrite:explain"),
             Suggestion("Write a commit message", "Write a short git commit message for the change on my screen.", "window")],
    "browser": [Suggestion("Summarise this page", "Summarise this page in five bullet points.", "window"),
                Suggestion("Explain selection", "Explain the text I have selected.", "rewrite:explain"),
                Suggestion("Translate selection", "Translate my selection to English.", "rewrite:translate")],
    "writing": [Suggestion("Fix grammar", "Fix the grammar of my selection.", "rewrite:grammar"),
                Suggestion("Make it shorter", "Make my selection shorter.", "rewrite:shorter"),
                Suggestion("Make it formal", "Make my selection more formal.", "rewrite:formal")],
    "mail": [Suggestion("Draft a reply", "Draft a reply to the email I have selected.", "rewrite:reply"),
             Suggestion("What's next today", "What's next on my calendar today?", "ask"),
             Suggestion("Make it formal", "Make my selection more formal.", "rewrite:formal")],
    "chat": [Suggestion("Suggest a reply", "Write a reply to the message I have selected.", "rewrite:reply"),
             Suggestion("Make it friendly", "Make my selection friendlier.", "rewrite:friendly"),
             Suggestion("Fix grammar", "Fix the grammar of my selection.", "rewrite:grammar")],
    "sheets": [Suggestion("Explain this formula", "Explain the formula on my screen.", "window"),
               Suggestion("Summarise this sheet", "Summarise what this spreadsheet shows.", "window")],
    "slides": [Suggestion("Improve this slide", "Suggest how to improve the slide on my screen.", "window"),
               Suggestion("Make it shorter", "Make my selection shorter.", "rewrite:shorter")],
    "pdf": [Suggestion("Summarise this page", "Summarise the page on my screen.", "window"),
            Suggestion("Explain selection", "Explain the text I have selected.", "rewrite:explain")],
    "explorer": [Suggestion("Find a file by content", "find files that mention ", "fill"),
                 Suggestion("Open Downloads", "open my downloads folder", "ask")],
    "default": [Suggestion("Explain this area", "", "region"),
                Suggestion("What's on my screen", "What's on my screen?", "window"),
                Suggestion("Fix grammar", "Fix the grammar of my selection.", "rewrite:grammar")],
}


def classify(exe: str, title: str = "") -> str:
    name = os.path.basename(exe or "").lower()
    t = (title or "").lower()
    if name in _CODE or "visual studio code" in t:
        return "code"
    if name in _MAIL or ("outlook" in t and name in _BROWSERS) or "gmail" in t:
        return "mail"
    if name in _BROWSERS:
        return "browser"
    if name in _WRITING or "google docs" in t:
        return "writing"
    if name in _CHAT:
        return "chat"
    if name in _SHEETS:
        return "sheets"
    if name in _SLIDES:
        return "slides"
    if name in _PDF or t.endswith(".pdf"):
        return "pdf"
    if name in _EXPLORER:
        return "explorer"
    return "default"


APP_NAMES = {"code": "your code editor", "browser": "the browser", "writing": "your document", "mail": "mail",
             "chat": "chat", "sheets": "Excel", "slides": "PowerPoint", "pdf": "the PDF", "explorer": "File Explorer",
             "default": "this app"}


def front_app() -> Tuple[str, str]:
    """(exe path, title) of the window behind AURA."""
    try:
        from ai.system_actions import SystemActionDispatcher as D
        from productivity.window_layouts import _process_path
        hwnd, title, _ = D._find_target_window(focus="active")
        if hwnd:
            return _process_path(hwnd), title
    except Exception:
        pass
    return "", ""


def suggestions_for(exe: Optional[str] = None, title: Optional[str] = None) -> Tuple[str, List[Suggestion]]:
    if exe is None and title is None:
        exe, title = front_app()
    kind = classify(exe or "", title or "")
    return kind, list(SUGGESTIONS.get(kind, SUGGESTIONS["default"]))
