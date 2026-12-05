"""Calendar and email: "what's next today", "what's on my calendar tomorrow", "draft a reply".

Sources (Settings > Calendar & mail):
- Outlook (classic desktop app): read through Outlook itself on this PC. Nothing to sign in to.
- Google Calendar: the calendar's "Secret address in iCal format", which you paste in Settings.
  It's stored in Windows Credential Manager, not in AURA's settings file.
Replies are only ever drafted (opened for you to edit), never sent.
"""
from __future__ import annotations

import re
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, List, Optional, Tuple

GOOGLE_ICAL_TARGET = "AURA/GoogleCalendarICal"


@dataclass
class Event:
    title: str
    start: datetime
    end: Optional[datetime] = None
    location: str = ""
    all_day: bool = False

    def as_dict(self) -> dict:
        return {"title": self.title, "start": "all day" if self.all_day else _clock(self.start),
                "location": self.location}


def _clock(dt: datetime) -> str:
    return dt.strftime("%I:%M %p").lstrip("0")


def _settings(key, default=None):
    try:
        from settings.settings_manager import settings_manager
        return settings_manager.get(key, default)
    except Exception:
        return default


# ---------------------------------------------------------------------- credentials
def _cred_read(target: str) -> str:
    try:
        import win32cred
        cred = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC)
        blob = cred.get("CredentialBlob") or b""
        return blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)
    except Exception:
        return ""


def set_google_ical_url(url: str) -> bool:
    try:
        import win32cred
        if not url:
            try:
                win32cred.CredDelete(GOOGLE_ICAL_TARGET, win32cred.CRED_TYPE_GENERIC, 0)
            except Exception:
                pass
            return True
        if not url.startswith("https://"):
            return False
        win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": GOOGLE_ICAL_TARGET,
                             "CredentialBlob": url, "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                             "UserName": "AURA"}, 0)
        return True
    except Exception:
        return False


def google_configured() -> bool:
    return bool(_cred_read(GOOGLE_ICAL_TARGET))


# ---------------------------------------------------------------------- iCal
def _unfold(text: str) -> List[str]:
    lines: List[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw.startswith((" ", "\t")) and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _parse_dt(value: str, params: str) -> Tuple[Optional[datetime], bool]:
    v = value.strip()
    try:
        if "VALUE=DATE" in params or re.fullmatch(r"\d{8}", v):
            return datetime.strptime(v[:8], "%Y%m%d"), True
        if v.endswith("Z"):
            utc = datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return utc.astimezone().replace(tzinfo=None), False
        tz = re.search(r"TZID=([^;:]+)", params)
        dt = datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
        if tz:
            try:
                from zoneinfo import ZoneInfo
                return dt.replace(tzinfo=ZoneInfo(tz.group(1))).astimezone().replace(tzinfo=None), False
            except Exception:
                pass
        return dt, False
    except Exception:
        return None, False


_BYDAY = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _occurs_on(start: datetime, rrule: str, day: date, exdates: List[date]) -> bool:
    if day in exdates or day < start.date():
        return False
    if not rrule:
        return start.date() == day
    rule = dict(p.split("=", 1) for p in rrule.split(";") if "=" in p)
    freq = rule.get("FREQ", "")
    interval = int(rule.get("INTERVAL", "1") or 1)
    until = rule.get("UNTIL")
    if until:
        u, _ = _parse_dt(until, "")
        if u and day > u.date():
            return False
    delta_days = (day - start.date()).days
    if freq == "DAILY":
        ok = delta_days % interval == 0
    elif freq == "WEEKLY":
        days = [_BYDAY[d[-2:]] for d in rule.get("BYDAY", "").split(",") if d[-2:] in _BYDAY] or [start.weekday()]
        ok = day.weekday() in days and (delta_days // 7) % interval == 0
    elif freq == "MONTHLY":
        ok = day.day == start.day
    elif freq == "YEARLY":
        ok = (day.month, day.day) == (start.month, start.day)
    else:
        return False
    if ok and rule.get("COUNT"):
        # Rough count check for daily/weekly rules
        per = {"DAILY": interval, "WEEKLY": 7 * interval}.get(freq)
        if per and delta_days // per >= int(rule["COUNT"]):
            return False
    return ok


def parse_ical(text: str, day: date) -> List[Event]:
    events: List[Event] = []
    cur = None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"ex": []}
        elif line == "END:VEVENT" and cur is not None:
            start = cur.get("start")
            if start and cur.get("status") != "CANCELLED" and not cur.get("recurrence_id"):
                if _occurs_on(start, cur.get("rrule", ""), day, cur["ex"]):
                    s = datetime.combine(day, start.time())
                    e = None
                    if cur.get("end"):
                        e = s + (cur["end"] - start)
                    events.append(Event(cur.get("summary", "(no title)"), s, e, cur.get("location", ""),
                                        cur.get("all_day", False)))
            elif start and cur.get("recurrence_id") and start.date() == day:
                events.append(Event(cur.get("summary", "(no title)"), start, cur.get("end"),
                                    cur.get("location", ""), cur.get("all_day", False)))
            cur = None
        elif cur is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            if name == "DTSTART":
                cur["start"], cur["all_day"] = _parse_dt(value, params)
            elif name == "DTEND":
                cur["end"], _ = _parse_dt(value, params)
            elif name == "SUMMARY":
                cur["summary"] = value.replace("\\,", ",").replace("\\n", " ").strip()
            elif name == "LOCATION":
                cur["location"] = value.replace("\\,", ",").strip()
            elif name == "RRULE":
                cur["rrule"] = value
            elif name == "EXDATE":
                for v in value.split(","):
                    d, _ = _parse_dt(v, params)
                    if d:
                        cur["ex"].append(d.date())
            elif name == "STATUS":
                cur["status"] = value.strip()
            elif name == "RECURRENCE-ID":
                cur["recurrence_id"] = value
    events.sort(key=lambda e: (not e.all_day, e.start))
    return events


def google_events(day: date, fetch: Optional[Callable[[str], str]] = None) -> List[Event]:
    url = _cred_read(GOOGLE_ICAL_TARGET)
    if not url:
        return []
    if fetch is None:
        def fetch(u):
            with urllib.request.urlopen(u, timeout=12) as r:
                return r.read().decode("utf-8", errors="ignore")
    return parse_ical(fetch(url), day)


# ---------------------------------------------------------------------- Outlook
def _outlook():
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    return win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")


def outlook_running() -> bool:
    try:
        import win32com.client
        win32com.client.GetActiveObject("Outlook.Application")
        return True
    except Exception:
        return False


def outlook_events(day: date) -> List[Event]:
    ns = _outlook()
    items = ns.GetDefaultFolder(9).Items  # olFolderCalendar
    items.IncludeRecurrences = True
    items.Sort("[Start]")
    start = datetime.combine(day, datetime.min.time())
    end = start + timedelta(days=1)
    fmt = "%m/%d/%Y %I:%M %p"
    restricted = items.Restrict(f"[Start] < '{end.strftime(fmt)}' AND [End] > '{start.strftime(fmt)}'")
    out = []
    for it in restricted:
        try:
            s = datetime.fromtimestamp(it.Start.timestamp()) if hasattr(it.Start, "timestamp") else start
            e = datetime.fromtimestamp(it.End.timestamp()) if hasattr(it.End, "timestamp") else None
            out.append(Event(str(it.Subject or "(no title)"), s, e, str(it.Location or ""), bool(it.AllDayEvent)))
        except Exception:
            continue
        if len(out) >= 30:
            break
    return out


def outlook_unread(limit: int = 5) -> Tuple[int, List[Tuple[str, str]]]:
    ns = _outlook()
    inbox = ns.GetDefaultFolder(6)  # olFolderInbox
    items = inbox.Items.Restrict("[UnRead] = True")
    items.Sort("[ReceivedTime]", True)
    out = []
    for it in items:
        try:
            out.append((str(it.SenderName or ""), str(it.Subject or "")))
        except Exception:
            continue
        if len(out) >= limit:
            break
    return inbox.UnReadItemCount, out


def outlook_draft_reply(make_reply: Callable[[str, str, str], str]) -> Tuple[bool, str]:
    """Reply to the email selected in Outlook (or the newest in the inbox), opened as a draft."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = win32com.client.Dispatch("Outlook.Application")
    mail = None
    try:
        sel = app.ActiveExplorer().Selection
        if sel.Count >= 1:
            mail = sel.Item(1)
    except Exception:
        mail = None
    if mail is None:
        items = app.GetNamespace("MAPI").GetDefaultFolder(6).Items
        items.Sort("[ReceivedTime]", True)
        mail = items.GetFirst()
    if mail is None:
        return False, "I couldn't find an email to reply to."
    body = str(getattr(mail, "Body", "") or "")[:6000]
    text = make_reply(str(mail.SenderName or ""), str(mail.Subject or ""), body)
    if not text:
        return False, "I couldn't write a reply just now."
    reply = mail.Reply()
    reply.Body = text.strip() + "\n\n" + str(reply.Body or "")
    reply.Display()  # shown for you to edit and send yourself; AURA never sends mail
    return True, f"Drafted a reply to {mail.SenderName}. Check it and press Send when you're happy."


# ---------------------------------------------------------------------- one place to ask
def calendar_source() -> str:
    src = _settings("productivity.calendar_source", "auto")
    if src == "auto":
        if google_configured():
            return "google"
        return "outlook"
    return src


def events_for(day: date) -> Tuple[List[Event], str]:
    """(events, error). Never raises."""
    src = calendar_source()
    try:
        if src == "google":
            return google_events(day), ""
        if src == "outlook":
            return outlook_events(day), ""
        return [], "No calendar is connected. Pick Outlook or Google in Settings › Calendar & mail."
    except Exception as e:
        if src == "outlook":
            return [], ("I couldn't read your Outlook calendar. The classic Outlook app needs to be installed; "
                        "or connect a Google Calendar in Settings.")
        return [], f"I couldn't read your calendar: {e}"


def next_event(now: Optional[datetime] = None) -> Tuple[Optional[Event], str]:
    now = now or datetime.now()
    events, err = events_for(now.date())
    upcoming = [e for e in events if not e.all_day and (e.end or e.start) >= now]
    return (upcoming[0] if upcoming else None), err


def describe_day(events: List[Event], day_word: str = "today", now: Optional[datetime] = None) -> str:
    now = now or datetime.now()
    if not events:
        return f"Nothing on your calendar {day_word}."
    if day_word == "today":
        later = [e for e in events if e.all_day or (e.end or e.start) >= now]
        if not later:
            return "You're done for today: no more events."
        events = later
    parts = [f"{e.title} {'all day' if e.all_day else 'at ' + _clock(e.start)}" for e in events[:5]]
    more = f", and {len(events) - 5} more" if len(events) > 5 else ""
    return f"{day_word.capitalize()}: " + "; ".join(parts) + more + "."


_NEXT_RX = re.compile(r"\b(?:what(?:'s| is)\s+(?:my\s+)?next|next\s+(?:meeting|event|appointment)|"
                      r"when\s+is\s+my\s+next|am\s+i\s+free)\b")
_DAY_RX = re.compile(r"\b(?:what(?:'s| is)\s+on\s+my\s+calendar|my\s+(?:calendar|schedule|meetings|agenda)|"
                     r"what\s+meetings|any\s+meetings|what\s+do\s+i\s+have)\b(?:.*\b(today|tomorrow)\b)?")
_MAIL_RX = re.compile(r"\b(?:unread\s+(?:emails?|mails?|messages)|check\s+my\s+(?:emails?|mail|inbox)|"
                      r"any\s+new\s+(?:emails?|mail)|what(?:'s| is)\s+in\s+my\s+inbox)\b")
_REPLY_RX = re.compile(r"\b(?:draft|write|compose)\s+(?:a\s+)?reply\s+(?:to\s+)?(?:this\s+|that\s+|the\s+)?"
                       r"(?:latest\s+|last\s+|selected\s+)?(?:email|mail)\b|\breply\s+to\s+(?:this|that|the)\s+email\b")


def parse_calendar_command(text: str) -> Optional[Tuple[str, str]]:
    clean = " ".join(re.sub(r"[?!.,]+", " ", (text or "").lower()).split())
    if _REPLY_RX.search(clean):
        return "draft_reply", ""
    if _MAIL_RX.search(clean):
        return "unread", ""
    if _NEXT_RX.search(clean) and ("calendar" in clean or "meeting" in clean or "event" in clean
                                   or "next today" in clean or "free" in clean or clean.startswith("what's next")
                                   or clean.startswith("what is next")):
        return "next", ""
    m = _DAY_RX.search(clean)
    if m:
        return "day", (m.group(1) or ("tomorrow" if "tomorrow" in clean else "today"))
    return None
