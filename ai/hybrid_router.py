"""
Hybrid mode: decide, per question, whether it is answered on this PC or by the cloud.

Private, PC-bound work stays on the PC: commands (volume, timers, apps, dark mode),
reading the screen, the selection and clipboard, documents and files. Questions that
need fresh facts or a big model go to the cloud: web, news and prices, general
knowledge, coding, writing. Only the question's text is sent; the voice is turned
into text on this PC first.

Say "@cloud" (or "ask Gemini") to send something to the cloud anyway, and
"@offline" (or "on this PC") to keep it here.

If the cloud cannot answer (no internet, wrong key, quota, or no reply within
CLOUD_REPLY_TIMEOUT seconds) the controller answers that one question on this PC;
the next question tries the cloud again.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

OFFLINE = "offline"
CLOUD = "cloud"

CLOUD_REPLY_TIMEOUT = 6.0     # seconds without a reply before answering on this PC
CLOUD_CONNECT_TIMEOUT = 3.0   # seconds to wait for a sleeping cloud session to connect

# The short chart behind the "i" next to the mode switch, and the Settings page.
# (what, Offline mode, Hybrid mode, Cloud mode)
MODE_CHART = (
    ("Voice to text", "PC", "PC", "Cloud"),
    ("PC commands, apps, timers", "PC", "PC", "Cloud"),
    ("Reading your screen", "PC", "PC", "Cloud"),
    ("Selection, clipboard, files", "PC", "PC", "Cloud"),
    ("Web, news, prices", "—", "Cloud", "Cloud"),
    ("Questions, coding, writing", "PC", "Cloud", "Cloud"),
    ("History", "PC", "PC", "PC"),
)
MODE_LABELS = {"local": "Offline", "hybrid": "Hybrid", "cloud": "Cloud"}
MODE_SUMMARIES = {
    "local": "Everything runs on this PC. Nothing leaves it.",
    "hybrid": "Private tasks run on this PC; web and big questions go to Gemini as text. "
              "No internet or key? It answers on this PC.",
    "cloud": "Your voice and questions go to Google Gemini.",
}


@dataclass(frozen=True)
class Route:
    where: str  # OFFLINE or CLOUD
    kind: str   # why: explicit, pc_command, screen, selection, documents, web, math, general


_FORCE_CLOUD = re.compile(
    r"(?:^|\s)@cloud\b|\b(?:ask|use)\s+(?:the\s+)?(?:gemini|cloud)\b|\bsearch\s+online\b|\bonline\s+answer\b"
)
_FORCE_OFFLINE = re.compile(
    r"(?:^|\s)@(?:offline|local|pc)\b|\b(?:on|using)\s+this\s+(?:pc|computer|laptop)\b|"
    r"\b(?:offline|locally)\s*[:,]|\bdon'?t\s+(?:use|send\s+(?:it|this)\s+to)\s+(?:the\s+)?(?:cloud|internet|gemini)\b"
)
# Fresh facts that only the web has
_WEB = re.compile(
    r"\b(?:news|headlines?|weather|forecast|temperature\s+(?:in|at|outside)|price|prices|cost\s+of|"
    r"stock|stocks|share\s+price|crypto|bitcoin|exchange\s+rate|score|scores|who\s+won|match|"
    r"latest|trending|today'?s|this\s+week'?s|right\s+now\s+in|currently\s+happening|"
    r"release\s+date|election|search\s+the\s+web|on\s+the\s+web|on\s+the\s+internet|online)\b"
)
# Commands that act on this PC (checked only when the words read as an instruction)
_PC_ACTION = re.compile(
    r"\b(?:open|launch|start|close|quit|minimi[sz]e|maximi[sz]e|snap|lock|sleep|shut\s*down|restart|"
    r"mute|unmute|volume|louder|quieter|brightness|dim|dark\s+mode|light\s+mode|night\s+light|"
    r"screenshot|screen\s*shot|timer|alarm|remind|reminder|countdown|stopwatch|play|pause|resume|"
    r"next\s+(?:track|song)|previous\s+(?:track|song)|skip|wi-?fi|bluetooth|airplane|"
    r"focus\s+mode|work\s+mode|macro|empty\s+(?:the\s+)?recycle|recycle\s+bin|"
    r"youtube|google|search|look\s+up|downloads|documents|desktop|folder|explorer|settings|"
    r"calculator|notepad|chrome|edge|firefox|spotify|vs\s*code|terminal|powershell)\b"
)
# Questions about this PC that it can answer itself
_PC_FACTS = re.compile(
    r"\b(?:what\s+time|time\s+is\s+it|current\s+time|what(?:'s|\s+is)\s+the\s+date|today'?s\s+date|"
    r"what\s+day\s+is|battery|charging|cpu\s+usage|ram\s+usage|memory\s+usage|disk\s+space|storage\s+left)\b"
)
# "Search the web for ..." wants an answer, not a browser tab (YouTube/Google searches open here)
_WEB_SEARCH = re.compile(
    r"\b(?:search|look)\s+(?:up\s+)?(?:on\s+)?(?:the\s+)?(?:web|internet|online)\b|\blook\s+up\b(?!.*\b(?:youtube|google)\b)"
)
_SELECTION = re.compile(
    r"\b(?:clipboard|copied|paste|selection|selected|highlighted|this\s+text|the\s+text\s+i|"
    r"what\s+i\s+(?:copied|selected|highlighted))\b"
)
_DOCUMENTS = re.compile(
    r"\b(?:document|documents|pdf|docx|word\s+file|txt|csv|spreadsheet|excel\s+file|my\s+files?|"
    r"this\s+file|the\s+file|resume|report\.|notes?|save\s+(?:a\s+)?note|my\s+notes)\b|\.(?:pdf|docx|txt|md|csv)\b"
)
_SCREEN = re.compile(
    r"@screen\b|\b(?:my|the|this|on)\s+screen\b|\b(?:read|see|check|look\s+at|describe|explain|"
    r"inspect|analy[sz]e|summari[sz]e|translate)\s+(?:the\s+|my\s+|this\s+)?(?:screen|window|page|tab|error)\b|"
    r"\bwhat(?:'s|\s+is)\s+on\s+(?:the\s+|my\s+)?(?:screen|monitor|display)\b|"
    r"\b(?:this|current|active)\s+(?:window|page|tab|error|chart|graph|image|photo|video)\b"
)
_MATH = re.compile(r"^[\s\d().,+\-*/x×÷^%=?]*\d[\s\d().,+\-*/x×÷^%=?]*$")
_MATH_WORDS = re.compile(
    r"^(?:what(?:'s|\s+is)\s+|calculate\s+|compute\s+|solve\s+)?[\d\s().,]+"
    r"(?:\s*(?:\+|-|\*|/|x|×|÷|plus|minus|times|divided\s+by|multiplied\s+by|to\s+the\s+power\s+of|percent\s+of|%\s+of)\s*[\d\s().,]+)+\??$"
)
_DISPLAY_SETTING = re.compile(r"\b(?:brightness|resolution|refresh\s+rate|screensaver)\b")


def _looks_like_command(clean: str) -> bool:
    try:
        from ai.system_actions import action_dispatcher
        punct = " ".join(re.sub(r"[.,!?;:\"'`]+", " ", clean).split())
        return bool(action_dispatcher._looks_like_command(punct))
    except Exception:
        return bool(re.match(r"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:open|launch|start|close|turn|set|mute|play|pause|lock|take|show|search)\b", clean))


def route_question(text: str) -> Route:
    """Where Hybrid mode answers this question, and why."""
    clean = " ".join((text or "").strip().lower().split())
    if not clean:
        return Route(OFFLINE, "empty")

    # 1. The person said where
    if _FORCE_OFFLINE.search(clean):
        return Route(OFFLINE, "explicit")
    if _FORCE_CLOUD.search(clean):
        return Route(CLOUD, "explicit")

    # 2. Private things on this PC: screen, selection and clipboard, documents and files
    if _SCREEN.search(clean) and not _DISPLAY_SETTING.search(clean):
        return Route(OFFLINE, "screen")
    if _SELECTION.search(clean):
        return Route(OFFLINE, "selection")
    if _DOCUMENTS.search(clean):
        return Route(OFFLINE, "documents")

    if _WEB_SEARCH.search(clean):
        return Route(CLOUD, "web")

    # 3. Commands and facts about this PC (opening a site or a search counts: it runs here)
    if _PC_FACTS.search(clean):
        return Route(OFFLINE, "pc_command")
    if _PC_ACTION.search(clean) and _looks_like_command(clean):
        return Route(OFFLINE, "pc_command")

    # 4. Plain arithmetic is instant here
    if _MATH.match(clean) or _MATH_WORDS.match(clean):
        return Route(OFFLINE, "math")

    # 5. Fresh facts from the web, then everything else needs the big model
    if _WEB.search(clean):
        return Route(CLOUD, "web")
    return Route(CLOUD, "general")


def chart_html(current_mode: str | None = None) -> str:
    """The short Offline / Hybrid / Cloud chart as rich text (tooltips, Settings)."""
    current = current_mode if current_mode in MODE_LABELS else "hybrid"
    pc, cloud, dash = "#5EEAD4", "#7DD3FC", "#7C8296"

    def cell(value: str, col: str) -> str:
        color = pc if value == "PC" else cloud if value == "Cloud" else dash
        shown = "This PC" if value == "PC" else value
        weight = "700" if col == current else "500"
        bg = " background-color:#17302B;" if col == current else ""
        return (f'<td align="center" style="padding:3px 8px;{bg} color:{color}; font-weight:{weight};">'
                f"{shown}</td>")

    head = "".join(
        f'<th style="padding:3px 8px; color:{"#ECEEF2" if key == current else "#A3A9B4"};'
        f'{" background-color:#17302B;" if key == current else ""}">'
        f'{label}{" ✓" if key == current else ""}</th>'
        for key, label in MODE_LABELS.items()
    )
    rows = "".join(
        f'<tr><td style="padding:3px 8px 3px 0; color:#C7CBDA;">{what}</td>'
        f'{cell(off, "local")}{cell(hyb, "hybrid")}{cell(cld, "cloud")}</tr>'
        for what, off, hyb, cld in MODE_CHART
    )
    return (
        '<div style="font-size:12px;">'
        '<p style="margin:0 0 6px 0; font-weight:700; color:#ECEEF2;">Where each task runs</p>'
        f'<table cellspacing="0" cellpadding="0"><tr><th></th>{head}</tr>{rows}</table>'
        f'<p style="margin:6px 0 0 0; color:#A3A9B4;">{MODE_SUMMARIES[current]}</p>'
        "</div>"
    )
