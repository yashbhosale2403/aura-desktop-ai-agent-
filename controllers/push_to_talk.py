"""
Push-to-Talk Controller and Central Interaction State Machine.
States: IDLE, LISTENING, PROCESSING, SPEAKING, RECONNECTING, ERROR.
Manages Key-Down, Key-Up, progressive playback, instant interruption,
empty turn prevention, and latency monitoring.
"""

import time
import logging
import threading
from enum import Enum
from typing import Optional, Callable
from audio.microphone import MicrophoneManager
from audio.audio_player import AudioPlayer
from audio.chime_player import ChimePlayer, get_chime_player
from audio.wasapi_ducker import wasapi_ducker
from ai.session_manager import GeminiSessionManager
from diagnostics.performance_monitor import perf_monitor
from settings.settings_manager import settings_manager
from ai.local_engine import LocalAIEngine, local_engine

logger = logging.getLogger("AURA.Controller")


class AssistantState(str, Enum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    PROCESSING = "PROCESSING"
    SPEAKING = "SPEAKING"
    RECONNECTING = "RECONNECTING"
    ERROR = "ERROR"


class PushToTalkController:
    """Orchestrates hardware keyboard events, audio streaming, and dual-engine AI sessions."""

    def __init__(
        self,
        microphone: MicrophoneManager,
        audio_player: AudioPlayer,
        session_manager: GeminiSessionManager,
        on_state_changed: Optional[Callable[[AssistantState, str], None]] = None,
        chime_player: Optional[ChimePlayer] = None,
        local_engine_instance: Optional[LocalAIEngine] = None,
        on_question_transcribed: Optional[Callable[[str], None]] = None,
        on_answer_transcribed: Optional[Callable[[str], None]] = None,
        on_answer_streaming: Optional[Callable[[str], None]] = None,
    ):
        self.microphone = microphone
        self.audio_player = audio_player
        self.session_manager = session_manager
        self.on_state_changed = on_state_changed
        self.chime_player = chime_player if chime_player is not None else get_chime_player()
        self.local_engine = local_engine_instance if local_engine_instance is not None else local_engine
        self.on_question_transcribed = on_question_transcribed
        self.on_answer_transcribed = on_answer_transcribed
        self.on_answer_streaming = on_answer_streaming

        self._state: AssistantState = AssistantState.IDLE
        self._status_message: str = "Ready"
        self._processing_timer: Optional[threading.Timer] = None

        # Wire callbacks from session manager and audio player
        self.session_manager.on_connection_state_changed = self._on_connection_state_changed
        self.audio_player.on_playback_started = self._on_playback_started
        self.audio_player.on_playback_finished = self._on_playback_finished

        # Wire live audio streaming hook from microphone to Gemini session
        self._wire_audio_streaming()

    def _start_processing_watchdog(self, timeout_sec: float = 12.0):
        self._cancel_processing_watchdog()
        self._processing_timer = threading.Timer(timeout_sec, self._on_processing_timeout)
        self._processing_timer.daemon = True
        self._processing_timer.start()

    def _cancel_processing_watchdog(self):
        if self._processing_timer is not None:
            self._processing_timer.cancel()
            self._processing_timer = None

    def _on_processing_timeout(self):
        """Safety fallback if Gemini Live stalls or drops without completing."""
        if self._state == AssistantState.PROCESSING:
            logger.warning("Gemini response timeout reached (12s). Resetting state to IDLE.")
            self._set_state(AssistantState.IDLE, "Ready")

    def _set_state(self, state: AssistantState, message: str = ""):
        # Manage processing watchdog timer
        if state == AssistantState.PROCESSING:
            timeout = 20.0 if settings_manager.get("ai.engine_mode", "cloud") == "cloud" else 12.0
            self._start_processing_watchdog(timeout)
        else:
            self._cancel_processing_watchdog()

        self._state = state
        self._status_message = message or state.value
        logger.info("State -> %s: %s", state.value, self._status_message)
        if self.on_state_changed:
            try:
                self.on_state_changed(state, self._status_message)
            except Exception as e:
                logger.error("Error in on_state_changed callback: %s", e)

    @property
    def current_state(self) -> AssistantState:
        return self._state

    @property
    def status_message(self) -> str:
        return self._status_message

    def _wire_audio_streaming(self):
        """Connect live microphone frames to the active Gemini Live WebSocket (Cloud mode only)."""
        def on_audio_frame(frame: bytes):
            engine_mode = settings_manager.get("ai.engine_mode", "cloud")
            if engine_mode == "cloud" and self._state == AssistantState.LISTENING and self.session_manager.is_ready():
                self.session_manager.send_audio_chunk(frame)

        self.microphone.add_frame_listener(on_audio_frame)

    def on_key_down(self):
        """
        User pressed the activation shortcut:
        - If speaking or processing, immediately interrupt!
        - Transition to LISTENING.
        - Start audio turn and send pre-roll buffer (in Cloud mode).
        """
        logger.info("=== PTT KEY DOWN ACTIVATED ===")
        perf_monitor.start_turn()

        # Windows WASAPI Audio Ducking: temporarily lower background media by 80%
        wasapi_ducker.duck()

        # Handle Interruption if currently speaking or thinking
        if self._state in (AssistantState.SPEAKING, AssistantState.PROCESSING):
            logger.info("Interrupting active response for new user query.")
            self.audio_player.interrupt()
            self.session_manager.cancel_turn()

        engine_mode = settings_manager.get("ai.engine_mode", "cloud")

        if engine_mode == "local":
            # 100% On-Device Offline Mode: Zero API Key required, no Gemini WebSocket connection
            self._set_state(AssistantState.LISTENING, "Listening (Local)...")
            self.chime_player.play_activation()
            self.microphone.start_recording_turn()
            return

        # Cloud Mode (Gemini Live API)
        # Wake session immediately if it was in idle sleep (80/20 Optimization #1)
        self.session_manager.wake_session()

        # Check if Gemini session is connected; capture audio cleanly while reconnecting
        if not self.session_manager.is_ready():
            if not self.session_manager.credential_manager.is_api_key_configured():
                self._set_state(AssistantState.ERROR, "API Key Missing. Open Settings.")
                return
            self.session_manager.start()

        # Transition state to LISTENING before activating microphone capture
        self._set_state(AssistantState.LISTENING, "Listening...")
        self.chime_player.play_activation()

        # Prepare AI session and microphone for new turn
        if self.session_manager.is_ready():
            self.session_manager.start_new_turn()
        self.microphone.start_recording_turn()

        # Pre-roll chunks were drained into stream_buffer by start_recording_turn
        # Send all available pre-roll chunks immediately to preserve the complete spoken question
        while self.session_manager.is_ready():
            pre_roll_chunk = self.microphone.stream_buffer.pop_frame()
            if not pre_roll_chunk:
                break
            self.session_manager.send_audio_chunk(pre_roll_chunk)

    def on_key_up(self):
        """
        User released the activation shortcut:
        - Stop capturing audio turn.
        - Verify not silent / empty.
        - In Cloud Mode: Send end_of_turn signal to Gemini Live.
        - In Local Mode: Run offline STT -> reasoning -> TTS in background thread.
        """
        logger.info("=== PTT KEY UP DETECTED ===")
        perf_monitor.record_keyup()

        # Restore system media volume immediately
        wasapi_ducker.restore()

        if self._state != AssistantState.LISTENING:
            return

        # 1. Finish recording turn
        total_pcm_bytes = self.microphone.end_recording_turn()

        # 2. Check for empty / silent input
        if self.microphone.is_silent(total_pcm_bytes):
            logger.info("Turn contained only silence or background noise. Discarding.")
            if settings_manager.get("ai.engine_mode", "cloud") == "cloud":
                self.session_manager.cancel_turn()
            self._set_state(AssistantState.IDLE, "No speech detected")
            return

        engine_mode = settings_manager.get("ai.engine_mode", "cloud")

        if engine_mode == "local":
            self._set_state(AssistantState.PROCESSING, "Thinking locally...")
            threading.Thread(
                target=self._process_local_turn,
                args=(total_pcm_bytes,),
                daemon=True,
                name="AURA_LocalTurnThread"
            ).start()
            return

        # 3. Cloud Mode: Wait for handshake if waking from standby, else send end_of_turn immediately
        if not self.session_manager.is_ready():
            self._set_state(AssistantState.PROCESSING, "Connecting to Gemini...")

            def _delayed_cloud_send():
                try:
                    wait_fn = getattr(self.session_manager, "wait_until_ready", None)
                    ready = bool(wait_fn(5.0)) if callable(wait_fn) else self.session_manager.is_ready()
                    if not ready:
                        self._set_state(AssistantState.ERROR, "Gemini Offline — Check Internet/Key")
                        return
                    self.session_manager.start_new_turn()
                    for idx in range(0, len(total_pcm_bytes), 3200):
                        self.session_manager.send_audio_chunk(total_pcm_bytes[idx:idx + 3200])
                    self.session_manager.enable_response_acceptance()
                    self.session_manager.signal_end_of_turn()
                    self._set_state(AssistantState.PROCESSING, "Thinking...")
                except Exception as ex:
                    logger.error("Failed delayed Cloud audio send: %s", ex)
                    self._set_state(AssistantState.ERROR, "Cloud Connection Error")

            threading.Thread(target=_delayed_cloud_send, daemon=True, name="AURA_CloudWakeSend").start()
            return

        self.session_manager.enable_response_acceptance()
        self.session_manager.signal_end_of_turn()
        self._set_state(AssistantState.PROCESSING, "Thinking...")

    def _process_local_turn(self, pcm_bytes: bytes):
        """Process turn completely on-device without internet or API keys, streaming audio progressively."""
        try:
            streamed_any = [False]

            def _on_local_chunk(chunk_bytes: bytes):
                if not chunk_bytes:
                    return
                if not streamed_any[0]:
                    streamed_any[0] = True
                    self._set_state(AssistantState.SPEAKING, "Speaking (Local)...")
                    self.chime_player.play_answer_ready()
                self.audio_player.play_chunk(chunk_bytes)

            def _on_local_text_token(partial_text: str):
                if partial_text and self.on_answer_streaming:
                    self.on_answer_streaming(partial_text)

            question_sent = [False]

            def _on_local_question(q_text: str):
                if q_text and not question_sent[0]:
                    question_sent[0] = True
                    if self.on_question_transcribed:
                        self.on_question_transcribed(q_text)

            user_text, assistant_text, pcm_audio = self.local_engine.process_turn(
                pcm_bytes,
                on_chunk=_on_local_chunk,
                on_text_token=_on_local_text_token,
                on_question_transcribed=_on_local_question,
            )
            if not user_text or not assistant_text:
                logger.info("Local STT yielded empty transcript or no response.")
                self._set_state(AssistantState.IDLE, "Ready")
                return

            logger.info("Local Turn: User='%s' -> Assistant='%s'", user_text, assistant_text)

            # Ensure UI has question if custom mock didn't invoke callback
            if not question_sent[0] and self.on_question_transcribed:
                self.on_question_transcribed(user_text)
            if self.on_answer_transcribed:
                self.on_answer_transcribed(assistant_text)

            # Record turn in persistent history
            try:
                from history.history_manager import history_manager
                history_manager.add_entry(
                    question=user_text,
                    answer=assistant_text
                )
            except Exception as he:
                logger.error("Failed to record local turn to history: %s", he)

            # Play audio response (handles non-streaming mocks as well as finalized streaming flush)
            if pcm_audio and not streamed_any[0]:
                self._set_state(AssistantState.SPEAKING, "Speaking (Local)...")
                self.chime_player.play_answer_ready()
                self.audio_player.play_chunk(pcm_audio)
                self.audio_player.mark_stream_complete()
            elif streamed_any[0]:
                self.audio_player.mark_stream_complete()
            else:
                self._set_state(AssistantState.IDLE, "Ready")
        except Exception as e:
            logger.error("Error in local turn processing: %s", e, exc_info=True)
            self._set_state(AssistantState.ERROR, "Local Engine Error")

    def submit_text_query(self, text: str, speak: bool = False):
        """Process a typed text query cleanly in either Local (Model) or Cloud (API Key) mode."""
        clean = (text or "").strip()
        if not clean:
            return

        logger.info("Typed text query submitted (speak=%s): '%s'", speak, clean)
        if self.on_question_transcribed:
            self.on_question_transcribed(clean)

        engine_mode = settings_manager.get("ai.engine_mode", "cloud")
        if engine_mode == "cloud":
            if self.session_manager.is_ready() and self.session_manager.send_text_query(clean, silent=not speak):
                self._set_state(AssistantState.PROCESSING, "Thinking...")
                return

            self._set_state(AssistantState.PROCESSING, "Connecting to Gemini...")

            def _cloud_text_worker():
                try:
                    wait_fn = getattr(self.session_manager, "wait_until_ready", None)
                    ready = bool(wait_fn(5.0)) if callable(wait_fn) else self.session_manager.is_ready()
                    if ready and self.session_manager.send_text_query(clean, silent=not speak):
                        self._set_state(AssistantState.PROCESSING, "Thinking...")
                        return

                    # Cloud REST fallback with full desktop & screen vision tool execution
                    ans = self._run_cloud_rest_fallback(clean)
                    if ans:
                        if self.on_answer_transcribed:
                            self.on_answer_transcribed(ans)
                        try:
                            from history.history_manager import history_manager
                            history_manager.add_entry(question=clean, answer=ans)
                        except Exception:
                            pass
                        self._set_state(AssistantState.IDLE, "Ready")
                        return

                    self._set_state(AssistantState.ERROR, "Gemini Unavailable. Check Key/Network.")
                except Exception as ex:
                    logger.error("Cloud typed query error: %s", ex, exc_info=True)
                    self._set_state(AssistantState.ERROR, "Cloud Query Error")

            threading.Thread(target=_cloud_text_worker, daemon=True, name="AURA_CloudTextThread").start()
            return

        self._set_state(AssistantState.PROCESSING, "Thinking..." if not speak else "Thinking locally...")

        def _worker():
            try:
                streamed_any = [False]

                def _on_chunk(chunk_bytes: bytes):
                    if not chunk_bytes or not speak:
                        return
                    if not streamed_any[0]:
                        streamed_any[0] = True
                        self._set_state(AssistantState.SPEAKING, "Speaking (Local)...")
                        self.chime_player.play_answer_ready()
                    self.audio_player.play_chunk(chunk_bytes)

                def _on_token(partial_text: str):
                    if partial_text and self.on_answer_streaming:
                        self.on_answer_streaming(partial_text)

                _, assistant_text, pcm_audio = self.local_engine.process_text_query(
                    clean,
                    speak=speak,
                    on_chunk=_on_chunk if speak else None,
                    on_text_token=_on_token,
                )

                if assistant_text:
                    if self.on_answer_transcribed:
                        self.on_answer_transcribed(assistant_text)
                    try:
                        from history.history_manager import history_manager
                        history_manager.add_entry(question=clean, answer=assistant_text)
                    except Exception:
                        pass

                if speak and pcm_audio and not streamed_any[0]:
                    self._set_state(AssistantState.SPEAKING, "Speaking (Local)...")
                    self.audio_player.play_chunk(pcm_audio)
                    self.audio_player.mark_stream_complete()
                elif speak and streamed_any[0]:
                    self.audio_player.mark_stream_complete()
                else:
                    self._set_state(AssistantState.IDLE, "Ready (Local)" if engine_mode == "local" else "Ready")
            except Exception as ex:
                logger.error("Error processing typed text query: %s", ex, exc_info=True)
                self._set_state(AssistantState.ERROR, "Query Error")

        threading.Thread(target=_worker, daemon=True, name="AURA_TextQueryThread").start()

    def emergency_stop(self):
        """Immediately stop all recording, generation, and audio playback."""
        logger.info("EMERGENCY STOP TRIGGERED.")
        if self._state == AssistantState.LISTENING:
            self.microphone.end_recording_turn()
        else:
            self.microphone.stop()
        self._cancel_processing_watchdog()
        self.audio_player.interrupt()
        self.chime_player.stop()
        wasapi_ducker.restore()
        self.session_manager.cancel_turn()
        self.session_manager.reset_context()
        perf_monitor.end_turn()
        self._set_state(AssistantState.IDLE, "Stopped")

    def replay_last_response(self) -> bool:
        """Replay the most recent vocal response."""
        if self._state in (AssistantState.LISTENING, AssistantState.PROCESSING):
            logger.info("Cannot replay audio during active input or processing.")
            return False
        if self.audio_player.replay_last_audio():
            self._set_state(AssistantState.SPEAKING, "Speaking...")
            return True
        return False

    def on_answer_ready(self):
        """Invoked when Gemini Live delivers an answer response."""
        logger.info("Controller: Answer ready notification received.")
        if self._state == AssistantState.PROCESSING:
            self._set_state(AssistantState.SPEAKING, "Speaking...")
        self.chime_player.play_answer_ready()

    def reset_topic(self):
        """Stop any active interaction and flush Gemini Live context for a fresh topic."""
        logger.info("Controller: Resetting topic and conversation context.")
        self.emergency_stop()
        if hasattr(self.audio_player, "clear_turn_buffers"):
            self.audio_player.clear_turn_buffers()
        self.session_manager.wake_session()
        self._set_state(AssistantState.IDLE, "Ready")
        import gc
        gc.collect()

    def on_turn_completed(self):
        """Invoked when Gemini Live sends turn_complete signal."""
        logger.info("Turn completed signal received from Gemini. State=%s, Audio playing=%s", self._state.value, self.audio_player.is_playing())
        if not self.audio_player.is_playing():
            if self._state in (AssistantState.PROCESSING, AssistantState.SPEAKING):
                self._set_state(AssistantState.IDLE, "Ready")

    def _on_playback_started(self):
        """Invoked when speaker starts outputting native audio response."""
        if self._state in (AssistantState.PROCESSING, AssistantState.LISTENING):
            self._set_state(AssistantState.SPEAKING, "Speaking...")

    def _on_playback_finished(self):
        """Invoked when audio playback has completely drained."""
        logger.info("Turn playback finished.")
        perf_monitor.end_turn()
        if self._state in (AssistantState.SPEAKING, AssistantState.PROCESSING):
            self._set_state(AssistantState.IDLE, "Ready")

    def _run_cloud_rest_fallback(self, prompt_text: str) -> Optional[str]:
        """Fallback Gemini REST text + multimodal tool loop when Live WebSocket is unavailable."""
        api_key = self.session_manager.credential_manager.get_api_key()
        if not api_key:
            return None
        try:
            from google import genai
            from google.genai import types
            from ai.system_actions import action_dispatcher
            from ai.prompt_config import build_system_instruction

            client = genai.Client(api_key=api_key)
            cfg = types.GenerateContentConfig(
                system_instruction=build_system_instruction(),
                tools=[action_dispatcher.get_gemini_tool_declarations()],
                temperature=0.2,
                max_output_tokens=400,
            )
            contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)])]

            for _ in range(3):
                resp = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=contents,
                    config=cfg,
                )
                fcs = getattr(resp, "function_calls", None) or []
                if not fcs:
                    txt = (getattr(resp, "text", None) or "").strip()
                    return txt or None

                cand = resp.candidates[0] if getattr(resp, "candidates", None) else None
                if cand and cand.content:
                    contents.append(cand.content)

                tool_parts = []
                for fc in fcs:
                    out = action_dispatcher.execute_tool_call(fc.name, dict(fc.args or {}))
                    img_bytes = out.pop("_image_bytes", None) if isinstance(out, dict) else None
                    tool_parts.append(types.Part.from_function_response(name=fc.name, response=out))
                    if img_bytes:
                        tool_parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))
                contents.append(types.Content(role="user", parts=tool_parts))
        except Exception as rest_err:
            logger.warning("Cloud REST fallback failed: %s", rest_err)
        return None

    def _on_connection_state_changed(self, conn_state: str, detail: str):
        """Invoked by GeminiSessionManager when WebSocket state changes."""
        if conn_state == "TOOL_ACTIVE":
            if self._state == AssistantState.PROCESSING:
                self._start_processing_watchdog(20.0)
            return
        if conn_state == "CONNECTED":
            if self._state in (AssistantState.RECONNECTING, AssistantState.ERROR):
                self._set_state(AssistantState.IDLE, "Ready")
        elif conn_state == "STANDBY":
            if self._state == AssistantState.IDLE:
                self._set_state(AssistantState.IDLE, "Standby (Sleeping)")
        elif conn_state == "RECONNECTING":
            if self._state != AssistantState.LISTENING:
                self._set_state(AssistantState.RECONNECTING, detail)
        elif conn_state == "ERROR":
            self._set_state(AssistantState.ERROR, detail)
        elif conn_state == "DISCONNECTED":
            if self._state != AssistantState.IDLE:
                self._set_state(AssistantState.IDLE, "Offline")

