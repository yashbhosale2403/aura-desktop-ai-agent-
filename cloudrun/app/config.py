"""
Server Configuration & Secret Management for AURA Cloud Run Service.
Loads secrets from environment variables (injected via Cloud Run + Secret Manager)
or optionally queries Google Cloud Secret Manager when configured.
Configures log sanitization so API keys and tokens never appear in logs.
"""

import logging
import os
import re
from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SensitiveDataFilter(logging.Filter):
    """Mask Gemini API keys, bearer tokens, and secret values in all server logs."""

    _KEY_PATTERN = re.compile(r"(AIzaSy[A-Za-z0-9_\-]{20,}|Bearer\s+[A-Za-z0-9._\-]{12,})")
    _PAIR_PATTERN = re.compile(
        r"(?i)(api[_-]?key|secret|token|password|authorization)(\s*[=:]\s*['\"]?)([A-Za-z0-9._\-]{8,})(['\"]?)"
    )

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(self._redact(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {
                    k: (self._redact(v) if isinstance(v, str) else v) for k, v in record.args.items()
                }
        return True

    @classmethod
    def _redact(cls, text: str) -> str:
        masked = cls._KEY_PATTERN.sub("***REDACTED_CREDENTIAL***", text)
        masked = cls._PAIR_PATTERN.sub(r"\1\2***REDACTED***\4", masked)
        return masked


class Settings(BaseSettings):
    """Runtime settings for AURA Cloud Run service."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AURA Cloud Workspace"
    app_version: str = "2.1.0"
    environment: str = Field(default="production", alias="AURA_ENV")
    port: int = Field(default=8080, alias="PORT")

    # Gemini credentials & model tuning
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gcp_project_id: str = Field(default="", alias="GCP_PROJECT_ID")
    gemini_secret_id: str = Field(default="aura-gemini-api-key", alias="GEMINI_SECRET_ID")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    gemini_timeout_sec: float = Field(default=45.0, alias="GEMINI_TIMEOUT_SEC")
    gemini_max_output_tokens: int = Field(default=1400, alias="GEMINI_MAX_OUTPUT_TOKENS")

    # Access control & abuse protection
    aura_access_token: str = Field(default="", alias="AURA_ACCESS_TOKEN")
    allow_unauthenticated_demo: bool = Field(default=False, alias="ALLOW_UNAUTHENTICATED_DEMO")
    rate_limit_per_minute: int = Field(default=20, alias="RATE_LIMIT_PER_MINUTE")
    daily_ai_request_cap: int = Field(default=400, alias="DAILY_AI_REQUEST_CAP")
    # How many proxies in front of the app append to X-Forwarded-For. Cloud Run's front end adds
    # one (the real client IP, at the end); add 1 per extra load balancer. 0 = ignore the header.
    trusted_proxy_hops: int = Field(default=1, alias="TRUSTED_PROXY_HOPS")
    cors_origins_raw: str = Field(default="", alias="ALLOWED_ORIGINS")

    # Upload bounds
    max_image_bytes: int = Field(default=5 * 1024 * 1024, alias="MAX_IMAGE_BYTES")  # 5 MB
    max_document_bytes: int = Field(default=10 * 1024 * 1024, alias="MAX_DOCUMENT_BYTES")  # 10 MB
    max_prompt_chars: int = Field(default=8000, alias="MAX_PROMPT_CHARS")

    @property
    def cors_origins(self) -> List[str]:
        if not self.cors_origins_raw.strip():
            return []
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    def resolve_gemini_api_key(self) -> str:
        """
        Resolve server-side Gemini API key without ever checking client inputs or desktop vaults:
        1. Env var GEMINI_API_KEY (Cloud Run Secret Manager mount/env injection)
        2. Optional Google Secret Manager SDK lookup when GCP_PROJECT_ID + GEMINI_SECRET_ID are set
        """
        if self.gemini_api_key and self.gemini_api_key.strip():
            return self.gemini_api_key.strip()

        if self.gcp_project_id.strip() and self.gemini_secret_id.strip():
            try:
                from google.cloud import secretmanager

                client = secretmanager.SecretManagerServiceClient()
                name = (
                    f"projects/{self.gcp_project_id.strip()}"
                    f"/secrets/{self.gemini_secret_id.strip()}/versions/latest"
                )
                response = client.access_secret_version(request={"name": name})
                secret_val = response.payload.data.decode("utf-8").strip()
                if secret_val:
                    self.gemini_api_key = secret_val
                    return secret_val
            except Exception as exc:
                logging.getLogger("AURA.Cloud.Config").warning(
                    "Secret Manager lookup skipped/failed: %s", exc
                )
        return ""


def configure_logging() -> logging.Logger:
    """Configure structured Cloud Run logging with sensitive-credential filtering."""
    root_logger = logging.getLogger("AURA.Cloud")
    root_logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    if not root_logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] [%(name)s] %(message)s", datefmt="%Y-%m-%dT%H:%M:%S"
        )
        handler.setFormatter(formatter)
        handler.addFilter(SensitiveDataFilter())
        root_logger.addHandler(handler)
    return root_logger


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
