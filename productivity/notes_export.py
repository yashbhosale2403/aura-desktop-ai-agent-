"""Send answers to notes (Markdown folder, Obsidian vault or Notion) and build a daily digest.

Destinations (Settings > Notes):
- markdown: Documents\\AURA_Notes (or a folder you pick), one file per note;
- obsidian: a folder inside your vault, plus today's daily note gets a link;
- notion:   a page you choose; the integration token is kept in Windows Credential Manager,
            typed by you in Settings, never shown again.
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

NOTION_TOKEN_TARGET = "AURA/NotionToken"


def _settings(key, default=None):
    try:
        from settings.settings_manager import settings_manager
        return settings_manager.get(key, default)
    except Exception:
        return default


def default_notes_dir() -> Path:
    return Path.home() / "Documents" / "AURA_Notes"


def notes_folder() -> Path:
    """Where Markdown notes, meeting notes and digests go (Settings, else Documents/AURA_Notes)."""
    folder = _settings("productivity.notes_folder", "") or ""
    return Path(folder) if folder else default_notes_dir()


def recent_notes(limit: int = 12) -> List[Path]:
    """Newest notes first, from the notes folder (and the Obsidian folder when that is in use)."""
    folders = [notes_folder()]
    vault = _settings("productivity.obsidian_vault", "") or ""
    if vault and _settings("productivity.notes_destination", "markdown") == "obsidian":
        folders.append(Path(vault) / (_settings("productivity.obsidian_folder", "AURA") or "AURA"))
    found = []
    for folder in folders:
        try:
            found.extend(p for p in folder.glob("*.md") if p.is_file())
        except Exception:
            continue
    found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return found[:limit]


def _slug(title: str) -> str:
    return re.sub(r"[^\w -]+", "", title).strip().replace(" ", "_")[:48] or "note"


def build_note(question: str, answer: str, title: Optional[str] = None, when: Optional[datetime] = None) -> Tuple[str, str]:
    when = when or datetime.now()
    q = (question or "").strip()
    t = (title or q.splitlines()[0][:60] if q else "AURA note").strip() or "AURA note"
    body = [f"# {t}", "", f"*{when.strftime('%d %b %Y, %I:%M %p').replace(' 0', ' ')} · AURA*", ""]
    if q:
        body += [f"**Question:** {q}", ""]
    body += [answer.strip(), ""]
    return t, "\n".join(body)


def save_markdown(title: str, markdown: str, folder: Optional[Path] = None,
                  when: Optional[datetime] = None) -> Path:
    when = when or datetime.now()
    folder = Path(folder) if folder else default_notes_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{when.strftime('%Y-%m-%d_%H%M%S')}_{_slug(title)}.md"
    path.write_text(markdown, encoding="utf-8")
    return path


def save_obsidian(title: str, markdown: str, vault: Path, when: Optional[datetime] = None) -> Path:
    when = when or datetime.now()
    sub = _settings("productivity.obsidian_folder", "AURA") or "AURA"
    path = save_markdown(title, markdown, Path(vault) / sub, when)
    daily = Path(vault) / f"{when.strftime('%Y-%m-%d')}.md"
    try:
        link = f"- [[{sub}/{path.stem}|{title}]]\n"
        with open(daily, "a", encoding="utf-8") as f:
            f.write(link)
    except Exception:
        pass
    return path


def _notion_token() -> str:
    try:
        import win32cred
        cred = win32cred.CredRead(NOTION_TOKEN_TARGET, win32cred.CRED_TYPE_GENERIC)
        blob = cred.get("CredentialBlob") or b""
        return blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)
    except Exception:
        return ""


def set_notion_token(token: str) -> bool:
    try:
        import win32cred
        if not token:
            try:
                win32cred.CredDelete(NOTION_TOKEN_TARGET, win32cred.CRED_TYPE_GENERIC, 0)
            except Exception:
                pass
            return True
        win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": NOTION_TOKEN_TARGET,
                             "CredentialBlob": token, "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                             "UserName": "AURA"}, 0)
        return True
    except Exception:
        return False


def notion_configured() -> bool:
    return bool(_notion_token() and _settings("productivity.notion_page_id", ""))


def save_notion(title: str, markdown: str, page_id: str, token: str, opener=urllib.request.urlopen) -> str:
    """Add the note as a child page under `page_id`. Returns the new page URL."""
    blocks = []
    for para in [p for p in markdown.split("\n\n") if p.strip()][1:40]:
        text = re.sub(r"[*#]+", "", para).strip()[:1900]
        blocks.append({"object": "block", "type": "paragraph",
                       "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]}})
    payload = {"parent": {"page_id": page_id},
               "properties": {"title": {"title": [{"type": "text", "text": {"content": title[:180]}}]}},
               "children": blocks}
    req = urllib.request.Request("https://api.notion.com/v1/pages", data=json.dumps(payload).encode("utf-8"),
                                 method="POST", headers={"Authorization": f"Bearer {token}",
                                                         "Notion-Version": "2022-06-28",
                                                         "Content-Type": "application/json"})
    with opener(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("url", "")


def send_to_notes(question: str, answer: str, title: Optional[str] = None) -> Tuple[bool, str, Optional[Path]]:
    """Save to whichever destination is set. Returns (ok, message, path-or-None)."""
    if not (answer or "").strip():
        return False, "There's no answer to save yet.", None
    t, md = build_note(question, answer, title)
    dest = _settings("productivity.notes_destination", "markdown")
    try:
        if dest == "obsidian" and _settings("productivity.obsidian_vault", ""):
            path = save_obsidian(t, md, Path(_settings("productivity.obsidian_vault")))
            return True, f"Saved to Obsidian: {path.name}", path
        if dest == "notion":
            token, page = _notion_token(), _settings("productivity.notion_page_id", "")
            if token and page:
                save_notion(t, md, page, token)
                return True, "Saved to Notion.", None
            dest = "markdown"  # not set up yet: keep it locally instead of losing it
        folder = _settings("productivity.notes_folder", "") or None
        path = save_markdown(t, md, Path(folder) if folder else None)
        return True, f"Saved to notes: {path.name}", path
    except Exception as e:
        return False, f"I couldn't save the note: {e}", None


# ---------------------------------------------------------------------- daily digest
def build_digest(day: Optional[datetime] = None, turns: Optional[List[Dict]] = None,
                 todos: Optional[List[Dict]] = None, reminders: Optional[List[Dict]] = None,
                 events: Optional[List[Dict]] = None, notes_dir: Optional[Path] = None) -> str:
    """Markdown summary of a day: what you asked, what you finished, what's coming up."""
    day = day or datetime.now()
    date = day.date()
    lines = [f"# AURA daily digest — {day.strftime('%A %d %B %Y')}", ""]
    if events:
        lines += ["## Calendar", *[f"- {e.get('start', '')} {e.get('title', '')}" for e in events], ""]
    done = [t for t in (todos or []) if t.get("done") and str(t.get("done_at") or "").startswith(date.isoformat())]
    open_ = [t for t in (todos or []) if not t.get("done")]
    if done:
        lines += ["## Finished", *[f"- [x] {t['text']}" for t in done], ""]
    if open_:
        lines += ["## Still to do", *[f"- [ ] {t['text']}" for t in open_[:15]], ""]
    if reminders:
        lines += ["## Coming up", *[f"- {r.get('when', r.get('due', ''))}: {r['text']}" for r in reminders[:10]], ""]
    if turns:
        lines += ["## What you asked"]
        for t in turns[-12:]:
            q = (t.get("question") or "").strip().replace("\n", " ")
            a = (t.get("answer") or "").strip().replace("\n", " ")
            if q:
                lines.append(f"- **{q[:120]}** — {a[:200]}")
        lines.append("")
    folder = Path(notes_dir) if notes_dir else notes_folder()
    if folder.exists():
        made = [p for p in folder.glob("*.md") if p.name.startswith(date.strftime("%Y-%m-%d"))]
        if made:
            lines += ["## Notes saved", *[f"- {p.name}" for p in sorted(made)], ""]
    if len(lines) <= 2:
        lines += ["A quiet day: nothing asked, finished or scheduled.", ""]
    return "\n".join(lines)


def save_digest(markdown: str, day: Optional[datetime] = None, folder: Optional[Path] = None) -> Path:
    day = day or datetime.now()
    folder = Path(folder) if folder else (Path(_settings("productivity.notes_folder", "") or default_notes_dir()))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day.strftime('%Y-%m-%d')}_daily_digest.md"
    path.write_text(markdown, encoding="utf-8")
    return path


def digest_spoken(todos: List[Dict], reminders: List[Dict], events: List[Dict]) -> str:
    """A short spoken version: 'You have 2 meetings, next is Standup at 10. 3 to-dos open...'"""
    parts = []
    if events:
        first = events[0]
        parts.append(f"You have {len(events)} event{'s' if len(events) != 1 else ''} today; next is "
                     f"{first.get('title', 'an event')} at {first.get('start', '')}.")
    open_ = [t for t in todos if not t.get("done")]
    if open_:
        parts.append(f"{len(open_)} to-do{'s' if len(open_) != 1 else ''} open, starting with {open_[0]['text']}.")
    if reminders:
        parts.append(f"Next reminder: {reminders[0]['text']} {reminders[0].get('when', '')}.")
    return " ".join(parts) or "Your day is clear: no events, reminders or open to-dos."


_SAVE_RX = re.compile(r"^(?:please\s+)?(?:save|send|add|put|copy)\s+(?:that|this|it|the\s+answer|your\s+answer)\s+"
                      r"(?:to|in|into)\s+(?:my\s+)?(?:notes?|obsidian|notion)$")
_DIGEST_RX = re.compile(r"\b(?:daily\s+digest|digest\s+of\s+(?:my\s+)?day|summari[sz]e\s+my\s+day|"
                        r"what\s+did\s+i\s+do\s+today|how\s+was\s+my\s+day|plan\s+my\s+day|read\s+my\s+day|"
                        r"what(?:'s| is)\s+my\s+day\s+look(?:ing)?\s+like)\b")


def parse_notes_command(text: str) -> Optional[str]:
    clean = " ".join(re.sub(r"[.!?,]+", " ", (text or "").lower()).split())
    clean = re.sub(r"^(?:hey\s+)?(?:aura\s+)?(?:can you\s+)?", "", clean)
    if _SAVE_RX.match(clean) or clean in ("save that", "save this", "note that", "save to notes"):
        return "save_answer"
    if _DIGEST_RX.search(clean):
        return "digest"
    return None
