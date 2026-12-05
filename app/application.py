"""
Central Application Coordinator for AURA.
Initializes and coordinates Qt UI, Audio engine, Gemini Live WebSocket,
Keyboard Hook, Windows Tray, and Lifecycle recovery.
"""

import sys
import logging
from typing import Optional, Callable
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QObject, Signal, Slot, Qt

from app.single_instance import SingleInstanceGuard
from app.lifecycle import WindowsStartupManager, PowerNotificationListener
from security.credential_manager import CredentialManager
from settings.settings_manager import settings_manager
from audio.microphone import MicrophoneManager
from audio.audio_player import AudioPlayer
from audio.chime_player import ChimePlayer
from ai.response_controller import ResponseController
from ai.session_manager import GeminiSessionManager
from keyboard.shortcut_manager import ShortcutManager
from keyboard.keyboard_recovery import KeyboardRecoveryWatchdog
from controllers.push_to_talk import PushToTalkController, AssistantState
from history.history_manager import history_manager
from ui.main_window import MainWindow
from ui.settings_window import SettingsDialog
from ui.history_dialog import HistoryDialog
from ui.tray_manager import TrayManager
from ui.tray_quick_panel import TrayQuickPanel
from ui.status_indicator import FloatingStatusIndicator
from ui.spotlight_window import SpotlightOverlay
from ui.welcome_dialog import WelcomeDialog, welcome_needed, mark_welcome_done, WELCOME_DONE_KEY
from audio.wake_word import WakeWordDetector

logger = logging.getLogger("AURA.Application")


LAZY_PREWARM_DELAY_MS = 20_000  # "load the offline model on first use": warm it up once the window is up


def _offline_engine_wanted() -> bool:
    """Offline and Hybrid both answer on this PC, so both keep the offline models loaded."""
    return settings_manager.get("ai.engine_mode", "cloud") in ("local", "hybrid")


class PTTApplication(QObject):
    """Main application lifecycle and event coordinator."""

    # Thread-safe Qt signals for cross-thread event dispatching
    state_signal = Signal(str, str)
    mic_level_signal = Signal(float, bool)
    question_signal = Signal(str)
    answer_signal = Signal(str)
    answer_stream_signal = Signal(str)
    answer_source_signal = Signal(str, str)  # Hybrid: where the answer came from, and why
    action_toast_signal = Signal(str)
    task_progress_signal = Signal(int, str, bool)
    timer_request_signal = Signal(float, str)
    spotlight_toggle_signal = Signal()
    wake_trigger_signal = Signal()

    def __init__(
        self,
        qapp: QApplication,
        guard: Optional[SingleInstanceGuard] = None,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ):
        super().__init__()
        self.qapp = qapp
        self.guard = guard or SingleInstanceGuard()

        def _prog(pct: int, msg: str):
            if progress_callback is not None:
                try:
                    progress_callback(pct, msg)
                except Exception:
                    pass

        # Enforce single instance with smooth IPC window activation if guard wasn't pre-acquired
        if guard is None and settings_manager.get("system.prevent_duplicate_instances", True):
            if self.guard.is_already_running():
                if SingleInstanceGuard.notify_existing_instance():
                    logger.info("Notified existing AURA instance to focus. Exiting.")
                    sys.exit(0)
                else:
                    logger.warning("Mutex owned by unresponsive process. Performing ghost cleanup.")
                    if SingleInstanceGuard.cleanup_ghost_instances():
                        logger.info("Existing AURA instance answered after starting up. Exiting.")
                        sys.exit(0)
                    self.guard.release()
                    if self.guard.is_already_running():
                        logger.error("Could not acquire mutex after ghost cleanup.")

        # Initialize local IPC server for window activation
        self.ipc_server = None
        self._init_ipc_server()

        # 1. Security & Credentials
        self.cred_manager = CredentialManager()

        # 2. Audio Engine
        in_idx = settings_manager.get("audio.input_device_index", None)
        out_idx = settings_manager.get("audio.output_device_index", None)
        gain = float(settings_manager.get("audio.input_gain", 1.0))
        gate_en = settings_manager.get("audio.noise_gate_enabled", True)
        gate_db = float(settings_manager.get("audio.noise_gate_threshold_db", -45.0))
        preroll_ms = int(settings_manager.get("audio.pre_roll_ms", 180))

        self.microphone = MicrophoneManager(
            device_index=in_idx,
            gain=gain,
            noise_gate_enabled=gate_en,
            noise_gate_threshold_db=gate_db,
            pre_roll_ms=preroll_ms,
            strict_privacy_mode=bool(settings_manager.get("privacy.strict_zero_listen_idle", False)),
        )
        speed = float(settings_manager.get("audio.playback_speed", 1.0))
        self.audio_player = AudioPlayer(
            device_index=out_idx,
            playback_speed=speed,
            retain_replay=bool(settings_manager.get("privacy.retain_audio", True)),
        )
        chimes_en = settings_manager.get("audio.chimes_enabled", True)
        chimes_vol = float(settings_manager.get("audio.chimes_volume", 0.6))
        chimes_style = settings_manager.get("audio.chime_style", "subtle_beep")
        chimes_startup = settings_manager.get("audio.startup_sound_enabled", True)
        self.chime_player = ChimePlayer(
            device_index=out_idx,
            enabled=chimes_en,
            volume=chimes_vol,
            sound_style=chimes_style,
            startup_sound_enabled=chimes_startup
        )

        # 3. AI Engine
        self.history_manager = history_manager
        self.response_controller = ResponseController(
            audio_player=self.audio_player,
            on_question_transcribed=self._on_question_transcribed,
            on_answer_transcribed=self._on_cloud_answer_transcribed,
            on_turn_recorded=self._on_turn_recorded,
            on_response_started=self._on_response_started
        )
        self.session_manager = GeminiSessionManager(
            response_controller=self.response_controller,
            credential_manager=self.cred_manager
        )

        # 4. Controller
        self._active_timers = []
        self.controller = PushToTalkController(
            microphone=self.microphone,
            audio_player=self.audio_player,
            session_manager=self.session_manager,
            on_state_changed=self._on_state_changed,
            chime_player=self.chime_player,
            on_question_transcribed=self._on_question_transcribed,
            on_answer_transcribed=self._on_answer_transcribed,
            on_answer_streaming=self._on_answer_streaming,
        )
        self.response_controller.on_turn_finished = self.controller.on_turn_completed
        self.controller.on_answer_source = self.answer_source_signal.emit
        _prog(76, "Registering global shortcuts & wake-word monitor...")

        # 5. Keyboard System
        self.shortcut_manager = ShortcutManager(
            on_press_start=self._on_shortcut_press_start,
            on_press_end=self.controller.on_key_up,
            on_reset_topic=self.reset_topic,
            on_spotlight=lambda: self.spotlight_toggle_signal.emit(),
        )
        self.watchdog = KeyboardRecoveryWatchdog(self.shortcut_manager)
        _prog(82, "Building AURA workspace window...")

        # 6. UI Components & Opt-in Wake Word
        self.main_window = MainWindow(self.controller)
        self.tray_manager = TrayManager()
        self.tray_quick_panel = TrayQuickPanel(self.controller, self.cred_manager)
        self.floating_indicator = FloatingStatusIndicator()
        self.spotlight_overlay = SpotlightOverlay()
        self.wake_detector = WakeWordDetector(
            microphone_manager=self.microphone,
            on_wake_detected=lambda: self.wake_trigger_signal.emit(),
            is_busy_fn=lambda: self.controller.current_state != AssistantState.IDLE,
        )
        self.settings_dialog = None
        self.history_dialog = None

        # Connect signals
        self._wire_signals()

        # Productivity features (reminders, voice typing, rewrite, explain-an-area, palette...)
        self.productivity = None
        try:
            from app.productivity_wiring import ProductivityWiring
            self.productivity = ProductivityWiring(self)
        except Exception as e:
            logger.error("Productivity features unavailable: %s", e)

        # Connect lifecycle sleep/wake recovery
        self.power_listener = PowerNotificationListener(
            on_sleep=self._on_system_sleep,
            on_wake=self._on_system_wake
        )

    def _wire_signals(self):
        # Cross-thread Qt signal dispatch
        self.state_signal.connect(self._handle_state_signal)
        self.mic_level_signal.connect(self._handle_mic_level_signal)
        self.question_signal.connect(self.main_window.set_question_text)
        self.answer_signal.connect(self.main_window.set_answer_text)
        self.answer_stream_signal.connect(self.main_window.stream_answer_text)
        self.answer_source_signal.connect(self.main_window.set_answer_source)
        self.action_toast_signal.connect(self.main_window.show_action_toast)
        self.task_progress_signal.connect(self.main_window.show_task_progress)
        self.timer_request_signal.connect(self._schedule_qt_timer)
        self.spotlight_toggle_signal.connect(self.spotlight_overlay.toggle_spotlight)
        self.wake_trigger_signal.connect(self._on_wake_word_triggered)

        try:
            from ai.system_actions import action_dispatcher
            action_dispatcher.add_action_listener(lambda msg: self.action_toast_signal.emit(msg))
            action_dispatcher.add_progress_listener(lambda pct, msg: self.task_progress_signal.emit(pct, msg, False))
            action_dispatcher.set_timer_handler(lambda sec, lbl: self.timer_request_signal.emit(sec, lbl))
        except Exception:
            pass

        # Connect live mic level updates from microphone manager to Qt signal
        self.microphone.add_level_listener(lambda dbfs, clip: self.mic_level_signal.emit(dbfs, clip))

        # UI actions
        self.main_window.new_topic_requested.connect(self.reset_topic)
        self.main_window.open_history_requested.connect(self.show_history)
        self.main_window.open_settings_requested.connect(self.show_settings)
        self.main_window.emergency_stop_requested.connect(self.controller.emergency_stop)
        self.main_window.voice_changed_requested.connect(self._on_voice_changed)
        # Replay: MainWindow._on_replay_clicked calls the controller itself (connecting here played it twice)
        self.main_window.minimized_to_tray_signal.connect(self._on_window_minimized_to_tray)
        self.main_window.engine_mode_changed.connect(self._on_engine_mode_changed)
        self.main_window.text_query_submitted.connect(self.controller.submit_text_query)
        self.main_window.open_spotlight_requested.connect(self.spotlight_overlay.toggle_spotlight)
        self.main_window.timer_cancel_requested.connect(self._cancel_qt_timer)

        # Spotlight overlay signals
        self.spotlight_overlay.query_submitted.connect(self.controller.submit_text_query)
        self.spotlight_overlay.mic_requested.connect(self._on_spotlight_mic_clicked)
        self.spotlight_overlay.open_full_requested.connect(self.show_main_window)

        # Tray actions: clicking tray ALWAYS opens the main middle interface
        self.tray_manager.toggle_quick_panel_requested.connect(self.show_main_window)
        self.tray_manager.show_window_requested.connect(self.show_main_window)
        self.tray_manager.open_spotlight_requested.connect(self.spotlight_overlay.toggle_spotlight)
        self.tray_manager.history_requested.connect(self.show_history)
        self.tray_manager.emergency_stop_requested.connect(self.controller.emergency_stop)
        self.tray_manager.settings_requested.connect(self.show_settings)
        self.tray_manager.exit_requested.connect(self.shutdown)

        # Quick panel actions
        self.tray_quick_panel.new_topic_requested.connect(self.reset_topic)
        self.tray_quick_panel.open_dashboard_requested.connect(self.show_main_window)
        self.tray_quick_panel.open_history_requested.connect(self.show_history)
        self.tray_quick_panel.open_settings_requested.connect(self.show_settings)
        self.tray_quick_panel.quit_requested.connect(self.shutdown)

    def start(self, progress_callback: Optional[Callable[[int, str], None]] = None):
        """Start hardware listeners and display interface."""
        logger.info("Starting AURA Application...")

        def _prog(pct: int, msg: str):
            if progress_callback is not None:
                try:
                    progress_callback(pct, msg)
                except Exception:
                    pass

        _prog(88, "Starting microphone & speaker streams...")
        # Start audio streams (Output player + warm idle input stream for zero-latency pre-roll)
        self.audio_player.start()
        if not self.microphone.strict_privacy_mode:
            self.microphone.start()  # in strict mode it opens only while a turn is recorded

        _prog(94, "Connecting AI engine & global hotkeys...")
        # Start AI session based on engine mode
        engine_mode = settings_manager.get("ai.engine_mode", "cloud")
        if engine_mode == "hybrid":
            # Both engines: the offline one warms up, the cloud connects if there is a key
            logger.info("Hybrid engine mode active.")
            self.controller._set_state(AssistantState.IDLE, "Ready")
            self._startup_prewarm()
            if self.cred_manager.is_api_key_configured():
                self.session_manager.start()
        elif engine_mode == "local":
            logger.info("Local engine mode active. Skipping cloud session initialization.")
            self.controller._set_state(AssistantState.IDLE, "Ready (Local)")
            self._startup_prewarm()
        elif self.cred_manager.is_api_key_configured():
            self.session_manager.start()
        elif welcome_needed(self.cred_manager):
            # First run: offer offline or a key instead of greeting a new user with a red error
            self.controller._set_state(AssistantState.IDLE, "Ready")
            from PySide6.QtCore import QTimer
            QTimer.singleShot(400, self.show_welcome)
        else:
            self.controller._set_state(AssistantState.ERROR, "API Key Missing. Open Settings.")
        self._applied_ai_signature = self._ai_signature()  # later settings changes compare to this
        if not settings_manager.get(WELCOME_DONE_KEY, False) and not welcome_needed(self.cred_manager):
            mark_welcome_done()  # people who already chose a mode never see the welcome later

        # Start global keyboard listener, watchdog, and opt-in wake word detector
        self.shortcut_manager.start()
        self.watchdog.start()
        self._apply_wake_word()
        if self.productivity is not None:
            self.productivity.start()
        # The dashboard's quick toggles save straight to settings; apply them live too
        self._local_part_values = {k: settings_manager.get(k) for k in self._LOCAL_LOADERS}
        if settings_manager.get("interaction_mode") == "toggle":
            self._apply_interaction_mode("toggle")  # fix a value older builds saved
        settings_manager.add_listener(self._on_live_setting_changed)

        # Show tray icon
        self.tray_manager.show()

        # Play startup sound feedback if enabled
        if self.chime_player and settings_manager.get("audio.startup_sound_enabled", True):
            self.chime_player.play_startup()

        # Check startup mode: start in background if launched with --startup / --minimized or setting is True
        is_startup_arg = any(arg.lower() in ("--startup", "--minimized", "-minimized", "-startup", "/startup") for arg in sys.argv[1:])
        start_minimized = is_startup_arg or settings_manager.get("ui.start_minimized", False)
        _prog(100, "Ready in system tray" if start_minimized else "AURA is ready")
        if not start_minimized:
            self.main_window.show()
        else:
            logger.info("Application launched in background mode (silent startup in system tray).")

        if settings_manager.get("ui.show_floating_indicator", False):
            self.floating_indicator.show()

        logger.info("Application started and running in background.")

    def toggle_quick_panel(self):
        """Always open the main middle interface instead of the corner panel."""
        self.show_main_window()

    def _init_ipc_server(self):
        """Start local IPC server so subsequent shortcut launches bring this window to front."""
        try:
            from app.single_instance import IPC_SERVER_NAME
            from PySide6.QtNetwork import QLocalServer
            QLocalServer.removeServer(IPC_SERVER_NAME)
            self.ipc_server = QLocalServer(self)
            self.ipc_server.newConnection.connect(self._on_ipc_connection)
            if not self.ipc_server.listen(IPC_SERVER_NAME):
                logger.warning("Could not start single-instance IPC server: %s", self.ipc_server.errorString())
            else:
                logger.info("Single-instance IPC server listening on %s", IPC_SERVER_NAME)
        except Exception as e:
            logger.warning("IPC server setup exception: %s", e)

    def _on_ipc_connection(self):
        """Handle incoming IPC activation from another instance."""
        while self.ipc_server and self.ipc_server.hasPendingConnections():
            socket = self.ipc_server.nextPendingConnection()
            if socket:
                socket.readyRead.connect(lambda s=socket: self._handle_ipc_message(s))

    def _handle_ipc_message(self, socket):
        try:
            msg = bytes(socket.readAll()).strip()
            if b"SHOW" in msg:
                logger.info("Received external activation signal. Bringing AURA window to front.")
                from PySide6.QtCore import QTimer
                QTimer.singleShot(0, self.show_main_window)
                try:
                    socket.write(b"ACK\n")
                    socket.flush()
                    socket.waitForBytesWritten(500)
                    socket.disconnectFromServer()
                except Exception:
                    pass
        except Exception as e:
            logger.error("Error processing IPC message: %s", e)

    def _wake_word_allowed(self) -> bool:
        """'Hey AURA' needs the microphone open between turns, which strict privacy forbids."""
        return (bool(settings_manager.get("ai.wake_word_enabled", False))
                and not bool(settings_manager.get("privacy.strict_zero_listen_idle", False)))

    def _apply_wake_word(self):
        if getattr(self, "wake_detector", None):
            try:
                self.wake_detector.set_enabled(self._wake_word_allowed())
            except Exception as e:
                logger.debug("Wake word toggle not applied: %s", e)

    def _on_live_setting_changed(self, key: str, value):
        try:
            if key == "privacy.strict_zero_listen_idle" and getattr(self, "microphone", None):
                self.microphone.set_strict_privacy_mode(bool(value))
            elif key == "privacy.retain_audio" and getattr(self, "audio_player", None):
                self.audio_player.set_retain_replay(bool(value))
        except Exception as e:
            logger.warning("Privacy setting %s not applied: %s", key, e)
        if key in ("ai.wake_word_enabled", "privacy.strict_zero_listen_idle"):
            self._apply_wake_word()
        elif key == "interaction_mode":
            self._apply_interaction_mode(value)
        elif key in self._LOCAL_LOADERS:
            self._reload_local_part(key, value)
        elif key in ("ai.answer_length", "ai.short_answer_strict"):
            self._schedule_answer_length_apply()

    def _schedule_answer_length_apply(self, delay_ms: int = 1200):
        """Brief / Normal / Detailed: offline answers use it at once; the cloud session is told on
        its next connect, so reconnect it once nothing is being said (never mid-answer)."""
        from PySide6.QtCore import QTimer
        timer = getattr(self, "_length_timer", None)
        if timer is None:
            timer = self._length_timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._apply_answer_length)
        timer.start(delay_ms)

    def _apply_answer_length(self):
        if settings_manager.get("ai.engine_mode", "cloud") not in ("cloud", "hybrid"):
            return
        if not getattr(self, "session_manager", None) or not self.cred_manager.is_api_key_configured():
            return
        if getattr(self.controller, "current_state", AssistantState.IDLE) != AssistantState.IDLE:
            self._schedule_answer_length_apply(3000)
            return
        self.session_manager.reconnect()
        self._applied_ai_signature = self._ai_signature()

    # Offline parts that load again when their setting changes (one place for
    # the dashboard, Settings and the tray, so nothing loads twice)
    _LOCAL_LOADERS = {
        "ai.local_llm_size": "load_llm",
        "ai.local_whisper_model": "load_model",
        "ai.local_voice": "load_tts",
    }

    def _apply_interaction_mode(self, value):
        mode = "toggle_to_talk" if value in ("toggle", "toggle_to_talk") else "push_to_talk"
        if value != mode:
            settings_manager.set("interaction_mode", mode)  # older builds saved "toggle"
        try:
            self.shortcut_manager._mode = mode
        except Exception as e:
            logger.debug("Talk mode not applied: %s", e)
        mw = getattr(self, "main_window", None)
        if mw is not None and hasattr(mw, "_update_shortcut_badge"):
            try:
                mw._update_shortcut_badge()
            except RuntimeError:
                pass

    def _reload_local_part(self, key: str, value):
        last = getattr(self, "_local_part_values", None)
        if last is None:
            last = self._local_part_values = {}
        if last.get(key, object()) == value:
            return
        last[key] = value
        if not _offline_engine_wanted():
            return  # loads on its own the next time Offline or Hybrid is used
        try:
            import threading
            from ai.local_engine import local_engine
            threading.Thread(
                target=getattr(local_engine, self._LOCAL_LOADERS[key]),
                name=f"aura-{self._LOCAL_LOADERS[key]}", daemon=True,
            ).start()
        except Exception as e:
            logger.debug("Offline reload skipped: %s", e)

    def _on_window_minimized_to_tray(self):
        """Show helpful hint once per session when user minimizes window to tray."""
        if not getattr(self, "_tray_minimized_hint_shown", False):
            self._tray_minimized_hint_shown = True
            self.tray_manager.show_message(
                "AURA Running in Background",
                "AURA is active in your taskbar tray. Click the desktop shortcut or tray icon anytime to open.",
                timeout_ms=3000
            )

    def _on_shortcut_press_start(self):
        """Called when user presses the hardware shortcut key or clicks to speak."""
        # Open and bring the main middle window to front so user always sees the interface
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self.show_main_window)
        self.controller.on_key_down()

    def show_main_window(self):
        """Bring the main middle window to the front, unminimize, unhide, and focus."""
        if not hasattr(self, "main_window") or self.main_window is None:
            return

        # 1. Unhide and restore normal geometry
        if self.main_window.isHidden():
            self.main_window.show()
        if self.main_window.isMinimized():
            self.main_window.showNormal()

        self.main_window.setWindowState(
            self.main_window.windowState() & ~Qt.WindowMinimized | Qt.WindowActive
        )
        self.main_window.show()
        self.main_window.raise_()
        self.main_window.activateWindow()

        # 2. Aggressive Win32 window foregrounding
        try:
            import ctypes
            hwnd = int(self.main_window.winId())
            user32 = ctypes.windll.user32
            # Force restore and show
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

            fore_hwnd = user32.GetForegroundWindow()
            fore_thread = user32.GetWindowThreadProcessId(fore_hwnd, None)
            app_thread = ctypes.windll.kernel32.GetCurrentThreadId()

            if fore_thread != app_thread:
                user32.AttachThreadInput(fore_thread, app_thread, True)
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
                user32.AttachThreadInput(fore_thread, app_thread, False)
            else:
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)

            # Momentary top-most toggle to ensure it surfaces above all windows
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_TOPMOST
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_NOTOPMOST
        except Exception as e:
            logger.debug("Win32 foregrounding helper: %s", e)

    def show_settings(self):
        if not self.settings_dialog:
            self.settings_dialog = SettingsDialog(
                shortcut_manager=self.shortcut_manager,
                microphone=self.microphone,
                audio_player=self.audio_player,
                credential_manager=self.cred_manager,
                chime_player=self.chime_player,
                parent=None
            )
            self.settings_dialog.settings_applied.connect(self._on_settings_applied)
            self.settings_dialog.api_key_changed.connect(self._on_api_key_changed)

        self.settings_dialog.center_on_screen()
        self.settings_dialog.show()
        if self.settings_dialog.isMinimized():
            self.settings_dialog.showNormal()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def show_welcome(self):
        """First-run choice: offline (no key) or a Gemini key, then a quick mic check."""
        existing = getattr(self, "welcome_dialog", None)
        if existing is not None and existing.isVisible():
            existing.raise_()
            existing.activateWindow()
            return
        parent = self.main_window if (getattr(self, "main_window", None) and self.main_window.isVisible()) else None
        self.welcome_dialog = WelcomeDialog(self.cred_manager, microphone=self.microphone, parent=parent)
        self.welcome_dialog.mode_chosen.connect(self._on_welcome_mode_chosen)
        self.welcome_dialog.finished.connect(self._on_welcome_finished)
        self.welcome_dialog.show()
        self.welcome_dialog.raise_()
        self.welcome_dialog.activateWindow()

    def _on_welcome_mode_chosen(self, mode: str):
        # Same path as the dashboard's Offline/Cloud switch (the key is already saved for "cloud")
        self._on_engine_mode_changed("local" if mode == "local" else "cloud")
        if self.settings_dialog is not None and hasattr(self.settings_dialog, "refresh_from_settings"):
            self.settings_dialog.refresh_from_settings()

    def _on_welcome_finished(self, _result: int):
        dlg = getattr(self, "welcome_dialog", None)
        if dlg is not None and dlg.chosen_mode is None:
            # Closed with "Decide later": say plainly what is missing, as before
            if settings_manager.get("ai.engine_mode", "cloud") == "cloud" and not self.cred_manager.is_api_key_configured():
                self.controller._set_state(AssistantState.ERROR, "API Key Missing. Open Settings.")
        self.welcome_dialog = None
        if dlg is not None:
            dlg.deleteLater()

    def show_history(self):
        if not self.history_dialog:
            self.history_dialog = HistoryDialog(
                hm=self.history_manager,
                parent=self.main_window
            )

        self.history_dialog.show()
        self.history_dialog.activateWindow()
        self.history_dialog.raise_()

    def reset_topic(self):
        """Flush active Gemini Live & local offline session context and start fresh topic with zero prior bias."""
        logger.info("Session Reset / New Topic triggered.")
        self.controller.reset_topic()
        try:
            from ai.local_engine import local_engine
            local_engine.reset_context()
        except Exception:
            pass
        self.history_manager.start_new_conversation()
        self.main_window.reset_for_new_topic()
        self.tray_quick_panel.reset_for_new_topic()
        import gc
        gc.collect()

    def _on_turn_recorded(self, question: str, answer: str):
        """Save completed turn to persistent history."""
        # If question is empty or voice placeholder, check current question displayed on UI
        if not question or question == "[Voice Query]":
            current_q = self.main_window.q_text_lbl.text().strip()
            if current_q and current_q not in ("Hold your shortcut button and ask a question...", "Listening..."):
                question = current_q
        self.history_manager.add_entry(question=question, answer=answer)
        if getattr(self, "productivity", None) is not None:
            self.productivity.hub.remember_turn(question, answer)

    def _on_response_started(self):
        """Called as soon as Gemini begins delivering the answer."""
        logger.info("Application: Response started, triggering answer ready chime.")
        self.controller.on_answer_ready()

    def _on_voice_changed(self, voice_name: str):
        """User changed voice persona from the main window front panel."""
        logger.info("Front panel changed voice persona to: %s", voice_name)
        settings_manager.set("ai.voice", voice_name)
        settings_manager.save()
        self.session_manager.update_voice(voice_name)

    def _on_settings_applied(self):
        """Reload and immediately apply configuration to all live hardware and software components."""
        logger.info("Applying updated settings across all active application components...")

        # 1. Keyboard and Shortcut System
        if hasattr(self, "shortcut_manager") and self.shortcut_manager:
            self.shortcut_manager.reload_from_settings()
        self.main_window._update_shortcut_badge()

        # 2. UI and Floating Dynamic Island Widget
        self.main_window.refresh_voice_selection()
        if settings_manager.get("ui.show_floating_indicator", False):
            self.floating_indicator.show()
        else:
            self.floating_indicator.hide()

        # 3. Audio Input (Microphone hardware, gain, noise gate, pre-roll buffer)
        if hasattr(self, "microphone") and self.microphone:
            in_dev = settings_manager.get("audio.input_device_index", None)
            self.microphone.set_device(in_dev)
            self.microphone.gain = float(settings_manager.get("audio.input_gain", 1.0))
            gate_en = settings_manager.get("audio.noise_gate_enabled", True)
            gate_db = float(settings_manager.get("audio.noise_gate_threshold_db", -45.0))
            self.microphone.noise_gate_enabled = gate_en
            self.microphone.noise_gate_threshold_db = gate_db
            if hasattr(self.microphone, "suppressor"):
                self.microphone.suppressor.gate_threshold_db = gate_db
            preroll_ms = int(settings_manager.get("audio.pre_roll_ms", 180))
            if hasattr(self.microphone, "stream_buffer"):
                self.microphone.stream_buffer.set_pre_roll_ms(preroll_ms)
            if hasattr(self.microphone, "set_strict_privacy_mode"):
                self.microphone.set_strict_privacy_mode(
                    bool(settings_manager.get("privacy.strict_zero_listen_idle", False)))

        # 4. Audio Output (Speaker hardware & playback speed)
        out_dev = settings_manager.get("audio.output_device_index", None)
        if hasattr(self, "audio_player") and self.audio_player:
            self.audio_player.set_device(out_dev)
            self.audio_player.set_playback_speed(float(settings_manager.get("audio.playback_speed", 1.0)))
            if hasattr(self.audio_player, "set_retain_replay"):
                self.audio_player.set_retain_replay(bool(settings_manager.get("privacy.retain_audio", True)))

        # 5. Acoustic Sound Feedback & Earcons
        if hasattr(self, "chime_player") and self.chime_player:
            self.chime_player.set_enabled(settings_manager.get("audio.chimes_enabled", True))
            self.chime_player.set_volume(float(settings_manager.get("audio.chimes_volume", 0.6)))
            self.chime_player.set_device(out_dev)
            self.chime_player.set_sound_style(settings_manager.get("audio.chime_style", "subtle_beep"))
            self.chime_player.set_startup_sound_enabled(settings_manager.get("audio.startup_sound_enabled", True))

        # 6. AI Engine Architecture (Cloud vs Local On-Device)
        # Settings now apply on every change, so only restart the AI when something it
        # uses changed: a speed or chime tweak must not cut off an answer mid-sentence.
        engine_mode = settings_manager.get("ai.engine_mode", "cloud")
        signature = self._ai_signature()
        if signature != getattr(self, "_applied_ai_signature", None):
            previous = getattr(self, "_applied_ai_signature", None)
            self._applied_ai_signature = signature
            if engine_mode == "hybrid":
                if previous is None or previous[0] != "hybrid":
                    self._prewarm_offline_engine()
                if self.cred_manager.is_api_key_configured():
                    self.session_manager.reconnect()
                else:
                    self.session_manager.stop()  # no key: everything is answered on this PC
                if getattr(self.controller, "current_state", None) in (AssistantState.ERROR, AssistantState.RECONNECTING):
                    self.controller._set_state(AssistantState.IDLE, "Ready")
            elif engine_mode == "cloud":
                if previous is not None and previous[0] in ("local", "hybrid"):
                    try:
                        from ai.local_engine import local_engine
                        local_engine.unload_model()  # give the offline model's memory back
                    except Exception as e:
                        logger.debug("Offline unload note: %s", e)
                if self.cred_manager.is_api_key_configured():
                    self.session_manager.reconnect()
                    if getattr(self.controller, "current_state", None) == AssistantState.ERROR:
                        self.controller._set_state(AssistantState.IDLE, "Ready")
                else:
                    self.controller._set_state(AssistantState.ERROR, "API Key Missing. Open Settings.")
            else:
                self.session_manager.stop()
                self.controller._set_state(AssistantState.IDLE, "Ready (Local)")
                try:
                    from ai.local_engine import local_engine
                    local_engine.prewarm_async(
                        is_still_local_fn=_offline_engine_wanted,
                        on_progress=lambda pct, msg: self.task_progress_signal.emit(pct, msg, True),
                    )
                except Exception as e:
                    logger.debug("Pre-warm note: %s", e)

        if hasattr(self, "main_window") and self.main_window:
            self.main_window.refresh_engine_mode_ui()
            self.main_window.refresh_voice_selection()
        if hasattr(self, "tray_quick_panel") and self.tray_quick_panel:
            self.tray_quick_panel.refresh_engine_mode()
        self._apply_wake_word()

        logger.info("All settings applied successfully and live hardware reconfigured.")

    def _ai_signature(self):
        """What the running AI session depends on; a change means reconnect or switch engine."""
        try:
            has_key = bool(self.cred_manager.is_api_key_configured())
        except Exception:
            has_key = False
        return (
            settings_manager.get("ai.engine_mode", "cloud"),
            settings_manager.get("ai.model", None),
            settings_manager.get("ai.voice", None),
            settings_manager.get("ai.language", None),
            settings_manager.get("ai.answer_length", ""),
            has_key,
            getattr(self, "_key_generation", 0),
        )

    def _on_api_key_changed(self):
        """A key was saved or removed in Settings: reconnect with it (or report it missing)."""
        self._key_generation = getattr(self, "_key_generation", 0) + 1
        self._on_settings_applied()

    def _on_engine_mode_changed(self, mode: str):
        """Handle live engine mode toggle from the home screen segmented button."""
        logger.info("Engine mode toggled from home screen segmented switch to: %s", mode)
        if mode == "hybrid":
            if hasattr(self, "main_window") and self.main_window:
                self.main_window.hide_task_progress()
            if not self.cred_manager.is_api_key_configured():
                logger.warning("Switch to Hybrid requested, but API Key is missing. Opening settings.")
                self.show_settings()
                self.main_window.set_engine_mode(settings_manager.get("ai.engine_mode", "local"))
                self.main_window.show_action_toast("Hybrid needs a Gemini key for its cloud half. Add one in Settings.")
                return
            settings_manager.set("ai.engine_mode", "hybrid")
            settings_manager.save()
            self._prewarm_offline_engine()
            self.session_manager.reconnect()
            self.controller._set_state(AssistantState.IDLE, "Ready")
            if self.chime_player:
                self.chime_player.play_answer_ready()
            self.main_window.refresh_engine_mode_ui()
            self.main_window.update_state(AssistantState.IDLE, "Ready")
            self.tray_quick_panel.refresh_engine_mode()
            self._applied_ai_signature = self._ai_signature()
        elif mode == "local":
            settings_manager.set("ai.engine_mode", "local")
            settings_manager.save()
            # Stop Gemini cloud WebSocket session to cease network activity
            self.session_manager.stop()
            self.controller._set_state(AssistantState.IDLE, "Ready (Local)")
            self._prewarm_offline_engine()
            if self.chime_player:
                self.chime_player.play_answer_ready()
            self.main_window.refresh_engine_mode_ui()
            self.main_window.update_state(AssistantState.IDLE, "Ready (Local)")
            self.tray_quick_panel.refresh_engine_mode()
            self._applied_ai_signature = self._ai_signature()
        else:
            # Cloud mode (API Key)
            if hasattr(self, "main_window") and self.main_window:
                self.main_window.hide_task_progress()
            if not self.cred_manager.is_api_key_configured():
                logger.warning("Switch to Cloud requested, but API Key is missing. Opening settings.")
                self.controller._set_state(AssistantState.ERROR, "API Key Missing. Open Settings.")
                self.show_settings()
                self.main_window.set_engine_mode(settings_manager.get("ai.engine_mode", "local"))
                return

            settings_manager.set("ai.engine_mode", "cloud")
            settings_manager.save()

            # Evict local models from memory
            try:
                from ai.local_engine import local_engine
                local_engine.unload_model()
            except Exception as e:
                logger.error("Error evicting local engine: %s", e)

            # Reconnect Gemini Live WebSocket session
            self.session_manager.reconnect()
            self.controller._set_state(AssistantState.IDLE, "Ready")
            if self.chime_player:
                self.chime_player.play_answer_ready()
            self.main_window.refresh_engine_mode_ui()
            self.main_window.update_state(AssistantState.IDLE, "Ready")
            self.tray_quick_panel.refresh_engine_mode()
            self._applied_ai_signature = self._ai_signature()

    def _on_state_changed(self, state: AssistantState, message: str):
        self.state_signal.emit(state.value, message)

    def _on_question_transcribed(self, text: str):
        from PySide6.QtCore import QTimer
        if not (hasattr(self, "spotlight_overlay") and self.spotlight_overlay and self.spotlight_overlay.isVisible()):
            QTimer.singleShot(0, self.show_main_window)
        self.question_signal.emit(text)

    def _on_answer_transcribed(self, text: str):
        self.answer_signal.emit(text)
        self.tray_quick_panel.set_answer_text(text)
        if hasattr(self, "spotlight_overlay") and self.spotlight_overlay:
            self.spotlight_overlay.set_final_answer(text)

    def _on_cloud_answer_transcribed(self, text: str):
        """Answer text from the cloud. In Hybrid it also tells the controller the cloud replied."""
        controller = getattr(self, "controller", None)
        if controller is not None and hasattr(controller, "note_cloud_answer_text"):
            try:
                controller.note_cloud_answer_text(text)
            except Exception as e:
                logger.debug("Hybrid reply note failed: %s", e)
        self._on_answer_transcribed(text)

    def _startup_prewarm(self):
        """Faster start: with "load the offline model on first use" on (the default), the model
        warms up a little after the window is ready instead of during start-up, and not at all
        while saving battery (it then loads the first time it's needed)."""
        if not settings_manager.get("system.lazy_offline_model", True):
            self._prewarm_offline_engine()
            return
        try:
            from productivity.power import low_power_wanted
            if low_power_wanted():
                logger.info("Low power: the offline model will load on first use.")
                return
        except Exception:
            pass
        from PySide6.QtCore import QTimer
        QTimer.singleShot(LAZY_PREWARM_DELAY_MS,
                          lambda: _offline_engine_wanted() and self._prewarm_offline_engine())

    def _prewarm_offline_engine(self):
        """Load the offline models in the background (Offline and Hybrid modes)."""
        try:
            from ai.local_engine import local_engine
            local_engine.prewarm_async(
                is_still_local_fn=_offline_engine_wanted,
                on_progress=lambda pct, msg: self.task_progress_signal.emit(pct, msg, True),
            )
        except Exception as e:
            logger.debug("Pre-warm note: %s", e)

    def _on_answer_streaming(self, partial_text: str):
        self.answer_stream_signal.emit(partial_text)
        if hasattr(self, "spotlight_overlay") and self.spotlight_overlay:
            self.spotlight_overlay.update_streaming_answer(partial_text)

    @Slot()
    def _on_spotlight_mic_clicked(self):
        if self.controller.current_state == AssistantState.LISTENING:
            self.controller.on_key_up()
        else:
            self.controller.on_key_down()

    @Slot()
    def _on_wake_word_triggered(self):
        self.spotlight_overlay.show_spotlight()
        if self.controller.current_state == AssistantState.IDLE:
            self.controller.on_key_down()

    @Slot(float, str)
    def _schedule_qt_timer(self, duration_sec: float, label: str):
        """Schedule a main-thread QTimer alert + live countdown badge for voice/text timers."""
        from PySide6.QtCore import QTimer
        import uuid
        secs = max(0.25, float(duration_sec))
        ms = max(250, int(round(secs * 1000)))
        timer_id = uuid.uuid4().hex[:8]
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda t=timer, tid=timer_id, lbl=label: self._on_timer_expired(t, tid, lbl))
        self._active_timers.append(timer)
        if not hasattr(self, "_timer_id_map"):
            self._timer_id_map = {}
        self._timer_id_map[timer_id] = timer
        if hasattr(self, "main_window") and self.main_window:
            self.main_window.add_active_timer(timer_id, secs, label)
        timer.start(ms)
        logger.info("Scheduled QTimer alert [%s] in %dms: %s", timer_id, ms, label)

    @Slot(str)
    def _cancel_qt_timer(self, timer_id: str):
        """Cancel an active countdown timer triggered from MainWindow."""
        timer_map = getattr(self, "_timer_id_map", {})
        timer = timer_map.pop(timer_id, None)
        if timer is not None:
            try:
                timer.stop()
                if timer in self._active_timers:
                    self._active_timers.remove(timer)
                timer.deleteLater()
            except Exception:
                pass
        if hasattr(self, "main_window") and self.main_window:
            self.main_window.show_action_toast("Timer Cancelled")
        logger.info("Cancelled timer [%s]", timer_id)

    def _on_timer_expired(self, timer, timer_id: str, label: str):
        """Handle timer expiration with chime, tray balloon notification, and UI alert."""
        try:
            if hasattr(self, "_timer_id_map"):
                self._timer_id_map.pop(timer_id, None)
            if timer in self._active_timers:
                self._active_timers.remove(timer)
            timer.deleteLater()
        except Exception:
            pass

        clean_label = (label or "Timer").strip()
        if self.chime_player:
            try:
                self.chime_player.play_answer_ready()
            except Exception:
                pass
        if hasattr(self, "tray_manager") and self.tray_manager:
            try:
                self.tray_manager.show_message("AURA Reminder", f"Time is up: {clean_label}", essential=True)
            except Exception:
                pass
        if hasattr(self, "main_window") and self.main_window:
            try:
                self.main_window.remove_active_timer(timer_id)
                self.main_window.show_action_toast(f"Reminder: {clean_label}")
                self.main_window.set_answer_text(f"⏰ Reminder: {clean_label}")
            except Exception:
                pass

    @Slot(str, str)
    def _handle_state_signal(self, state_str: str, message: str):
        state = AssistantState(state_str)
        self.main_window.update_state(state, message)
        self.tray_manager.update_state(state_str, message)
        self.tray_quick_panel.update_state(state, message)
        self.floating_indicator.set_state(state_str, message)
        # Errors are already shown in the window; raise a desktop notification only when it is hidden
        # (at most once every 2 minutes per message, so a reconnect loop can't spam balloons).
        if state == AssistantState.ERROR and not self.main_window.isVisible():
            import time as _time
            text = message or "Something went wrong."
            last_text, last_at = getattr(self, "_last_error_balloon", ("", 0.0))
            if text != last_text or _time.monotonic() - last_at > 120:
                try:
                    from PySide6.QtWidgets import QSystemTrayIcon
                    if self.tray_manager.show_message("AURA problem", text, QSystemTrayIcon.Warning, 5000):
                        self._last_error_balloon = (text, _time.monotonic())
                except Exception:
                    pass

    @Slot(float, bool)
    def _handle_mic_level_signal(self, dbfs: float, is_clipping: bool):
        self.main_window.update_mic_level(dbfs, is_clipping)
        self.floating_indicator.set_mic_level(dbfs, is_clipping)

    def _on_system_sleep(self):
        """Prepare hardware and network for system sleep."""
        logger.info("System sleep detected. Suspending audio and AI connection.")
        self.audio_player.interrupt()
        self.session_manager.stop()
        self.microphone.stop()

    def _on_system_wake(self):
        """Reinitialize hardware after system resume."""
        logger.info("System wake detected. Reinitializing hardware...")
        self.audio_player.start()
        # Sleep closed the microphone; reopen it unless strict privacy keeps it closed when idle
        if not self.microphone.strict_privacy_mode:
            self.microphone.start()
        self.shortcut_manager.reload_from_settings()
        self.watchdog.restart_hook()
        if settings_manager.get("ai.engine_mode", "cloud") in ("cloud", "hybrid") and self.cred_manager.is_api_key_configured():
            self.session_manager.start()

    def shutdown(self):
        """Clean teardown of all system hooks, audio streams, and background threads."""
        if getattr(self, "_is_shutting_down", False):
            return
        self._is_shutting_down = True
        logger.info("Shutting down AURA Application...")
        closing_splash = None
        try:
            was_visible = bool(getattr(self, "main_window", None) and self.main_window.isVisible())
            if was_visible:
                try:
                    from ui.splash_window import SplashWindow
                    closing_splash = SplashWindow()
                    closing_splash.headline_lbl.setText("Shutting down AURA...")
                    closing_splash.show_centered()
                    closing_splash.set_progress(35, "Saving settings & closing audio streams...")
                except Exception:
                    closing_splash = None

            # 1. Immediately hide tray icon
            if hasattr(self, "tray_manager") and self.tray_manager:
                try:
                    self.tray_manager.hide()
                except Exception:
                    pass

            # 2. Close and clean up IPC server socket
            if hasattr(self, "ipc_server") and self.ipc_server:
                try:
                    self.ipc_server.close()
                    from app.single_instance import IPC_SERVER_NAME
                    from PySide6.QtNetwork import QLocalServer
                    QLocalServer.removeServer(IPC_SERVER_NAME)
                except Exception:
                    pass

            # 3. Close open dialogs and windows
            if hasattr(self, "history_dialog") and self.history_dialog:
                self.history_dialog.close()
            if hasattr(self, "settings_dialog") and self.settings_dialog:
                self.settings_dialog.close()
            if hasattr(self, "tray_quick_panel") and self.tray_quick_panel:
                self.tray_quick_panel.close()
            if hasattr(self, "spotlight_overlay") and self.spotlight_overlay:
                self.spotlight_overlay.close()
            if hasattr(self, "wake_detector") and self.wake_detector:
                self.wake_detector.stop()
            if hasattr(self, "main_window") and self.main_window:
                self.main_window.close()

            if closing_splash is not None:
                closing_splash.set_progress(72, "Stopping hotkeys & unloading AI sessions...")

            # 4. Stop active timers, hardware, and background listeners
            for t in list(getattr(self, "_active_timers", [])):
                try:
                    t.stop()
                    t.deleteLater()
                except Exception:
                    pass
            if hasattr(self, "_active_timers"):
                self._active_timers.clear()
            if getattr(self, "productivity", None) is not None:
                try:
                    self.productivity.shutdown()
                except Exception:
                    pass
            if hasattr(self, "watchdog") and self.watchdog:
                self.watchdog.stop()
            if hasattr(self, "shortcut_manager") and self.shortcut_manager:
                self.shortcut_manager.stop()
            if hasattr(self, "microphone") and self.microphone:
                self.microphone.stop()
            if hasattr(self, "audio_player") and self.audio_player:
                self.audio_player.stop()
            if hasattr(self, "chime_player") and self.chime_player:
                self.chime_player.stop()
            if hasattr(self, "session_manager") and self.session_manager:
                self.session_manager.stop()

            # Evict any local engine models from RAM
            try:
                from ai.local_engine import local_engine
                local_engine.unload_model()
            except Exception:
                pass

            if closing_splash is not None:
                closing_splash.set_progress(100, "Goodbye")
                closing_splash.close()

            # 5. Release single-instance mutex
            if hasattr(self, "guard") and self.guard:
                self.guard.release()
        except Exception as e:
            logger.error("Error during teardown: %s", e)
        finally:
            if closing_splash is not None:
                try:
                    closing_splash.close()
                except Exception:
                    pass
            self.qapp.quit()
