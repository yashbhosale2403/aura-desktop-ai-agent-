"""
Security Utilities for AURA Cloud Run Service:
- Optional server-side Bearer / X-AURA-Token authentication guard
- Abuse protection via per-IP sliding-window rate limiter + daily credit cap
- Magic-byte & extension validation for screenshots & documents
- Security response headers middleware
"""

import hmac
import logging
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional, Tuple

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

from cloudrun.app.config import Settings

logger = logging.getLogger("AURA.Cloud.Security")

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp"}
ALLOWED_DOC_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


class RateLimiter:
    """Thread-safe per-IP sliding-window rate limiter with global daily AI budget guard."""

    def __init__(self, per_minute: int = 20, daily_cap: int = 400):
        self.per_minute = max(1, int(per_minute))
        self.daily_cap = max(1, int(daily_cap))
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._day_key: str = time.strftime("%Y-%m-%d", time.gmtime())
        self._day_count: int = 0

    def check_and_consume(self, client_ip: str) -> Tuple[bool, str]:
        now = time.monotonic()
        today = time.strftime("%Y-%m-%d", time.gmtime())

        with self._lock:
            if today != self._day_key:
                self._day_key = today
                self._day_count = 0

            if self._day_count >= self.daily_cap:
                return False, "Daily service AI quota cap reached. Try again tomorrow."

            bucket = self._hits[client_ip or "unknown"]
            cutoff = now - 60.0
            while bucket and bucket[0] < cutoff:
                bucket.popleft()

            if len(bucket) >= self.per_minute:
                return False, f"Rate limit exceeded ({self.per_minute} requests/minute). Please slow down."

            bucket.append(now)
            self._day_count += 1
            return True, "ok"


def get_client_ip(request: Request, trusted_hops: int = 1) -> str:
    """Client IP for rate limiting.

    Clients can put anything in X-Forwarded-For; each trusted proxy (Cloud Run's front end)
    appends the address it saw to the END. So read the entry `trusted_hops` from the right,
    never the leftmost one, which a caller could change on every request to dodge the limit.
    """
    if trusted_hops > 0:
        hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
        if hops:
            return hops[-min(trusted_hops, len(hops))]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def verify_access_policy(request: Request, settings: Settings) -> None:
    """
    Enforce API access authentication before invoking Gemini endpoints:
    - If AURA_ACCESS_TOKEN is configured, require matching `X-AURA-Token` or `Authorization: Bearer <token>`.
    - If AURA_ACCESS_TOKEN is empty and ALLOW_UNAUTHENTICATED_DEMO is False:
      * Fail closed in production (`AURA_ENV=production`) with 503 unless explicitly enabled for public demo
        or running behind Cloud Run IAM/local development.
    """
    expected = (settings.aura_access_token or "").strip()
    if expected:
        provided = (request.headers.get("x-aura-token") or "").strip()
        if not provided:
            auth_hdr = (request.headers.get("authorization") or "").strip()
            if auth_hdr.lower().startswith("bearer "):
                provided = auth_hdr[7:].strip()
        if not provided or not hmac.compare_digest(provided, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid AURA access token is required.",
            )
        return

    if not settings.allow_unauthenticated_demo and settings.environment.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Server requires either AURA_ACCESS_TOKEN (recommended) or explicit "
                "ALLOW_UNAUTHENTICATED_DEMO=true in Cloud Run configuration."
            ),
        )


def validate_image_upload(filename: str, content_type: Optional[str], raw_bytes: bytes, max_bytes: int) -> str:
    """Validate screenshot extension, Content-Type, size, and magic bytes."""
    clean_name = (filename or "screenshot.png").strip()
    ext = ("." + clean_name.rsplit(".", 1)[-1].lower()) if "." in clean_name else ""
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported screenshot type '{ext or 'none'}'. Allowed: PNG, JPG, JPEG, WEBP.",
        )

    if content_type and content_type.split(";")[0].strip().lower() not in ALLOWED_IMAGE_MIMES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported MIME type '{content_type}'. Allowed: image/png, image/jpeg, image/webp.",
        )

    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded screenshot is empty.")

    if len(raw_bytes) > max_bytes:
        mb = round(max_bytes / (1024 * 1024), 1)
        raise HTTPException(
            status_code=getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413),
            detail=f"Screenshot exceeds {mb} MB limit.",
        )

    # Verify magic header bytes cleanly so renamed binaries/scripts are rejected
    is_png = raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpeg = raw_bytes.startswith(b"\xff\xd8\xff")
    is_webp = raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP"

    if not (is_png or is_jpeg or is_webp):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file signature. Upload a genuine PNG, JPEG, or WEBP screenshot.",
        )

    return "image/png" if is_png else ("image/jpeg" if is_jpeg else "image/webp")


def validate_document_upload(filename: str, raw_bytes: bytes, max_bytes: int) -> str:
    """Validate document extension, size, and structural signature (.pdf, .docx, .txt, .md)."""
    clean_name = (filename or "").strip()
    if not clean_name or "." not in clean_name:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Document filename must end with .pdf, .docx, .txt, or .md.",
        )

    ext = "." + clean_name.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_DOC_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported document format '{ext}'. Allowed: .pdf, .docx, .txt, .md.",
        )

    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded document is empty.")

    if len(raw_bytes) > max_bytes:
        mb = round(max_bytes / (1024 * 1024), 1)
        raise HTTPException(
            status_code=getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413),
            detail=f"Document exceeds {mb} MB limit.",
        )

    if ext == ".pdf" and not raw_bytes.lstrip().startswith(b"%PDF-"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid PDF file header.")

    if ext == ".docx" and not raw_bytes.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid DOCX archive header.")

    return ext


def sanitize_prompt_text(text: str, max_chars: int = 8000) -> str:
    """Strip null bytes / control characters and enforce length limits."""
    clean = "".join(ch for ch in (text or "") if ch == "\n" or ch == "\t" or ord(ch) >= 32).strip()
    if len(clean) > max_chars:
        clean = clean[:max_chars]
    return clean


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach hardened HTTP security headers to all FastAPI responses."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "microphone=(), camera=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; "
            "connect-src 'self';"
        )
        return response
