import os
import sys
import shutil
import atexit
import tempfile

# Keep the test run away from the real AURA profile. This runs before any test module imports
# settings_manager / history_manager / memory_store, which read %APPDATA%\AURA at import time.
_TEST_APPDATA = tempfile.mkdtemp(prefix="aura-tests-")
os.environ["APPDATA"] = _TEST_APPDATA
os.environ.pop("GEMINI_API_KEY", None)
atexit.register(shutil.rmtree, _TEST_APPDATA, ignore_errors=True)

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(["pytest"])
    yield app


class _FakeRunKey:
    def __init__(self, store):
        self._store = store

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeWinreg:
    """In-memory stand-in for the HKCU Run key so tests never change what starts with Windows."""
    HKEY_CURRENT_USER = object()
    KEY_READ = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self):
        self.values = {}

    def OpenKey(self, *_args, **_kwargs):
        return _FakeRunKey(self.values)

    def QueryValueEx(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, _key, name, _reserved, _type, value):
        self.values[name] = value

    def DeleteValue(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


@pytest.fixture(autouse=True)
def fake_startup_registry(monkeypatch):
    import app.lifecycle as lifecycle
    fake = _FakeWinreg()
    monkeypatch.setattr(lifecycle, "winreg", fake)
    return fake
