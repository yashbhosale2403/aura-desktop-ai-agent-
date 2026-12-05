"""
Gemini Live WebSocket Client.
Maintains a persistent, low-latency, bidirectional WebSocket connection
using the official Google Gen AI SDK (google-genai).
Streams 16kHz PCM audio chunks in real-time, receives native 24kHz PCM audio,
and handles turn completions, server interruptions, and session resumption.
"""

import asyncio
import time
import logging
import random
import socket
import ctypes
from typing import Optional, Callable
from google import genai
from google.genai import types
from ai.prompt_config import build_live_config, live_generation_settings, DEFAULT_MODEL, SYSTEM_INSTRUCTION
from ai.response_controller import ResponseController
from diagnostics.performance_monitor import perf_monitor

logger = logging.getLogger("AURA.GeminiLive")


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def get_system_idle_seconds() -> float:
    """Return seconds since last user input on Windows (mouse/keyboard). Safe fallback to 0.0 on non-Windows."""
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if hasattr(ctypes, "windll") and hasattr(ctypes.windll, "user32"):
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
                millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
                return max(0.0, millis / 1000.0)
    except Exception:
        pass
    return 0.0


class GeminiLiveSession:
    """Manages an active Gemini Live WebSocket session in an asyncio loop."""

    def __init__(
        self,
        api_key: str,
        response_controller: ResponseController,
        model: str = DEFAULT_MODEL,
        voice: str = "Aoede",
        language: str = "Indian English",
        on_status_change: Optional[Callable[[str, str], None]] = None
    ):
        self.api_key = api_key
        self.response_controller = response_controller
        self.model = model
        self.voice = voice
        self.language = language
        self.on_status_change = on_status_change

        self._session: Optional[types.ClientSession] = None
        self._client: Optional[genai.Client] = None
        self._audio_send_queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._resumption_handle: Optional[str] = None
        self._running = False
        self._is_connected = False
        self._send_task: Optional[asyncio.Task] = None
        self._receive_task: Optional[asyncio.Task] = None
        self._keepalive_task: Optional[asyncio.Task] = None
        self._last_traffic_time: float = time.time()
        self._current_turn_cancelled = False
        self._current_turn_id: int = 0
        self._awaiting_turn_response: bool = False
        self._server_is_generating: bool = False
        self._discard_until_turn_complete: bool = False

        # Idle sleep & wake management (80/20 Optimization #1)
        self._wake_event: asyncio.Event = asyncio.Event()
        self._is_sleeping: bool = False
        self.idle_sleep_timeout_sec: float = 300.0  # 5 minutes idle threshold

    def set_status(self, status: str, detail: str = ""):
        logger.info("Live Session Status: %s (%s)", status, detail)
        if self.on_status_change:
            try:
                self.on_status_change(status, detail)
            except Exception:
                pass

    def wake(self):
        """Wake up the session from idle sleep immediately."""
        if self._is_sleeping:
            logger.info("Waking Gemini Live session from idle sleep...")
            self._is_sleeping = False
            if self._wake_event:
                self._wake_event.set()

    def _enable_tcp_nodelay(self, session):
        """Set TCP_NODELAY=1 on underlying socket to reduce audio frame transmission latency."""
        try:
            sock = None
            if hasattr(session, "_ws") and session._ws:
                ws = session._ws
                if hasattr(ws, "transport") and ws.transport:
                    sock = ws.transport.get_extra_info("socket")
                elif hasattr(ws, "socket"):
                    sock = ws.socket
            if sock and hasattr(socket, "IPPROTO_TCP") and hasattr(socket, "TCP_NODELAY"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                logger.debug("TCP_NODELAY enabled on Gemini Live socket.")
        except Exception as e:
            logger.debug("Could not set TCP_NODELAY on socket: %s", e)

    async def connect_and_run(self):
        """Establish persistent connection and run send/receive loops."""
        self._running = True
        backoff = 1.0

        while self._running:
            # If in idle sleep, wait until awakened by hotkey tap or user interaction
            if self._is_sleeping:
                self._wake_event.clear()
                self.set_status("STANDBY", "Idle sleep (press hotkey to wake)")
                logger.info("PC idle for >5 minutes. Gemini Live in idle sleep; awaiting hotkey or user input...")
                while self._running and self._is_sleeping:
                    try:
                        await asyncio.wait_for(self._wake_event.wait(), timeout=5.0)
                        break
                    except asyncio.TimeoutError:
                        if get_system_idle_seconds() < 5.0:
                            logger.info("User activity detected on PC (idle <5s). Waking Gemini Live session.")
                            self._is_sleeping = False
                            break
                if not self._running:
                    break
                self._is_sleeping = False

            try:
                self.set_status("CONNECTING", f"Connecting to {self.model}...")
                self._client = genai.Client(api_key=self.api_key)

                config = build_live_config(
                    voice_name=self.voice,
                    language=self.language,
                    resumption_handle=self._resumption_handle,
                    **live_generation_settings(),
                )

                async with self._client.aio.live.connect(model=self.model, config=config) as session:
                    self._session = session
                    self._is_connected = True
                    backoff = 1.0

                    # Enable TCP_NODELAY on the outgoing audio WebSocket
                    self._enable_tcp_nodelay(session)

                    self.set_status("CONNECTED", "Ready")

                    # Launch concurrent send, receive, and proactive keep-alive tasks
                    self._last_traffic_time = time.time()
                    self._send_task = asyncio.create_task(self._send_loop())
                    self._receive_task = asyncio.create_task(self._receive_loop())
                    self._keepalive_task = asyncio.create_task(self._keepalive_loop())

                    # Wait until one task terminates or connection breaks
                    done, pending = await asyncio.wait(
                        [self._send_task, self._receive_task, self._keepalive_task],
                        return_when=asyncio.FIRST_COMPLETED
                    )

                    for task in pending:
                        task.cancel()
                        try:
                            await task
                        except asyncio.CancelledError:
                            pass

                    for task in done:
                        if task.exception():
                            raise task.exception()

            except asyncio.CancelledError:
                break
            except Exception as e:
                was_generating = self._awaiting_turn_response or self._server_is_generating
                self._is_connected = False
                self._session = None
                self._resumption_handle = None  # Clear expired handle to prevent 1008 reconnection loops
                self._awaiting_turn_response = False
                self._server_is_generating = False
                if was_generating:
                    try:
                        self.response_controller.handle_interrupted()
                    except Exception:
                        pass
                err_str = str(e)
                logger.info("Gemini Live session disconnected: %s", err_str)

                if not self._running:
                    break

                err_lower = err_str.lower()
                # If configured model was deprecated/not found, automatically fall back to supported Live model
                if ("not found" in err_lower or "not supported for bidigeneratecontent" in err_lower) and (
                    self.model != "gemini-2.5-flash-native-audio-latest"
                ):
                    fallback = "gemini-2.5-flash-native-audio-latest"
                    logger.warning("Model '%s' unavailable (%s). Falling back to '%s'.", self.model, err_str, fallback)
                    self.model = fallback
                    try:
                        from settings.settings_manager import settings_manager
                        settings_manager.set("ai.model", fallback, auto_save=True)
                    except Exception:
                        pass
                    await asyncio.sleep(0.2)
                    backoff = 1.0
                elif any(k in err_lower for k in ("api key not valid", "api_key_invalid", "permission_denied", "403")):
                    logger.error("Gemini API authentication error: %s", err_str)
                    self.set_status("ERROR", "Invalid API Key. Open Settings.")
                    break
                # If session closed due to inactivity or code 1008, reconnect immediately
                elif "inactivity" in err_lower or "1008" in err_str:
                    logger.info("Session closed by server. Reconnecting with fresh session immediately...")
                    await asyncio.sleep(0.2)
                    backoff = 1.0
                else:
                    self.set_status("RECONNECTING", f"Reconnecting in {backoff:.1f}s...")
                    jitter = random.uniform(0.1, 0.5)
                    await asyncio.sleep(backoff + jitter)
                    backoff = min(backoff * 2.0, 16.0)

        self._is_connected = False
        self._session = None
        self.set_status("DISCONNECTED", "Session closed")

    async def _send_loop(self):
        """Streams outbound audio frames to Gemini Live over WebSocket."""
        first_chunk_sent = False

        while self._running:
            item = await self._audio_send_queue.get()
            if item is None:
                break

            self._last_traffic_time = time.time()
            msg_type, payload, tid = item

            # If this turn was cancelled or belongs to an older turn, discard
            if self._current_turn_cancelled or tid != self._current_turn_id:
                self._audio_send_queue.task_done()
                continue

            if msg_type == "activity_start":
                try:
                    logger.debug("Sending activity_start signal to Gemini Live for Turn ID %d.", tid)
                    await self._session.send_realtime_input(activity_start=types.ActivityStart())
                except Exception as e:
                    logger.debug("activity_start notice: %s", e)

            elif msg_type == "audio":
                if not first_chunk_sent:
                    first_chunk_sent = True
                    perf_monitor.record_first_tx()

                try:
                    blob = types.Blob(data=payload, mime_type="audio/pcm;rate=16000")
                    await self._session.send_realtime_input(audio=blob)
                except Exception as e:
                    logger.error("Failed to send audio chunk: %s", e)
                    raise

            elif msg_type == "end_of_turn":
                first_chunk_sent = False
                try:
                    logger.debug("Sending activity_end to Gemini Live for Turn ID %d.", tid)
                    try:
                        await self._session.send_realtime_input(activity_end=types.ActivityEnd())
                    except Exception as e_ae:
                        logger.debug("activity_end note (%s); falling back to audio_stream_end.", e_ae)
                        try:
                            await self._session.send_realtime_input(audio_stream_end=True)
                        except Exception as e_ase:
                            logger.debug("audio_stream_end note: %s", e_ase)

                    # Only open response acceptance once user speech has cleanly ended
                    if not self._current_turn_cancelled and tid == self._current_turn_id:
                        self._awaiting_turn_response = True
                        self._server_is_generating = True
                        self.response_controller.enable_response_acceptance(tid)
                except Exception as e:
                    logger.error("Failed to send end_of_turn signals: %s", e)
                    raise

            elif msg_type == "text_query":
                try:
                    logger.info("Sending typed text query to Gemini Live for Turn ID %d.", tid)
                    # With manual VAD enabled on the session, send_client_content triggers turns reliably
                    await self._session.send_client_content(
                        turns=types.Content(role="user", parts=[types.Part(text=str(payload))]),
                        turn_complete=True,
                    )
                    if not self._current_turn_cancelled and tid == self._current_turn_id:
                        self._awaiting_turn_response = True
                        self._server_is_generating = True
                        self.response_controller.enable_response_acceptance(tid)
                except Exception as e:
                    logger.error("Failed to send text query: %s", e)
                    raise

            self._audio_send_queue.task_done()

    async def _receive_loop(self):
        """Processes inbound server messages from Gemini Live continuously across all turns."""
        while self._running and self._is_connected and self._session:
            try:
                # Use raw _receive() to process messages continuously without breaking per-turn
                message = await self._session._receive()
                if not message:
                    break
                self._last_traffic_time = time.time()

                # 1. Setup Complete
                if message.setup_complete:
                    logger.info("Gemini Live session handshake complete.")
                    self.set_status("CONNECTED", "Ready")

                # 2. Session Resumption Token
                if message.session_resumption_update:
                    update = message.session_resumption_update
                    if hasattr(update, "new_handle") and update.new_handle:
                        self._resumption_handle = update.new_handle
                        logger.debug("Received session resumption handle.")

                # 3. Server GoAway Notice
                if message.go_away:
                    logger.warning("Server issued GoAway notice. Session will gracefully reconnect.")
                    break

                # 3.5 Server Tool Call (Agentic Desktop Actions in Cloud Mode)
                if getattr(message, "tool_call", None) and message.tool_call.function_calls:
                    tid = self._current_turn_id
                    if self._current_turn_cancelled:
                        continue
                    if self.on_status_change:
                        try:
                            self.on_status_change("TOOL_ACTIVE", message.tool_call.function_calls[0].name or "tool")
                        except Exception:
                            pass
                    responses = []
                    from ai.system_actions import action_dispatcher
                    for fc in message.tool_call.function_calls:
                        fn_name = getattr(fc, "name", "")
                        fn_args = dict(getattr(fc, "args", None) or {})
                        fn_id = getattr(fc, "id", None)
                        logger.info("Executing Cloud Gemini Live Tool Call: %s(%s)", fn_name, fn_args)
                        result = await asyncio.to_thread(action_dispatcher.execute_tool_call, fn_name, fn_args)
                        image_bytes = result.pop("_image_bytes", None) if isinstance(result, dict) else None
                        if image_bytes and self._session:
                            try:
                                await self._session.send_realtime_input(
                                    media=types.Blob(data=image_bytes, mime_type="image/jpeg")
                                )
                                logger.info("Streamed captured screen JPEG (%d bytes) to Gemini Live vision.", len(image_bytes))
                            except Exception as img_err:
                                logger.error("Failed to stream screen image to Gemini Live: %s", img_err)
                        responses.append(
                            types.FunctionResponse(
                                id=fn_id,
                                name=fn_name,
                                response=result,
                            )
                        )
                    if responses and self._session:
                        try:
                            await self._session.send_tool_response(function_responses=responses)
                            logger.info("Sent %d tool response(s) back to Gemini Live.", len(responses))
                        except Exception as te:
                            logger.error("Failed to send tool response: %s", te)
                    continue

                # 4. Server Content (Audio & Transcriptions)
                if message.server_content:
                    content = message.server_content
                    logger.debug("Live server_content: model_turn=%s, out_trans=%s, in_trans=%s, turn_complete=%s, interrupted=%s, gen_complete=%s",
                                 bool(content.model_turn), bool(content.output_transcription), bool(content.input_transcription), content.turn_complete, content.interrupted, content.generation_complete)

                    tid = self._current_turn_id

                    # 4a. Server Interruption Notice
                    if content.interrupted:
                        logger.info("Received server interrupted notice for Turn ID %d.", tid)
                        self._server_is_generating = False
                        self._discard_until_turn_complete = False
                        self._awaiting_turn_response = False
                        self.response_controller.handle_interrupted()
                        continue

                    # 4b. Process user speech transcription (deliver directly to UI)
                    if content.input_transcription and hasattr(content.input_transcription, "text"):
                        if content.input_transcription.text and not self._current_turn_cancelled:
                            self.response_controller.handle_input_transcription(content.input_transcription.text)

                    # 4c. Filter model output: discard only if turn explicitly cancelled or clearing stale generation
                    if self._current_turn_cancelled or self._discard_until_turn_complete:
                        logger.debug("Discarding server model output outside valid response window (cancelled=%s, discarding_stale=%s).",
                                     self._current_turn_cancelled, self._discard_until_turn_complete)
                        if content.turn_complete:
                            logger.debug("Trailing in-flight turn complete received. Cleared stale discard flag.")
                            self._discard_until_turn_complete = False
                            self._server_is_generating = False
                        continue

                    # 4d. Model generation start
                    perf_monitor.record_response_init()

                    # 4e. Process model speech transcription
                    has_output_transcription = False
                    if content.output_transcription and hasattr(content.output_transcription, "text"):
                        if content.output_transcription.text:
                            has_output_transcription = True
                            self.response_controller.handle_output_transcription(content.output_transcription.text, tid)

                    # 4f. Process native audio chunks and fallback text parts (strictly filter internal thought/reasoning parts)
                    if content.model_turn and content.model_turn.parts:
                        for part in content.model_turn.parts:
                            if part.inline_data and part.inline_data.data:
                                self.response_controller.handle_audio_chunk(part.inline_data.data, tid)
                            if (
                                not has_output_transcription
                                and not getattr(part, "thought", False)
                                and hasattr(part, "text")
                                and part.text
                            ):
                                txt_part = part.text.strip()
                                # Skip Gemini internal reasoning headers (e.g. "**Evaluating user screen...**")
                                if txt_part and not (txt_part.startswith("**") and "\n" not in txt_part and not (part.inline_data and part.inline_data.data)):
                                    self.response_controller.handle_output_transcription(part.text, tid)

                    # 4g. Turn complete (all audio chunks for this turn arrived)
                    if content.turn_complete:
                        logger.debug("Received turn_complete from Gemini Live for Turn ID %d.", tid)
                        self._awaiting_turn_response = False
                        self._server_is_generating = False
                        self.response_controller.handle_turn_complete(tid)

            except asyncio.CancelledError:
                break
            except Exception as e:
                if self._running:
                    logger.error("Error in receive loop: %s", e)
                raise

    async def _keepalive_loop(self):
        """Monitors idle session time; sends WS ping every 30s and proactively refreshes at 95s."""
        last_ping_time = time.time()

        while self._running and self._is_connected and self._session:
            await asyncio.sleep(4.0)
            now = time.time()
            idle_time = now - self._last_traffic_time

            # 1. Periodic transport-level WebSocket ping every 30 seconds
            if (now - last_ping_time) >= 30.0 and idle_time >= 25.0:
                last_ping_time = now
                if hasattr(self._session, "_ws") and self._session._ws and hasattr(self._session._ws, "ping"):
                    try:
                        logger.debug("Sending WebSocket ping keep-alive (idle %.1fs).", idle_time)
                        pong_waiter = self._session._ws.ping()
                        if asyncio.iscoroutine(pong_waiter) or isinstance(pong_waiter, asyncio.Future):
                            await asyncio.wait_for(pong_waiter, timeout=4.0)
                    except Exception as e:
                        logger.debug("WS ping failed/unsupported: %s", e)

            # 2. Check system idle: If PC has been idle for >= 5 minutes (300s), put WebSocket to sleep
            sys_idle = get_system_idle_seconds()
            if sys_idle >= self.idle_sleep_timeout_sec:
                if not self._awaiting_turn_response and not self._server_is_generating and self._audio_send_queue.empty():
                    logger.info("PC idle for %.1fs (>= %.1fs). Putting Gemini Live WebSocket to sleep to conserve quota.", sys_idle, self.idle_sleep_timeout_sec)
                    self._is_sleeping = True
                    break

            # 3. Proactive warm idle refresh at 95 seconds to prevent 1008 server timeout
            if idle_time >= 95.0:
                # Only cycle when completely idle (no active turn and queue empty)
                if not self._awaiting_turn_response and not self._server_is_generating and self._audio_send_queue.empty():
                    logger.info("Proactively cycling idle session (idle %.1fs) to maintain 100%% warm latency.", idle_time)
                    break

    def send_audio_chunk(self, pcm_bytes: bytes, turn_id: Optional[int] = None):
        """Put audio chunk into transmission queue."""
        if self._is_connected and not self._current_turn_cancelled:
            tid = turn_id if turn_id is not None else self._current_turn_id
            try:
                self._audio_send_queue.put_nowait(("audio", pcm_bytes, tid))
            except asyncio.QueueFull:
                logger.warning("Outbound audio queue full; dropping frame.")

    def signal_end_of_turn(self, turn_id: Optional[int] = None):
        """Send end-of-turn signal when user releases Push-to-Talk button."""
        if self._is_connected and not self._current_turn_cancelled:
            tid = turn_id if turn_id is not None else self._current_turn_id
            try:
                self._audio_send_queue.put_nowait(("end_of_turn", None, tid))
            except asyncio.QueueFull:
                pass

    def send_text_query(self, text: str, turn_id: Optional[int] = None):
        """Queue a typed text query for immediate Gemini Live response."""
        if self._is_connected and not self._current_turn_cancelled and text:
            tid = turn_id if turn_id is not None else self._current_turn_id
            try:
                self._audio_send_queue.put_nowait(("text_query", text, tid))
            except asyncio.QueueFull:
                pass

    def cancel_current_turn(self):
        """Cancel ongoing turn immediately (e.g. on new key-down or stop button)."""
        self._current_turn_cancelled = True
        self._awaiting_turn_response = False
        self._discard_until_turn_complete = True
        # Drain unsent audio
        while not self._audio_send_queue.empty():
            try:
                self._audio_send_queue.get_nowait()
                self._audio_send_queue.task_done()
            except Exception:
                break
        self.response_controller.handle_interrupted()

    def start_new_turn(self, turn_id: Optional[int] = None, is_text_query: bool = False):
        """Reset cancellation flag for a new user turn and interrupt any in-flight previous turn."""
        if turn_id is not None and turn_id == self._current_turn_id and self._awaiting_turn_response:
            # Already armed for this exact turn ID; do not mark current turn stale
            return
        if turn_id is not None:
            self._current_turn_id = turn_id
        else:
            self._current_turn_id += 1
        self._current_turn_cancelled = False
        self._awaiting_turn_response = False

        if self._server_is_generating:
            logger.info("Server was actively generating prior turn; flagging discard_until_turn_complete.")
            self._discard_until_turn_complete = True
        else:
            self._discard_until_turn_complete = False

        if getattr(self.response_controller, "_turn_id", None) != self._current_turn_id:
            self.response_controller.reset_turn(self._current_turn_id)

        # Queue activity_start only for spoken audio turns (text queries send directly)
        if not is_text_query and self._is_connected and self._session is not None:
            try:
                self._audio_send_queue.put_nowait(("activity_start", None, self._current_turn_id))
            except Exception:
                pass

    def enable_response_acceptance(self, turn_id: Optional[int] = None):
        """Immediately open reception window for model output upon user key-up."""
        if turn_id is not None:
            self._current_turn_id = max(self._current_turn_id, turn_id)
        self._awaiting_turn_response = True
        self._server_is_generating = True
        self._discard_until_turn_complete = False
        self.response_controller.enable_response_acceptance(self._current_turn_id)
        logger.info("Live session response acceptance immediately opened for Turn ID %d.", self._current_turn_id)

    def flush_context(self):
        """Clear session resumption handle and cancel ongoing turn so next connection is pristine."""
        self._resumption_handle = None
        self.cancel_current_turn()

    def close(self):
        """Shutdown session."""
        self._running = False
        self._resumption_handle = None
        if self._send_task:
            self._send_task.cancel()
        if self._receive_task:
            self._receive_task.cancel()
        if self._keepalive_task:
            self._keepalive_task.cancel()
        # Drain queue
        while not self._audio_send_queue.empty():
            try:
                self._audio_send_queue.get_nowait()
                self._audio_send_queue.task_done()
            except Exception:
                break
