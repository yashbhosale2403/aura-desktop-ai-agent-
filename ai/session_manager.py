"""
Session Manager for Gemini Live Background Worker.
Manages an isolated asyncio background thread, handles network drop recovery,
credential updates, model/voice configuration changes, and thread-safe dispatch.
"""

import time
import asyncio
import threading
import logging
from typing import Optional, Callable
from ai.gemini_live import GeminiLiveSession
from ai.response_controller import ResponseController
from ai.prompt_config import DEFAULT_MODEL, DEFAULT_VOICE
from security.credential_manager import CredentialManager
from settings.settings_manager import settings_manager

logger = logging.getLogger("AURA.SessionManager")


class GeminiSessionManager:
    """Thread-safe controller that runs GeminiLiveSession on a dedicated event loop."""

    def __init__(
        self,
        response_controller: ResponseController,
        credential_manager: Optional[CredentialManager] = None,
        on_connection_state_changed: Optional[Callable[[str, str], None]] = None
    ):
        self.response_controller = response_controller
        self.credential_manager = credential_manager or CredentialManager()
        self.on_connection_state_changed = on_connection_state_changed

        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._live_session: Optional[GeminiLiveSession] = None
        self._running = False
        self._state = "DISCONNECTED"
        self._turn_sequence_id: int = 0
        self._ready_event = threading.Event()

    def start(self) -> bool:
        """Start the background asyncio thread and connect to Gemini Live."""
        if self._running:
            return True

        api_key = self.credential_manager.get_api_key()
        if not api_key:
            self._set_state("ERROR", "Gemini API key not configured")
            logger.warning("Cannot start Gemini session: API key not configured.")
            return False

        self._running = True
        self._thread = threading.Thread(target=self._run_event_loop, name="GeminiLiveLoopThread", daemon=True)
        self._thread.start()
        return True

    def stop(self):
        """Cleanly shutdown the session and event loop."""
        self._running = False
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.close)

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

        if self._loop and self._loop.is_running():
            try:
                self._loop.call_soon_threadsafe(self._loop.stop)
            except Exception:
                pass
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=0.8)

        self._loop = None
        self._thread = None
        self._live_session = None
        self._set_state("DISCONNECTED", "Offline")
        logger.info("Gemini session manager stopped.")

    def wake_session(self):
        """Wake up live session if in idle sleep."""
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.wake)

    def reconnect(self):
        """Force restart session (e.g. after updating API key or waking from sleep)."""
        logger.info("Reconnecting Gemini Live session...")
        self.stop()
        self.start()

    def reset_context(self):
        """Flush active Gemini Live session context and restart immediately (New Topic)."""
        logger.info("Flushing Gemini Live conversation context (New Topic)...")
        self.response_controller._last_completed_answer = ""
        if self._live_session:
            self._live_session.flush_context()
        self.stop()
        self.start()

    def update_voice(self, voice_name: str):
        """Update live voice persona dynamically and reconnect."""
        logger.info("Updating Gemini Live voice persona to: %s. Reconnecting session...", voice_name)
        settings_manager.set("ai.voice", voice_name)
        settings_manager.save()
        self.stop()
        self.start()

    def send_audio_chunk(self, chunk: bytes):
        """Thread-safe dispatch of microphone audio chunk to WebSocket."""
        tid = self._turn_sequence_id
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.send_audio_chunk, chunk, tid)

    def signal_end_of_turn(self):
        """Thread-safe signal that user released the Push-to-Talk button."""
        tid = self._turn_sequence_id
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.signal_end_of_turn, tid)

    def send_text_query(self, text: str, silent: bool = True) -> bool:
        """Thread-safe dispatch of typed text prompt to Gemini Live."""
        if not text or not text.strip():
            return False
        if not self.is_ready():
            return False
        tid = self.start_new_turn(is_text_query=True)
        self.response_controller.suppress_audio = silent
        self.enable_response_acceptance()
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.send_text_query, text.strip(), tid)
            return True
        return False

    def cancel_turn(self):
        """Thread-safe immediate cancellation of current turn."""
        self.response_controller.handle_interrupted()
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.cancel_current_turn)

    def start_new_turn(self, is_text_query: bool = False) -> int:
        """Thread-safe notification that a new user turn is beginning."""
        self._turn_sequence_id += 1
        tid = self._turn_sequence_id
        self.response_controller.reset_turn(tid)
        if self._live_session:
            self._live_session._current_turn_cancelled = False
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.start_new_turn, tid, is_text_query)
        return tid

    def enable_response_acceptance(self):
        """Allow response controller and live session to accept model output chunks in strict FIFO loop order."""
        tid = self._turn_sequence_id
        self.response_controller.enable_response_acceptance(tid)
        if self._live_session and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._live_session.enable_response_acceptance, tid)
        elif self._live_session:
            self._live_session.enable_response_acceptance(tid)

    def is_ready(self) -> bool:
        """Check if WebSocket is connected and ready to accept audio."""
        return self._state == "CONNECTED" and self._live_session is not None and self._live_session._is_connected

    def wait_until_ready(self, timeout_sec: float = 5.0) -> bool:
        """Wake or start Gemini Live if needed and block until CONNECTED or timeout."""
        if self.is_ready():
            return True
        if not self.credential_manager.is_api_key_configured():
            return False
        if not self._running:
            self.start()
        else:
            self.wake_session()
        deadline = time.monotonic() + max(0.2, float(timeout_sec))
        while time.monotonic() < deadline:
            if self.is_ready():
                return True
            if self._state == "ERROR":
                return False
            self._ready_event.wait(timeout=min(0.25, max(0.05, deadline - time.monotonic())))
        return self.is_ready()

    def _set_state(self, state: str, detail: str = ""):
        if state == "CONNECTED":
            self._ready_event.set()
        elif state != "TOOL_ACTIVE":
            self._ready_event.clear()
        if state == "TOOL_ACTIVE":
            if self.on_connection_state_changed:
                try:
                    self.on_connection_state_changed(state, detail)
                except Exception:
                    pass
            return
        self._state = state
        logger.info("Session Manager State -> %s (%s)", state, detail)
        if self.on_connection_state_changed:
            try:
                self.on_connection_state_changed(state, detail)
            except Exception:
                pass

    def _run_event_loop(self):
        """Target for background thread running asyncio event loop."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)

        api_key = self.credential_manager.get_api_key()
        model = settings_manager.get("ai.model", DEFAULT_MODEL)
        voice = settings_manager.get("ai.voice", DEFAULT_VOICE)
        language = settings_manager.get("ai.language", "Indian English")

        self._live_session = GeminiLiveSession(
            api_key=api_key,
            response_controller=self.response_controller,
            model=model,
            voice=voice,
            language=language,
            on_status_change=self._set_state
        )

        try:
            self._loop.run_until_complete(self._live_session.connect_and_run())
        except Exception as e:
            if self._running:
                logger.error("Unhandled error in Gemini Live loop: %s", e)
                self._set_state("ERROR", str(e))
            else:
                logger.debug("Gemini Live loop closed during shutdown: %s", e)
        finally:
            self._loop.close()
            logger.info("Asyncio event loop closed.")
