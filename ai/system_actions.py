"""
System Actions & Agentic OS Execution Engine for AURA.
Enables desktop voice automation in BOTH Offline Model Mode and Cloud API Key Mode:
1. Open common system folders (Downloads, Documents, Desktop, Pictures, Music, Videos),
   with STT homophone & fuzzy correction (e.g. 'downward folder' -> Downloads).
2. Fuzzy search and auto-open files (e.g. 'open result pdf from file').
3. Launch desktop applications (Microsoft Edge, Chrome, Notepad, Calculator, Task Manager).
4. Web navigation & search (YouTube search, Google search, open websites).
5. System clock, date, battery, and CPU/RAM telemetry.
6. Clipboard text reader & Active-Window Screen Vision capture (JPEG).
7. Google Gemini Live Function Calling schema & unified tool call executor.
"""

import io
import os
import re
import html
import json
import ctypes
import zipfile
import datetime
import difflib
import urllib.parse
import urllib.request
import webbrowser
import subprocess
import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Tuple, List, Dict, Any, Callable, Collection

logger = logging.getLogger("AURA.SystemActions")

# Common STT mishearings for folder names mapped to canonical folder keys
FOLDER_STT_ALIASES: Dict[str, str] = {
    "download": "downloads",
    "downloads": "downloads",
    "downward": "downloads",
    "downwards": "downloads",
    "downloaded": "downloads",
    "downlow": "downloads",
    "document": "documents",
    "documents": "documents",
    "dock": "documents",
    "docs": "documents",
    "desktop": "desktop",
    "picture": "pictures",
    "pictures": "pictures",
    "photo": "pictures",
    "photos": "pictures",
    "music": "music",
    "video": "videos",
    "videos": "videos",
}

CANONICAL_FOLDERS = ("downloads", "documents", "desktop", "pictures", "music", "videos")


class SystemActionDispatcher:
    """Executes local Windows actions safely with vocal and visual confirmation."""

    _action_listeners: List[Callable[[str], None]] = []
    _timer_handler: Optional[Callable[[float, str], None]] = None

    @classmethod
    def set_timer_handler(cls, callback: Optional[Callable[[float, str], None]]):
        """Register handler(duration_seconds, label) to schedule QTimer reminders on the GUI thread."""
        cls._timer_handler = callback

    @classmethod
    def schedule_timer(cls, duration_seconds: float, label: str = "Timer") -> Tuple[bool, str]:
        """Schedule a countdown timer or reminder notification."""
        secs = max(1.0, float(duration_seconds))
        clean_label = (label or "Reminder").strip()
        if cls._timer_handler is None:
            return False, "Timer service is not initialized."
        try:
            cls._timer_handler(secs, clean_label)
            if secs >= 3600:
                hrs = secs / 3600.0
                dur_str = f"{hrs:g} hour" + ("s" if hrs != 1 else "")
            elif secs >= 60:
                mins = secs / 60.0
                dur_str = f"{mins:g} minute" + ("s" if mins != 1 else "")
            else:
                dur_str = f"{int(secs)} second" + ("s" if int(secs) != 1 else "")
            cls._notify_action(f"Timer Set ({dur_str})")
            return True, f"Set a {dur_str} timer for '{clean_label}'."
        except Exception as e:
            logger.error("Failed to schedule timer: %s", e)
            return False, f"Could not schedule timer: {e}"

    @staticmethod
    def _parse_timer_command(clean_punct: str) -> Optional[Tuple[float, str]]:
        """Parse 'set a 5 minute timer', 'remind me in 10 seconds to check build', etc."""
        word_nums = {
            "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15,
            "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "sixty": 60,
        }
        has_trigger = any(k in clean_punct for k in ("timer", "remind me", "reminder", "alarm"))
        if not has_trigger:
            return None

        text_norm = clean_punct
        for w, num in word_nums.items():
            text_norm = re.sub(rf"\b{w}\b", str(num), text_norm)

        m = re.search(r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)\b", text_norm)
        if not m:
            return None

        val = float(m.group(1))
        unit = m.group(2).lower()
        if unit.startswith("h"):
            total_sec = val * 3600.0
        elif unit.startswith("m"):
            total_sec = val * 60.0
        else:
            total_sec = val

        # Extract optional label after 'to' / 'for'
        after = text_norm[m.end():].strip()
        label_match = re.search(r"(?:to|for|about)\s+(.+)", after)
        label = label_match.group(1).strip() if label_match else "AURA Reminder"
        label = re.sub(r"\b(timer|alarm|reminder)\b", "", label).strip() or "AURA Reminder"
        return total_sec, label

    @classmethod
    def add_action_listener(cls, callback: Callable[[str], None]):
        """Subscribe to UI toast notifications whenever an OS action executes."""
        if callback not in cls._action_listeners:
            cls._action_listeners.append(callback)

    @classmethod
    def remove_action_listener(cls, callback: Callable[[str], None]):
        if callback in cls._action_listeners:
            cls._action_listeners.remove(callback)

    @classmethod
    def _notify_action(cls, message: str):
        for cb in list(cls._action_listeners):
            try:
                cb(message)
            except Exception:
                pass

    @classmethod
    def add_progress_listener(cls, callback: Callable[[int, str], None]):
        """Subscribe to inline task progress updates (percent, status_message)."""
        if not hasattr(cls, "_progress_listeners"):
            cls._progress_listeners = []
        if callback not in cls._progress_listeners:
            cls._progress_listeners.append(callback)

    @classmethod
    def _notify_progress(cls, percent: int, message: str):
        for cb in list(getattr(cls, "_progress_listeners", [])):
            try:
                cb(int(percent), str(message))
            except Exception:
                pass

    @staticmethod
    def _resolve_folder_key(raw_name: str) -> Optional[str]:
        """Resolve raw/misheard folder name to a canonical folder key."""
        clean = raw_name.strip().lower()
        clean = re.sub(r"\b(folder|directory|files?|the|my)\b", " ", clean).strip()
        if not clean:
            return None

        compact = clean.replace(" ", "")
        if "download" in compact or "downward" in compact or "downlow" in compact:
            return "downloads"

        words = clean.split()
        for w in words:
            if w in FOLDER_STT_ALIASES:
                return FOLDER_STT_ALIASES[w]

        for w in words:
            matches = difflib.get_close_matches(w, list(FOLDER_STT_ALIASES.keys()), n=1, cutoff=0.62)
            if matches:
                return FOLDER_STT_ALIASES[matches[0]]

        return None

    @classmethod
    def open_folder(cls, folder_name: str) -> Tuple[bool, str]:
        ok, msg = cls._open_folder_impl(folder_name)
        if ok:
            cls._log_habit("open_folder", {"folder_name": (folder_name or "").strip().lower()})
        return ok, msg

    @classmethod
    def _open_folder_impl(cls, folder_name: str) -> Tuple[bool, str]:
        """Open a standard user directory in Windows Explorer."""
        home = Path.home()
        folder_map = {
            "downloads": (home / "Downloads", "Downloads"),
            "documents": (home / "Documents", "Documents"),
            "desktop": (home / "Desktop", "Desktop"),
            "pictures": (home / "Pictures", "Pictures"),
            "music": (home / "Music", "Music"),
            "videos": (home / "Videos", "Videos"),
        }

        key = cls._resolve_folder_key(folder_name) or "downloads"
        target_path, display_name = folder_map[key]

        if not target_path.exists():
            target_path.mkdir(parents=True, exist_ok=True)

        try:
            os.startfile(str(target_path))
            logger.info("Opened folder: %s", target_path)
            msg = f"Opening your {display_name} folder."
            cls._notify_action(f"Opened {display_name}")
            return True, msg
        except Exception as e:
            logger.error("Failed to open folder %s: %s", target_path, e)
            try:
                subprocess.Popen(["explorer.exe", str(target_path)])
                msg = f"Opening your {display_name} folder."
                cls._notify_action(f"Opened {display_name}")
                return True, msg
            except Exception as e2:
                return False, f"Could not open {display_name} folder: {e2}"

    @staticmethod
    def _user_file_roots() -> List[Path]:
        """Folders the file tools may read or open: Downloads, Documents and Desktop
        (including OneDrive-redirected Documents/Desktop)."""
        home = Path.home()
        roots = [home / "Downloads", home / "Documents", home / "Desktop"]
        for env in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            od = os.environ.get(env)
            if od:
                roots += [Path(od) / "Documents", Path(od) / "Desktop"]
        unique: List[Path] = []
        for r in roots:
            if r not in unique:
                unique.append(r)
        return unique

    @classmethod
    def _is_in_user_folders(cls, path: Path) -> bool:
        try:
            real = path.resolve(strict=True)
        except (OSError, RuntimeError):
            return False
        for root in cls._user_file_roots():
            try:
                real.relative_to(root.resolve())
                return True
            except (ValueError, OSError):
                continue
        return False

    _PATH_LIKE = re.compile(r"^(?:[a-zA-Z]:[\\/]|[\\/~])|[\\/]")

    @classmethod
    def _find_matching_file(
        cls,
        query: str,
        extension: Optional[str] = None,
    ) -> Tuple[Optional[Path], str]:
        """Locate the highest-scoring file across Downloads, Documents, and Desktop."""
        raw_input = (query or "").strip()
        unquoted = raw_input.strip('"\'')
        # A path (from Gemini or the user) is used only if it is inside the user folders, so a
        # request can't read or open system files such as C:\Windows\System32\drivers\etc\hosts.
        if unquoted and cls._PATH_LIKE.search(unquoted):
            direct = Path(os.path.expanduser(unquoted))
            if direct.is_file():
                if cls._is_in_user_folders(direct):
                    return direct, ""
                return None, "For your privacy I only open files in your Downloads, Documents and Desktop folders."

        raw = raw_input.lower()
        if not extension:
            ext_map = {
                "pdf": ".pdf",
                "txt": ".txt",
                "text": ".txt",
                "md": ".md",
                "docx": ".docx",
                "word": ".docx",
                "doc": ".doc",
                "xlsx": ".xlsx",
                "excel": ".xlsx",
                "csv": ".csv",
                "json": ".json",
                "log": ".log",
                "py": ".py",
                "png": ".png",
                "jpg": ".jpg",
                "jpeg": ".jpeg",
            }
            for k, ext_val in ext_map.items():
                if re.search(rf"\b{k}\b", raw):
                    extension = ext_val
                    break

        if extension and not extension.startswith("."):
            extension = f".{extension}"

        clean_q = re.sub(
            r"\b(open|find|search|view|launch|show|read|summarize|check|the|a|an|my|file|files|folder|from|in|of|document|documents|doc|pdf|txt|text|docx|xlsx|csv|md|log|json|png|jpg)\b",
            " ",
            raw,
        )
        tokens = [t for t in re.split(r"[^a-z0-9]+", clean_q) if len(t) >= 2]
        if not tokens and "result" in raw:
            tokens = ["result"]

        search_dirs = cls._user_file_roots()

        scored_matches: List[Tuple[int, float, Path]] = []
        for sdir in search_dirs:
            if not sdir.exists():
                continue
            try:
                for root, dirs, files in os.walk(str(sdir)):
                    dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("node_modules", "__pycache__")]
                    depth = len(Path(root).relative_to(sdir).parts)
                    if depth > 2:
                        dirs.clear()
                        continue

                    for fname in files:
                        if fname.startswith("~$") or fname.startswith("."):
                            continue
                        fname_lower = fname.lower()
                        if extension and not fname_lower.endswith(extension.lower()):
                            continue

                        fpath = Path(root) / fname
                        if not tokens:
                            try:
                                mtime = fpath.stat().st_mtime
                            except OSError:
                                mtime = 0.0
                            scored_matches.append((1, mtime, fpath))
                            continue

                        stem_lower = fpath.stem.lower()
                        score = 0
                        for tok in tokens:
                            if tok in stem_lower:
                                score += 10
                            else:
                                fwords = [fw for fw in re.split(r"[^a-z0-9]+", stem_lower) if fw]
                                if difflib.get_close_matches(tok, fwords, n=1, cutoff=0.72):
                                    score += 6
                        if score > 0:
                            try:
                                mtime = fpath.stat().st_mtime
                            except OSError:
                                mtime = 0.0
                            scored_matches.append((score, mtime, fpath))
            except Exception as e:
                logger.debug("Error searching %s: %s", sdir, e)

        if not scored_matches:
            query_label = " ".join(tokens) if tokens else (query or "matching file")
            ext_label = f" {extension}" if extension else ""
            return None, f"I searched your Downloads, Documents, and Desktop, but could not find any{ext_label} file matching '{query_label}'."

        scored_matches.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return scored_matches[0][2], ""

    @classmethod
    def search_and_open_file(cls, query: str, extension: Optional[str] = None) -> Tuple[bool, str]:
        """
        Search user folders (Downloads, Documents, Desktop) for a file and open it.
        Supports multi-word and fuzzy matching (e.g. query='result pdf' -> opens newest matching PDF).
        """
        chosen_file, err_msg = cls._find_matching_file(query, extension=extension)
        if chosen_file is None:
            return False, err_msg

        try:
            os.startfile(str(chosen_file))
            logger.info("Found and opened file: %s", chosen_file)
            cls._notify_action(f"Opened {chosen_file.name}")
            return True, f"Found and opened '{chosen_file.name}'."
        except Exception as e:
            logger.error("Failed to open file %s: %s", chosen_file, e)
            return False, f"Found '{chosen_file.name}', but encountered an error opening it: {e}"

    @classmethod
    def read_document(
        cls,
        query_or_path: str,
        extension: Optional[str] = None,
        max_chars: int = 3000,
    ) -> Tuple[bool, str]:
        """Read and return text content from PDF, DOCX, TXT, MD, LOG, JSON, CSV, or code files."""
        chosen_file, err_msg = cls._find_matching_file(query_or_path, extension=extension)
        if chosen_file is None:
            return False, err_msg

        suffix = chosen_file.suffix.lower()
        extracted = ""
        try:
            cls._notify_progress(15, f"Reading {chosen_file.name}...")
            if suffix == ".pdf":
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(str(chosen_file))
                    parts: List[str] = []
                    target_pages = reader.pages[:6]
                    total_pg = max(1, len(target_pages))
                    for idx, page in enumerate(target_pages, start=1):
                        pct = 20 + int((idx / total_pg) * 75)
                        cls._notify_progress(pct, f"Indexing {chosen_file.name} · page {idx}/{total_pg}...")
                        txt = (page.extract_text() or "").strip()
                        if txt:
                            parts.append(txt)
                        if sum(len(p) for p in parts) >= max_chars:
                            break
                    extracted = "\n".join(parts)
                    cls._notify_progress(100, f"Indexed {chosen_file.name}")
                except Exception as pdf_err:
                    cls._notify_progress(100, "")
                    return False, f"Could not extract text from PDF '{chosen_file.name}': {pdf_err}"
            elif suffix == ".docx":
                try:
                    cls._notify_progress(55, f"Parsing {chosen_file.name}...")
                    with zipfile.ZipFile(str(chosen_file), "r") as zf:
                        xml_bytes = zf.read("word/document.xml")
                    root = ET.fromstring(xml_bytes)
                    paras: List[str] = []
                    for p in root.iter():
                        if p.tag.endswith("}p"):
                            texts = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                            if texts:
                                paras.append("".join(texts))
                    extracted = "\n".join(paras)
                    cls._notify_progress(100, f"Indexed {chosen_file.name}")
                except Exception as docx_err:
                    cls._notify_progress(100, "")
                    return False, f"Could not read DOCX '{chosen_file.name}': {docx_err}"
            else:
                extracted = chosen_file.read_text(encoding="utf-8", errors="replace")
                cls._notify_progress(100, f"Read {chosen_file.name}")
        except Exception as read_err:
            return False, f"Failed reading '{chosen_file.name}': {read_err}"

        clean_text = re.sub(r"\n{3,}", "\n\n", (extracted or "").strip())
        if not clean_text:
            return False, f"'{chosen_file.name}' did not contain extractable text (it may be an image-only scan)."
        if len(clean_text) > max_chars:
            clean_text = clean_text[:max_chars] + "..."
        cls._notify_action(f"Read {chosen_file.name}")
        return True, f"[Document: {chosen_file.name}]\n{clean_text}"

    @classmethod
    def open_application(cls, app_name: str) -> Tuple[bool, str]:
        ok, msg = cls._open_application_impl(app_name)
        if ok:
            cls._log_habit("open_application", {"app_name": (app_name or "").strip().lower()})
        return ok, msg

    @classmethod
    def _open_application_impl(cls, app_name: str) -> Tuple[bool, str]:
        """Launch common Windows desktop applications."""
        name = (app_name or "").strip().lower()

        if any(w in name for w in ["edge", "microsoft edge", "msedge"]):
            try:
                subprocess.Popen(["cmd", "/c", "start", "msedge"], shell=True)
                cls._notify_action("Launched Edge")
                return True, "Opening Microsoft Edge."
            except Exception:
                webbrowser.open("https://www.bing.com")
                cls._notify_action("Launched Edge")
                return True, "Opening Microsoft Edge."

        if "chrome" in name:
            try:
                subprocess.Popen(["cmd", "/c", "start", "chrome"], shell=True)
                cls._notify_action("Launched Chrome")
                return True, "Opening Google Chrome."
            except Exception:
                webbrowser.open("https://www.google.com")
                cls._notify_action("Launched Chrome")
                return True, "Opening Google Chrome."

        if any(w in name for w in ["browser", "web browser"]):
            webbrowser.open("https://www.google.com")
            cls._notify_action("Opened Browser")
            return True, "Opening your web browser."

        if "notepad" in name:
            try:
                subprocess.Popen(["notepad.exe"])
                cls._notify_action("Launched Notepad")
                return True, "Opening Notepad."
            except Exception as e:
                return False, f"Could not launch Notepad: {e}"

        if any(w in name for w in ["calc", "calculator"]):
            try:
                subprocess.Popen(["calc.exe"])
                cls._notify_action("Launched Calculator")
                return True, "Opening Calculator."
            except Exception as e:
                return False, f"Could not launch Calculator: {e}"

        if any(w in name for w in ["task manager", "taskmgr"]):
            try:
                subprocess.Popen(["taskmgr.exe"])
                cls._notify_action("Launched Task Manager")
                return True, "Opening Task Manager."
            except Exception as e:
                return False, f"Could not launch Task Manager: {e}"

        if any(w in name for w in ["explorer", "file explorer"]):
            try:
                subprocess.Popen(["explorer.exe"])
                cls._notify_action("Opened File Explorer")
                return True, "Opening File Explorer."
            except Exception as e:
                return False, f"Could not launch File Explorer: {e}"

        if any(w in name for w in ["cmd", "command prompt", "terminal", "powershell"]):
            try:
                subprocess.Popen(["cmd.exe", "/c", "start", "powershell.exe"])
                cls._notify_action("Opened Terminal")
                return True, "Opening PowerShell terminal."
            except Exception as e:
                return False, f"Could not launch terminal: {e}"

        if "settings" in name:
            try:
                os.startfile("ms-settings:")
                cls._notify_action("Opened Windows Settings")
                return True, "Opening Windows Settings."
            except Exception as e:
                return False, f"Could not open Windows Settings: {e}"

        try:
            clean_app = re.sub(r"[^a-zA-Z0-9_\-\.]", "", name)
            if not clean_app:
                return False, f"Could not identify application '{app_name}'."
            subprocess.Popen(["cmd", "/c", "start", clean_app], shell=True)
            cls._notify_action(f"Launched {clean_app}")
            return True, f"Launching {app_name}."
        except Exception as e:
            return False, f"Could not launch {app_name}: {e}"

    @classmethod
    def open_url_or_search(cls, query: str, site: Optional[str] = None) -> Tuple[bool, str]:
        ok, msg = cls._open_url_or_search_impl(query, site)
        if ok and not site:
            cls._log_habit("open_url_or_search", {"query": (query or "").strip().lower()})
        return ok, msg

    @classmethod
    def _open_url_or_search_impl(cls, query: str, site: Optional[str] = None) -> Tuple[bool, str]:
        """Navigate to websites or execute targeted web queries."""
        clean_text = (query or "").strip()
        lower_text = clean_text.lower()

        if (site and site.lower() == "youtube") or "youtube" in lower_text or "you tube" in lower_text:
            term = re.sub(
                r"\b(open|search|find|play|look|for|on|in|to|the|and|edge|chrome|browser|youtube|you|tube)\b",
                " ",
                lower_text
            )
            term = " ".join(term.split()).strip()
            if term:
                url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(term)}"
                webbrowser.open(url)
                cls._notify_action(f"YouTube: {term[:22]}")
                return True, f"Searching YouTube for '{term}'."

            webbrowser.open("https://www.youtube.com")
            cls._notify_action("Opened YouTube")
            return True, "Opening YouTube."

        term = re.sub(r"\b(search|google|look\s+up|find|open|browser|edge|chrome|for|on|in|the)\b", " ", lower_text)
        term = " ".join(term.split()).strip()
        if any(w in lower_text for w in ["search", "google", "look up"]) and term:
            url = f"https://www.google.com/search?q={urllib.parse.quote_plus(term)}"
            webbrowser.open(url)
            cls._notify_action(f"Searched: {term[:22]}")
            return True, f"Searching Google for '{term}'."

        domain_match = re.search(r"\b([a-zA-Z0-9\-]+\.(?:com|org|net|io|edu|gov|dev|in))\b", lower_text)
        if domain_match:
            domain = domain_match.group(1)
            webbrowser.open(f"https://{domain}")
            cls._notify_action(f"Opened {domain}")
            return True, f"Opening {domain}."

        if term:
            webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote_plus(term)}")
            cls._notify_action(f"Searched: {term[:22]}")
            return True, f"Searching the web for '{term}'."

        webbrowser.open("https://www.google.com")
        cls._notify_action("Opened Google")
        return True, "Opening Google."

    @staticmethod
    def get_system_info(metric: str) -> Tuple[bool, str]:
        """Return live Windows clock, date, battery, or CPU/RAM telemetry."""
        m = (metric or "time").strip().lower()
        now = datetime.datetime.now()

        if "time" in m:
            return True, f"The current time is {now.strftime('%I:%M %p')}."
        if "date" in m or "day" in m:
            return True, f"Today is {now.strftime('%A, %B %d, %Y')}."
        if "battery" in m:
            try:
                import psutil
                battery = psutil.sensors_battery()
                if battery:
                    pct = int(battery.percent)
                    plugged = "plugged in" if battery.power_plugged else "on battery"
                    return True, f"Your battery is at {pct} percent and {plugged}."
                return True, "Battery status is unavailable on this desktop system."
            except Exception:
                return False, "Battery information is unavailable."
        if any(w in m for w in ["cpu", "ram", "memory", "processor", "system"]):
            try:
                import psutil
                cpu = int(psutil.cpu_percent(interval=None))
                mem = int(psutil.virtual_memory().percent)
                return True, f"CPU usage is {cpu} percent, and memory is at {mem} percent."
            except Exception:
                return False, "System hardware telemetry is unavailable."

        return True, f"The current time is {now.strftime('%I:%M %p')}."

    @staticmethod
    def get_clipboard_text_raw(max_chars: int = 1500) -> str:
        """Read current Windows clipboard text safely across threads."""
        text = ""
        try:
            import win32clipboard
            import win32con
            win32clipboard.OpenClipboard()
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                    if isinstance(data, str):
                        text = data
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            try:
                from PySide6.QtGui import QGuiApplication
                cb = QGuiApplication.clipboard()
                if cb:
                    text = cb.text() or ""
            except Exception:
                pass
        text = (text or "").strip()
        if len(text) > max_chars:
            text = text[:max_chars] + "..."
        return text

    @staticmethod
    def set_clipboard_text_raw(text: str) -> bool:
        """Write plain Unicode text to the Windows clipboard safely."""
        try:
            import win32clipboard
            import win32con
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, str(text or ""))
                return True
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            try:
                from PySide6.QtGui import QGuiApplication
                cb = QGuiApplication.clipboard()
                if cb:
                    cb.setText(str(text or ""))
                    return True
            except Exception:
                pass
        return False

    @staticmethod
    def _send_ctrl_combo(vk_key: int):
        """Send Ctrl+<key> synthetic keystroke via Win32 keybd_event."""
        import time as _time
        VK_CONTROL = 0x11
        KEYEVENTF_KEYUP = 0x0002
        u = ctypes.windll.user32
        u.keybd_event(VK_CONTROL, 0, 0, 0)
        u.keybd_event(vk_key, 0, 0, 0)
        _time.sleep(0.03)
        u.keybd_event(vk_key, 0, KEYEVENTF_KEYUP, 0)
        u.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

    # Clipboard writes AURA makes itself (copying a selection, pasting an answer) are not
    # something the user copied, so clipboard history skips changes until this moment.
    _own_clipboard_until: float = 0.0

    @classmethod
    def _mark_own_clipboard(cls, seconds: float = 1.2) -> None:
        import time as _time
        cls._own_clipboard_until = _time.monotonic() + seconds

    @classmethod
    def is_own_clipboard_change(cls) -> bool:
        import time as _time
        return _time.monotonic() < cls._own_clipboard_until

    @staticmethod
    def clipboard_sequence() -> int:
        """Windows bumps this number on every clipboard change (0 if it can't be read)."""
        try:
            return int(ctypes.windll.user32.GetClipboardSequenceNumber())
        except Exception:
            return 0

    @staticmethod
    def get_clipboard_files() -> List[str]:
        """Files and folders on the clipboard (copied in File Explorer), as full paths."""
        try:
            import win32clipboard
            import win32con
            win32clipboard.OpenClipboard()
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_HDROP):
                    return [str(p) for p in win32clipboard.GetClipboardData(win32con.CF_HDROP)]
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            pass
        return []

    @classmethod
    def capture_selection(cls, max_chars: int = 1800) -> Dict[str, Any]:
        """Copy what is selected in the window behind AURA (Ctrl+C) and give the clipboard back.

        Returns {"text", "files", "hwnd", "window"}. Nothing selected gives empty text and files:
        the old clipboard is never passed off as the selection. Selected files or folders (in
        File Explorer) come back as their paths, not as text.
        """
        import time as _time
        result: Dict[str, Any] = {"text": "", "files": [], "hwnd": None, "window": ""}
        before = cls.clipboard_sequence()
        saved = cls.get_clipboard_text_raw(max_chars=1_000_000)
        saved_files = cls.get_clipboard_files() if not saved else []
        try:
            target_hwnd, title, _ = cls._find_target_window(focus="active")
            result["hwnd"], result["window"] = target_hwnd, title or ""
            if target_hwnd:
                try:
                    ctypes.windll.user32.SetForegroundWindow(target_hwnd)
                    _time.sleep(0.06)
                except Exception:
                    pass
            cls._mark_own_clipboard()
            cls._send_ctrl_combo(0x43)  # 'C'
            changed = False
            for _ in range(8):  # give slow apps up to ~0.4 s to fill the clipboard
                _time.sleep(0.05)
                if before == 0 or cls.clipboard_sequence() != before:
                    changed = True
                    break
            if not changed:
                return result  # Ctrl+C copied nothing: there is no selection
            files = cls.get_clipboard_files()
            text = cls.get_clipboard_text_raw(max_chars=max_chars)
            if files:
                result["files"] = files
            elif text:
                result["text"] = text
            if result["text"] or result["files"]:
                cls._notify_action("Captured Selection")
        except Exception as e:
            logger.debug("capture_selection note: %s", e)
        finally:
            # Put back what the user had copied (text only: other formats can't be rebuilt)
            if before and cls.clipboard_sequence() != before and saved and not saved_files:
                cls._mark_own_clipboard()
                cls.set_clipboard_text_raw(saved)
        return result

    @staticmethod
    def describe_selection(sel: Dict[str, Any]) -> str:
        """The selection as text for the AI: the text itself, or which files are selected."""
        if sel.get("text"):
            return sel["text"]
        files = sel.get("files") or []
        if files:
            names = []
            for f in files[:12]:
                p = Path(f)
                kind = "folder" if p.is_dir() else "file"
                names.append(f"{kind} \"{p.name}\" in {p.parent}")
            more = f" and {len(files) - 12} more" if len(files) > 12 else ""
            return "[Selected in File Explorer: " + "; ".join(names) + more + "]"
        return ""

    @classmethod
    def capture_selected_text(cls, max_chars: int = 1800) -> str:
        """What is selected in the window behind AURA, as text ("" when nothing is selected)."""
        return cls.describe_selection(cls.capture_selection(max_chars=max_chars))

    @classmethod
    def replace_selection_with_text(cls, text: str, hwnd: Optional[int] = None) -> bool:
        """Paste text over the selection in the window behind AURA (or `hwnd`) with Ctrl+V."""
        import time as _time
        clean = text if (text or "").strip() else ""
        if not clean:
            return False
        cls._mark_own_clipboard()
        if not cls.set_clipboard_text_raw(clean):
            return False
        try:
            target_hwnd = hwnd
            if not target_hwnd:
                target_hwnd, _, _ = cls._find_target_window(focus="active")
            if target_hwnd:
                try:
                    ctypes.windll.user32.SetForegroundWindow(target_hwnd)
                    _time.sleep(0.08)
                except Exception:
                    pass
            cls._send_ctrl_combo(0x56)  # 'V'
            cls._notify_action("Pasted to Selection")
            return True
        except Exception as e:
            logger.warning("replace_selection_with_text note: %s", e)
            return False

    @staticmethod
    def _tap_vk(vk_code: int, count: int = 1, delay: float = 0.0) -> None:
        """Tap a virtual key code cleanly via Win32 keybd_event."""
        import time as _time
        KEYEVENTF_KEYUP = 0x0002
        u = ctypes.windll.user32
        for _ in range(max(1, int(count))):
            u.keybd_event(vk_code, 0, 0, 0)
            u.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
            if delay > 0:
                _time.sleep(delay)

    @classmethod
    def system_control(cls, action: str, value: Optional[str] = None, confirmed: bool = False) -> Tuple[bool, str]:
        """Run a PC control, asking first for risky ones and remembering how to undo it."""
        act = (action or "").strip().lower()
        try:
            from productivity.undo import RISKY_ACTIONS, confirmation_gate, undo_journal
        except Exception:
            return cls._system_control_impl(act, value)
        if not confirmed and confirmation_gate.needs_confirmation(act):
            title = ""
            if act == "close_window":
                try:
                    _, title, _ = cls._find_target_window(focus="active")
                except Exception:
                    title = "this window"
            question = RISKY_ACTIONS[act].format(title=title or "this window")
            return False, confirmation_gate.ask(act, question, lambda: cls._system_control_impl(act, value))
        before = undo_journal.before_system_action(act, value)
        ok, msg = cls._system_control_impl(act, value)
        if ok:
            undo_journal.after_system_action(act, value, before)
            cls._log_habit("system_control", {"action": act, **({"value": value} if value else {})})
        return ok, msg

    @staticmethod
    def _log_habit(tool: str, args: Dict[str, Any]):
        try:
            from productivity.routines import routine_store
            routine_store.log_action(tool, args)
        except Exception:
            pass

    @classmethod
    def _system_control_impl(cls, action: str, value: Optional[str] = None) -> Tuple[bool, str]:
        """
        Execute Windows power, display, audio, media, window, screenshot, and theme controls:
        - lock, minimize_all, screenshot, dark_mode, light_mode, brightness
        - volume_up, volume_down, volume_set, mute
        - media_play_pause, media_next, media_prev
        - snap_left, snap_right, maximize_window, minimize_window, close_window
        """
        act = (action or "").strip().lower()

        # Hardware audio & media virtual-key dispatch table
        vk_media_map = {
            "volume_up": (0xAF, 2, "Volume Up", "Turned volume up."),
            "volume_down": (0xAE, 2, "Volume Down", "Turned volume down."),
            "mute": (0xAD, 1, "Toggled Mute", "Toggled audio mute."),
            "media_play_pause": (0xB3, 1, "Play/Pause Media", "Toggled media playback."),
            "media_next": (0xB0, 1, "Next Track", "Skipped to the next track."),
            "media_prev": (0xB1, 1, "Previous Track", "Returned to the previous track."),
        }
        if act in vk_media_map:
            vk_code, taps, toast, reply = vk_media_map[act]
            try:
                cls._tap_vk(vk_code, count=taps)
                cls._notify_action(toast)
                return True, reply
            except Exception as e:
                return False, f"Media control failed: {e}"

        if act == "volume_set":
            m = re.search(r"(\d+)", str(value or ""))
            if not m:
                return False, "Please specify a volume percentage between 0 and 100."
            pct = max(0, min(100, int(m.group(1))))
            try:
                cls._tap_vk(0xAE, count=50)  # Reset baseline cleanly to 0%
                if pct > 0:
                    cls._tap_vk(0xAF, count=max(1, round(pct / 2.0)))
                cls._notify_action(f"Volume {pct}%")
                return True, f"Set volume to {pct} percent."
            except Exception as e:
                return False, f"Could not adjust volume: {e}"

        if act in ("snap_left", "snap_right", "maximize_window", "minimize_window", "close_window"):
            try:
                import time as _time
                target_hwnd, win_title, _ = cls._find_target_window(focus="active")
                if not target_hwnd:
                    return False, "No active application window found."
                u = ctypes.windll.user32
                if act == "maximize_window":
                    u.ShowWindow(target_hwnd, 3)  # SW_MAXIMIZE
                    cls._notify_action("Maximized Window")
                    return True, f"Maximized '{win_title}'."
                if act == "minimize_window":
                    u.ShowWindow(target_hwnd, 6)  # SW_MINIMIZE
                    cls._notify_action("Minimized Window")
                    return True, f"Minimized '{win_title}'."
                if act == "close_window":
                    u.PostMessageW(target_hwnd, 0x0010, 0, 0)  # WM_CLOSE
                    cls._notify_action("Closed Window")
                    return True, f"Closed '{win_title}'."
                # Win+Left / Win+Right snap
                try:
                    u.SetForegroundWindow(target_hwnd)
                    _time.sleep(0.05)
                except Exception:
                    pass
                arrow_vk = 0x25 if act == "snap_left" else 0x27
                u.keybd_event(0x5B, 0, 0, 0)
                u.keybd_event(arrow_vk, 0, 0, 0)
                _time.sleep(0.03)
                u.keybd_event(arrow_vk, 0, 0x0002, 0)
                u.keybd_event(0x5B, 0, 0x0002, 0)
                side = "left" if act == "snap_left" else "right"
                cls._notify_action(f"Snapped {side.title()}")
                return True, f"Snapped '{win_title}' to the {side} side."
            except Exception as e:
                return False, f"Window action failed: {e}"

        if act == "lock":
            try:
                ctypes.windll.user32.LockWorkStation()
                cls._notify_action("Locked PC")
                return True, "Locking your PC."
            except Exception as e:
                return False, f"Could not lock PC: {e}"

        if act in ("minimize_all", "show_desktop"):
            try:
                VK_LWIN = 0x5B
                KEYEVENTF_KEYUP = 0x0002
                u = ctypes.windll.user32
                u.keybd_event(VK_LWIN, 0, 0, 0)
                u.keybd_event(0x4D, 0, 0, 0)  # 'M'
                u.keybd_event(0x4D, 0, KEYEVENTF_KEYUP, 0)
                u.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
                cls._notify_action("Minimized Windows")
                return True, "Minimized all windows."
            except Exception as e:
                return False, f"Could not minimize windows: {e}"

        if act == "screenshot":
            ok, win_title, png_bytes = cls.capture_screen_context(
                focus="full", max_width=1920, quality=95, image_format="PNG", use_printwindow=False
            )
            if not ok or not png_bytes:
                return False, "Could not capture a screenshot."
            try:
                shot_dir = Path.home() / "Pictures" / "Screenshots"
                shot_dir.mkdir(parents=True, exist_ok=True)
                fname = f"AURA_Screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                out_path = shot_dir / fname
                with open(out_path, "wb") as f:
                    f.write(png_bytes)
                cls._notify_action(f"Saved {fname[:18]}")
                return True, f"Saved screenshot to {fname} in Pictures Screenshots."
            except Exception as e:
                return False, f"Could not save screenshot: {e}"

        if act in ("dark_mode", "light_mode"):
            is_light = 1 if act == "light_mode" else 0
            try:
                import winreg
                reg_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
                    winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, is_light)
                    winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, is_light)
                try:
                    HWND_BROADCAST = 0xFFFF
                    WM_SETTINGCHANGE = 0x001A
                    ctypes.windll.user32.SendMessageTimeoutW(
                        HWND_BROADCAST, WM_SETTINGCHANGE, 0, "ImmersiveColorSet", 2, 1000, None
                    )
                except Exception:
                    pass
                mode_lbl = "Light" if is_light else "Dark"
                cls._notify_action(f"{mode_lbl} Mode Enabled")
                return True, f"Switched Windows to {mode_lbl.lower()} mode."
            except Exception as e:
                return False, f"Could not change Windows theme: {e}"

        if act == "brightness":
            m = re.search(r"(\d+)", str(value or ""))
            if not m:
                return False, "Please specify a brightness percentage between 0 and 100."
            pct = max(0, min(100, int(m.group(1))))
            try:
                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {pct})"
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps],
                    capture_output=True, text=True, timeout=6, creationflags=creation_flags
                )
                if proc.returncode == 0:
                    cls._notify_action(f"Brightness {pct}%")
                    return True, f"Set screen brightness to {pct} percent."
                return False, "Monitor brightness control is not supported by this display."
            except Exception as e:
                return False, f"Could not adjust brightness: {e}"

        return False, f"Unknown system action '{action}'."

    @classmethod
    def save_note(
        cls,
        content: str,
        title: Optional[str] = None,
        notes_dir: Optional[Path] = None,
    ) -> Tuple[bool, str]:
        """Save a timestamped Markdown note to Documents\\AURA_Notes."""
        body = (content or "").strip()
        if not body:
            return False, "No note content provided."
        target_dir = Path(notes_dir) if notes_dir else (Path.home() / "Documents" / "AURA_Notes")
        target_dir.mkdir(parents=True, exist_ok=True)
        now = datetime.datetime.now()
        clean_title = (title or body.splitlines()[0][:40] or "Quick Note").strip()
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", clean_title).strip("_")[:36] or "note"
        fname = f"{now.strftime('%Y-%m-%d_%H%M%S')}_{slug}.md"
        note_path = target_dir / fname
        md = f"# {clean_title}\n*{now.strftime('%Y-%m-%d %I:%M %p')}*\n\n{body}\n"
        try:
            note_path.write_text(md, encoding="utf-8")
            cls._notify_action("Saved Note")
            return True, f"Saved note '{fname}' in Documents AURA_Notes."
        except Exception as e:
            return False, f"Could not save note: {e}"

    @classmethod
    def read_clipboard(cls) -> Tuple[bool, str]:
        """Read Windows clipboard contents and notify UI."""
        clip = cls.get_clipboard_text_raw(max_chars=1500)
        if not clip:
            return False, "Your clipboard is currently empty or does not contain text."
        cls._notify_action("Read Clipboard")
        return True, clip

    @classmethod
    def copy_to_clipboard(cls, text: str) -> Tuple[bool, str]:
        """Copy generated or cleaned text directly to the Windows clipboard."""
        clean = str(text or "").strip()
        if not clean:
            return False, "No text provided to copy to the clipboard."
        if cls.set_clipboard_text_raw(clean):
            cls._notify_action("Copied to Clipboard")
            preview = clean[:90] + ("..." if len(clean) > 90 else "")
            return True, f"Copied to your clipboard: {preview}"
        return False, "Could not access the Windows clipboard."

    @classmethod
    def web_search(cls, query: str, max_results: int = 4) -> Tuple[bool, str]:
        """Perform a lightweight HTTPS search via DuckDuckGo Instant API + HTML fallback."""
        q = (query or "").strip()
        if not q:
            return False, "No web search query provided."
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AURA/2.0"}
        snippets: List[str] = []

        # 1. Fast DuckDuckGo Instant Answer JSON API
        try:
            api_url = f"https://api.duckduckgo.com/?q={urllib.parse.quote_plus(q)}&format=json&no_html=1&skip_disambig=1"
            req = urllib.request.Request(api_url, headers=headers)
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            abstract = (data.get("AbstractText") or data.get("Answer") or "").strip()
            heading = (data.get("Heading") or "").strip()
            if abstract:
                prefix = f"{heading}: " if heading else ""
                snippets.append(f"{prefix}{abstract}")
            for topic in (data.get("RelatedTopics") or [])[:max_results]:
                if isinstance(topic, dict) and topic.get("Text"):
                    snippets.append(str(topic["Text"]).strip())
        except Exception as api_err:
            logger.debug("DuckDuckGo JSON API fallback (%s)", api_err)

        # 2. DuckDuckGo HTML fallback for live news/current results
        if len(snippets) < 2:
            try:
                html_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote_plus(q)}"
                req = urllib.request.Request(html_url, headers=headers)
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    body = resp.read().decode("utf-8", errors="replace")
                matches = re.findall(
                    r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
                    body,
                    flags=re.DOTALL | re.IGNORECASE,
                )
                for m in matches[:max_results]:
                    cleaned = html.unescape(re.sub(r"<[^>]+>", " ", m))
                    cleaned = " ".join(cleaned.split()).strip()
                    if cleaned and cleaned not in snippets:
                        snippets.append(cleaned)
            except Exception as html_err:
                logger.debug("DuckDuckGo HTML fallback failed (%s)", html_err)

        if not snippets:
            return False, f"Could not fetch live web results for '{q}' right now."
        cls._notify_action("Searched Web")
        combined = "\n- ".join(snippets[:max_results])
        return True, f"[Web Search Results for '{q}']:\n- {combined}"

    @classmethod
    def get_active_window_title(cls) -> str:
        """Return the active non-AURA desktop window title cleanly."""
        try:
            _, win_title, _ = cls._find_target_window(focus="active")
            return (win_title or "Desktop Screen").strip()
        except Exception:
            return "Desktop Screen"

    @classmethod
    def _find_target_window(cls, focus: str = "active") -> Tuple[Optional[int], str, Optional[Tuple[int, int, int, int]]]:
        """
        Identify the user's target desktop window.
        If AURA itself is in the foreground (because user clicked UI or pressed hotkey),
        automatically walk Z-order to find the topmost visible non-AURA window behind it.
        """
        window_title = "Desktop Screen"
        target_hwnd = None
        bbox = None
        try:
            user32 = ctypes.windll.user32
            dwmapi = getattr(ctypes.windll, "dwmapi", None)

            def _get_title(h: int) -> str:
                length = user32.GetWindowTextLengthW(h)
                if length <= 0:
                    return ""
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(h, buf, length + 1)
                return buf.value.strip()

            def _is_cloaked(h: int) -> bool:
                if dwmapi is None:
                    return False
                try:
                    cloaked = ctypes.c_int(0)
                    res = dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
                    return res == 0 and cloaked.value != 0
                except Exception:
                    return False

            def _is_tool_or_noactivate(h: int) -> bool:
                try:
                    ex_style = user32.GetWindowLongW(h, -20)  # GWL_EXSTYLE
                    if ex_style & 0x00000080:  # WS_EX_TOOLWINDOW
                        return True
                    if ex_style & 0x08000000:  # WS_EX_NOACTIVATE
                        return True
                except Exception:
                    pass
                return False

            def _is_own_process(h: int) -> bool:
                try:
                    pid = ctypes.c_ulong(0)
                    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                    return pid.value == os.getpid()
                except Exception:
                    return False

            def _usable_rect(h: int) -> Optional[Tuple[int, int, int, int]]:
                rect = ctypes.wintypes.RECT()
                if not user32.GetWindowRect(h, ctypes.byref(rect)):
                    return None
                w = rect.right - rect.left
                ht = rect.bottom - rect.top
                if w >= 360 and ht >= 220 and rect.right > 0 and rect.bottom > 0:
                    return (max(0, rect.left), max(0, rect.top), rect.right, rect.bottom)
                return None

            skip_titles = {
                "program manager",
                "windows input experience",
                "microsoft text input application",
                "status",
                "default ime",
                "msctfime ui",
                "nvidia geforce overlay",
                "settings",
                "search",
            }

            fg = user32.GetForegroundWindow()
            fg_title = _get_title(fg) if fg else ""
            if (
                fg
                and fg_title
                and "AURA" not in fg_title
                and fg_title.lower() not in skip_titles
                and not _is_own_process(fg)
                and not _is_tool_or_noactivate(fg)
                and not user32.IsIconic(fg)
            ):
                r = _usable_rect(fg)
                if r:
                    target_hwnd = fg
                    window_title = fg_title
                    bbox = r if focus == "active" else None
                    return target_hwnd, window_title, bbox

            # AURA/overlay is in foreground -> walk Z-order for real non-tool Alt-Tab app behind AURA
            h = user32.GetTopWindow(0)
            steps = 0
            while h and steps < 120:
                steps += 1
                if (
                    user32.IsWindowVisible(h)
                    and not user32.IsIconic(h)
                    and not _is_cloaked(h)
                    and not _is_own_process(h)
                    and not _is_tool_or_noactivate(h)
                ):
                    t = _get_title(h)
                    if t and "AURA" not in t and t.lower() not in skip_titles:
                        r = _usable_rect(h)
                        if r:
                            target_hwnd = h
                            window_title = t
                            bbox = r if focus == "active" else None
                            break
                h = user32.GetWindow(h, 2)  # GW_HWNDNEXT
        except Exception as e:
            logger.debug("Target window lookup note: %s", e)

        return target_hwnd, window_title, bbox

    @staticmethod
    def _capture_hwnd_printwindow(hwnd: int):
        """Render a background window off-screen cleanly via Win32 PrintWindow (no AURA occlusion)."""
        import win32gui
        import win32ui
        from PIL import Image

        rect = ctypes.wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w < 100 or h < 100:
            return None

        hwndDC = win32gui.GetWindowDC(hwnd)
        mfcDC = win32ui.CreateDCFromHandle(hwndDC)
        saveDC = mfcDC.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        try:
            bmp.CreateCompatibleBitmap(mfcDC, w, h)
            saveDC.SelectObject(bmp)
            # PW_RENDERFULLCONTENT = 2 captures GPU/DirectComposition browsers (Edge/Chrome)
            ok = ctypes.windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 2)
            if not ok:
                return None
            bits = bmp.GetBitmapBits(True)
            img = Image.frombuffer("RGB", (w, h), bits, "raw", "BGRX", 0, 1)
            # Guard against blank/black frames on exotic windows
            extrema = img.getextrema()
            if all(lo == hi == 0 for lo, hi in extrema):
                return None
            return img
        finally:
            try:
                win32gui.DeleteObject(bmp.GetHandle())
            except Exception:
                pass
            try:
                saveDC.DeleteDC()
                mfcDC.DeleteDC()
                win32gui.ReleaseDC(hwnd, hwndDC)
            except Exception:
                pass

    @classmethod
    def capture_screen_context(
        cls,
        focus: str = "active",
        max_width: int = 1280,
        quality: int = 75,
        image_format: str = "JPEG",
        use_printwindow: bool = True,
    ) -> Tuple[bool, str, Optional[bytes]]:
        """
        Capture the active/topmost non-AURA window (or full screen fallback) as an image.
        Uses PrintWindow when capturing behind AURA so AURA's own window never blocks text.
        Returns (success, window_title, image_bytes).
        """
        if focus == "full":
            target_hwnd, window_title, bbox = None, "Desktop Screen", None
        else:
            target_hwnd, window_title, bbox = cls._find_target_window(focus=focus)

        try:
            from PIL import ImageGrab, Image

            img = None
            if focus == "active" and use_printwindow and target_hwnd:
                try:
                    img = cls._capture_hwnd_printwindow(target_hwnd)
                except Exception as pw_err:
                    logger.debug("PrintWindow fallback to ImageGrab: %s", pw_err)
                    img = None

            if img is None:
                img = ImageGrab.grab(bbox=bbox, all_screens=False)

            if img.mode != "RGB":
                img = img.convert("RGB")
            if img.width > max_width:
                ratio = max_width / float(img.width)
                img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)

            out = io.BytesIO()
            fmt = (image_format or "JPEG").upper()
            if fmt == "PNG":
                img.save(out, format="PNG")
            else:
                img.save(out, format="JPEG", quality=quality)
            img_bytes = out.getvalue()
            cls._notify_action(f"Captured Screen ({len(img_bytes) // 1024} KB)")
            logger.info("Captured screen frame '%s' (%d bytes, %s).", window_title, len(img_bytes), fmt)
            return True, window_title, img_bytes
        except Exception as e:
            logger.error("Screen capture failed: %s", e)
            return False, window_title, None

    @classmethod
    def _run_winrt_ocr_bytes(cls, img_bytes: bytes, max_chars: int) -> str:
        """Execute Windows.Media.Ocr.OcrEngine headlessly on encoded PNG/JPEG bytes."""
        import base64
        import tempfile
        import time as _time

        temp_png = os.path.join(tempfile.gettempdir(), f"aura_ocr_{os.getpid()}_{_time.time_ns()}.png")
        try:
            from PIL import Image
            if img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
                with open(temp_png, "wb") as f:
                    f.write(img_bytes)
            else:
                img = Image.open(io.BytesIO(img_bytes))
                img.save(temp_png, format="PNG")

            ps_script = f"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
function Await($WinRtTask, $ResultType) {{
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{temp_png}')) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$ocr = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$res = Await ($ocr.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
Write-Output $res.Text
"""
            encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-EncodedCommand", encoded],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdin=subprocess.DEVNULL,
                timeout=18,
                creationflags=creation_flags,
            )
            extracted = "\n".join(line.strip() for line in (proc.stdout or "").splitlines() if line.strip())
            if len(extracted) > max_chars:
                extracted = extracted[:max_chars] + "..."
            return extracted
        finally:
            if os.path.exists(temp_png):
                try:
                    os.remove(temp_png)
                except Exception:
                    pass

    @classmethod
    def ocr_screen_text(cls, focus: str = "active", max_chars: int = 2600) -> Tuple[bool, str, str]:
        """
        100% Offline Screen OCR using built-in Windows 10/11 WinRT Windows.Media.Ocr.OcrEngine.
        Tries clean behind-AURA window capture first, then falls back to ImageGrab/full monitor
        if fewer than 25 chars were extracted (e.g. hardware-accelerated or overlay windows).
        Returns (success, window_title, extracted_text).
        """
        ok, win_title, img_bytes = cls.capture_screen_context(
            focus=focus, max_width=1920, quality=95, image_format="PNG", use_printwindow=True
        )
        if not ok or not img_bytes:
            return False, win_title, ""

        try:
            extracted = cls._run_winrt_ocr_bytes(img_bytes, max_chars=max_chars)

            # Fallback 1: ImageGrab on same window bbox (if PrintWindow returned blank on GPU app)
            if focus == "active" and len(extracted) < 25:
                ok_g, win_title_g, img_g = cls.capture_screen_context(
                    focus="active", max_width=1920, quality=95, image_format="PNG", use_printwindow=False
                )
                if ok_g and img_g and img_g != img_bytes:
                    ext_g = cls._run_winrt_ocr_bytes(img_g, max_chars=max_chars)
                    if len(ext_g) > len(extracted):
                        extracted = ext_g
                        win_title = win_title_g

            # Fallback 2: Full primary desktop capture if active window still yielded < 25 chars
            if focus == "active" and len(extracted) < 25:
                ok_f, _, img_f = cls.capture_screen_context(
                    focus="full", max_width=1920, quality=95, image_format="PNG", use_printwindow=False
                )
                if ok_f and img_f:
                    ext_f = cls._run_winrt_ocr_bytes(img_f, max_chars=max_chars)
                    if len(ext_f) > len(extracted):
                        extracted = ext_f
                        if win_title.lower() in ("status", "desktop screen", ""):
                            win_title = "Desktop Screen"

            if extracted:
                cls._notify_action("Read Screen OCR")
            logger.info("Offline WinRT OCR on '%s' extracted %d chars.", win_title, len(extracted))
            return True, win_title, extracted
        except Exception as e:
            logger.warning("Offline OCR error: %s", e)
            return False, win_title, ""

    @staticmethod
    def _clean_ocr_preview(ocr_txt: str, max_len: int = 240) -> str:
        """Filter repetitive IDE/browser chrome words so fallback OCR previews stay readable."""
        if not ocr_txt:
            return ""
        noise_words = {
            "file", "edit", "selection", "view", "go", "run", "terminal", "help", "explorer",
            "settings", "general", "appearance", "notifications", "models", "browser",
            "projects", "extensions", "problems", "output", "debug", "ports", "comments",
            "outline", "timeline", "conversations", "give", "feedback", "show", "all",
        }
        clean_lines = []
        for raw_ln in ocr_txt.splitlines():
            ln = " ".join(raw_ln.split())
            if not ln or len(ln) <= 2:
                continue
            words = {w.lower().strip(".,:;|/\\") for w in ln.split()}
            if len(words) >= 3 and len(words - noise_words) <= 1:
                continue
            clean_lines.append(ln)
        joined = " · ".join(clean_lines) if clean_lines else " ".join(ocr_txt.split())
        return (joined[:max_len] + "...") if len(joined) > max_len else joined

    # "what's my battery level", "is my battery charging", "battery" -- but not "a battery of tests".
    _BATTERY_QUERY = re.compile(
        r"\b(?:battery\s+(?:level|status|percent(?:age)?|charge|life|left|remaining|health)"
        r"|(?:my|the|laptop|pc|computer)\s+battery|how\s+much\s+battery|is\s+(?:it|my\s+laptop)\s+charging)\b"
        r"|^battery$"
    )
    # Filler people put before a command: "hey aura please", "can you", "I want you to".
    _POLITE_PREFIX = re.compile(
        r"^(?:(?:hey|hi|ok|okay)\s+)?(?:aura\s+)?(?:please\s+)?"
        r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|i\s+(?:want|need)\s+you\s+to\s+)?(?:please\s+)?"
    )
    _COMMAND_START = re.compile(
        r"^(?:open|launch|start|run|lock|take|save|capture|make|switch|turn|enable|disable|set|change|"
        r"increase|decrease|lower|raise|mute|unmute|play|pause|resume|next|previous|skip|snap|"
        r"maximi[sz]e|minimi[sz]e|close|show|hide|go|search|look\s+up|google|find|view|explore|"
        r"write|note|remind|timer|alarm|reminder|wake\s+me|put|use|volume|brightness|screenshot|"
        r"screen\s*(?:shot|capture)|youtube|louder|quieter|dark|light)\b"
    )
    # "show me how to lock my computer" starts with a verb but is still a question.
    _QUESTION_HINT = re.compile(
        r"\b(?:how\s+(?:to|do|does|can|could|would|should)|why|tutorial|explain|meaning\s+of|"
        r"what\s+(?:is|are|does)|should\s+i|is\s+it\s+(?:safe|ok|okay|good|better))\b"
    )

    @classmethod
    def _looks_like_command(cls, clean_punct: str) -> bool:
        """True when the utterance is an instruction to act, not a question or remark."""
        stripped = cls._POLITE_PREFIX.sub("", clean_punct, count=1).strip()
        if not cls._COMMAND_START.match(stripped):
            return False
        # A web search only opens a browser, and its words are the search terms.
        if re.match(r"^(?:search|look\s+up|google|youtube)\b", stripped):
            return True
        return not cls._QUESTION_HINT.search(stripped)

    @classmethod
    def parse_and_execute(cls, text: str) -> Optional[str]:
        """
        Analyze spoken text for agentic desktop intents (with STT error tolerance).
        If an action intent is detected, executes it and returns spoken confirmation.
        Returns None if text is a general knowledge, clipboard-LLM, or conversational query.
        """
        if not text or not text.strip():
            return None

        clean = text.strip().lower()
        clean_punct = re.sub(r"[.,!?;:\"'`]+", " ", clean)
        clean_punct = " ".join(clean_punct.split())

        # 1. Time / Date / Hardware Telemetry
        if any(w in clean_punct for w in ["what time", "current time", "time is it", "time right now", "what is time", "tell me time", "tell me the time"]):
            return cls.get_system_info("time")[1]

        if any(w in clean_punct for w in ["what date", "today's date", "todays date", "what is the date", "what day is", "current date", "what is today"]):
            return cls.get_system_info("date")[1]

        if cls._BATTERY_QUERY.search(clean_punct):
            return cls.get_system_info("battery")[1]

        if any(w in clean_punct for w in ["cpu usage", "ram usage", "memory usage", "processor usage"]):
            return cls.get_system_info("cpu")[1]

        # 2. Pure "read clipboard" command (summarize/explain/fix clipboard routes to LLM)
        if re.search(r"^(?:read|show|what is in|what's in)\s+(?:the\s+|my\s+)?clipboard$", clean_punct):
            ok, content = cls.read_clipboard()
            if not ok:
                return content
            preview = content[:180] + ("..." if len(content) > 180 else "")
            return f"Your clipboard says: {preview}"

        # 3. Direct OCR preview fallback (note: LocalAIEngine routes screen queries to Vision/LLM first)
        if re.search(r"^(?:please\s+)?(?:read|show|scan)\s+(?:the\s+|my\s+)?screen$", clean_punct):
            ok, win_title, ocr_txt = cls.ocr_screen_text()
            if ok and ocr_txt:
                preview = cls._clean_ocr_preview(ocr_txt, max_len=240)
                if preview:
                    return f"On '{win_title}', I see: {preview}"
            return f"Your active window is '{win_title}', but no readable text was detected."

        # User macros fire only on their whole trigger phrase ("focus mode", "run focus mode").
        try:
            from ai.macros import macro_manager
            macro_reply = macro_manager.try_run_macro(text, cls)
            if macro_reply:
                return macro_reply
        except Exception:
            pass

        # Reminders, to-dos, clipboard history, layouts, notes, calendar, rewrite, undo, yes/cancel...
        try:
            from productivity.intents import handle_utterance
            productivity_reply = handle_utterance(text)
            if productivity_reply:
                return productivity_reply
        except Exception as e:
            logger.warning("Productivity command failed: %s", e)

        # Everything below changes something on the PC. Run it only for commands
        # ("lock my pc", "can you open chrome"); questions and remarks ("how do I lock my
        # computer", "is dark mode better") go to the AI, which can still call the same tools.
        if not cls._looks_like_command(clean_punct):
            return None

        # 3.4 Voice Timers & Reminders
        timer_parsed = cls._parse_timer_command(clean_punct)
        if timer_parsed is not None:
            secs, label = timer_parsed
            return cls.schedule_timer(secs, label)[1]

        # 3.5 Power, Theme, Screenshot & Brightness Controls
        if re.search(r"\b(?:lock\s+(?:the\s+|my\s+)?(?:pc|computer|laptop|screen|workstation))\b", clean_punct):
            return cls.system_control("lock")[1]

        if re.search(r"\b(?:minimize\s+all(?:\s+windows)?|show\s+(?:the\s+)?desktop|hide\s+all\s+windows)\b", clean_punct):
            return cls.system_control("minimize_all")[1]

        if re.search(r"\b(?:(?:take|save|capture|do|make)\s+(?:a\s+|my\s+|the\s+)?(?:screenshot|screen\s*shot|screen\s*capture)|screen\s*capture|screenshot)\b", clean_punct):
            return cls.system_control("screenshot")[1]

        if re.search(r"\b(?:dark\s+(?:mode|theme))\b", clean_punct) and any(w in clean_punct for w in ("enable", "turn on", "switch", "use", "set", "go")):
            return cls.system_control("dark_mode")[1]

        if re.search(r"\b(?:light\s+(?:mode|theme))\b", clean_punct) and any(w in clean_punct for w in ("enable", "turn on", "switch", "use", "set", "go")):
            return cls.system_control("light_mode")[1]

        bright_match = re.search(r"\bbrightness\b.*?(\d+)\s*%?", clean_punct)
        if bright_match:
            return cls.system_control("brightness", bright_match.group(1))[1]

        # 3.6 Audio Volume, Media Playback, Window Management, Quick Notes & Macros
        vol_set = re.search(r"\b(?:set|change|turn)\s+(?:the\s+)?volume\b.*?(\d+)\s*%?", clean_punct)
        if vol_set:
            return cls.system_control("volume_set", vol_set.group(1))[1]
        if re.search(r"\b(?:volume\s+up|increase\s+(?:the\s+)?volume|louder)\b", clean_punct):
            return cls.system_control("volume_up")[1]
        if re.search(r"\b(?:volume\s+down|decrease\s+(?:the\s+)?volume|quieter|lower\s+(?:the\s+)?volume)\b", clean_punct):
            return cls.system_control("volume_down")[1]
        if re.search(r"\b(?:mute|unmute)\b(?:\s+(?:the\s+)?(?:audio|sound|volume|speakers))?$", clean_punct):
            return cls.system_control("mute")[1]

        if re.search(r"^(?:play|pause|resume)\s+(?:the\s+)?(?:music|video|media|song|track)$", clean_punct) or clean_punct in ("pause", "resume music"):
            return cls.system_control("media_play_pause")[1]
        if re.search(r"\bnext\s+(?:song|track)\b", clean_punct):
            return cls.system_control("media_next")[1]
        if re.search(r"\bprevious\s+(?:song|track)\b", clean_punct):
            return cls.system_control("media_prev")[1]

        if re.search(r"\bsnap\s+(?:this\s+|the\s+|active\s+)?window\s+(?:to\s+(?:the\s+)?)?left\b", clean_punct):
            return cls.system_control("snap_left")[1]
        if re.search(r"\bsnap\s+(?:this\s+|the\s+|active\s+)?window\s+(?:to\s+(?:the\s+)?)?right\b", clean_punct):
            return cls.system_control("snap_right")[1]
        if re.search(r"\bmaximize\s+(?:this\s+|the\s+|active\s+)?window\b", clean_punct):
            return cls.system_control("maximize_window")[1]
        if re.search(r"\bminimize\s+(?:this\s+|the\s+|active\s+)?window\b", clean_punct):
            return cls.system_control("minimize_window")[1]
        if re.search(r"\bclose\s+(?:this\s+|the\s+|active\s+)?window\b", clean_punct):
            return cls.system_control("close_window")[1]

        note_match = re.match(r"^(?:take|save|write|make)\s+(?:a\s+)?note(?:\s+(?:that|saying|about))?[:\s]+(.+)$", text.strip(), re.IGNORECASE)
        if note_match:
            return cls.save_note(note_match.group(1))[1]

        # 4. Folder Opening (handles STT homophones like "open downward folder" -> Downloads)
        folder_cmd = re.search(
            r"\b(?:open|show|explore|go to|launch)\s+(?:the\s+|my\s+)?([a-z\s]+?)\s*(?:folder|directory)\b",
            clean_punct
        )
        if folder_cmd:
            resolved = cls._resolve_folder_key(folder_cmd.group(1))
            if resolved:
                return cls.open_folder(resolved)[1]

        direct_folder = re.search(
            r"\b(?:open|show|explore)\s+(?:the\s+|my\s+)?(downloads?|documents?|desktop|pictures?|videos?|music)\b",
            clean_punct
        )
        if direct_folder:
            return cls.open_folder(direct_folder.group(1))[1]

        # 5. Desktop Applications (before file search, so "open file explorer" launches Explorer,
        # and before the generic "google" web search, so "open Google Chrome" never searches Google)
        app_match = re.search(
            r"\b(?:open|launch|start)\s+(?:the\s+|my\s+)?(microsoft\s+edge|msedge|edge|google\s+chrome|chrome|vs\s*code|vscode|visual\s+studio\s+code|spotify|discord|browser|notepad|calculator|calc|task\s+manager|file\s+explorer|file\s+manager|explorer|terminal|powershell|cmd|settings)\b"
            r"(?!\s+(?:file|files|pdf|doc|docx|document|folder))",
            clean_punct
        )
        if app_match:
            app_name = app_match.group(1)
            if re.fullmatch(r"file\s+manager", app_name):
                app_name = "file explorer"
            return cls.open_application(app_name)[1]

        # 6. Search and Open File (e.g. "open result pdf from file" or "open my resume on desktop")
        if re.search(r"\b(open|find|view|launch|show)\b", clean_punct) and (
            re.search(r"\b(pdf|file|files|document|doc|docx|xlsx|sheet|txt|csv)\b", clean_punct)
            or re.search(r"\b(?:on|in|from)\s+(?:the\s+|my\s+)?(?:desktop|downloads?|documents?)\b", clean_punct)
        ):
            ext = ".pdf" if "pdf" in clean_punct else None
            return cls.search_and_open_file(query=clean_punct, extension=ext)[1]

        # 7. Web & YouTube Actions
        if "youtube" in clean_punct or "you tube" in clean_punct:
            return cls.open_url_or_search(clean_punct, site="youtube")[1]

        if re.search(r"\b(?:search|look up)\b", clean_punct) or re.search(r"\bgoogle\b(?!\s+(?:chrome|drive|docs|sheets|maps))", clean_punct):
            if not any(w in clean_punct for w in ["plus", "minus", "times", "percent", "square root"]):
                return cls.open_url_or_search(clean_punct)[1]

        return None

    @classmethod
    def execute_tool_call(cls, tool_name: str, args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Unified dispatcher for Gemini Live function calling."""
        params = args or {}
        try:
            if tool_name == "open_folder":
                ok, msg = cls.open_folder(str(params.get("folder_name", "downloads")))
                return {"success": ok, "message": msg}
            elif tool_name == "search_and_open_file":
                ok, msg = cls.search_and_open_file(
                    query=str(params.get("query", "")),
                    extension=params.get("extension")
                )
                return {"success": ok, "message": msg}
            elif tool_name == "open_application":
                ok, msg = cls.open_application(str(params.get("app_name", "edge")))
                return {"success": ok, "message": msg}
            elif tool_name == "open_url_or_search":
                ok, msg = cls.open_url_or_search(
                    query=str(params.get("query", "")),
                    site=params.get("site")
                )
                return {"success": ok, "message": msg}
            elif tool_name == "get_system_info":
                ok, msg = cls.get_system_info(str(params.get("metric", "time")))
                return {"success": ok, "message": msg}
            elif tool_name == "read_clipboard":
                ok, content = cls.read_clipboard()
                return {"success": ok, "clipboard_text": content if ok else "", "message": content if not ok else "Clipboard read successfully."}
            elif tool_name == "capture_screen_for_vision":
                focus = str(params.get("focus", "active"))
                ok, win_title, jpeg_bytes = cls.capture_screen_context(focus=focus)
                ocr_fallback = ""
                if ok and jpeg_bytes:
                    try:
                        ocr_fallback = cls._run_winrt_ocr_bytes(jpeg_bytes, max_chars=2200)
                    except Exception:
                        ocr_fallback = ""
                return {
                    "success": ok,
                    "window_title": win_title,
                    "ocr_text": ocr_fallback,
                    "message": (
                        f"Captured live screen for window '{win_title}'. Use the attached visual image frame and ocr_text to answer."
                        if ok else "Failed to capture screen."
                    ),
                    "_image_bytes": jpeg_bytes,
                }
            elif tool_name == "set_timer":
                secs = float(params.get("duration_seconds", 60))
                label = str(params.get("label", "AURA Reminder"))
                ok, msg = cls.schedule_timer(secs, label)
                return {"success": ok, "message": msg}
            elif tool_name == "read_selection":
                sel = cls.capture_selected_text()
                return {
                    "success": bool(sel),
                    "selected_text": sel,
                    "message": "Captured highlighted selection." if sel else "Nothing is selected in the window behind AURA; ask the user to highlight the text first.",
                }
            elif tool_name == "system_control":
                act = str(params.get("action", ""))
                val = params.get("value")
                ok, msg = cls.system_control(act, val)
                if not ok and "Say yes" in msg:
                    msg += " (Ask the user; after a clear yes, call confirm_pending_action.)"
                return {"success": ok, "message": msg}
            elif tool_name == "read_document":
                ok, content = cls.read_document(
                    query_or_path=str(params.get("query_or_path", params.get("query", ""))),
                    extension=params.get("extension"),
                )
                return {"success": ok, "document_text": content if ok else "", "message": content}
            elif tool_name == "copy_to_clipboard":
                ok, msg = cls.copy_to_clipboard(str(params.get("text", "")))
                return {"success": ok, "message": msg}
            elif tool_name == "web_search":
                ok, content = cls.web_search(str(params.get("query", "")))
                return {"success": ok, "results": content if ok else "", "message": content}
            elif tool_name == "replace_selection":
                ok = cls.replace_selection_with_text(str(params.get("text", "")))
                return {"success": ok, "message": "Replaced highlighted selection." if ok else "Failed to replace selection."}
            elif tool_name == "save_note":
                ok, msg = cls.save_note(content=str(params.get("content", "")), title=params.get("title"))
                return {"success": ok, "message": msg}
            elif tool_name == "run_macro":
                from ai.macros import macro_manager
                ok, msg = macro_manager.run_macro_by_name(str(params.get("name", "")), cls)
                return {"success": ok, "message": msg}
            else:
                from productivity.intents import execute_tool
                result = execute_tool(tool_name, params)
                if result is not None:
                    return result
                return {"success": False, "message": f"Unknown tool: {tool_name}"}
        except Exception as e:
            logger.error("Tool execution error (%s): %s", tool_name, e)
            return {"success": False, "message": str(e)}

    @staticmethod
    def get_gemini_tool_declarations():
        """Build Google GenAI Tool declarations for Cloud Gemini Live mode."""
        from google.genai import types

        return types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="open_folder",
                    description="Open a Windows user folder in File Explorer (downloads, documents, desktop, pictures, music, videos).",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "folder_name": types.Schema(
                                type="STRING",
                                description="Name of the folder to open, e.g. 'downloads', 'documents', 'desktop'."
                            )
                        },
                        required=["folder_name"]
                    )
                ),
                types.FunctionDeclaration(
                    name="search_and_open_file",
                    description="Search Windows Downloads, Documents, and Desktop folders for a file by keyword or extension (such as a PDF like 'result') and open it.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "query": types.Schema(
                                type="STRING",
                                description="Filename keyword(s) to look for, e.g. 'result', 'resume', 'invoice'."
                            ),
                            "extension": types.Schema(
                                type="STRING",
                                description="Optional file extension filter like '.pdf', '.docx', '.txt'."
                            )
                        },
                        required=["query"]
                    )
                ),
                types.FunctionDeclaration(
                    name="open_application",
                    description="Launch a Windows desktop application such as Microsoft Edge, Chrome, Notepad, Calculator, Task Manager, File Explorer, or PowerShell.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "app_name": types.Schema(
                                type="STRING",
                                description="Name of the application, e.g. 'edge', 'chrome', 'notepad', 'calculator'."
                            )
                        },
                        required=["app_name"]
                    )
                ),
                types.FunctionDeclaration(
                    name="open_url_or_search",
                    description="Open a website like YouTube or perform a YouTube or Google search in the user's browser.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "query": types.Schema(
                                type="STRING",
                                description="Search query, URL, or website name (e.g. 'youtube' or 'python tutorial')."
                            ),
                            "site": types.Schema(
                                type="STRING",
                                description="Optional target site such as 'youtube' or 'google'."
                            )
                        },
                        required=["query"]
                    )
                ),
                types.FunctionDeclaration(
                    name="get_system_info",
                    description="Get local Windows PC information such as current clock time, date, battery level, or CPU/RAM usage.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "metric": types.Schema(
                                type="STRING",
                                description="One of 'time', 'date', 'battery', 'cpu'."
                            )
                        },
                        required=["metric"]
                    )
                ),
                types.FunctionDeclaration(
                    name="read_clipboard",
                    description="Read the text currently copied to the user's Windows clipboard so you can summarize, explain, translate, or fix copied errors/code.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={},
                    )
                ),
                types.FunctionDeclaration(
                    name="capture_screen_for_vision",
                    description="Take a screenshot of the user's active Windows application window or full screen so you can see and explain what is on their screen.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "focus": types.Schema(
                                type="STRING",
                                description="Either 'active' (foreground window) or 'full' (entire monitor)."
                            )
                        },
                    )
                ),
                types.FunctionDeclaration(
                    name="set_timer",
                    description="Schedule a desktop countdown timer or reminder notification that chimes and alerts the user after duration_seconds.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "duration_seconds": types.Schema(
                                type="NUMBER",
                                description="Number of seconds until the timer/reminder fires (e.g. 300 for 5 minutes)."
                            ),
                            "label": types.Schema(
                                type="STRING",
                                description="Short description of the reminder, e.g. 'check build'."
                            )
                        },
                        required=["duration_seconds"]
                    )
                ),
                types.FunctionDeclaration(
                    name="read_selection",
                    description="Copy and read the currently highlighted text from the user's active application window so you can explain, fix, rewrite, or translate it.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={},
                    )
                ),
                types.FunctionDeclaration(
                    name="system_control",
                    description="Control Windows power, theme, brightness, audio volume, media playback, screenshots, and window layout.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "action": types.Schema(
                                type="STRING",
                                description="One of 'lock', 'minimize_all', 'screenshot', 'dark_mode', 'light_mode', 'brightness', 'volume_up', 'volume_down', 'volume_set', 'mute', 'media_play_pause', 'media_next', 'media_prev', 'snap_left', 'snap_right', 'maximize_window', 'minimize_window', 'close_window'."
                            ),
                            "value": types.Schema(
                                type="STRING",
                                description="Optional numeric percentage for brightness or volume_set (0-100)."
                            )
                        },
                        required=["action"]
                    )
                ),
                types.FunctionDeclaration(
                    name="read_document",
                    description="Find and read text from a PDF, DOCX, TXT, MD, CSV, JSON, or LOG file in Downloads, Documents, or Desktop.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "query_or_path": types.Schema(
                                type="STRING",
                                description="Filename keyword (e.g. 'resume', 'invoice pdf') or full path."
                            ),
                            "extension": types.Schema(
                                type="STRING",
                                description="Optional extension filter like '.pdf', '.docx', '.txt'."
                            )
                        },
                        required=["query_or_path"]
                    )
                ),
                types.FunctionDeclaration(
                    name="copy_to_clipboard",
                    description="Copy text (a summary, fix, rewritten draft, or extracted text) directly to the Windows clipboard.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "text": types.Schema(
                                type="STRING",
                                description="Text to place on the clipboard."
                            )
                        },
                        required=["text"]
                    )
                ),
                types.FunctionDeclaration(
                    name="replace_selection",
                    description="Replace the currently highlighted text in the active app by pasting improved/rewritten text.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "text": types.Schema(
                                type="STRING",
                                description="Final corrected or rewritten text to paste in place of the selection."
                            )
                        },
                        required=["text"]
                    )
                ),
                types.FunctionDeclaration(
                    name="save_note",
                    description="Save a timestamped Markdown quick note in Documents\\AURA_Notes.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "content": types.Schema(type="STRING", description="Body text of the note."),
                            "title": types.Schema(type="STRING", description="Optional short note title."),
                        },
                        required=["content"]
                    )
                ),
                types.FunctionDeclaration(
                    name="run_macro",
                    description="Execute a saved multi-step AURA workflow macro (such as 'work mode', 'focus mode', or 'end work').",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "name": types.Schema(type="STRING", description="Macro name or trigger phrase.")
                        },
                        required=["name"]
                    )
                ),
                types.FunctionDeclaration(
                    name="web_search",
                    description="Search the live web for factual snippets, weather, documentation, or current information.",
                    parameters=types.Schema(
                        type="OBJECT",
                        properties={
                            "query": types.Schema(
                                type="STRING",
                                description="Concise web search query."
                            )
                        },
                        required=["query"]
                    )
                ),
            ] + _productivity_gemini_declarations()
        )

    @staticmethod
    def get_openai_tool_schemas(
        include_web: bool = False,
        tool_names: Optional[Collection[str]] = None,
    ) -> List[Dict[str, Any]]:
        """OpenAI/Qwen2.5 JSON tool declarations (full or intent-trimmed subset) for offline function calling."""
        schemas: List[Dict[str, Any]] = [
            {
                "type": "function",
                "function": {
                    "name": "open_folder",
                    "description": "Open a Windows folder (downloads, documents, desktop, pictures, music, videos).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "folder_name": {"type": "string", "description": "Folder name: downloads, documents, desktop, pictures, music, or videos."}
                        },
                        "required": ["folder_name"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_and_open_file",
                    "description": "Find and open a local file in Downloads, Documents, or Desktop by keyword or extension.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Filename keyword(s) e.g. 'result', 'resume'."},
                            "extension": {"type": "string", "description": "Optional extension e.g. '.pdf', '.docx'."},
                        },
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "open_application",
                    "description": "Launch a desktop app (edge, chrome, vscode, notepad, calculator, task manager, explorer, powershell, settings).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "app_name": {"type": "string", "description": "Application name e.g. 'chrome', 'edge', 'notepad'."}
                        },
                        "required": ["app_name"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "open_url_or_search",
                    "description": "Open YouTube or search Google/YouTube in browser.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search query or site name."},
                            "site": {"type": "string", "description": "Optional site: 'youtube' or 'google'."},
                        },
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_system_info",
                    "description": "Get live PC time, date, battery, or CPU/RAM telemetry.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "metric": {"type": "string", "description": "One of 'time', 'date', 'battery', 'cpu'."}
                        },
                        "required": ["metric"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "read_clipboard",
                    "description": "Read text currently on the Windows clipboard.",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "read_selection",
                    "description": "Copy and read currently highlighted text from the active app.",
                    "parameters": {"type": "object", "properties": {}},
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "capture_screen_for_vision",
                    "description": "Capture screenshot of the active app window or full monitor to inspect what is visible on screen.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "focus": {"type": "string", "description": "'active' or 'full'."}
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "set_timer",
                    "description": "Set a countdown timer or reminder notification.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "duration_seconds": {"type": "number", "description": "Seconds until alarm fires."},
                            "label": {"type": "string", "description": "Reminder label."},
                        },
                        "required": ["duration_seconds"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "system_control",
                    "description": "Control PC lock, minimize_all, screenshot PNG, theme, brightness, audio volume, media playback, or active window layout.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "description": "Action: lock, minimize_all, screenshot, dark_mode, light_mode, brightness, volume_up, volume_down, volume_set, mute, media_play_pause, media_next, media_prev, snap_left, snap_right, maximize_window, minimize_window, close_window.",
                            },
                            "value": {"type": "string", "description": "Optional percentage for brightness or volume_set e.g. '70'."},
                        },
                        "required": ["action"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "read_document",
                    "description": "Search Downloads/Documents/Desktop or open a path to extract and read text from PDF, DOCX, TXT, MD, CSV, or LOG files.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query_or_path": {"type": "string", "description": "Filename keyword e.g. 'resume pdf' or file path."},
                            "extension": {"type": "string", "description": "Optional file extension e.g. '.pdf'."},
                        },
                        "required": ["query_or_path"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "copy_to_clipboard",
                    "description": "Copy generated text, summaries, or extracted values directly to the user's Windows clipboard.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": "Text to copy to clipboard."}
                        },
                        "required": ["text"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "replace_selection",
                    "description": "Replace highlighted text in the active app with improved, fixed, or rewritten text.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": "Replacement text to paste."}
                        },
                        "required": ["text"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "save_note",
                    "description": "Save a timestamped Markdown note to Documents\\AURA_Notes.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "content": {"type": "string", "description": "Note body."},
                            "title": {"type": "string", "description": "Optional note title."},
                        },
                        "required": ["content"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "run_macro",
                    "description": "Run a custom multi-step automation macro such as 'work mode', 'focus mode', or 'end work'.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "Macro name."}
                        },
                        "required": ["name"],
                    },
                },
            },
        ]
        if include_web:
            schemas.append({
                "type": "function",
                "function": {
                    "name": "web_search",
                    "description": "Fetch live web search snippets for current facts, documentation, or news.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search query."}
                        },
                        "required": ["query"],
                    },
                },
            })
        try:
            from productivity.intents import openai_schemas
            schemas.extend(openai_schemas())
        except Exception:
            pass
        if tool_names is not None:
            allowed = set(tool_names)
            return [s for s in schemas if (s.get("function") or {}).get("name") in allowed]
        return schemas


def _productivity_gemini_declarations():
    try:
        from productivity.intents import gemini_declarations
        return gemini_declarations()
    except Exception as e:
        logger.warning("Productivity tools unavailable for Gemini: %s", e)
        return []


action_dispatcher = SystemActionDispatcher()
