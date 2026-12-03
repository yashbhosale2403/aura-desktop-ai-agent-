"""
Studio UI Kit for AURA Voice Intelligence.
Provides:
- Windows 11 DWM Dark Title Bar, Rounded Corners & Obsidian Caption Color
- Crisp Anti-Aliased QPainter Vector Icons (Zero QtSvg dependency; PyInstaller safe)
- Animated iOS/macOS Sliding Pill ToggleSwitch (QCheckBox subclass)
- Smooth Opacity/Geometry Fade-In Helper
"""

import sys
import ctypes
from pathlib import Path
from typing import Dict

from PySide6.QtCore import Qt, QPointF, QRectF, Property, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath
from PySide6.QtWidgets import QCheckBox, QWidget


_ICON_CACHE: Dict[tuple, QIcon] = {}


def apply_dark_dwm_frame(widget: QWidget) -> None:
    """Apply Windows 11 DWM immersive dark titlebar, obsidian caption color, and rounded corners."""
    if sys.platform != "win32" or widget is None:
        return
    try:
        hwnd = int(widget.winId())
        if not hwnd:
            return
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(1)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE, 19 = older Win10 builds
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val))
        dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark_val), ctypes.sizeof(dark_val))
        # 33 = DWMWA_WINDOW_CORNER_PREFERENCE -> 2 (DWMWCP_ROUND)
        corner_pref = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref))
        # 35 = DWMWA_CAPTION_COLOR (COLORREF BGR: #0D0B14 -> 0x00140B0D)
        caption_bgr = ctypes.c_uint32(0x00140B0D)
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_bgr), ctypes.sizeof(caption_bgr))
        # 34 = DWMWA_BORDER_COLOR (COLORREF BGR: #2B2142 -> 0x0042212B)
        border_bgr = ctypes.c_uint32(0x0042212B)
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border_bgr), ctypes.sizeof(border_bgr))
    except Exception:
        pass


def vector_icon(name: str, color: str = "#B87CF8", size: int = 16) -> QIcon:
    """Render a sharp HiDPI monochrome vector icon using pure QPainter paths."""
    key = (name, color, size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    scale = 2  # Render at 2x for crisp HiDPI edges
    px = size * scale
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(scale, scale)

    c = QColor(color)
    pen = QPen(c, max(1.4, size * 0.105), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    s = float(size)
    u = s / 16.0  # Normalized 16x16 coordinate grid

    if name == "sparkles":
        path = QPainterPath()
        path.moveTo(8 * u, 1.5 * u)
        path.quadTo(8 * u, 7.6 * u, 14.5 * u, 8 * u)
        path.quadTo(8 * u, 8.4 * u, 8 * u, 14.5 * u)
        path.quadTo(8 * u, 8.4 * u, 1.5 * u, 8 * u)
        path.quadTo(8 * u, 7.6 * u, 8 * u, 1.5 * u)
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawPath(path)

    elif name == "history":
        p.drawEllipse(QRectF(2.5 * u, 2.5 * u, 11 * u, 11 * u))
        p.drawLine(QPointF(8 * u, 5 * u), QPointF(8 * u, 8.3 * u))
        p.drawLine(QPointF(8 * u, 8.3 * u), QPointF(10.5 * u, 9.8 * u))

    elif name == "settings":
        p.drawEllipse(QRectF(5.5 * u, 5.5 * u, 5 * u, 5 * u))
        for deg in range(0, 360, 45):
            import math
            rad = math.radians(deg)
            p.drawLine(
                QPointF((8 + 4.3 * math.cos(rad)) * u, (8 + 4.3 * math.sin(rad)) * u),
                QPointF((8 + 6.1 * math.cos(rad)) * u, (8 + 6.1 * math.sin(rad)) * u),
            )

    elif name == "minimize":
        p.drawLine(QPointF(3.8 * u, 8 * u), QPointF(12.2 * u, 8 * u))

    elif name == "zen":
        # Compact/expand dual chevron inward/outward look
        p.drawRoundedRect(QRectF(2.4 * u, 3.2 * u, 11.2 * u, 9.6 * u), 2.2 * u, 2.2 * u)
        p.drawLine(QPointF(2.8 * u, 6.4 * u), QPointF(13.2 * u, 6.4 * u))

    elif name == "mic":
        p.drawRoundedRect(QRectF(5.8 * u, 2.0 * u, 4.4 * u, 7.2 * u), 2.2 * u, 2.2 * u)
        p.drawArc(QRectF(4.0 * u, 5.2 * u, 8.0 * u, 6.2 * u), 180 * 16, 180 * 16)
        p.drawLine(QPointF(8 * u, 11.5 * u), QPointF(8 * u, 14.0 * u))
        p.drawLine(QPointF(5.5 * u, 14.0 * u), QPointF(10.5 * u, 14.0 * u))

    elif name in ("volume", "volume_off"):
        poly = QPainterPath()
        poly.moveTo(2.5 * u, 6.2 * u)
        poly.lineTo(5.2 * u, 6.2 * u)
        poly.lineTo(8.5 * u, 3.4 * u)
        poly.lineTo(8.5 * u, 12.6 * u)
        poly.lineTo(5.2 * u, 9.8 * u)
        poly.lineTo(2.5 * u, 9.8 * u)
        poly.closeSubpath()
        p.drawPath(poly)
        if name == "volume":
            p.drawArc(QRectF(9.0 * u, 5.5 * u, 3.4 * u, 5.0 * u), -55 * 16, 110 * 16)
            p.drawArc(QRectF(10.2 * u, 3.8 * u, 4.4 * u, 8.4 * u), -55 * 16, 110 * 16)
        else:
            p.drawLine(QPointF(11.0 * u, 5.8 * u), QPointF(14.0 * u, 10.2 * u))
            p.drawLine(QPointF(14.0 * u, 5.8 * u), QPointF(11.0 * u, 10.2 * u))

    elif name == "send":
        p.drawLine(QPointF(8 * u, 13.0 * u), QPointF(8 * u, 3.4 * u))
        p.drawLine(QPointF(4.2 * u, 7.0 * u), QPointF(8 * u, 3.2 * u))
        p.drawLine(QPointF(11.8 * u, 7.0 * u), QPointF(8 * u, 3.2 * u))

    elif name == "copy":
        p.drawRoundedRect(QRectF(5.4 * u, 5.4 * u, 7.8 * u, 7.8 * u), 1.6 * u, 1.6 * u)
        path = QPainterPath()
        path.moveTo(4.0 * u, 10.4 * u)
        path.lineTo(3.2 * u, 10.4 * u)
        path.lineTo(3.2 * u, 3.2 * u)
        path.lineTo(10.4 * u, 3.2 * u)
        path.lineTo(10.4 * u, 4.0 * u)
        p.drawPath(path)

    elif name == "paste":
        p.drawRoundedRect(QRectF(3.5 * u, 4.0 * u, 9.0 * u, 9.8 * u), 1.6 * u, 1.6 * u)
        p.drawRoundedRect(QRectF(5.8 * u, 2.2 * u, 4.4 * u, 2.4 * u), 0.9 * u, 0.9 * u)
        p.drawLine(QPointF(6.0 * u, 8.6 * u), QPointF(10.0 * u, 8.6 * u))
        p.drawLine(QPointF(8.0 * u, 6.8 * u), QPointF(8.0 * u, 10.6 * u))

    elif name == "stop":
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(4.2 * u, 4.2 * u, 7.6 * u, 7.6 * u), 2.0 * u, 2.0 * u)

    elif name == "chevron_down":
        p.drawLine(QPointF(3.5 * u, 5.8 * u), QPointF(8.0 * u, 10.4 * u))
        p.drawLine(QPointF(8.0 * u, 10.4 * u), QPointF(12.5 * u, 5.8 * u))

    p.end()
    icon = QIcon(pm)
    _ICON_CACHE[key] = icon
    return icon


def ensure_chevron_png(color: str = "#9D95B5") -> str:
    """Create a tiny cached PNG chevron for crisp QComboBox::down-arrow rendering."""
    import tempfile
    cache_path = Path(tempfile.gettempdir()) / f"aura_chevron_{color.lstrip('#')}.png"
    if not cache_path.exists():
        icon = vector_icon("chevron_down", color=color, size=12)
        icon.pixmap(12, 12).save(str(cache_path), "PNG")
    return str(cache_path).replace("\\", "/")


class ToggleSwitch(QCheckBox):
    """Animated iOS/macOS style pill toggle switch (100% QCheckBox API compatible)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._offset = 0.0
        self._anim = QPropertyAnimation(self, b"thumb_offset", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(self._animate_toggle)

    def get_thumb_offset(self) -> float:
        return self._offset

    def set_thumb_offset(self, val: float) -> None:
        self._offset = float(val)
        self.update()

    thumb_offset = Property(float, get_thumb_offset, set_thumb_offset)

    def _animate_toggle(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        self._offset = 1.0 if checked else 0.0
        self.update()

    def sizeHint(self):
        sz = super().sizeHint()
        return sz.expandedTo(QRectF(0, 0, 56 + len(self.text()) * 7, 26).size().toSize())

    def hitButton(self, pos) -> bool:
        return self.contentsRect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        track_w, track_h = 38.0, 20.0
        y = (self.height() - track_h) / 2.0
        track_rect = QRectF(0.0, y, track_w, track_h)

        # Interpolate obsidian track -> luminous violet
        t = max(0.0, min(1.0, self._offset))
        if self.isChecked() and t == 0.0:
            t = 1.0
        r = int(38 + t * (108 - 38))
        g = int(31 + t * (56 - 31))
        b = int(58 + t * (247 - 58))
        p.setBrush(QColor(r, g, b))
        p.setPen(QPen(QColor(184, 124, 248, 95 if t > 0.5 else 55), 1.0))
        p.drawRoundedRect(track_rect, track_h / 2.0, track_h / 2.0)

        # Crisp sliding thumb
        thumb_d = 14.0
        thumb_x = 3.0 + t * (track_w - thumb_d - 6.0)
        thumb_y = y + (track_h - thumb_d) / 2.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF") if t > 0.2 else QColor("#B4ACC8"))
        p.drawEllipse(QRectF(thumb_x, thumb_y, thumb_d, thumb_d))

        # Label text cleanly aligned right of switch
        if self.text():
            p.setPen(QColor("#E4E4E7") if self.isEnabled() else QColor("#71717A"))
            text_rect = QRectF(track_w + 10.0, 0.0, max(10.0, self.width() - track_w - 10.0), float(self.height()))
            p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self.text())

        p.end()


# =============================================================================
# Windows 10/11 Taskbar Progress & Overlay Badge (ITaskbarList3 via ctypes COM)
# =============================================================================
class WindowsTaskbarController:
    """
    Lightweight pure-ctypes COM wrapper around Windows ITaskbarList3 to render
    taskbar button progress bars and status dot overlays without PySide6 QtWinExtras.
    """

    TBPF_NOPROGRESS = 0x0
    TBPF_INDETERMINATE = 0x1
    TBPF_NORMAL = 0x2
    TBPF_ERROR = 0x4
    TBPF_PAUSED = 0x8

    def __init__(self, widget: Optional[QWidget] = None):
        self._widget = widget
        self._taskbar_ptr = None
        self._init_done = False

    def attach(self, widget: QWidget) -> None:
        self._widget = widget

    def _ensure_com(self) -> bool:
        if self._init_done:
            return self._taskbar_ptr is not None
        self._init_done = True
        if sys.platform != "win32":
            return False
        try:
            ole32 = ctypes.windll.ole32
            ole32.CoInitialize(None)

            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", ctypes.c_uint32),
                    ("Data2", ctypes.c_uint16),
                    ("Data3", ctypes.c_uint16),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            # CLSID_TaskbarList = {56FDF344-FD6D-11d0-958A-006097C9A090}
            clsid = GUID(0x56FDF344, 0xFD6D, 0x11D0, (ctypes.c_ubyte * 8)(0x95, 0x8A, 0x00, 0x60, 0x97, 0xC9, 0xA0, 0x90))
            # IID_ITaskbarList3 = {EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF}
            iid = GUID(0xEA1AFB91, 0x9E28, 0x4B86, (ctypes.c_ubyte * 8)(0x90, 0xE9, 0x9E, 0x9F, 0x8A, 0x5E, 0xEF, 0xAF))

            ptr = ctypes.c_void_p()
            hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(ptr))
            if hr != 0 or not ptr.value:
                return False

            # vtable[3] = HrInit()
            vtable = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
            hr_init = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtable[3])
            if hr_init(ptr) != 0:
                return False

            self._taskbar_ptr = ptr
            return True
        except Exception:
            self._taskbar_ptr = None
            return False

    def _hwnd(self) -> int:
        if self._widget is None:
            return 0
        try:
            if not self._widget.isVisible():
                return 0
            return int(self._widget.winId())
        except Exception:
            return 0

    def set_progress(self, value: int, maximum: int = 100, state: int = TBPF_NORMAL) -> None:
        hwnd = self._hwnd()
        if not hwnd or not self._ensure_com():
            return
        try:
            ptr = self._taskbar_ptr
            vtable = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
            # vtable[9] = SetProgressValue(hwnd, ullCompleted, ullTotal)
            set_val = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64)(vtable[9])
            # vtable[10] = SetProgressState(hwnd, tbpFlags)
            set_state = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)(vtable[10])
            set_state(ptr, hwnd, int(state))
            if state not in (self.TBPF_NOPROGRESS, self.TBPF_INDETERMINATE):
                set_val(ptr, hwnd, max(0, int(value)), max(1, int(maximum)))
        except Exception:
            pass

    def clear_progress(self) -> None:
        self.set_progress(0, 100, self.TBPF_NOPROGRESS)

    def set_badge_color(self, hex_color: Optional[str], description: str = "") -> None:
        """Draw a crisp 16x16 taskbar status overlay badge or clear it when None."""
        hwnd = self._hwnd()
        if not hwnd or not self._ensure_com():
            return
        try:
            ptr = self._taskbar_ptr
            vtable = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
            # vtable[18] = SetOverlayIcon(hwnd, hIcon, pszDescription)
            set_overlay = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p)(vtable[18])
            if not hex_color:
                set_overlay(ptr, hwnd, None, "")
                return

            from PySide6.QtGui import QImage
            pm = QPixmap(16, 16)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QPen(QColor("#0D0B14"), 2.0))
            p.setBrush(QColor(hex_color))
            p.drawEllipse(QRectF(2.0, 2.0, 12.0, 12.0))
            p.end()
            hicon = pm.toImage().convertToFormat(QImage.Format_ARGB32).toHICON() if hasattr(QImage, "toHICON") else 0
            if hicon:
                set_overlay(ptr, hwnd, hicon, description)
                try:
                    ctypes.windll.user32.DestroyIcon(hicon)
                except Exception:
                    pass
        except Exception:
            pass

