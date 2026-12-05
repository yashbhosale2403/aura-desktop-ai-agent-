"""Explain this (Ctrl+Alt+E): the screen under the pointer freezes and dims; drag over the part
you want explained, or just click a window to take the whole window. Esc cancels.

The picture is cropped from a still frame taken before the overlay appeared, so AURA itself is
never in it. `captured` gives JPEG bytes; nothing leaves this PC until the app decides where to
send them (Hybrid keeps screen pictures on this PC).
"""
from __future__ import annotations

import ctypes
import os
from typing import Optional, Tuple

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

MIN_DRAG = 8  # pixels; anything smaller is a click (take the whole window)
JPEG_QUALITY = 82
MAX_SIDE = 1600


def _monitor_origin(x: int, y: int) -> Tuple[int, int]:
    """Physical top-left of the monitor holding (x, y) physical pixels."""
    try:
        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]

        user32 = ctypes.windll.user32
        user32.MonitorFromPoint.restype = ctypes.c_void_p
        mon = user32.MonitorFromPoint(POINT(x, y), 2)  # MONITOR_DEFAULTTONEAREST
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(info)):
            return info.rcMonitor.left, info.rcMonitor.top
    except Exception:
        pass
    return 0, 0


def window_rect_at(x: int, y: int) -> Optional[Tuple[int, int, int, int]]:
    """Physical (left, top, right, bottom) of the topmost visible window of another app under the
    point, using the visible frame (no invisible resize borders). None if there isn't one."""
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        own_pid = os.getpid()
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        def _each(hwnd, _lp):
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == own_pid:
                return True
            cloaked = ctypes.c_int(0)
            dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if cloaked.value:
                return True
            if user32.GetWindowLongW(hwnd, -20) & 0x00000080:  # tool windows
                return True
            rect = wintypes.RECT()
            if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
            if rect.left <= x < rect.right and rect.top <= y < rect.bottom and rect.right - rect.left > 40:
                found.append((rect.left, rect.top, rect.right, rect.bottom))
                return False  # Z-order: the first hit is the one on top
            return True

        user32.EnumWindows(_each, 0)
        return found[0] if found else None
    except Exception:
        return None


def pixmap_to_jpeg(pm: QPixmap, max_side: int = MAX_SIDE, quality: int = JPEG_QUALITY) -> bytes:
    if pm.isNull():
        return b""
    if max(pm.width(), pm.height()) > max_side:
        pm = pm.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    pm.save(buf, "JPEG", quality)
    buf.close()
    return bytes(data)


class RegionCaptureOverlay(QWidget):
    captured = Signal(bytes, str)  # (JPEG bytes, "area" or "window")
    cancelled = Signal()

    def __init__(self, screen=None, frozen: Optional[QPixmap] = None, prompt: str = ""):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setAccessibleName("Drag to select an area to explain")
        self.prompt = prompt
        self._screen = screen or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self._frozen = frozen if frozen is not None else self._screen.grabWindow(0)
        self._dpr = self._frozen.width() / max(1, self._screen.geometry().width())
        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self._done = False
        self.setGeometry(self._screen.geometry())

    # -------------------------------------------------------------- showing
    def start(self):
        self.setGeometry(self._screen.geometry())
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

    def selection_rect(self) -> QRect:
        if self._origin is None or self._current is None:
            return QRect()
        return QRect(self._origin, self._current).normalized()

    # -------------------------------------------------------------- painting
    def paintEvent(self, _event):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self._frozen)
        p.fillRect(self.rect(), QColor(4, 6, 14, 150))
        sel = self.selection_rect()
        if sel.width() >= MIN_DRAG and sel.height() >= MIN_DRAG:
            src = QRect(int(sel.x() * self._dpr), int(sel.y() * self._dpr),
                        int(sel.width() * self._dpr), int(sel.height() * self._dpr))
            p.drawPixmap(sel, self._frozen, src)
            p.setPen(QPen(QColor(94, 234, 212), 2))
            p.drawRect(sel.adjusted(0, 0, -1, -1))
            size = f"{src.width()} × {src.height()}"
            p.setFont(QFont("Segoe UI", 9))
            p.setPen(QColor(255, 255, 255))
            p.drawText(sel.x() + 4, max(14, sel.y() - 6), size)
        # Hint pill
        hint = self.prompt or "Drag over what you want explained  ·  Click a window to take all of it  ·  Esc to cancel"
        p.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
        fm = p.fontMetrics()
        w = fm.horizontalAdvance(hint) + 32
        box = QRect((self.width() - w) // 2, 28, w, 36)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor(94, 234, 212, 140), 1))
        p.setBrush(QColor(18, 20, 28, 235))
        p.drawRoundedRect(box, 18, 18)
        p.setPen(QColor(236, 238, 242))
        p.drawText(box, Qt.AlignCenter, hint)
        p.end()

    # -------------------------------------------------------------- mouse & keys
    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self._cancel()
            return
        self._origin = event.position().toPoint()
        self._current = self._origin
        self.update()

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if self._origin is None or event.button() != Qt.LeftButton:
            return
        self._current = event.position().toPoint()
        sel = self.selection_rect()
        if sel.width() < MIN_DRAG or sel.height() < MIN_DRAG:
            self._capture_window_at(self._current)
        else:
            self._finish(self.crop_logical(sel), "area")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._cancel()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._finish(self._frozen, "window")  # the whole screen
        else:
            super().keyPressEvent(event)

    # -------------------------------------------------------------- results
    def crop_logical(self, sel: QRect) -> QPixmap:
        src = QRect(int(sel.x() * self._dpr), int(sel.y() * self._dpr),
                    int(sel.width() * self._dpr), int(sel.height() * self._dpr))
        return self._frozen.copy(src)

    def _capture_window_at(self, local: QPoint):
        phys_x = int((self._screen.geometry().x() + local.x()) * self._dpr)
        phys_y = int((self._screen.geometry().y() + local.y()) * self._dpr)
        rect = window_rect_at(phys_x, phys_y)
        if rect is None:
            self._finish(self._frozen, "window")
            return
        ox, oy = _monitor_origin(phys_x, phys_y)
        l, t, r, b = rect
        src = QRect(l - ox, t - oy, r - l, b - t).intersected(QRect(0, 0, self._frozen.width(), self._frozen.height()))
        self._finish(self._frozen.copy(src) if src.isValid() else self._frozen, "window")

    def _finish(self, pm: QPixmap, kind: str):
        if self._done:
            return
        self._done = True
        data = pixmap_to_jpeg(pm)
        self.hide()
        if data:
            self.captured.emit(data, kind)
        else:
            self.cancelled.emit()
        self.close()

    def _cancel(self):
        if self._done:
            return
        self._done = True
        self.hide()
        self.cancelled.emit()
        self.close()
