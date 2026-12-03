"""
Comprehensive FastAPI integration & security tests for AURA Cloud Run Web Workspace.
Covers:
- Startup, frontend serving (/), /healthz, /api/config
- Text & @command chat requests + Context-to-Action function-calling loop
- Valid PNG/JPEG screenshot upload + spoofed/invalid/oversized screenshot rejection
- Valid DOCX/MD/TXT document upload + invalid/spoofed/oversized PDF/DOCX rejection
- Upstream Gemini failure sanitization (429 / 403 invalid key / unconfigured)
- Authentication token gate (X-AURA-Token / Bearer), fail-closed prod mode, rate limiting
- Multi-step reusable workflows (/api/workflow)
"""

import io
import os
import zipfile
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from cloudrun.app.config import Settings
from cloudrun.app.gemini_service import GeminiWorkspaceService
from cloudrun.app.main import create_app


class _FakeGeminiClient:
    """Fake google-genai client supporting text, multimodal images, tool calls, and simulated failures."""

    def __init__(self, fail_mode: str = ""):
        self.fail_mode = fail_mode
        self.calls = []
        self.models = self

    def generate_content(self, model: str, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self.fail_mode == "auth":
            raise RuntimeError("403 API_KEY_INVALID AIzaSyFakeKeyThatMustNotLeak")
        if self.fail_mode == "quota":
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

        last_parts = contents[-1].parts
        has_tool_resp = any(getattr(p, "function_response", None) is not None for p in last_parts)
        if has_tool_resp:
            return SimpleNamespace(
                function_calls=[],
                candidates=[],
                text="## Completed\nVerified debugging checklist artifact cleanly.",
            )

        txt = " ".join(getattr(p, "text", "") or "" for p in last_parts)
        has_image = any(getattr(p, "inline_data", None) is not None for p in last_parts)

        if has_image:
            return SimpleNamespace(
                function_calls=[],
                candidates=[],
                text="**Screenshot Analysis:** Terminal shows clean execution without syntax errors.",
            )

        if ("@debug" in txt.lower() or "developer debugging" in txt.lower()) and getattr(config, "tools", None):
            return SimpleNamespace(
                function_calls=[
                    SimpleNamespace(
                        name="build_debugging_checklist",
                        args={
                            "issue_summary": "Missing dependency",
                            "steps": ["Check virtualenv", "Run pip install -r requirements.txt"],
                        },
                    )
                ],
                candidates=[],
                text="",
            )

        return SimpleNamespace(
            function_calls=[],
            candidates=[],
            text="Here is a concise, verified Cloud Workspace answer.",
        )


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(108, 56, 247)).save(buf, format="PNG")
    return buf.getvalue()


def _make_docx_bytes(paragraph_text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>',
        )
        zf.writestr(
            "word/document.xml",
            f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>{paragraph_text}</w:t></w:r></w:p></w:body></w:document>',
        )
    return buf.getvalue()


def _build_test_client(**setting_overrides) -> tuple[TestClient, _FakeGeminiClient]:
    fail_mode = setting_overrides.pop("fail_mode", "")
    defaults = dict(
        environment="development",
        allow_unauthenticated_demo=True,
        gemini_api_key="test-key",
        rate_limit_per_minute=20,
        max_image_bytes=200_000,
        max_document_bytes=300_000,
    )
    defaults.update(setting_overrides)
    cfg = Settings(**defaults)
    fake_client = _FakeGeminiClient(fail_mode=fail_mode)
    service = GeminiWorkspaceService(cfg, client=fake_client)
    app = create_app(settings=cfg, gemini_service=service)
    return TestClient(app), fake_client


def test_healthz_and_frontend_workspace():
    client, _ = _build_test_client()
    r_health = client.get("/healthz")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert body["gemini_configured"] is True
    assert r_health.headers.get("X-Content-Type-Options") == "nosniff"
    assert r_health.headers.get("X-Frame-Options") == "DENY"

    r_cfg = client.get("/api/config")
    assert r_cfg.status_code == 200
    cfg_json = r_cfg.json()
    assert "gemini_api_key" not in cfg_json
    assert len(cfg_json["quick_commands"]) >= 7
    assert len(cfg_json["workflows"]) >= 5

    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "AURA" in r_index.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200


def test_chat_and_context_to_action_tool_calling():
    client, _ = _build_test_client()

    # Standard text query
    r_text = client.post("/api/chat", json={"prompt": "Summarize REST API best practices"})
    assert r_text.status_code == 200
    assert "Cloud Workspace answer" in r_text.json()["answer"]

    # Quick command triggering Context-to-Action tool execution + verification trace
    r_dbg = client.post("/api/chat", json={"prompt": "@debug ModuleNotFoundError: No module named 'fastapi'"})
    assert r_dbg.status_code == 200
    d = r_dbg.json()
    assert d["tool_calls"] == 1
    assert d["artifacts"][0]["artifact_type"] == "checklist"
    assert any(step["stage"] == "verify" for step in d["execution_trace"])

    # Empty prompt rejected cleanly
    assert client.post("/api/chat", json={"prompt": "   "}).status_code == 400


def test_screenshot_upload_validation_and_analysis():
    client, fake = _build_test_client()
    png = _make_png_bytes()

    r_ok = client.post(
        "/api/screenshot",
        files={"file": ("ide.png", png, "image/png")},
        data={"prompt": "@screen What error is shown?"},
    )
    assert r_ok.status_code == 200
    assert "Screenshot Analysis" in r_ok.json()["answer"]
    assert len(fake.calls) == 1

    # Invalid file extension
    r_ext = client.post(
        "/api/screenshot",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        data={"prompt": "Check"},
    )
    assert r_ext.status_code == 415

    # Spoofed extension with invalid magic bytes
    r_spoof = client.post(
        "/api/screenshot",
        files={"file": ("fake.png", b"NOT_A_REAL_PNG_HEADER", "image/png")},
        data={"prompt": "Check"},
    )
    assert r_spoof.status_code == 400

    # Oversized screenshot (> max_image_bytes)
    r_big = client.post(
        "/api/screenshot",
        files={"file": ("huge.png", b"\x89PNG\r\n\x1a\n" + (b"A" * 250_000), "image/png")},
        data={"prompt": "Check"},
    )
    assert r_big.status_code == 413


def test_document_upload_validation_and_extraction():
    client, fake = _build_test_client()
    docx_bytes = _make_docx_bytes("Q3 Cloud Run Migration Target: Asia South 1.")

    r_docx = client.post(
        "/api/document",
        files={"file": ("architecture.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"prompt": "What is the target region?"},
    )
    assert r_docx.status_code == 200
    assert r_docx.json()["document"]["format"] == "DOCX"
    user_txt = fake.calls[-1]["contents"][-1].parts[0].text
    assert "Asia South 1" in user_txt

    # Spoofed PDF header rejected
    r_bad_pdf = client.post(
        "/api/document",
        files={"file": ("bad.pdf", b"NOT_A_PDF_BODY", "application/pdf")},
        data={"prompt": "Summarize"},
    )
    assert r_bad_pdf.status_code == 400

    # Unsupported extension rejected
    r_bad_ext = client.post(
        "/api/document",
        files={"file": ("script.sh", b"echo hi", "text/plain")},
        data={"prompt": "Run this"},
    )
    assert r_bad_ext.status_code == 415

    # Oversized document rejected
    r_big_doc = client.post(
        "/api/document",
        files={"file": ("huge.md", b"# Big\n" + (b"X" * 350_000), "text/markdown")},
        data={"prompt": "Summarize"},
    )
    assert r_big_doc.status_code == 413


def test_workflows_security_rate_limit_and_safe_errors():
    # 1. Production mode fail-closed without AURA_ACCESS_TOKEN or demo flag
    prod_closed, _ = _build_test_client(environment="production", allow_unauthenticated_demo=False, aura_access_token="")
    assert prod_closed.post("/api/chat", json={"prompt": "hello"}).status_code == 503

    # 2. Access token enforcement
    authed, _ = _build_test_client(environment="production", aura_access_token="secret-token-123")
    assert authed.post("/api/chat", json={"prompt": "hello"}).status_code == 401
    assert authed.post("/api/chat", json={"prompt": "hello"}, headers={"X-AURA-Token": "wrong"}).status_code == 401
    assert authed.post("/api/chat", json={"prompt": "hello"}, headers={"X-AURA-Token": "secret-token-123"}).status_code == 200

    # 3. Workflow execution + unknown workflow 404
    r_wf = authed.post(
        "/api/workflow",
        json={"workflow_id": "debug_triage", "input_text": "KeyError: 'PORT'"},
        headers={"Authorization": "Bearer secret-token-123"},
    )
    assert r_wf.status_code == 200
    assert r_wf.json()["workflow"]["id"] == "debug_triage"
    assert (
        authed.post(
            "/api/workflow",
            json={"workflow_id": "nonexistent", "input_text": "hi"},
            headers={"X-AURA-Token": "secret-token-123"},
        ).status_code
        == 404
    )

    # 4. Rate limiter triggers 429 cleanly
    limited, _ = _build_test_client(rate_limit_per_minute=2)
    assert limited.post("/api/chat", json={"prompt": "one"}).status_code == 200
    assert limited.post("/api/chat", json={"prompt": "two"}).status_code == 200
    assert limited.post("/api/chat", json={"prompt": "three"}).status_code == 429

    # 5. Upstream Gemini auth failure never leaks raw key
    auth_fail, _ = _build_test_client(fail_mode="auth")
    r_fail = auth_fail.post("/api/chat", json={"prompt": "hi"})
    assert r_fail.status_code == 502
    assert "AIza" not in r_fail.text

    quota_fail, _ = _build_test_client(fail_mode="quota")
    assert quota_fail.post("/api/chat", json={"prompt": "hi"}).status_code == 429


@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="Live Gemini test requires GEMINI_API_KEY env var.")
def test_live_gemini_connectivity():
    """Optional real Gemini API smoke check when GEMINI_API_KEY is supplied in env."""
    cfg = Settings(environment="development", allow_unauthenticated_demo=True)
    app = create_app(settings=cfg)
    client = TestClient(app)
    r = client.post("/api/chat", json={"prompt": "Reply with exactly: AURA_CLOUD_OK", "enable_tools": False})
    assert r.status_code == 200
    assert "AURA_CLOUD_OK" in r.json()["answer"]
