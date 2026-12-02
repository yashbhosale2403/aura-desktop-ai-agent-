"""
Unit tests for Linux isolation, document extraction, SafeWebToolDispatcher,
quick command resolution, and SensitiveDataFilter log redaction.
"""

import logging
from pathlib import Path

from cloudrun.app.config import SensitiveDataFilter
from cloudrun.app.document_processor import extract_document_text
from cloudrun.app.workflows import SafeWebToolDispatcher, resolve_quick_command


def test_quick_command_resolution():
    prefix, prompt = resolve_quick_command("@debug TypeError on line 42")
    assert prefix == "@debug"
    assert "DEVELOPER DEBUGGING" in prompt
    assert "TypeError on line 42" in prompt

    p2, raw = resolve_quick_command("normal question")
    assert p2 is None
    assert raw == "normal question"


def test_safe_web_tool_dispatcher():
    note = SafeWebToolDispatcher.execute(
        "create_markdown_note",
        {"title": "Deploy Notes", "markdown_body": "- Check /healthz", "tags": ["cloudrun"]},
    )
    assert note["ok"] is True
    assert "# Deploy Notes" in note["markdown"]

    plan = SafeWebToolDispatcher.execute(
        "create_action_plan",
        {"goal": "Ship v2.1", "tasks": [{"title": "Run pytest", "priority": "P0"}]},
    )
    assert plan["ok"] is True and len(plan["tasks"]) == 1

    timer = SafeWebToolDispatcher.execute("schedule_web_reminder", {"duration_seconds": 120, "label": "Check build"})
    assert timer["ok"] is True and timer["duration_seconds"] == 120

    # Unsupported / shell-like tools must be blocked cleanly
    blocked = SafeWebToolDispatcher.execute("run_powershell_script", {"command": "rm -rf /"})
    assert blocked["ok"] is False


def test_document_txt_and_md_extraction():
    doc = extract_document_text("notes.md", ".md", b"# Heading\nLine 1\n\n\nLine 2")
    assert doc.extension == ".md"
    assert "# Heading" in doc.text
    assert doc.char_count > 10


def test_sensitive_log_redaction():
    flt = SensitiveDataFilter()
    rec = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Upstream call failed using api_key=AIzaSyDummySecretValue1234567890",
        args=(),
        exc_info=None,
    )
    flt.filter(rec)
    assert "AIzaSy" not in rec.msg
    assert "REDACTED" in rec.msg


def test_cloudrun_has_zero_windows_or_desktop_imports():
    """Verify cloudrun/app modules never import PySide6, win32, local_engine, or system_actions."""
    app_dir = Path(__file__).resolve().parent.parent / "app"
    forbidden = ("PySide6", "win32", "ctypes.windll", "winreg", "sounddevice", "llama_cpp", "faster_whisper", "ai.system_actions")
    for py_file in app_dir.glob("*.py"):
        src = py_file.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in src, f"Forbidden desktop dependency '{token}' found in {py_file.name}"
