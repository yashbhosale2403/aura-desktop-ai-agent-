# AURA Cloud Workspace — HTTP API Reference

All AI endpoints enforce `verify_access_policy` (`X-AURA-Token` or `Authorization: Bearer <token>` when configured) and `RateLimiter` (`429` on limit exceeded).

---

## 1. Health & Configuration

### `GET /healthz`
Returns container health status without revealing credentials.

```json
{
  "status": "ok",
  "service": "AURA Cloud Workspace",
  "version": "2.1.0",
  "gemini_configured": true,
  "model": "gemini-3.5-flash-lite"
}
```

### `GET /api/config`
Returns workspace quick commands, reusable workflows, upload limits, and whether an access token is required.

---

## 2. Agent Chat & Quick Commands

### `POST /api/chat`
Request body (`application/json`):
```json
{
  "prompt": "@debug ModuleNotFoundError: No module named 'fastapi'",
  "context": "Optional terminal log or code snippet",
  "history": [{"role": "user", "content": "..."}],
  "enable_tools": true
}
```

Response (`200 OK`):
```json
{
  "ok": true,
  "answer": "### Root Cause...",
  "model": "gemini-3.5-flash-lite",
  "latency_ms": 1420,
  "tool_calls": 1,
  "artifacts": [{"ok": true, "artifact_type": "checklist", "title": "...", "steps": [...]}],
  "execution_trace": [{"stage": "intent", "detail": "..."}, ...]
}
```

---

## 3. Multimodal Screenshot Intelligence

### `POST /api/screenshot` (`multipart/form-data`)
- `file`: PNG, JPG, JPEG, or WEBP image (max 5 MB, validated by extension + MIME + magic header bytes)
- `prompt`: User question or `@screen` command

---

## 4. Document Intelligence

### `POST /api/document` (`multipart/form-data`)
- `file`: `.pdf`, `.docx`, `.txt`, or `.md` file (max 10 MB, validated by extension + structural header signature `%PDF-` / `PK\x03\x04`)
- `prompt`: Summarization or Q&A instruction

---

## 5. Multi-Step Reusable Workflows

### `POST /api/workflow` (`application/json`)
- `workflow_id`: One of `debug_triage`, `feature_breakdown`, `doc_action_brief`, `tech_docs_generator`, `daily_focus_sprint`
- `input_text`: Code, error logs, notes, or sprint goals
