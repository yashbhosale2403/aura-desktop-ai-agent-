"""
Follow Windows' "Make text bigger" setting (Settings > Accessibility > Text size).

Qt follows display scaling but not that setting, and AURA sets most text sizes in
stylesheets as pixels. When the setting is above 100%, this scales the app font and
every `font-size: Npx` in widget stylesheets, including ones set later (status pills
restyle themselves as the state changes).
"""
from __future__ import annotations

import logging
import os
import re

from PySide6.QtCore import QEvent, QObject

logger = logging.getLogger(__name__)

_PX_RE = re.compile(r"font-size:(\s*)(\d+(?:\.\d+)?)px")
_SCALED_PROP = "_aura_scaled_qss"
_MAX_SCALE = 2.25  # Windows allows up to 225%


def windows_text_scale() -> float:
    """Windows text size as a factor (1.0 = 100%). AURA_TEXT_SCALE overrides it (tests, support)."""
    override = os.environ.get("AURA_TEXT_SCALE")
    if override:
        try:
            return max(1.0, min(_MAX_SCALE, float(override)))
        except ValueError:
            pass
    try:
        import winreg  # read-only lookup
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as key:
            value, _ = winreg.QueryValueEx(key, "TextScaleFactor")
        return max(1.0, min(_MAX_SCALE, int(value) / 100.0))
    except Exception:
        return 1.0


def scale_stylesheet(qss: str, factor: float) -> str:
    """Scale every `font-size: Npx` in a stylesheet (whole pixels, never smaller)."""
    if not qss or factor <= 1.0:
        return qss

    def _scaled(m: re.Match) -> str:
        return f"font-size:{m.group(1)}{max(1, round(float(m.group(2)) * factor))}px"

    return _PX_RE.sub(_scaled, qss)


class _StylesheetScaler(QObject):
    def __init__(self, factor: float, parent=None):
        super().__init__(parent)
        self.factor = factor

    def eventFilter(self, obj, event):
        et = event.type()
        if et in (QEvent.Polish, QEvent.StyleChange) and hasattr(obj, "styleSheet"):
            try:
                qss = obj.styleSheet()
                if qss and "font-size" in qss and qss != obj.property(_SCALED_PROP):
                    scaled = scale_stylesheet(qss, self.factor)
                    obj.setProperty(_SCALED_PROP, scaled)  # set first: setStyleSheet re-enters here
                    if scaled != qss:
                        obj.setStyleSheet(scaled)
            except RuntimeError:
                pass  # widget already being destroyed
        return False


def install_text_scaling(app, factor: float | None = None) -> float:
    """Apply the Windows text size to the whole app. Returns the factor used."""
    factor = windows_text_scale() if factor is None else max(1.0, min(_MAX_SCALE, factor))
    if factor <= 1.0:
        return 1.0
    font = app.font()
    if font.pointSizeF() > 0:
        font.setPointSizeF(font.pointSizeF() * factor)
    elif font.pixelSize() > 0:
        font.setPixelSize(round(font.pixelSize() * factor))
    app.setFont(font)
    if app.styleSheet():
        app.setStyleSheet(scale_stylesheet(app.styleSheet(), factor))
    scaler = _StylesheetScaler(factor, app)
    app.installEventFilter(scaler)
    app._aura_text_scaler = scaler  # keep it alive
    logger.info("Following Windows text size: %d%%", round(factor * 100))
    return factor
