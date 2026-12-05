"""
FastAPI Application Server for AURA — Google Cloud Run Web Workspace.
Designed cleanly as a stateless Linux container bound to 0.0.0.0:$PORT:
- `/healthz` health probe
- `/api/config` sanitized workspace metadata & quick commands
- `/api/chat` conversational + `@command` context-to-action endpoint
- `/api/screenshot` multimodal screenshot upload & analysis
- `/api/document` PDF/DOCX/TXT/MD upload extraction & summarization/Q&A
- `/api/workflow` multi-step reusable productivity workflows
- `/` serves responsive Obsidian/Violet web interface
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cloudrun.app.config import Settings, configure_logging, get_settings
from cloudrun.app.document_processor import document_metadata_summary, extract_document_text
from cloudrun.app.gemini_service import GeminiWorkspaceService
from cloudrun.app.security import (
    RateLimiter,
    SecurityHeadersMiddleware,
    get_client_ip,
    sanitize_prompt_text,
    validate_document_upload,
    validate_image_upload,
    verify_access_policy,
)
from cloudrun.app.workflows import QUICK_COMMANDS, WORKFLOW_CATALOG, resolve_quick_command

logger = configure_logging()

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class ChatTurn(BaseModel):
    role: str = Field(..., pattern="^(user|model|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=8000)
    context: str = Field(default="", max_length=24000)
    history: List[ChatTurn] = Field(default_factory=list, max_length=10)
    enable_tools: bool = True


class WorkflowRequest(BaseModel):
    workflow_id: str = Field(..., min_length=1, max_length=64)
    input_text: str = Field(..., min_length=1, max_length=24000)


def _format_agent_response(res) -> Dict[str, Any]:
    return {
        "ok": True,
        "answer": res.answer_markdown,
        "model": res.model,
        "latency_ms": res.latency_ms,
        "tool_calls": res.tool_calls_count,
        "artifacts": res.artifacts,
        "execution_trace": res.execution_trace,
    }


def _safe_gemini_http_error(exc: Exception) -> HTTPException:
    msg = str(exc).lower()
    if "not configured" in msg:
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Gemini API credentials are not configured on this server.",
        )
    if any(tok in msg for tok in ("401", "403", "api_key_invalid", "api key not valid", "permission_denied")):
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream Gemini authentication failed. Check server Secret Manager key.",
        )
    if "429" in msg or "resource exhausted" in msg:
        return HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Gemini upstream quota rate limit reached. Please retry in a moment.",
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Gemini upstream request failed temporarily. Please try again.",
    )


def create_app(
    settings: Optional[Settings] = None,
    gemini_service: Optional[GeminiWorkspaceService] = None,
) -> FastAPI:
    cfg = settings or get_settings()
    rate_limiter = RateLimiter(per_minute=cfg.rate_limit_per_minute, daily_cap=cfg.daily_ai_request_cap)
    service = gemini_service or GeminiWorkspaceService(cfg)

    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="Stateless Cloud Run companion workspace for AURA powered by Google Gemini.",
        docs_url="/api/docs" if cfg.environment.lower() != "production" else None,
        redoc_url=None,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    if cfg.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_origins,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-AURA-Token"],
        )

    def _guard_ai_endpoint(request: Request) -> None:
        verify_access_policy(request, cfg)
        ip = get_client_ip(request, cfg.trusted_proxy_hops)
        allowed, reason = rate_limiter.check_and_consume(ip)
        if not allowed:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=reason)

    @app.get("/healthz", tags=["Health"])
    async def healthz() -> Dict[str, Any]:
        return {
            "status": "ok",
            "service": cfg.app_name,
            "version": cfg.app_version,
            "gemini_configured": service.is_configured(),
            "model": cfg.gemini_model,
        }

    @app.get("/api/config", tags=["Workspace"])
    async def workspace_config() -> Dict[str, Any]:
        return {
            "app_name": cfg.app_name,
            "version": cfg.app_version,
            "model": cfg.gemini_model,
            "auth_required": bool((cfg.aura_access_token or "").strip()),
            "gemini_configured": service.is_configured(),
            "max_image_mb": round(cfg.max_image_bytes / (1024 * 1024), 1),
            "max_document_mb": round(cfg.max_document_bytes / (1024 * 1024), 1),
            "quick_commands": QUICK_COMMANDS,
            "workflows": list(WORKFLOW_CATALOG.values()),
        }

    @app.post("/api/chat", tags=["Agent"])
    async def chat(
        payload: ChatRequest,
        _: None = Depends(_guard_ai_endpoint),
    ) -> Dict[str, Any]:
        clean_prompt = sanitize_prompt_text(payload.prompt, max_chars=cfg.max_prompt_chars)
        if not clean_prompt:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Prompt cannot be empty.")

        clean_ctx = sanitize_prompt_text(payload.context, max_chars=24000)
        prefix, expanded_prompt = resolve_quick_command(clean_prompt)
        history_list = [t.model_dump() for t in payload.history]

        try:
            res = service.run_agent(
                user_prompt=expanded_prompt,
                context_text=clean_ctx,
                history=history_list,
                enable_tools=payload.enable_tools,
                quick_prefix=prefix,
            )
            return _format_agent_response(res)
        except Exception as exc:
            logger.error("Chat endpoint error: %s", exc)
            raise _safe_gemini_http_error(exc) from exc

    @app.post("/api/screenshot", tags=["Multimodal"])
    async def analyze_screenshot(
        file: UploadFile = File(...),
        prompt: str = Form(default="Inspect this screenshot, explain key info/errors, and provide actionable next steps."),
        _: None = Depends(_guard_ai_endpoint),
    ) -> Dict[str, Any]:
        raw_bytes = await file.read(cfg.max_image_bytes + 1)
        mime_type = validate_image_upload(
            filename=file.filename or "screenshot.png",
            content_type=file.content_type,
            raw_bytes=raw_bytes,
            max_bytes=cfg.max_image_bytes,
        )
        clean_prompt = sanitize_prompt_text(prompt, max_chars=cfg.max_prompt_chars) or (
            "Inspect this screenshot and explain key content cleanly."
        )
        prefix, expanded = resolve_quick_command(clean_prompt)

        try:
            res = service.run_agent(
                user_prompt=expanded,
                image_bytes=raw_bytes,
                image_mime=mime_type,
                enable_tools=True,
                quick_prefix=prefix or "@screen",
            )
            payload = _format_agent_response(res)
            payload["screenshot"] = {
                "filename": file.filename or "screenshot.png",
                "mime_type": mime_type,
                "size_bytes": len(raw_bytes),
            }
            return payload
        except Exception as exc:
            logger.error("Screenshot analysis error: %s", exc)
            raise _safe_gemini_http_error(exc) from exc

    @app.post("/api/document", tags=["Documents"])
    async def analyze_document(
        file: UploadFile = File(...),
        prompt: str = Form(default="Summarize key points, risks, and actionable next steps from this document."),
        _: None = Depends(_guard_ai_endpoint),
    ) -> Dict[str, Any]:
        raw_bytes = await file.read(cfg.max_document_bytes + 1)
        ext = validate_document_upload(
            filename=file.filename or "",
            raw_bytes=raw_bytes,
            max_bytes=cfg.max_document_bytes,
        )
        extracted = extract_document_text(
            filename=file.filename or "document" + ext,
            ext=ext,
            raw_bytes=raw_bytes,
        )
        clean_prompt = sanitize_prompt_text(prompt, max_chars=cfg.max_prompt_chars) or (
            "Summarize key points and actionable next steps."
        )
        prefix, expanded = resolve_quick_command(clean_prompt)

        try:
            res = service.run_agent(
                user_prompt=expanded,
                context_text=f"Uploaded Document ({extracted.filename}):\n{extracted.text}",
                enable_tools=True,
                quick_prefix=prefix or "@doc",
            )
            payload = _format_agent_response(res)
            payload["document"] = document_metadata_summary(extracted)
            return payload
        except Exception as exc:
            logger.error("Document analysis error: %s", exc)
            raise _safe_gemini_http_error(exc) from exc

    @app.post("/api/workflow", tags=["Workflows"])
    async def run_workflow(
        payload: WorkflowRequest,
        _: None = Depends(_guard_ai_endpoint),
    ) -> Dict[str, Any]:
        wf = WORKFLOW_CATALOG.get(payload.workflow_id)
        if not wf:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown workflow_id '{payload.workflow_id}'.",
            )
        clean_input = sanitize_prompt_text(payload.input_text, max_chars=24000)
        if not clean_input:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Workflow input cannot be empty.")

        composed_prompt = (
            f"[Executing Reusable Workflow: {wf['name']}]\n"
            f"Instructions: {wf['instruction']}\n\n"
            f"User Input:\n{clean_input}"
        )
        try:
            res = service.run_agent(
                user_prompt=composed_prompt,
                enable_tools=True,
                quick_prefix=f"workflow:{wf['id']}",
            )
            out = _format_agent_response(res)
            out["workflow"] = {"id": wf["id"], "name": wf["name"], "planned_steps": wf["steps"]}
            return out
        except Exception as exc:
            logger.error("Workflow '%s' error: %s", payload.workflow_id, exc)
            raise _safe_gemini_http_error(exc) from exc

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error("Unhandled error on %s: %s", request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error. Request failed safely without leaking server state."},
        )

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

        @app.get("/", include_in_schema=False)
        async def serve_workspace():
            return FileResponse(str(STATIC_DIR / "index.html"))

    return app


app = create_app()
