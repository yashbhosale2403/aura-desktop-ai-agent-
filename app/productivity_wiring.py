"""Connects the productivity features to the running app.

- `QtBridge` is the hub's UI: the hub may call it from any thread, and every call becomes a Qt
  signal handled on the main thread.
- `ProductivityWiring` owns the hub and handles what reaches it from outside: the voice-typing,
  rewrite and "explain this" hotkeys, Spotlight commands, dashboard buttons, the tray menu,
  reminders and confirmations, the clipboard, the daily digest and low-power mode.

Nothing here starts a thread, timer or hook until `start()`, so the app can be built in tests.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Callable, Dict, Optional

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from settings.settings_manager import settings_manager

logger = logging.getLogger("AURA.Productivity.Wiring")

PAGE_COMMANDS = ("tasks", "routines", "notes", "memory", "workspace", "conversations", "home", "settings",
                 "search", "clipboard", "layouts")


class QtBridge(QObject):
    """The hub's NullUI interface, turned into signals (safe from any thread)."""

    notify_signal = Signal(str, str, str)
    page_signal = Signal(str)
    region_signal = Signal(str)
    rewrite_menu_signal = Signal()
    dictation_signal = Signal(str, str)
    reminder_signal = Signal(object)
    confirm_signal = Signal(str)
    answer_signal = Signal(str, str, str)
    speak_signal = Signal(str)
    meeting_signal = Signal(str, str)

    def notify(self, title: str, message: str, kind: str = "info"):
        self.notify_signal.emit(title or "AURA", message or "", kind or "info")

    def show_page(self, name: str):
        self.page_signal.emit(name or "home")

    def request_region(self, prompt: str = ""):
        self.region_signal.emit(prompt or "")

    def show_rewrite_menu(self):
        self.rewrite_menu_signal.emit()

    def dictation_state(self, state: str, message: str):
        self.dictation_signal.emit(state or "", message or "")

    def reminder_due(self, item: Dict):
        self.reminder_signal.emit(dict(item or {}))

    def confirm_prompt(self, question: str):
        self.confirm_signal.emit(question or "")

    def show_answer(self, question: str, answer: str, source: str = ""):
        self.answer_signal.emit(question or "", answer or "", source or "")

    def speak(self, text: str):
        self.speak_signal.emit(text or "")

    def meeting_state(self, state: str, message: str):
        self.meeting_signal.emit(state or "", message or "")


class _Worker(QObject):
    """Runs a function off the main thread and hands the result back on it."""

    done = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.done.connect(self._deliver)

    def run(self, fn: Callable, callback: Optional[Callable] = None, name: str = "AURA_Productivity"):
        def _go():
            try:
                result = fn()
            except Exception as e:  # report, never crash the app
                logger.warning("%s failed: %s", name, e)
                result = e
            if callback is not None:
                self.done.emit(callback, result)
        threading.Thread(target=_go, daemon=True, name=name).start()

    @Slot(object, object)
    def _deliver(self, callback, result):
        try:
            callback(result)
        except Exception as e:
            logger.warning("Productivity callback failed: %s", e)


class ProductivityWiring(QObject):
    # Hotkeys arrive on the keyboard hook's thread; these move them to the main thread.
    _dictation_down = Signal()
    _dictation_up = Signal()
    _rewrite_hotkey = Signal()
    _region_hotkey = Signal()

    TICK_MS = 60_000

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.bridge = QtBridge()
        self.worker = _Worker()
        self._started = False
        self._rewrite_menu = None
        self._region_overlay = None
        self._region_hid_window = False
        self._indicator_was_visible = False
        self._last_active = time.monotonic()
        self._low_power: Optional[bool] = None
        self._tick_count = 0
        self._last_digest_day = ""
        self._busy = False

        from productivity.brain import Brain
        from productivity.hub import ProductivityHub, set_hub
        self.hub = ProductivityHub(Brain(credential_manager=getattr(app, "cred_manager", None)), ui=self.bridge,
                                   microphone=getattr(app, "microphone", None), controller=getattr(app, "controller", None))
        set_hub(self.hub)
        self.hub.dictation = self._make_dictation()

        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(self.TICK_MS)
        self.tick_timer.timeout.connect(self._tick)
        self._wire()

    # ------------------------------------------------------------------ set-up
    def _make_dictation(self):
        try:
            from ai.system_actions import SystemActionDispatcher as D
            from controllers.push_to_talk import AssistantState
            from productivity.dictation import DictationSession
            from productivity.undo import undo_paste
        except Exception as e:
            logger.debug("Voice typing unavailable: %s", e)
            return None
        mic = getattr(self.app, "microphone", None)
        if mic is None:
            return None
        controller = getattr(self.app, "controller", None)
        return DictationSession(
            microphone=mic,
            transcribe=lambda pcm: self.hub.brain.transcribe(pcm).text,
            paste=lambda text, hwnd: D.replace_selection_with_text(text, hwnd=hwnd),
            target_window=lambda: D._find_target_window()[0],
            undo=lambda hwnd: undo_paste(hwnd, "the dictation"),
            on_state=self.bridge.dictation_state,
            busy=lambda: controller is not None and getattr(controller, "current_state", None) not in (
                None, AssistantState.IDLE, AssistantState.ERROR),
        )

    def _wire(self):
        b, app = self.bridge, self.app
        mw = app.main_window
        b.notify_signal.connect(self._on_notify)
        b.page_signal.connect(self.show_page)
        b.region_signal.connect(self.start_region)
        b.rewrite_menu_signal.connect(self.start_rewrite)
        b.dictation_signal.connect(self._on_dictation_state)
        b.reminder_signal.connect(self._on_reminder_due)
        b.confirm_signal.connect(self._on_confirm_prompt)
        b.answer_signal.connect(self.show_answer)
        b.speak_signal.connect(self._speak)
        b.meeting_signal.connect(mw.set_meeting_state)
        # The hub only reports a new question; a "yes"/"cancel" said aloud must hide the banner too
        self.hub.gate.add_listener(lambda p: b.confirm_signal.emit(p.question if p else ""))

        self._dictation_down.connect(self._on_dictation_down)
        self._dictation_up.connect(self._on_dictation_up)
        self._rewrite_hotkey.connect(self.start_rewrite)
        self._region_hotkey.connect(lambda: self.start_region(""))
        sm = getattr(app, "shortcut_manager", None)
        if sm is not None:
            sm.on_dictation_down = self._dictation_down.emit
            sm.on_dictation_up = self._dictation_up.emit
            sm.on_rewrite = self._rewrite_hotkey.emit
            sm.on_region = self._region_hotkey.emit

        mw.productivity_command.connect(self.run_command)
        spot = getattr(app, "spotlight_overlay", None)
        if spot is not None and hasattr(spot, "command_chosen"):
            spot.set_command_provider(self.palette_extras)
            spot.command_chosen.connect(self.run_palette_command)
        tray = getattr(app, "tray_manager", None)
        if tray is not None and hasattr(tray, "command_requested"):
            tray.command_requested.connect(self.run_palette_command)
        app.state_signal.connect(self._note_activity)

        try:
            clip = app.qapp.clipboard()
            clip.dataChanged.connect(self._on_clipboard_changed)
        except Exception as e:
            logger.debug("Clipboard history not connected: %s", e)

    def start(self):
        if self._started:
            return
        self._started = True
        self.hub.start()
        self.tick_timer.start()
        QTimer.singleShot(3000, self._tick)

    def shutdown(self):
        self.tick_timer.stop()
        if self.hub.dictation is not None and self.hub.dictation.active:
            try:
                self.hub.dictation.cancel()
            except Exception:
                pass
        if self._started:
            self.hub.shutdown()
        self._started = False

    # ------------------------------------------------------------------ helpers
    def _window_visible(self) -> bool:
        mw = self.app.main_window
        return bool(mw.isVisible() and not mw.isMinimized())

    @Slot(str, str, str)
    def _on_notify(self, title: str, message: str, kind: str):
        if not message:
            return
        if self._window_visible():
            self.app.main_window.show_page_toast(message, 5000 if kind in ("success", "error") else 3200)
        elif kind != "progress":
            from PySide6.QtWidgets import QSystemTrayIcon
            icon = QSystemTrayIcon.Warning if kind == "error" else QSystemTrayIcon.Information
            self.app.tray_manager.show_message(title, message, icon, 5000)

    def toast(self, message: str):
        """A short result: on the dashboard if it's open, else a tray balloon."""
        if message:
            self._on_notify("AURA", message, "info")

    @Slot(str)
    def show_page(self, name: str):
        name = (name or "home").strip().lower()
        if name == "settings":
            self.app.show_settings()
            return
        self.app.show_main_window()
        self.app.main_window.show_page(name)

    @Slot(str, str, str)
    def show_answer(self, question: str, answer: str, source: str = ""):
        mw = self.app.main_window
        if not self._window_visible():
            spot = getattr(self.app, "spotlight_overlay", None)
            if not (spot is not None and spot.isVisible()):
                self.app.show_main_window()
        mw.show_page("home")
        mw.set_question_text(question)
        mw.set_answer_text(answer)
        if source:
            mw.set_answer_source(source, "")
        spot = getattr(self.app, "spotlight_overlay", None)
        if spot is not None and spot.isVisible():
            spot.set_final_answer(answer)
        try:
            self.app.history_manager.add_entry(question=question, answer=answer)
        except Exception:
            pass

    def _note_activity(self, state: str, _msg: str = ""):
        if state != "IDLE":
            self._last_active = time.monotonic()

    # ------------------------------------------------------------------ voice typing
    @Slot()
    def _on_dictation_down(self):
        d = self.hub.dictation
        if d is None:
            self.toast("Voice typing isn't available on this PC.")
            return
        d.key_down()

    @Slot()
    def _on_dictation_up(self):
        if self.hub.dictation is not None:
            self.hub.dictation.key_up()

    @Slot(str, str)
    def _on_dictation_state(self, state: str, message: str):
        """Voice typing usually happens with AURA hidden, so the floating pill shows its state."""
        self._last_active = time.monotonic()
        ind = getattr(self.app, "floating_indicator", None)
        if ind is not None:
            if state == "listening":
                self._indicator_was_visible = ind.isVisible()
                ind.set_state("LISTENING", "Voice typing")
                ind.show()
            elif state == "processing":
                ind.set_state("PROCESSING", "Typing...")
            else:
                ind.set_state("ERROR" if state == "error" else "IDLE", "Typed" if state == "done" else "")
                if not self._indicator_was_visible:
                    QTimer.singleShot(1600 if state == "error" else 900, self._hide_indicator_after_dictation)
        if self._window_visible():
            self.app.main_window.show_dictation_state(state, message if state != "done" else "Typed it ✓")
        elif state == "error" and message:
            self.app.tray_manager.show_message("Voice typing", message)

    def _hide_indicator_after_dictation(self):
        d = self.hub.dictation
        ind = getattr(self.app, "floating_indicator", None)
        if ind is not None and not (d is not None and d.active) and not settings_manager.get("ui.show_floating_indicator", False):
            ind.hide()

    # ------------------------------------------------------------------ rewrite selected text
    @Slot()
    def start_rewrite(self, mode: str = ""):
        """Copy the selected text (off the main thread), then show the rewrite menu at the pointer."""
        from ai.system_actions import SystemActionDispatcher as D

        def _done(sel):
            if isinstance(sel, Exception) or not (sel or {}).get("text", "").strip():
                self.toast("Highlight some text first, then press Ctrl+Alt+R.")
                return
            if mode:
                self._rewrite_with(mode, "English", sel)
                return
            from ui.rewrite_menu import RewriteMenu
            menu = RewriteMenu(preview=sel["text"][:140])
            menu.mode_chosen.connect(lambda m, lang: self._rewrite_with(m, lang, sel))
            self._rewrite_menu = menu  # keep it alive while open
            menu.popup_at_cursor()
        self.worker.run(lambda: D.capture_selection(), _done, "AURA_CaptureSelection")

    def _rewrite_with(self, mode: str, language: str, selection: Dict):
        self.worker.run(lambda: self.hub.rewrite_selection(mode, language or "English", selection=selection),
                        lambda res: self._after_rewrite(res), "AURA_Rewrite")

    def _after_rewrite(self, res):
        if isinstance(res, Exception):
            self.toast("I couldn't rewrite that just now.")
            return
        ok, msg = res
        if not ok:
            self.toast(msg)
        elif "undo" in msg:  # replaced in place: say so and offer Undo
            self.toast(msg.split(" Say ")[0])
            if self._window_visible():
                self.app.main_window.offer_undo("the rewrite")
        # otherwise (reply / explain) the hub already showed the answer

    # ------------------------------------------------------------------ explain an area / a window
    @Slot(str)
    def start_region(self, prompt: str = ""):
        """Freeze the screen and let the user drag over an area (or click a window) to explain it."""
        if self._region_overlay is not None:
            return
        mw = self.app.main_window
        self._region_hid_window = self._window_visible() and mw.isActiveWindow()
        spot = getattr(self.app, "spotlight_overlay", None)
        if spot is not None and spot.isVisible():
            spot.hide()
        if self._region_hid_window:
            mw.hide()
            QTimer.singleShot(260, lambda: self._open_region_overlay(prompt))  # let the window fade first
        else:
            self._open_region_overlay(prompt)

    def _open_region_overlay(self, prompt: str):
        from PySide6.QtGui import QCursor, QGuiApplication
        from ui.region_capture import RegionCaptureOverlay
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        try:
            overlay = RegionCaptureOverlay(screen=screen, frozen=screen.grabWindow(0), prompt="")
        except Exception as e:
            logger.warning("Screen capture failed: %s", e)
            self._region_closed()
            self.toast("I couldn't capture the screen.")
            return
        self._region_overlay = overlay
        overlay.captured.connect(lambda data, kind: self._on_region_captured(data, kind, prompt))
        overlay.cancelled.connect(self._region_closed)
        overlay.start()

    def _region_closed(self):
        self._region_overlay = None
        if self._region_hid_window:
            self._region_hid_window = False
            self.app.show_main_window()

    def _on_region_captured(self, data: bytes, kind: str, prompt: str):
        self._region_overlay = None
        self._region_hid_window = False
        mw = self.app.main_window
        self.app.show_main_window()
        mw.show_page("home")
        question = prompt.strip() or ("Explain this window" if kind == "window" else "Explain this area")
        mw.set_question_text(question)
        mw.show_task_progress(30, "Reading the picture...", False)

        def _work():
            from ai.system_actions import SystemActionDispatcher as D
            try:
                ocr = D._run_winrt_ocr_bytes(data, 3000) or ""
            except Exception:
                ocr = ""
            return self.hub.explain_image(data, ocr, prompt)

        def _done(res):
            mw.hide_task_progress()
            if isinstance(res, Exception):
                mw.set_answer_text("I couldn't read that area.")
                return
            ok, text, source = res
            self.show_answer(question, text, source)
        self.worker.run(_work, _done, "AURA_ExplainArea")

    # ------------------------------------------------------------------ reminders & confirmations
    @Slot(object)
    def _on_reminder_due(self, item: Dict):
        text = item.get("text", "Reminder")
        try:
            self.app.main_window.show_reminder(item)
        except Exception:
            pass
        try:
            self.app.tray_manager.show_message("AURA Reminder", text, essential=True, timeout_ms=8000)
        except Exception:
            pass
        chime = getattr(self.app, "chime_player", None)
        if chime is not None:
            try:
                chime.play_answer_ready()
            except Exception:
                pass

    @Slot(str)
    def _on_confirm_prompt(self, question: str):
        mw = self.app.main_window
        if not question:
            mw.hide_confirm_prompt()
            return
        mw.show_confirm_prompt(question)
        if not self._window_visible():
            self.app.tray_manager.show_message("AURA needs a yes", f"{question} Say “yes” or “cancel”.", essential=True)

    # ------------------------------------------------------------------ dashboard buttons
    @Slot(str, str)
    def run_command(self, kind: str, arg: str = ""):
        """Buttons on the dashboard and its pages (MainWindow.productivity_command)."""
        hub = self.hub
        if kind == "save_note":
            self.worker.run(hub.save_answer_to_notes, self._toast_result, "AURA_SaveNote")
        elif kind == "rewrite":
            QTimer.singleShot(120, lambda: self.start_rewrite(arg))
        elif kind in ("region", "explain_window"):
            self.start_region(arg)
        elif kind == "undo":
            self.worker.run(hub.undo_last, self._toast_result, "AURA_Undo")
        elif kind == "snooze":
            from productivity.tasks import task_store
            self.toast("Snoozed for 10 minutes." if task_store.snooze(arg, 10) else "That reminder is gone.")
        elif kind == "done_reminder":
            from productivity.tasks import task_store
            task_store.delete(arg)
        elif kind == "confirm":
            self.worker.run(hub.confirm, self._toast_result, "AURA_Confirm")
        elif kind == "cancel":
            self.worker.run(hub.cancel, self._toast_result, "AURA_Cancel")
        elif kind == "length":
            self.app.main_window._sync_length_buttons(arg or None)
        elif kind == "open_settings":
            self.app.show_settings()
            dlg = getattr(self.app, "settings_dialog", None)
            if dlg is not None and arg and hasattr(dlg, "show_section"):
                try:
                    dlg.show_section(arg)
                except Exception:
                    pass
        elif kind == "digest":
            self._run_digest(spoken=True)
        elif kind == "whats_next":
            self.worker.run(lambda: hub.calendar_reply("next"),
                            lambda msg: self.show_answer("What's next today?", str(msg), ""), "AURA_Calendar")
        elif kind == "meeting":
            self._toggle_meeting()
        elif kind == "dictation":
            msg = hub.toggle_dictation()
            if msg:
                self.toast(msg)
        else:
            logger.debug("Unknown productivity command: %s", kind)

    def _toast_result(self, res):
        if isinstance(res, Exception):
            self.toast("That didn't work this time.")
        elif res:
            self.toast(str(res))

    def _toggle_meeting(self):
        hub = self.hub
        if hub.meeting is not None and hub.meeting.recording:
            self.toast(hub.stop_meeting())
        else:
            self.toast(hub.start_meeting("Meeting"))

    # ------------------------------------------------------------------ Spotlight / tray commands
    def palette_extras(self):
        """Saved layouts and routines, so Spotlight can run them by name."""
        extra = []
        try:
            for name in self.hub.layouts.names():
                extra.append((f"layout:{name}", f"Layout: {name.title()}", "Put your windows back this way", "grid"))
        except Exception:
            pass
        try:
            from ai.macros import macro_manager
            for name in [m.get("name", "") for m in macro_manager.list_macros()][:20]:
                if not name:
                    continue
                extra.append((f"routine:{name}", f"Run routine: {name.title()}", "Run its steps now", "repeat"))
        except Exception:
            pass
        return extra

    @Slot(str)
    def run_palette_command(self, cmd: str):
        cmd = (cmd or "").strip()
        hub = self.hub
        if cmd.startswith("page:"):
            self.show_page(cmd.split(":", 1)[1])
        elif cmd.startswith("length:"):
            from productivity.answer_style import LABELS, set_length
            key = cmd.split(":", 1)[1]
            if set_length(key):
                self.app.main_window._sync_length_buttons(key)
                self.toast(f"Answers: {LABELS[key]}")
        elif cmd.startswith("layout:"):
            name = cmd.split(":", 1)[1]
            self.worker.run(lambda: hub.apply_layout(name), self._toast_result, "AURA_Layout")
        elif cmd.startswith("routine:"):
            name = cmd.split(":", 1)[1]

            def _run():
                from ai.macros import macro_manager
                from ai.system_actions import SystemActionDispatcher as D
                return macro_manager.run_macro_by_name(name, D)[1]
            self.worker.run(_run, self._toast_result, "AURA_Routine")
        elif cmd == "region":
            QTimer.singleShot(150, lambda: self.start_region(""))
        elif cmd == "rewrite":
            QTimer.singleShot(250, lambda: self.start_rewrite(""))  # let focus return to the app first
        elif cmd == "dictation":
            QTimer.singleShot(250, lambda: self.run_command("dictation"))
        elif cmd == "search_files":
            self.show_page("workspace")
            page = self.app.main_window.page_widget("workspace")
            if page is not None and hasattr(page, "search_input"):
                page.search_input.setFocus()
        elif cmd in ("whats_next", "meeting", "save_note", "digest", "undo"):
            self.run_command(cmd)
        else:
            logger.debug("Unknown palette command: %s", cmd)

    # ------------------------------------------------------------------ speaking (routine "say" steps)
    @Slot(str)
    def _speak(self, text: str):
        if not text.strip():
            return
        controller = getattr(self.app, "controller", None)
        try:
            from controllers.push_to_talk import AssistantState
            if controller is not None and controller.current_state != AssistantState.IDLE:
                return  # never talk over an answer
        except Exception:
            pass

        def _say():
            from ai.local_engine import local_engine
            pcm = local_engine.synthesize(text)
            if pcm:
                self.app.audio_player.play_chunk(pcm)
        self.worker.run(_say, None, "AURA_Say")

    # ------------------------------------------------------------------ clipboard
    @Slot()
    def _on_clipboard_changed(self):
        if not settings_manager.get("productivity.clipboard_history", True):
            return
        try:
            self.hub.clipboard.capture_now()
        except Exception as e:
            logger.debug("Clipboard capture skipped: %s", e)

    # ------------------------------------------------------------------ once a minute
    def _tick(self):
        self._tick_count += 1
        self.apply_power_mode()
        self._maybe_digest()
        if self._tick_count % 5 == 1:
            self._refresh_next_event()

    def apply_power_mode(self, wanted: Optional[bool] = None):
        """Low power (on battery, battery saver, or set in Settings): the hotkey backup check and
        the dashboard meters run less often, and an idle offline model is unloaded."""
        if wanted is None:
            try:
                from productivity.power import low_power_wanted
                wanted = low_power_wanted()
            except Exception:
                wanted = False
        if wanted != self._low_power:
            self._low_power = wanted
            sm = getattr(self.app, "shortcut_manager", None)
            if sm is not None and hasattr(sm, "set_low_power"):
                sm.set_low_power(wanted)
            mw = self.app.main_window
            timer = getattr(mw, "telemetry_timer", None)
            if timer is not None:
                timer.setInterval(3000 if wanted else 1000)
            logger.info("Low-power mode %s.", "on" if wanted else "off")
        if wanted:
            self._unload_idle_model()

    def _unload_idle_model(self):
        from productivity.power import IDLE_UNLOAD_MINUTES
        if time.monotonic() - self._last_active < IDLE_UNLOAD_MINUTES * 60:
            return
        if self.hub.meeting is not None and self.hub.meeting.recording:
            return
        try:
            from ai.local_engine import local_engine
            if local_engine.is_loaded():
                local_engine.unload_model()
                logger.info("Unloaded the idle offline model to save battery.")
        except Exception as e:
            logger.debug("Idle unload skipped: %s", e)

    def _maybe_digest(self, now: Optional[datetime] = None):
        at = (settings_manager.get("productivity.daily_digest_time", "") or "").strip()
        if not at or self._busy:
            return
        now = now or datetime.now()
        try:
            hh, mm = (int(x) for x in at.split(":", 1))
        except ValueError:
            return
        today = now.date().isoformat()
        if self._last_digest_day == today or (now.hour, now.minute) < (hh, mm):
            return
        self._last_digest_day = today
        try:
            from pathlib import Path
            from productivity.notes_export import notes_folder
            if (Path(notes_folder()) / f"{today}_daily_digest.md").exists():
                return  # already saved today (also by an earlier run of AURA)
        except Exception:
            pass
        self._run_digest(spoken=False)

    def _run_digest(self, spoken: bool):
        self._busy = True

        def _done(res):
            self._busy = False
            if isinstance(res, Exception):
                self.toast("I couldn't build the digest.")
            elif spoken:
                self.show_answer("Daily digest", str(res), "")
            else:
                self._on_notify("Daily digest saved", "Today's digest is in your notes.", "success")
        self.worker.run(lambda: self.hub.digest(save=True), _done, "AURA_Digest")

    def _refresh_next_event(self):
        if not settings_manager.get("productivity.calendar_enabled", False):
            self.app.main_window.set_today_event("")
            return

        def _find():
            from productivity import calendar_mail as cm
            ev, err = cm.next_event()
            if err or ev is None:
                return ""
            return f"{ev.title} at {cm._clock(ev.start)}"
        self.worker.run(_find, lambda text: self.app.main_window.set_today_event(
            "" if isinstance(text, Exception) else text), "AURA_NextEvent")
