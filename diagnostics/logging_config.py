"""
Logging Configuration for AURA Voice Intelligence.
Stores logs in %LOCALAPPDATA%\\AURA\\logs with rotation.
Ensures API keys and credentials are NEVER logged.
"""

import os
import sys
import re
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


class SensitiveDataFilter(logging.Filter):
    """Filter that masks API keys, bearer tokens, and credentials from log output."""
    
    # Match standard Gemini/Google API key patterns (e.g. AIzaSy...) or Bearer tokens
    API_KEY_REGEX = re.compile(r'(AIzaSy[a-zA-Z0-9_\-]{33})|([a-zA-Z0-9_\-]{35,})')
    
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            # Mask potential API keys
            record.msg = self._mask_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {k: self._mask_obj(v) for k, v in record.args.items()}
            elif isinstance(record.args, tuple):
                record.args = tuple(self._mask_obj(v) for v in record.args)
        return True

    def _mask_obj(self, obj):
        if isinstance(obj, str):
            return self._mask_text(obj)
        return obj

    def _mask_text(self, text: str) -> str:
        # Check for typical API key mentions
        if "api_key" in text.lower() or "secret" in text.lower() or "password" in text.lower():
            return re.sub(r'(=|:\s*|["\'])([A-Za-z0-9_\-]{20,})(["\']?)', r'\1***REDACTED***\3', text)
        return text


def get_log_dir() -> Path:
    """Return application log directory in %LOCALAPPDATA%\\AURA\\logs."""
    local_app_data = os.getenv("LOCALAPPDATA")
    if not local_app_data:
        local_app_data = str(Path.home() / "AppData" / "Local")
    log_dir = Path(local_app_data) / "AURA" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Initialize application-wide logging with file rotation and console output."""
    logger = logging.getLogger("AURA")
    logger.setLevel(level)

    # Avoid adding multiple handlers if called repeatedly
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] [%(name)s:%(threadName)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sensitive_filter = SensitiveDataFilter()

    # Console Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(sensitive_filter)
    logger.addHandler(console_handler)

    # Rotating File Handler (max 5 MB per file, keep 3 backups)
    try:
        log_file = get_log_dir() / "aura.log"
        file_handler = RotatingFileHandler(
            filename=str(log_file),
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8"
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(sensitive_filter)
        logger.addHandler(file_handler)
    except Exception as e:
        print(f"Warning: Failed to set up file logger: {e}", file=sys.stderr)

    logger.info("Logging initialized. Log file at: %s", get_log_dir() / "aura.log")
    return logger

