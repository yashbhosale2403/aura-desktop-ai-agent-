"""
Unit & Integration Tests for Agentic System Actions, Offline LLM Intelligence,
STT Homophone Correction, and Cloud Tool Calling.
"""

import re
import pytest
from unittest.mock import patch
from pathlib import Path
from ai.system_actions import SystemActionDispatcher, action_dispatcher
from ai.local_engine import LocalAIEngine, local_engine
from ai.prompt_config import build_live_config


def test_offline_llm_general_knowledge_and_conversation():
    """Verify real built-in offline LLM answers general knowledge & social prompts (no canned debug text)."""
    r_pm = local_engine.generate_response("Who is Prime Minister of India?")
    assert "modi" in r_pm.lower(), f"Expected real factual answer, got: {r_pm}"
    assert "i heard you say" not in r_pm.lower()

    r_sci = local_engine.generate_response("What is photosynthesis?")
    assert any(k in r_sci.lower() for k in ("plant", "light", "energy", "chlorophyll")), f"Got: {r_sci}"

    r_meet = local_engine.generate_response("Nice to meet you.")
    # The real model samples at temperature 0.2, so the wording varies between runs
    # ("Nice to meet you too!" / "Hello! How can I assist you today?" / "You too! How can I
    # assist you today?"); any friendly reply is right.
    assert re.search(r"\b(meet|pleasure|nice|glad|hello|hi|hey|welcome|you too|assist|help)\b",
                     r_meet.lower()), f"Got: {r_meet}"
    assert "offline engine received" not in r_meet.lower()
    assert "i heard you say" not in r_meet.lower()


def test_local_engine_llm_eviction():
    """Verify both Whisper and LLM evict cleanly to 0 MB overhead when switching to Cloud mode."""
    engine = LocalAIEngine()
    assert not engine.is_loaded()
    assert engine.load_model()
    assert engine.load_llm()
    assert engine.is_loaded()
    engine.unload_model()
    assert not engine.is_loaded()
    assert engine._llm_model is None
    assert engine._whisper_model is None


def test_time_and_date_queries():
    """Verify time and date queries return real values."""
    time_resp = local_engine.generate_response("what is time right now")
    assert "current time is" in time_resp.lower()

    date_resp = local_engine.generate_response("what is today's date")
    assert "today is" in date_resp.lower()


@patch("os.startfile")
def test_open_folders_including_stt_homophones(mock_startfile):
    """Verify open folder actions including STT slips like 'Open downward folder.'."""
    success, reply = action_dispatcher.open_folder("downloads")
    assert success is True
    assert "Downloads folder" in reply
    assert mock_startfile.called

    mock_startfile.reset_mock()
    reply_slip = action_dispatcher.parse_and_execute("Open downward folder.")
    assert reply_slip is not None
    assert "Downloads folder" in reply_slip
    assert mock_startfile.called


@patch("os.startfile")
def test_search_and_open_file_in_temp_downloads(mock_startfile, tmp_path):
    """Verify searching and opening a matching PDF file."""
    downloads_dir = tmp_path / "Downloads"
    downloads_dir.mkdir()
    sample_pdf = downloads_dir / "Semester_Result_2026.pdf"
    sample_pdf.write_bytes(b"%PDF-1.4 test")

    with patch.object(Path, "home", return_value=tmp_path):
        ok, msg = action_dispatcher.search_and_open_file("open result pdf from file")
        assert ok is True
        assert "Semester_Result_2026.pdf" in msg
        mock_startfile.assert_called_once_with(str(sample_pdf))


@patch("subprocess.Popen")
@patch("webbrowser.open")
def test_open_applications(mock_web, mock_popen):
    """Verify opening Edge, Chrome, Notepad, Calculator."""
    s1, r1 = action_dispatcher.open_application("edge")
    assert s1 is True
    assert "Microsoft Edge" in r1

    s2, r2 = action_dispatcher.open_application("notepad")
    assert s2 is True
    assert "Notepad" in r2

    s3, r3 = action_dispatcher.open_application("calculator")
    assert s3 is True
    assert "Calculator" in r3


@patch("webbrowser.open")
def test_open_youtube_and_search(mock_web):
    """Verify opening YouTube and executing searches."""
    s1, r1 = action_dispatcher.open_url_or_search("open youtube", site="youtube")
    assert s1 is True
    assert "Opening YouTube" in r1
    mock_web.assert_called_with("https://www.youtube.com")

    s2, r2 = action_dispatcher.open_url_or_search("search youtube for python tutorial", site="youtube")
    assert s2 is True
    assert "python tutorial" in r2
    assert "youtube.com/results" in mock_web.call_args[0][0]


def test_agentic_parser_and_cloud_tools():
    """Verify Cloud Live config includes desktop tool declarations and execute_tool_call works."""
    cfg = build_live_config()
    assert cfg.tools and len(cfg.tools) == 1
    names = [fn.name for fn in cfg.tools[0].function_declarations]
    for expected in (
        "open_folder",
        "search_and_open_file",
        "open_application",
        "open_url_or_search",
        "get_system_info",
        "read_clipboard",
        "capture_screen_for_vision",
    ):
        assert expected in names

    with patch("os.startfile"):
        res = action_dispatcher.execute_tool_call("open_folder", {"folder_name": "downloads"})
        assert res["success"] is True
        assert "Downloads folder" in res["message"]

    res_time = action_dispatcher.execute_tool_call("get_system_info", {"metric": "time"})
    assert res_time["success"] is True
    assert "current time is" in res_time["message"].lower()


def test_piper_neural_tts_and_clipboard_and_screen_vision():
    """Verify Piper ONNX 24kHz TTS, clipboard tool, screen capture JPEG, and Num / label polish."""
    engine = LocalAIEngine()
    assert engine.load_tts(), "Piper neural TTS should load cleanly."
    pcm = engine.synthesize("Hello from Piper neural voice.", target_sample_rate=24000)
    assert isinstance(pcm, bytes) and len(pcm) > 10000
    engine.unload_model()
    assert not engine.is_loaded()
    assert engine._piper_voice is None

    # Clipboard tool
    with patch.object(SystemActionDispatcher, "get_clipboard_text_raw", return_value="ModuleNotFoundError: No module named foo"):
        clip_res = action_dispatcher.execute_tool_call("read_clipboard", {})
        assert clip_res["success"] is True
        assert "ModuleNotFoundError" in clip_res["clipboard_text"]

    # Screen vision capture tool
    from PIL import Image
    fake_img = Image.new("RGB", (640, 480), color=(30, 30, 40))
    with patch("PIL.ImageGrab.grab", return_value=fake_img):
        vis_res = action_dispatcher.execute_tool_call("capture_screen_for_vision", {"focus": "full"})
        assert vis_res["success"] is True
        assert isinstance(vis_res.get("_image_bytes"), bytes) and len(vis_res["_image_bytes"]) > 1000

    # Key label polish (0x6F -> Num /)
    from keyboard.key_detector import get_key_name
    assert get_key_name(0x6F) == "Num /"
    assert get_key_name(0x6A) == "Num *"


def test_voice_and_cloud_timers(tmp_path, monkeypatch):
    """Verify voice/text timer parsing, Cloud set_timer tool declaration, and handler invocation.
    "Remind me in 10 seconds…" is a saved reminder now (it survives a restart), not a countdown."""
    import productivity.hub as hub_mod
    import productivity.tasks as tasks_mod
    from productivity.hub import NullUI, ProductivityHub, set_hub
    from productivity.tasks import TaskStore
    store = TaskStore(tmp_path / "tasks.json")
    monkeypatch.setattr(tasks_mod, "task_store", store)
    monkeypatch.setattr(hub_mod, "task_store", store)
    previous_hub = hub_mod._hub
    set_hub(ProductivityHub(ui=NullUI()))
    cfg = build_live_config()
    names = [fn.name for fn in cfg.tools[0].function_declarations]
    assert "set_timer" in names

    scheduled = []
    action_dispatcher.set_timer_handler(lambda secs, lbl: scheduled.append((secs, lbl)))
    try:
        r1 = action_dispatcher.parse_and_execute("Set a 5 minute timer")
        assert r1 is not None and "5 minute" in r1.lower()
        assert len(scheduled) == 1
        assert scheduled[0][0] == 300.0

        r2 = action_dispatcher.parse_and_execute("Remind me in 10 seconds to check build")
        assert r2 is not None and "check build in 10 seconds" in r2.lower()  # survives the clock ticking over
        assert [r["text"] for r in store.list_reminders()] == ["check build"]
        assert len(scheduled) == 1

        res_tool = action_dispatcher.execute_tool_call("set_timer", {"duration_seconds": 45, "label": "Tea break"})
        assert res_tool["success"] is True
        assert scheduled[1] == (45.0, "Tea break")
    finally:
        set_hub(previous_hub)
        action_dispatcher._timer_handler = None


def test_offline_winrt_screen_ocr_and_read_screen():
    """Verify 100% offline Windows.Media.Ocr.OcrEngine extracts text from a captured window frame."""
    from PIL import Image, ImageDraw
    import io

    img = Image.new("RGB", (900, 220), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((40, 80), "ModuleNotFoundError: No module named torch", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    fake_jpeg = buf.getvalue()

    with patch.object(SystemActionDispatcher, "capture_screen_context", return_value=(True, "TerminalWindow", fake_jpeg)):
        ok, win_title, extracted = action_dispatcher.ocr_screen_text(focus="active")
        assert ok is True
        assert win_title == "TerminalWindow"
        assert "modulenotfounderror" in extracted.lower() or "torch" in extracted.lower(), f"Got OCR text: {extracted}"

        direct = action_dispatcher.parse_and_execute("read my screen")
        assert direct is not None and "TerminalWindow" in direct

        # Verify analytical query like "Read my screen and tell me..." injects OCR & system grounding rule
        engine = LocalAIEngine()
        q = "Read my screen and tell me what error is shown."
        assert engine._is_screen_query(q) is True
        msgs = engine._prepare_llm_messages(q)
        sys_msg = msgs[0]["content"]
        usr_msg = msgs[-1]["content"]
        assert "LIVE SCREEN OCR TEXT" in sys_msg
        assert "NEVER claim" in sys_msg
        assert "[Active Window: 'TerminalWindow']" in usr_msg
        assert "No module named torch" in usr_msg or "torch" in usr_msg.lower()


def test_capture_skips_aura_foreground_window():
    """Verify _find_target_window skips AURA, toolwindows, and overlay 'Status' windows to find Edge."""
    import ctypes
    titles = {
        101: "AURA - Voice Intelligence",
        102: "Status",
        103: "(33) FLYING A PLANE IS NOT THAT EASY! - Microsoft Edge",
    }
    nxt_map = {101: 102, 102: 103, 103: 0}
    ex_styles = {101: 0, 102: 0x00000080, 103: 0}

    class FakeUser32:
        def GetForegroundWindow(self): return 101
        def GetTopWindow(self, _): return 101
        def GetWindow(self, h, _): return nxt_map.get(h, 0)
        def IsWindowVisible(self, h): return True
        def IsIconic(self, h): return False
        def GetWindowLongW(self, h, _): return ex_styles.get(h, 0)
        def GetWindowThreadProcessId(self, h, ref): return 1
        def GetWindowTextLengthW(self, h): return len(titles.get(h, ""))
        def GetWindowTextW(self, h, buf, n):
            t = titles.get(h, "")
            buf.value = t
            return len(t)
        def GetWindowRect(self, h, ref):
            obj = ctypes.cast(ref, ctypes.POINTER(ctypes.wintypes.RECT)).contents
            obj.left, obj.top, obj.right, obj.bottom = 0, 0, 1280, 800
            return 1

    with patch.object(ctypes, "windll", create=True) as mock_windll:
        mock_windll.user32 = FakeUser32()
        mock_windll.dwmapi = None
        hwnd, title, bbox = SystemActionDispatcher._find_target_window(focus="active")
        assert hwnd == 103
        assert "Edge" in title
        assert bbox == (0, 0, 1280, 800)


def test_ocr_falls_back_to_full_screen_when_active_blank():
    """Verify ocr_screen_text falls back to ImageGrab/full screen if PrintWindow returns blank text."""
    from PIL import Image, ImageDraw
    import io

    blank_img = Image.new("RGB", (600, 300), color=(0, 0, 0))
    b_blank = io.BytesIO()
    blank_img.save(b_blank, format="PNG")

    rich_img = Image.new("RGB", (900, 240), color=(255, 255, 255))
    draw = ImageDraw.Draw(rich_img)
    draw.text((40, 80), "FLYING A PLANE 3,738,504 views", fill=(0, 0, 0))
    b_rich = io.BytesIO()
    rich_img.save(b_rich, format="PNG")

    def fake_capture(focus="active", max_width=1920, quality=95, image_format="PNG", use_printwindow=True):
        if focus == "full":
            return True, "Desktop Screen", b_rich.getvalue()
        return True, "Status", b_blank.getvalue()

    with patch.object(SystemActionDispatcher, "capture_screen_context", side_effect=fake_capture):
        ok, win_title, extracted = action_dispatcher.ocr_screen_text()
        assert ok is True
        assert win_title == "Desktop Screen"
        assert "flying" in extracted.lower() or "3,738,504" in extracted.lower() or "views" in extracted.lower(), f"Got: {extracted}"


def test_silent_text_query_and_live_streaming(qapp):
    """Verify live LLM text streaming, silent text query execution (0 TTS audio), and MainWindow text bar."""
    from unittest.mock import MagicMock
    from controllers.push_to_talk import PushToTalkController
    from settings.settings_manager import settings_manager
    from ui.main_window import MainWindow

    streamed_updates = []
    engine = LocalAIEngine()
    user_txt, ans_txt, pcm = engine.process_text_query(
        "What is 15 percent of 200?",
        speak=False,
        on_text_token=lambda p: streamed_updates.append(p),
    )
    assert ans_txt == "15 percent of 200 is 30."
    assert pcm == b""
    assert streamed_updates and streamed_updates[-1] == "15 percent of 200 is 30."

    # Verify controller submit_text_query in silent local mode skips audio_player playback
    orig_mode = settings_manager.get("ai.engine_mode", "cloud")
    settings_manager.set("ai.engine_mode", "local")
    try:
        mock_mic = MagicMock()
        mock_audio = MagicMock()
        mock_session = MagicMock()
        mock_session.is_ready.return_value = False
        mock_chime = MagicMock()
        seen_q, seen_a = [], []

        ctrl = PushToTalkController(
            microphone=mock_mic,
            audio_player=mock_audio,
            session_manager=mock_session,
            on_state_changed=lambda s, m: None,
            chime_player=mock_chime,
            on_question_transcribed=lambda t: seen_q.append(t),
            on_answer_transcribed=lambda t: seen_a.append(t),
            on_answer_streaming=lambda t: None,
        )
        ctrl.submit_text_query("What is 10 plus 20?", speak=False)

        # Wait briefly for worker thread to finish
        import time
        deadline = time.time() + 5.0
        while not seen_a and time.time() < deadline:
            qapp.processEvents()
            time.sleep(0.05)

        assert seen_q == ["What is 10 plus 20?"]
        assert seen_a and "30" in seen_a[0]
        assert not mock_audio.play_chunk.called

        # Verify MainWindow text bar & live streaming display
        win = MainWindow(ctrl)
        try:
            emitted = []
            win.text_query_submitted.connect(lambda txt, spk: emitted.append((txt, spk)))
            assert win.btn_text_voice_toggle.isChecked() is False  # defaults to Silent
            win.text_input.setText("What is 2 plus 2?")
            win._on_text_query_submit()
            assert emitted == [("What is 2 plus 2?", False)]
            assert win.text_input.text() == ""

            win.stream_answer_text("The answer is ")
            assert "The answer is" in win.a_text_lbl.text()
            win.set_answer_text("The answer is 4.")
            assert "The answer is 4." in win._raw_answer_text
        finally:
            win.close()
    finally:
        settings_manager.set("ai.engine_mode", orig_mode)


def test_chrome_routing_selection_power_and_lite_fallback(tmp_path):
    """Verify #1 Chrome app routing, #2.2 selection capture/injection, #2.6 system_control, and #2.7 Lite/voice options."""
    from settings.settings_manager import settings_manager
    from ai.local_engine import LOCAL_PIPER_VOICES, get_local_piper_voice_info, LITE_LLM_REPO, LITE_LLM_FILENAME

    # 1. Chrome routing MUST launch Chrome instead of searching Google for "can you"
    with patch("subprocess.Popen") as mock_popen, patch("webbrowser.open") as mock_web:
        reply = action_dispatcher.parse_and_execute("Can you open Google Chrome?")
        assert reply is not None
        assert "Google Chrome" in reply
        assert mock_popen.called
        assert not mock_web.called

    # 2.2 Highlighted Selection capture & LLM prompt injection
    with patch.object(SystemActionDispatcher, "capture_selected_text", return_value="ZeroDivisionError: division by zero"):
        eng = LocalAIEngine()
        msgs = eng._prepare_llm_messages("Explain my selection")
        assert "ZeroDivisionError" in msgs[-1]["content"]
        tool_sel = action_dispatcher.execute_tool_call("read_selection", {})
        assert tool_sel["success"] is True
        assert "ZeroDivisionError" in tool_sel["selected_text"]

    # 2.6 Power, Screenshot, Lock, Minimize, Dark/Light & Cloud declarations
    cfg = build_live_config()
    tool_names = [fn.name for fn in cfg.tools[0].function_declarations]
    assert "read_selection" in tool_names
    assert "system_control" in tool_names

    fake_png = b"\x89PNG\r\n\x1a\nfake"
    with patch.object(Path, "home", return_value=tmp_path), \
         patch.object(SystemActionDispatcher, "capture_screen_context", return_value=(True, "Desktop", fake_png)):
        r_shot = action_dispatcher.parse_and_execute("take a screenshot")
        assert r_shot is not None and "Saved screenshot" in r_shot
        r_cap = action_dispatcher.parse_and_execute("screen capture")
        assert r_cap is not None and "Saved screenshot" in r_cap
        saved_files = list((tmp_path / "Pictures" / "Screenshots").glob("AURA_Screenshot_*.png"))
        assert len(saved_files) >= 1

    with patch.object(SystemActionDispatcher, "system_control", return_value=(True, "Locking your PC.")) as mock_ctrl:
        r_lock = action_dispatcher.parse_and_execute("lock my computer")
        assert r_lock == "Locking your PC."
        mock_ctrl.assert_called_with("lock")

    with patch.object(SystemActionDispatcher, "system_control", return_value=(True, "Switched Windows to dark mode.")) as mock_ctrl:
        r_dark = action_dispatcher.parse_and_execute("switch to dark mode")
        assert r_dark == "Switched Windows to dark mode."
        mock_ctrl.assert_called_with("dark_mode")

    # 2.7 Lite 0.5B fallback & selectable Piper voices
    assert "en_US-ryan-medium" in LOCAL_PIPER_VOICES
    assert get_local_piper_voice_info("en_US-ryan-medium")["id"] == "en_US-ryan-medium"

    orig_size = settings_manager.get("ai.local_llm_size", "auto")
    try:
        settings_manager.set("ai.local_llm_size", "auto", auto_save=False)
        eng2 = LocalAIEngine()
        called_repos = []

        def fake_try_load(repo, fn, threads, label):
            called_repos.append((repo, fn, label))
            if repo != LITE_LLM_REPO:
                raise RuntimeError("Out of commit memory")
            eng2._llm_model = object()
            eng2._loaded_llm_tier = label
            return True

        with patch.object(LocalAIEngine, "_get_available_commit_mb", return_value=2048.0), \
             patch.object(eng2, "_try_load_gguf", side_effect=fake_try_load):
            assert eng2.load_llm() is True
            assert called_repos[0][2] == "1.5B"
            assert called_repos[1] == (LITE_LLM_REPO, LITE_LLM_FILENAME, "0.5B-Lite")
            assert eng2._loaded_llm_tier == "0.5B-Lite"
    finally:
        settings_manager.set("ai.local_llm_size", orig_size, auto_save=False)


def test_offline_gpu_tool_calling_vision_and_eviction(monkeypatch):
    """Verify Vulkan GPU selection, 10-tool OpenAI schemas, offline dynamic tool execution, Pixel Vision, and full eviction."""
    import os
    from unittest.mock import MagicMock
    import ai.local_engine as local_mod

    # 1. Discrete Vulkan GPU preference helper (before llama_cpp loads)
    monkeypatch.delenv("GGML_VK_VISIBLE_DEVICES", raising=False)
    fake_llama_mod = MagicMock()
    fake_llama_mod.llama_supports_gpu_offload.return_value = True
    with patch.object(local_mod, "detect_vulkan_devices", return_value=[(0, 1, "AMD Radeon iGPU"), (1, 2, "NVIDIA RTX 5050")]), \
         patch.dict("sys.modules", {"llama_cpp": fake_llama_mod}):
        layers, gpu_label = local_mod._configure_vulkan_gpu()
        assert layers == -1
        assert "RTX 5050" in gpu_label
        assert os.environ.get("GGML_VK_VISIBLE_DEVICES") == "1"

    # 2. 10-tool OpenAI schemas export
    schemas = action_dispatcher.get_openai_tool_schemas()
    schema_names = {entry["function"]["name"] for entry in schemas if entry.get("type") == "function"}
    expected_tools = {
        "open_folder",
        "search_and_open_file",
        "open_application",
        "open_url_or_search",
        "get_system_info",
        "read_clipboard",
        "read_selection",
        "capture_screen_for_vision",
        "set_timer",
        "system_control",
        "read_document",
        "copy_to_clipboard",
        "replace_selection",
        "save_note",
        "run_macro",
        # productivity tools (productivity/intents.py)
        "add_reminder", "add_todo", "list_tasks", "complete_todo", "paste_from_clipboard_history",
        "window_layout", "search_file_contents", "set_answer_length", "save_answer_to_notes", "daily_digest",
        "calendar", "meeting_notes", "rewrite_selection", "forget_memory", "undo_last_action",
        "confirm_pending_action",
    }
    assert expected_tools == schema_names
    web_schemas = action_dispatcher.get_openai_tool_schemas(include_web=True)
    assert any(s["function"]["name"] == "web_search" for s in web_schemas)

    # 3. _extract_tool_calls supports both OpenAI structured calls and Qwen XML blocks
    xml_msg = {"content": 'Okay\n<tool_call>\n{"name": "open_folder", "arguments": {"folder": "downloads"}}\n</tool_call>'}
    calls, clean_txt = LocalAIEngine._extract_tool_calls(xml_msg)
    assert calls == [("open_folder", {"folder": "downloads"}, "xml_call_0")]
    assert clean_txt == "Okay"

    struct_msg = {
        "content": "",
        "tool_calls": [{"id": "c1", "function": {"name": "get_system_info", "arguments": '{"metric": "battery"}'}}],
    }
    calls2, _ = LocalAIEngine._extract_tool_calls(struct_msg)
    assert calls2 == [("get_system_info", {"metric": "battery"}, "c1")]

    # 4. Dynamic offline tool call loop inside _generate_llm_response
    class FakeToolLLM:
        def __init__(self):
            self.calls = []

        def create_chat_completion(self, messages, **kwargs):
            self.calls.append((messages, kwargs))
            if len(self.calls) == 1:
                assert "tools" in kwargs and 1 <= len(kwargs["tools"]) <= 5
                tool_names = {t["function"]["name"] for t in kwargs["tools"]}
                assert "system_control" in tool_names
                return {
                    "choices": [{
                        "message": {
                            "content": '<tool_call>\n{"name": "system_control", "arguments": {"action": "brightness_set", "value": "60"}}\n</tool_call>'
                        }
                    }]
                }
            return {"choices": [{"message": {"content": "Screen brightness is now set to 60 percent."}}]}

        def close(self):
            self.closed = True

    eng = LocalAIEngine()
    fake_llm = FakeToolLLM()
    eng._llm_model = fake_llm
    eng._loaded_llm_tier = "1.5B"
    eng._is_loaded = True

    with patch.object(action_dispatcher, "execute_tool_call", return_value={"success": True, "message": "Brightness 60%"}) as mock_exec:
        out = eng._generate_llm_response("Could you set my screen brightness to 60?")
        assert out == "Screen brightness is now set to 60 percent."
        mock_exec.assert_called_once_with("system_control", {"action": "brightness_set", "value": "60"})

    # 5. Offline Pixel Vision passes base64 image_url + OCR to _vision_model and unloads cleanly
    class FakeVisionLLM:
        def __init__(self):
            self.messages_seen = None
            self.closed = False

        def create_chat_completion(self, messages, **kwargs):
            self.messages_seen = messages
            return {"choices": [{"message": {"content": "It shows a yellow cargo area in a flight game."}}]}

        def close(self):
            self.closed = True

    fake_vis = FakeVisionLLM()
    eng._vision_model = fake_vis
    eng._vision_handler = object()

    vis_ctx = (True, "YouTube", b"\xff\xd8\xff\xe0fakejpeg")
    with patch.object(action_dispatcher, "capture_screen_context", return_value=vis_ctx), \
         patch.object(action_dispatcher, "_run_winrt_ocr_bytes", return_value="FLYING A PLANE"):
        vis_reply = eng._generate_llm_response("See my screen and tell me what game is showing.")
        assert "flight game" in vis_reply.lower()
        assert fake_vis.messages_seen is not None
        user_content = fake_vis.messages_seen[-1]["content"]
        assert isinstance(user_content, list)
        assert user_content[0]["type"] == "image_url"
        assert user_content[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    eng.unload_model()
    assert eng.is_loaded() is False
    assert eng._llm_model is None
    assert eng._vision_model is None
    assert eng._vision_handler is None
    assert fake_vis.closed is True


def test_phase1_phase2_phase3_optimizations(tmp_path):
    """Verify live date/time grounding, adaptive token budget, VAD STT, 45s Vision cache, multi-step tools, read_document, clipboard write, FTS5 memory, and Settings presets."""
    import zipfile
    import numpy as np
    from unittest.mock import MagicMock
    from history.memory_store import MemoryStore
    from settings.settings_manager import settings_manager
    import ai.local_engine as local_mod

    # 1. Static System Prefix KV Cache + User-Header Date/Time/Window Grounding + Adaptive max_tokens
    eng = LocalAIEngine()
    with patch.object(action_dispatcher, "get_active_window_title", return_value="Visual Studio Code"):
        msgs = eng._prepare_llm_messages("Explain why this error occurs")
    with patch.object(action_dispatcher, "get_active_window_title", return_value="Terminal"):
        msgs2 = eng._prepare_llm_messages("What is TCP?")
    sys_msg = msgs[0]["content"]
    usr_msg = msgs[-1]["content"]
    assert msgs[0]["content"] == msgs2[0]["content"]  # 100% static prefix for llama.cpp KV reuse
    assert "Current Local Date/Time:" in usr_msg
    assert "Visual Studio Code" in usr_msg
    assert "Current Local Date/Time:" not in sys_msg
    assert eng._compute_token_budget("open downloads") == 88
    assert eng._compute_token_budget("Explain why my script failed") == 260
    assert eng._compute_token_budget("how are you", voice_mode=True) == 72
    assert eng._compute_token_budget("summarize my notes", voice_mode=True) == 220

    # 2. Silero VAD filter + Dynamic Active Window STT conditioning
    class FakeWhisper:
        def __init__(self):
            self.kwargs = None

        def transcribe(self, audio, **kwargs):
            self.kwargs = kwargs
            seg = MagicMock()
            seg.text = "hello world"
            return [seg], None

    fw = FakeWhisper()
    eng._whisper_model = fw
    pcm = (np.ones(4000, dtype=np.int16) * 500).tobytes()
    with patch.object(action_dispatcher, "get_active_window_title", return_value="PowerShell"):
        out_stt = eng.transcribe(pcm)
    assert out_stt == "hello world"
    assert fw.kwargs.get("vad_filter") is True
    assert "PowerShell" in fw.kwargs.get("initial_prompt", "")

    # 3. 45s Vision Frame TTL cache on follow-up questions
    class FakeVisionFollowup:
        def __init__(self):
            self.calls = 0

        def create_chat_completion(self, messages, **kwargs):
            self.calls += 1
            return {"choices": [{"message": {"content": f"Answer #{self.calls}"}}]}

    eng._vision_model = FakeVisionFollowup()
    vis_ctx = (True, "Browser", b"\xff\xd8\xff\xe0fakejpeg")
    with patch.object(action_dispatcher, "capture_screen_context", return_value=vis_ctx) as mock_cap, \
         patch.object(action_dispatcher, "_run_winrt_ocr_bytes", return_value="Dashboard"):
        a1 = eng._answer_screen_with_vision("See my screen right now")
        a2 = eng._answer_screen_with_vision("What else is on the bottom right?")
        assert a1 == "Answer #1"
        assert a2 == "Answer #2"
        assert mock_cap.call_count == 1  # Second turn reused 45s cached frame cleanly

    # 4. Multi-step (chained) tool loop preserving tool_calls + native assistant turn
    class FakeChainedToolLLM:
        def __init__(self):
            self.round = 0

        def create_chat_completion(self, messages, **kwargs):
            self.round += 1
            if self.round == 1:
                return {
                    "choices": [{
                        "message": {
                            "content": "",
                            "tool_calls": [{"id": "t1", "function": {"name": "read_document", "arguments": '{"query_or_path": "notes.txt"}'}}],
                        }
                    }]
                }
            if self.round == 2:
                return {
                    "choices": [{
                        "message": {
                            "content": "",
                            "tool_calls": [{"id": "t2", "function": {"name": "copy_to_clipboard", "arguments": '{"text": "Summary copied"}'}}],
                        }
                    }]
                }
            return {"choices": [{"message": {"content": "I read notes.txt and copied the summary to your clipboard."}}]}

    eng._llm_model = FakeChainedToolLLM()
    eng._vision_model = None
    eng._loaded_llm_tier = "4B-Balanced"
    eng._is_loaded = True
    exec_seq = []

    def fake_exec(name, args):
        exec_seq.append((name, args))
        if name == "read_document":
            return {"success": True, "document_text": "Meeting at 3 PM."}
        return {"success": True, "message": "Copied to clipboard."}

    with patch.object(action_dispatcher, "execute_tool_call", side_effect=fake_exec):
        chain_reply = eng._generate_llm_response("Read my notes.txt and copy a summary to clipboard")
    assert "copied" in chain_reply.lower()
    assert exec_seq == [
        ("read_document", {"query_or_path": "notes.txt"}),
        ("copy_to_clipboard", {"text": "Summary copied"}),
    ]

    # 5. Single-Slot GPU Swap closes idle Vision model before loading heavy 4B tier
    fake_vis_handle = MagicMock()
    eng._vision_model = fake_vis_handle
    fake_llama_cls = MagicMock(return_value=MagicMock())
    fake_llama_mod = MagicMock(Llama=fake_llama_cls, llama_supports_gpu_offload=lambda: False)
    fake_hf_mod = MagicMock(hf_hub_download=lambda **kw: str(tmp_path / "model.gguf"))
    with patch.dict("sys.modules", {"llama_cpp": fake_llama_mod, "huggingface_hub": fake_hf_mod}):
        assert eng._try_load_gguf("repo", "file.gguf", 4, "4B-Balanced") is True
    fake_vis_handle.close.assert_called_once()
    assert eng._vision_model is None

    # 6. read_document (.txt + .docx) & copy_to_clipboard
    # Files only open from the user's Downloads/Documents/Desktop, so use a fake home's Documents.
    fake_home = tmp_path / "home"
    docs_dir = fake_home / "Documents"
    docs_dir.mkdir(parents=True)
    txt_file = docs_dir / "alpha_report.txt"
    txt_file.write_text("Project AURA status is green.", encoding="utf-8")
    docx_file = docs_dir / "sample.docx"
    with zipfile.ZipFile(str(docx_file), "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Hello from DOCX paragraph.</w:t></w:r></w:p></w:body></w:document>",
        )
    outside_file = tmp_path / "outside_secret.txt"
    outside_file.write_text("should not be read", encoding="utf-8")

    with patch.object(Path, "home", return_value=fake_home), patch.dict("os.environ", {}, clear=False) as env:
        for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            env.pop(var, None)
        ok_txt, content_txt = action_dispatcher.read_document(str(txt_file))
        assert ok_txt is True and "Project AURA status is green" in content_txt

        ok_docx, content_docx = action_dispatcher.read_document(str(docx_file))
        assert ok_docx is True and "Hello from DOCX paragraph." in content_docx

        # A full path outside those folders is refused, not read
        ok_out, msg_out = action_dispatcher.read_document(str(outside_file))
        assert ok_out is False and "should not be read" not in msg_out

    with patch.object(SystemActionDispatcher, "set_clipboard_text_raw", return_value=True) as mock_set_cb:
        ok_cp, msg_cp = action_dispatcher.copy_to_clipboard("Test clipboard copy")
        assert ok_cp is True and "Copied to your clipboard" in msg_cp
        mock_set_cb.assert_called_once_with("Test clipboard copy")

    # 7. Persistent SQLite FTS5 MemoryStore (index, fact priority recall, clear)
    mem = MemoryStore(db_path=tmp_path / "aura_memory_test.db")
    assert mem.index_turn("What editor do I use for Python?", "You use Neovim with LSP.") is True
    assert mem.save_fact("Preferred terminal theme is Dark Violet.") is True
    hits = mem.recall("editor Python")
    assert len(hits) >= 1 and "Neovim" in hits[0]["answer"]
    assert mem.count() == 2
    mem.clear()
    assert mem.count() == 0

    # 8. Catalog tiers & Settings UI presets/dropdowns
    assert "small.en" in local_mod.LOCAL_WHISPER_MODELS
    assert isinstance(local_mod.get_cached_llm_summary().get("cached"), dict)
    from PySide6.QtWidgets import QApplication
    from ui.settings_window import SettingsDialog
    from keyboard.shortcut_manager import ShortcutManager
    app = QApplication.instance() or QApplication([])
    cred_mock = MagicMock()
    cred_mock.get_api_key.return_value = None
    cred_mock.is_api_key_configured.return_value = False
    win = SettingsDialog(
        shortcut_manager=ShortcutManager(),
        microphone=MagicMock(),
        audio_player=MagicMock(),
        credential_manager=cred_mock,
    )
    try:
        llm_tiers = [win.combo_local_llm.itemData(i) for i in range(win.combo_local_llm.count())]
        assert {"auto", "balanced", "pro", "vision", "vision_pro", "standard", "lite"}.issubset(set(llm_tiers))
        wh_tiers = [win.combo_local_whisper.itemData(i) for i in range(win.combo_local_whisper.count())]
        assert {"base.en", "small.en", "distil-small.en", "distil-medium.en"} == set(wh_tiers)
        assert hasattr(win, "chk_offline_web")
    finally:
        win.close()


def test_all_seven_aura_upgrades(tmp_path):
    """Verify OS volume/media/window controls, save_note, replace_selection, macros, model manager, spotlight, wake word, and CI file."""
    from unittest.mock import MagicMock
    from PySide6.QtWidgets import QApplication
    from ai.macros import MacroManager
    from audio.wake_word import WakeWordDetector
    from ui.spotlight_window import SpotlightOverlay
    from ui.model_manager_dialog import ModelManagerDialog, MacroEditorDialog
    from ui.settings_window import SettingsDialog
    from keyboard.shortcut_manager import ShortcutManager
    import ai.local_engine as local_mod

    # 1. OS Audio, Media, & Window Snap/Max/Min/Close controls
    with patch.object(SystemActionDispatcher, "_tap_vk") as mock_tap:
        assert "Turned volume up" in action_dispatcher.parse_and_execute("volume up")
        assert "Toggled audio mute" in action_dispatcher.parse_and_execute("mute volume")
        assert "Skipped to the next track" in action_dispatcher.parse_and_execute("next song")
        assert "Toggled media playback" in action_dispatcher.parse_and_execute("pause music")
        ok_vs, msg_vs = action_dispatcher.system_control("volume_set", "40")
        assert ok_vs is True and "40 percent" in msg_vs
        assert mock_tap.called

    with patch.object(SystemActionDispatcher, "_find_target_window", return_value=(12345, "Notepad", None)), \
         patch("ctypes.windll.user32.ShowWindow", return_value=1) as mock_sw, \
         patch("ctypes.windll.user32.PostMessageW", return_value=1) as mock_pm:
        assert "Maximized 'Notepad'" in action_dispatcher.parse_and_execute("maximize active window")
        assert "Minimized 'Notepad'" in action_dispatcher.parse_and_execute("minimize active window")
        from productivity.undo import confirmation_gate
        assert action_dispatcher.parse_and_execute("close active window").startswith("Close “Notepad”?")
        mock_pm.assert_not_called()  # nothing closes before a yes
        ok_close, msg_close = confirmation_gate.confirm()
        assert ok_close is True and "Closed 'Notepad'" in msg_close
        assert mock_sw.call_count == 2
        mock_pm.assert_called_once()

    # 2. Quick Note tool & Inline Selection Replacement tool
    notes_dir = tmp_path / "AURA_Notes"
    ok_n, msg_n = action_dispatcher.save_note("Remember to benchmark 4B model", title="Benchmark", notes_dir=notes_dir)
    assert ok_n is True and len(list(notes_dir.glob("*.md"))) == 1
    with patch.object(SystemActionDispatcher, "replace_selection_with_text", return_value=True) as mock_rep:
        res_rep = action_dispatcher.execute_tool_call("replace_selection", {"text": "Polished text."})
        assert res_rep["success"] is True
        mock_rep.assert_called_once_with("Polished text.")

    # 3. Custom Voice Macros engine
    mm = MacroManager(file_path=tmp_path / "macros.json")
    assert mm.save_macro(
        "study mode",
        ["start study mode", "study time"],
        [{"tool": "get_system_info", "args": {"metric": "date"}}],
    )
    ok_m, msg_m = mm.run_macro_by_name("start study mode", action_dispatcher)
    assert ok_m is True and "study mode" in msg_m
    assert mm.delete_macro("study mode") is True

    # 4. Model Manager Catalog, Inventory, & Delete protection
    inv = local_mod.get_detailed_model_inventory()
    inv_ids = {item["id"] for item in inv}
    assert {"lite", "standard", "balanced", "pro", "vision", "vision_pro", "base.en", "small.en"}.issubset(inv_ids)

    # 5. Spotlight Overlay UI
    app = QApplication.instance() or QApplication([])
    spot = SpotlightOverlay()
    submitted = []
    spot.query_submitted.connect(lambda q, s: submitted.append((q, s)))
    spot.input_box.setText("Check my CPU usage")
    spot._on_submit()
    assert submitted == [("Check my CPU usage", False)]
    spot.set_final_answer("CPU usage is 12%.")
    assert spot.answer_view.toPlainText() == "CPU usage is 12%."
    spot.close()

    # 6. Opt-In Wake Word detector (strict off by default)
    assert WakeWordDetector.matches_wake_phrase("Hey AURA open downloads") is True
    assert WakeWordDetector.matches_wake_phrase("just talking randomly") is False
    wd = WakeWordDetector(microphone_manager=MagicMock())
    assert wd._enabled is False
    wd.start()
    assert wd._enabled is True
    wd.stop()
    assert wd._enabled is False

    # 7. Settings Model Manager & Macro Editor UIs + CI workflow file present
    cred_mock = MagicMock()
    cred_mock.get_api_key.return_value = None
    cred_mock.is_api_key_configured.return_value = False
    sd = SettingsDialog(ShortcutManager(), MagicMock(), MagicMock(), cred_mock)
    assert hasattr(sd, "btn_manage_models")
    assert hasattr(sd, "btn_manage_macros")
    assert hasattr(sd, "chk_wake_word")
    sd.close()

    mmd = ModelManagerDialog()
    assert mmd.list_models.count() >= 10
    mmd.close()

    med = MacroEditorDialog()
    assert med.list_macros.count() >= 1
    med.close()

    assert (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml").exists()


def test_clean_answer_streaming_and_read_screen_summary(qapp):
    """Verify <think>/<tool_call>/ReAct noise never leaks while streaming and read-screen summarizes cleanly."""
    from unittest.mock import MagicMock
    from ai.local_engine import LocalAIEngine
    from ai.system_actions import SystemActionDispatcher, action_dispatcher
    from controllers.push_to_talk import AssistantState
    from ui.main_window import MainWindow

    # 1. Streaming sanitization suppresses <think>, <tool_call>, and partial tags
    assert LocalAIEngine._sanitize_model_output("<think>internal notes</think>The answer is 42.") == "The answer is 42."
    assert LocalAIEngine._sanitize_model_output("<think>still thinking", partial=True) == ""
    assert LocalAIEngine._sanitize_model_output("<tool_call>{\"name\":\"open_app\"}</tool_call>Done.", partial=False) == "Done."
    assert LocalAIEngine._sanitize_model_output("Thought: check cpu\n\nCPU usage is 12%.") == "CPU usage is 12%."

    # Streaming chunk filter holds back reasoning and only emits clean answer prose
    chunks = [
        {"choices": [{"delta": {"content": "<think>"}}]},
        {"choices": [{"delta": {"content": "let me think about this..."}}]},
        {"choices": [{"delta": {"content": "</think>"}}]},
        {"choices": [{"delta": {"content": "You have Antigravity settings open."}}]},
    ]
    fake_model = MagicMock()
    fake_model.create_chat_completion.return_value = iter(chunks)
    streamed_tokens = []
    streamed_sentences = []
    final = LocalAIEngine._stream_completion_chunks(
        fake_model,
        messages=[{"role": "user", "content": "read my screen"}],
        on_sentence=streamed_sentences.append,
        on_text_token=streamed_tokens.append,
    )
    assert final == "You have Antigravity settings open."
    assert all("<think>" not in tok and "let me think" not in tok for tok in streamed_tokens)
    assert streamed_sentences == ["You have Antigravity settings open."]

    # 2. Clean OCR preview strips IDE menu bar noise
    noisy = "File Edit Selection View Go Run Terminal Help\nAntigravity Settings\nModels: Gemini 4 active"
    cleaned = SystemActionDispatcher._clean_ocr_preview(noisy)
    assert "File Edit Selection" not in cleaned
    assert "Antigravity Settings" in cleaned

    # 3. 'read my screen' skips raw parse_and_execute in process_text_query and summarizes cleanly via LLM
    eng = LocalAIEngine()
    eng._llm_model = MagicMock()
    eng._llm_model.create_chat_completion.return_value = {
        "choices": [{"message": {"content": "The Antigravity IDE Models settings panel is open on screen."}}]
    }
    eng._loaded_llm_tier = ""
    with patch.object(action_dispatcher, "ocr_screen_text", return_value=(True, "Antigravity Settings", noisy)):
        _, ans, _ = eng.process_text_query("read my screen.", speak=False)
    assert "Antigravity IDE" in ans
    assert "File Edit Selection" not in ans

    # 4. MainWindow set_question_text never clobbers already-streamed prose with 'Thinking...'
    mock_ctrl = MagicMock()
    mock_ctrl.current_state = AssistantState.PROCESSING
    mock_ctrl.status_message = "Thinking..."
    mock_ctrl.is_ready.return_value = True
    mock_ctrl.shortcut_manager = MagicMock()
    mock_ctrl.shortcut_manager.get_trigger_display.return_value = "F8"

    win = MainWindow(controller=mock_ctrl)
    try:
        win.stream_answer_text("You have Settings open.")
        win.set_question_text("read my screen.")
        assert "Thinking..." not in win.a_text_lbl.text()
        assert "You have Settings open." in win._raw_answer_text
    finally:
        win.close()


def test_offline_latency_optimizations(tmp_path):
    """Verify intent-gated tool trimming, OCR-first hybrid routing, flash_attn/Q8 KV, 560/896 Vision scaling, and clause TTS streaming."""
    import io
    import base64
    from PIL import Image
    from unittest.mock import MagicMock
    from ai.local_engine import LocalAIEngine, STATIC_SYSTEM_PROMPT

    # 1. Intent-gate tool schemas: normal Q&A sends NO tools; actions attach only 2-5 relevant tools
    assert LocalAIEngine._select_relevant_tool_names("What is photosynthesis?") == []
    assert LocalAIEngine._select_relevant_tool_names("Explain TCP congestion control") == []
    vol_tools = LocalAIEngine._select_relevant_tool_names("Turn volume up to 70")
    assert 1 <= len(vol_tools) <= 4 and "system_control" in vol_tools

    # Normal factual Q&A bypasses synchronous tools pass and streams directly
    eng = LocalAIEngine()
    seen_kwargs = []

    class FakeStreamLLM:
        def create_chat_completion(self, messages, **kwargs):
            seen_kwargs.append((messages, kwargs))
            assert "tools" not in kwargs
            return iter([
                {"choices": [{"delta": {"content": "Photosynthesis converts sunlight into chemical energy, "}}]},
                {"choices": [{"delta": {"content": "keeping plants alive."}}]},
            ])

    eng._llm_model = FakeStreamLLM()
    eng._loaded_llm_tier = "4B-Balanced"
    clauses = []
    reply = eng._generate_llm_response(
        "What is photosynthesis?",
        on_sentence=clauses.append,
        voice_mode=True,
    )
    assert "Photosynthesis converts sunlight into chemical energy," in clauses
    assert "keeping plants alive." in reply
    assert seen_kwargs[0][0][0]["content"] == STATIC_SYSTEM_PROMPT

    # 2. OCR-first hybrid routing skips Vision image encoding when plain screen OCR is rich
    eng2 = LocalAIEngine()
    fake_text_llm = MagicMock()
    fake_text_llm.create_chat_completion.return_value = {
        "choices": [{"message": {"content": "Pytest shows 11 tests passing in Terminal."}}]
    }
    fake_vis_llm = MagicMock()
    eng2._llm_model = fake_text_llm
    eng2._vision_model = fake_vis_llm
    eng2._loaded_llm_tier = "4B-Balanced"

    rich_ocr = "pytest cloudrun/tests -v\ncollected 11 items\n11 passed, 1 warning in 6.44s"
    with patch.object(action_dispatcher, "capture_screen_context", return_value=(True, "PowerShell", b"fakejpg")), \
         patch.object(action_dispatcher, "_run_winrt_ocr_bytes", return_value=rich_ocr):
        out = eng2._generate_llm_response("read my screen error output")
    assert "11 tests passing" in out
    assert fake_vis_llm.create_chat_completion.call_count == 0
    assert fake_text_llm.create_chat_completion.call_count == 1

    # 3. Vision resizes down to 560px (general) / 896px (detail) when image encoding IS used
    big_img = Image.new("RGB", (1920, 1080), color=(30, 30, 50))
    buf = io.BytesIO()
    big_img.save(buf, format="JPEG")
    big_jpeg = buf.getvalue()

    captured_dims = []

    def inspect_vis_msgs(messages, **kwargs):
        img_url = messages[-1]["content"][0]["image_url"]["url"]
        raw = base64.b64decode(img_url.split(",", 1)[1])
        with Image.open(io.BytesIO(raw)) as resized:
            captured_dims.append(max(resized.width, resized.height))
        return {"choices": [{"message": {"content": "Dark game screen."}}]}

    eng2._vision_model = MagicMock(side_effect=None)
    eng2._vision_model.create_chat_completion.side_effect = inspect_vis_msgs
    with patch.object(action_dispatcher, "capture_screen_context", return_value=(True, "Game", big_jpeg)), \
         patch.object(action_dispatcher, "_run_winrt_ocr_bytes", return_value=""):
        eng2._answer_screen_with_vision("See my screen and tell me what game is showing")
        eng2._answer_screen_with_vision("See small error code text on screen")
    assert captured_dims == [560, 896]

    # 4. _build_llama_init_kwargs enables flash_attn, Q8 KV cache (8), and n_ctx=2048 on GPU
    fake_mod = MagicMock(GGML_TYPE_Q8_0=8)
    kw = LocalAIEngine._build_llama_init_kwargs(fake_mod, "m.gguf", n_ctx=2048, threads=4, n_gpu_layers=-1)
    assert kw["n_ctx"] == 2048
    assert kw["flash_attn"] is True
    assert kw["type_k"] == 8 and kw["type_v"] == 8






