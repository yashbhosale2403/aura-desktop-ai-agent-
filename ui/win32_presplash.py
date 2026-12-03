"""
Instant Zero-Dependency Native Win32 Pre-Splash Window (< 50ms startup).
Appears before PySide6 / NumPy / heavy modules finish loading, then hands off
seamlessly to Qt's SplashWindow.
"""

import ctypes
from ctypes import wintypes
import sys
import threading
import time
from typing import Optional


class Win32PreSplash:
    """Pure-ctypes Win32 GDI frameless card shown before Qt initializes."""

    def __init__(self, title: str = "AURA", subtitle: str = "AURA is launching..."):
        self.title = title
        self.subtitle = subtitle
        self._hwnd: int = 0
        self._thread: Optional[threading.Thread] = None
        self._ready_evt = threading.Event()
        self._closed = False

    def start(self, timeout: float = 0.25) -> None:
        """Spawn background Win32 message-pump window cleanly (non-blocking)."""
        if sys.platform != "win32":
            return
        self._thread = threading.Thread(target=self._run, name="AURA_Win32PreSplash", daemon=True)
        self._thread.start()
        self._ready_evt.wait(timeout=timeout)

    def close(self) -> None:
        """Close the Win32 pre-splash cleanly once Qt SplashWindow is visible."""
        if self._closed or sys.platform != "win32":
            return
        self._closed = True
        hwnd = self._hwnd
        if hwnd:
            try:
                WM_CLOSE = 0x0010
                ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass

    def _run(self) -> None:
        try:
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            kernel32 = ctypes.windll.kernel32

            LRESULT = ctypes.c_ssize_t
            LPARAM = ctypes.c_ssize_t
            WPARAM = ctypes.c_size_t
            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
            user32.DefWindowProcW.restype = LRESULT
            user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
            user32.PostMessageW.restype = wintypes.BOOL
            user32.CreateWindowExW.argtypes = [
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
            ]
            user32.CreateWindowExW.restype = wintypes.HWND
            user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
            user32.SetTimer.restype = ctypes.c_size_t
            user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
            user32.KillTimer.restype = wintypes.BOOL
            user32.DestroyWindow.argtypes = [wintypes.HWND]
            user32.DestroyWindow.restype = wintypes.BOOL
            user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
            user32.InvalidateRect.restype = wintypes.BOOL
            user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
            user32.SetWindowRgn.restype = ctypes.c_int
            user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.c_void_p]
            user32.BeginPaint.restype = wintypes.HDC
            user32.EndPaint.argtypes = [wintypes.HWND, ctypes.c_void_p]
            user32.EndPaint.restype = wintypes.BOOL
            user32.UpdateWindow.argtypes = [wintypes.HWND]
            user32.UpdateWindow.restype = wintypes.BOOL
            user32.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.c_void_p, wintypes.UINT]
            user32.DrawTextW.restype = ctypes.c_int
            user32.FillRect.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.HBRUSH]
            user32.FillRect.restype = ctypes.c_int
            kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE
            gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
            gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
            gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.COLORREF]
            gdi32.CreatePen.restype = wintypes.HPEN
            gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
            gdi32.SelectObject.restype = wintypes.HGDIOBJ
            gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
            gdi32.DeleteObject.restype = wintypes.BOOL
            gdi32.RoundRect.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
            gdi32.RoundRect.restype = wintypes.BOOL
            gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
            gdi32.SetBkMode.restype = ctypes.c_int
            gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
            gdi32.SetTextColor.restype = wintypes.COLORREF
            gdi32.CreateFontW.argtypes = [
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
            ]
            gdi32.CreateFontW.restype = wintypes.HFONT
            gdi32.CreateRoundRectRgn.argtypes = [
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int
            ]
            gdi32.CreateRoundRectRgn.restype = wintypes.HRGN

            WNDPROC = ctypes.WINFUNCTYPE(
                LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM
            )

            class WNDCLASSEXW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.UINT),
                    ("style", wintypes.UINT),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                    ("hIconSm", wintypes.HICON),
                ]

            class PAINTSTRUCT(ctypes.Structure):
                _fields_ = [
                    ("hdc", wintypes.HDC),
                    ("fErase", wintypes.BOOL),
                    ("rcPaint", wintypes.RECT),
                    ("fRestore", wintypes.BOOL),
                    ("fIncUpdate", wintypes.BOOL),
                    ("rgbReserved", ctypes.c_byte * 32),
                ]

            def _rgb(r: int, g: int, b: int) -> int:
                return r | (g << 8) | (b << 16)

            width, height = 380, 192
            screen_w = user32.GetSystemMetrics(0)
            screen_h = user32.GetSystemMetrics(1)
            x = max(0, (screen_w - width) // 2)
            y = max(0, (screen_h - height) // 2)

            title_txt = self.title
            sub_txt = self.subtitle
            hint_txt = "Preparing runtime..."
            t_start = time.monotonic()

            def _wnd_proc(hwnd, msg, wparam, lparam):
                WM_PAINT = 0x000F
                WM_DESTROY = 0x0002
                WM_CLOSE = 0x0010
                WM_TIMER = 0x0113

                if msg == WM_PAINT:
                    ps = PAINTSTRUCT()
                    hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
                    try:
                        # Background #0F0B19 and border #B87CF8 -> RGB(15,11,25) / RGB(150,104,225)
                        bg_brush = gdi32.CreateSolidBrush(_rgb(15, 11, 25))
                        pen = gdi32.CreatePen(0, 2, _rgb(142, 92, 232))
                        old_brush = gdi32.SelectObject(hdc, bg_brush)
                        old_pen = gdi32.SelectObject(hdc, pen)
                        gdi32.RoundRect(hdc, 0, 0, width - 1, height - 1, 24, 24)
                        gdi32.SelectObject(hdc, old_brush)
                        gdi32.SelectObject(hdc, old_pen)
                        gdi32.DeleteObject(bg_brush)
                        gdi32.DeleteObject(pen)

                        gdi32.SetBkMode(hdc, 1)  # TRANSPARENT

                        # Fonts
                        font_title = gdi32.CreateFontW(
                            -26, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI"
                        )
                        font_sub = gdi32.CreateFontW(
                            -15, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI"
                        )
                        font_hint = gdi32.CreateFontW(
                            -12, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI"
                        )

                        old_font = gdi32.SelectObject(hdc, font_title)
                        gdi32.SetTextColor(hdc, _rgb(255, 255, 255))
                        rc_title = wintypes.RECT(28, 34, width - 28, 72)
                        user32.DrawTextW(hdc, title_txt, -1, ctypes.byref(rc_title), 0x00000001)

                        gdi32.SelectObject(hdc, font_sub)
                        gdi32.SetTextColor(hdc, _rgb(196, 181, 253))
                        rc_sub = wintypes.RECT(28, 74, width - 28, 102)
                        user32.DrawTextW(hdc, sub_txt, -1, ctypes.byref(rc_sub), 0x00000001)

                        # Progress track & animated indeterminate shimmer chunk
                        track_brush = gdi32.CreateSolidBrush(_rgb(29, 22, 49))
                        rc_track = wintypes.RECT(32, 118, width - 32, 126)
                        user32.FillRect(hdc, ctypes.byref(rc_track), track_brush)
                        gdi32.DeleteObject(track_brush)

                        elapsed = (time.monotonic() - t_start) * 1.4
                        span = width - 64
                        chunk_w = max(56, span // 3)
                        offset = int((elapsed % 1.0) * (span - chunk_w))
                        chunk_brush = gdi32.CreateSolidBrush(_rgb(138, 86, 248))
                        rc_chunk = wintypes.RECT(32 + offset, 118, 32 + offset + chunk_w, 126)
                        user32.FillRect(hdc, ctypes.byref(rc_chunk), chunk_brush)
                        gdi32.DeleteObject(chunk_brush)

                        gdi32.SelectObject(hdc, font_hint)
                        gdi32.SetTextColor(hdc, _rgb(157, 149, 181))
                        rc_hint = wintypes.RECT(28, 142, width - 28, 168)
                        user32.DrawTextW(hdc, hint_txt, -1, ctypes.byref(rc_hint), 0x00000001)

                        gdi32.SelectObject(hdc, old_font)
                        gdi32.DeleteObject(font_title)
                        gdi32.DeleteObject(font_sub)
                        gdi32.DeleteObject(font_hint)
                    finally:
                        user32.EndPaint(hwnd, ctypes.byref(ps))
                    return 0
                if msg == WM_TIMER:
                    user32.InvalidateRect(hwnd, None, False)
                    return 0
                if msg == WM_CLOSE:
                    user32.KillTimer(hwnd, 1)
                    user32.DestroyWindow(hwnd)
                    return 0
                if msg == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            wndproc = WNDPROC(_wnd_proc)
            hinst = kernel32.GetModuleHandleW(None)
            cls_name = f"AURA_PreSplash_{int(time.monotonic() * 1000)}"

            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
            wc.style = 0x0003  # CS_HREDRAW | CS_VREDRAW
            wc.lpfnWndProc = wndproc
            wc.hInstance = hinst
            wc.hCursor = user32.LoadCursorW(0, 32512)
            wc.lpszClassName = cls_name

            user32.RegisterClassExW(ctypes.byref(wc))

            WS_EX_TOPMOST = 0x00000008
            WS_EX_TOOLWINDOW = 0x00000080
            WS_POPUP = 0x80000000
            WS_VISIBLE = 0x10000000

            hwnd = user32.CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
                cls_name,
                title_txt,
                WS_POPUP | WS_VISIBLE,
                x, y, width, height,
                0, 0, hinst, None,
            )
            self._hwnd = hwnd
            if hwnd:
                try:
                    # Clip to rounded corners matching Qt SplashWindow
                    rgn = gdi32.CreateRoundRectRgn(0, 0, width, height, 24, 24)
                    user32.SetWindowRgn(hwnd, rgn, True)
                except Exception:
                    pass
                user32.SetTimer(hwnd, 1, 35, None)
                user32.UpdateWindow(hwnd)
            self._ready_evt.set()

            if not hwnd or self._closed:
                if hwnd:
                    user32.DestroyWindow(hwnd)
                return

            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            self._ready_evt.set()
