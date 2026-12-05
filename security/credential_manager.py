"""
Windows Credential Management for Gemini API Key.
Stores credentials securely in the Windows Credential Manager (WinVault)
using the standard Python keyring library.

SECURITY NOTICE & THREAT MODEL:
Windows Credential Manager stores credentials securely encrypted per user account
using DPAPI (Data Protection API). Any process running with the credentials of
the currently logged-in user can query the credential manager for that user's secrets.
Therefore, locally stored credentials are not immune to extraction by a locally executed
malicious process or a privileged local attacker.
"""

import os
import re
import logging
from typing import Optional
import keyring
try:
    import keyring.backends.Windows
except Exception:
    pass

logger = logging.getLogger("AURA.Security")

SERVICE_NAME = "AURA"
LEGACY_SERVICE_NAME = "GeminiPushToTalk"
API_KEY_USERNAME = "gemini_live_api_key"


class CredentialManager:
    """Manages secure retrieval and persistence of API credentials."""

    def __init__(self, service_name: str = SERVICE_NAME, username: str = API_KEY_USERNAME):
        self.service_name = service_name
        self.username = username

        # Explicitly configure Windows Credential Manager backend for PyInstaller frozen runtime
        try:
            if hasattr(keyring, "backends") and hasattr(keyring.backends, "Windows"):
                current_backend = keyring.get_keyring()
                if "fail" in type(current_backend).__name__.lower() or not getattr(current_backend, "priority", 0):
                    keyring.set_keyring(keyring.backends.Windows.WinVaultKeyring())
        except Exception as e:
            logger.warning("Could not set Windows keyring backend explicitly: %s", e)

    def get_api_key(self) -> Optional[str]:
        """
        Retrieve the Gemini API key.
        Priority:
        1. Environment variable GEMINI_API_KEY (useful for headless/CI/dev)
        2. Windows Credential Manager (standard user vault)
        """
        # 1. Check environment
        env_key = os.getenv("GEMINI_API_KEY")
        if env_key and env_key.strip():
            logger.info("Retrieved API key from environment variable.")
            return env_key.strip()

        # 2. Check Windows Credential Manager (with automatic migration from legacy vault name)
        try:
            stored_key = keyring.get_password(self.service_name, self.username)
            if not (stored_key and stored_key.strip()) and self.service_name == SERVICE_NAME:
                legacy_key = keyring.get_password(LEGACY_SERVICE_NAME, self.username)
                if legacy_key and legacy_key.strip():
                    stored_key = legacy_key.strip()
                    try:
                        keyring.set_password(self.service_name, self.username, stored_key)
                    except Exception:
                        pass
            if stored_key and stored_key.strip():
                logger.info("Retrieved API key from Windows Credential Manager.")
                return stored_key.strip()
        except keyring.errors.NoKeyringError:
            try:
                if hasattr(keyring, "backends") and hasattr(keyring.backends, "Windows"):
                    keyring.set_keyring(keyring.backends.Windows.WinVaultKeyring())
                    stored_key = keyring.get_password(self.service_name, self.username)
                    if stored_key and stored_key.strip():
                        logger.info("Retrieved API key from Windows Credential Manager after explicit backend set.")
                        return stored_key.strip()
            except Exception as e:
                logger.error("Failed to query Windows Credential Manager: %s", type(e).__name__)
        except Exception as e:
            logger.error("Failed to query Windows Credential Manager: %s", type(e).__name__)

        return None

    # Gemini keys are "AIza" + 35 characters, or the newer "AQ." format. Anything else made of
    # key-safe characters and long enough is accepted too, so a future format isn't locked out.
    _CLASSIC_KEY = re.compile(r"AIza[0-9A-Za-z_\-]{35}")
    _KEY_CHARS = re.compile(r"[0-9A-Za-z_.\-]{30,200}")

    @classmethod
    def looks_like_api_key(cls, api_key: Optional[str]) -> bool:
        """Cheap offline check that catches typos, pasted sentences and placeholder text."""
        key = (api_key or "").strip()
        if key.startswith("AIza"):
            return bool(cls._CLASSIC_KEY.fullmatch(key))
        return bool(cls._KEY_CHARS.fullmatch(key))

    def set_api_key(self, api_key: str) -> bool:
        """Save API key to Windows Credential Manager. Returns False (and keeps the old key)
        when the text doesn't look like a Gemini API key."""
        if not api_key or not api_key.strip():
            return False
        clean_key = api_key.strip()
        if not self.looks_like_api_key(clean_key):
            logger.warning("Refused to save API key: it doesn't look like a Gemini API key.")
            return False
        try:
            keyring.set_password(self.service_name, self.username, clean_key)
            logger.info("API key successfully saved to Windows Credential Manager.")
            return True
        except Exception as e:
            logger.error("Failed to store API key in Windows Credential Manager: %s", type(e).__name__)
            return False

    def save_api_key(self, api_key: str) -> bool:
        """Alias for set_api_key for consistent API naming."""
        return self.set_api_key(api_key)

    def delete_api_key(self) -> bool:
        """Remove API key from Windows Credential Manager."""
        try:
            keyring.delete_password(self.service_name, self.username)
            logger.info("API key removed from Windows Credential Manager.")
            return True
        except keyring.errors.PasswordDeleteError:
            logger.info("No stored API key found to delete.")
            return True
        except Exception as e:
            logger.error("Failed to remove API key: %s", type(e).__name__)
            return False

    def is_api_key_configured(self) -> bool:
        """Check if an API key is available without exposing it."""
        key = self.get_api_key()
        return bool(key and len(key) >= 10)

    @staticmethod
    def mask_key(key: Optional[str]) -> str:
        """Return masked key for UI display (e.g., 'AIzaSy...****')."""
        if not key:
            return "Not Configured"
        clean = key.strip()
        if len(clean) <= 8:
            return "********"
        return f"{clean[:6]}...{clean[-4:]}"

