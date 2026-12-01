"""
App Icon Helper.
Loads the multi-resolution Claude-style AURA icon for Windows Taskbar, Alt-Tab, and Window Titlebars.
"""

import sys
from pathlib import Path
from PySide6.QtGui import QIcon


def get_app_icon_path() -> Path:
    """Return the filesystem path to app_icon.ico or app_icon.png."""
    if getattr(sys, "frozen", False):
        base_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base_dir = Path(__file__).resolve().parent.parent

    for name in ("app_icon.ico", "app_icon.png"):
        p = base_dir / name
        if p.exists():
            return p
    return base_dir / "app_icon.ico"


def get_app_icon() -> QIcon:
    """Return QIcon loaded from the resolved icon file."""
    p = get_app_icon_path()
    if p.exists():
        return QIcon(str(p))
    return QIcon()
