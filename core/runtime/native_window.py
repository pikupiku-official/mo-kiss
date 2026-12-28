"""Win32 geometry for the single window owned by pygame.display."""

import ctypes
import math
from ctypes import wintypes

import pygame


def _caption_height(dpi, system_height, diagonal=0):
    # Physical panel size matters even when both displays run at 100%.
    if 0 < diagonal <= 18.5 or (not diagonal and dpi > 96):
        return system_height
    return round(14 * dpi / 96)


def caption_metrics():
    """Return the active screen's DPI and caption-button height."""
    if not pygame.display.get_surface() or pygame.display.get_driver() != "windows":
        return 96, 14
    user = ctypes.windll.user32
    if not hasattr(user, "GetDpiForWindow"):
        return 96, 14
    hwnd = wintypes.HWND(pygame.display.get_wm_info()["window"])
    dpi = user.GetDpiForWindow(hwnd) or 96
    from PyQt5.QtWidgets import QApplication
    diagonal = 0
    if QApplication.instance() is not None:
        # Qt and Win32 share screen origins on Windows, even at mixed DPI.
        user.MonitorFromWindow.restype = wintypes.HMONITOR
        monitor = user.MonitorFromWindow(hwnd, 2)
        info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
        if user.GetMonitorInfoW(wintypes.HMONITOR(monitor), ctypes.byref(info)):
            for screen in QApplication.screens():
                rect = screen.geometry()
                if (rect.x(), rect.y()) == (info.monitor.left, info.monitor.top):
                    size = screen.physicalSize()
                    if size.width() > 0 and size.height() > 0:
                        diagonal = math.hypot(size.width(), size.height()) / 25.4
                    break
    return dpi, _caption_height(dpi, max(22, user.GetSystemMetricsForDpi(31, dpi)), diagonal)


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("monitor", wintypes.RECT),
        ("work", wintypes.RECT),
        ("flags", wintypes.DWORD),
    ]


def _rect(native):
    return pygame.Rect(native.left, native.top, native.right - native.left, native.bottom - native.top)


class WindowsWindow:
    @classmethod
    def from_display(cls):
        if pygame.display.get_driver() != "windows":
            return None
        return cls(pygame.display.get_wm_info()["window"])

    def __init__(self, handle):
        self.handle = handle
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._get_rect = user32.GetWindowRect
        self._get_rect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        self._get_rect.restype = wintypes.BOOL
        self._get_client = user32.GetClientRect
        self._get_client.argtypes = self._get_rect.argtypes
        self._get_client.restype = wintypes.BOOL
        self._is_visible = user32.IsWindowVisible
        self._is_visible.argtypes = (wintypes.HWND,)
        self._is_visible.restype = wintypes.BOOL
        self._move = user32.SetWindowPos
        self._move.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
        self._move.restype = wintypes.BOOL
        self._get_cursor = user32.GetCursorPos
        self._get_cursor.argtypes = (ctypes.POINTER(wintypes.POINT),)
        self._get_cursor.restype = wintypes.BOOL
        self._monitor_from_window = user32.MonitorFromWindow
        self._monitor_from_window.argtypes = (wintypes.HWND, wintypes.DWORD)
        self._monitor_from_window.restype = wintypes.HMONITOR
        self._get_monitor = user32.GetMonitorInfoW
        self._get_monitor.argtypes = (wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo))
        self._get_monitor.restype = wintypes.BOOL
        self._show = user32.ShowWindow
        self._show.argtypes = (wintypes.HWND, ctypes.c_int)
        self._show.restype = wintypes.BOOL

    def bounds(self):
        rect = wintypes.RECT()
        if not self._get_rect(self.handle, ctypes.byref(rect)):
            raise ctypes.WinError(ctypes.get_last_error())
        return _rect(rect)

    def client_size(self):
        rect = wintypes.RECT()
        if not self._get_client(self.handle, ctypes.byref(rect)):
            raise ctypes.WinError(ctypes.get_last_error())
        return rect.right, rect.bottom

    def is_visible(self):
        return bool(self._is_visible(self.handle))

    def move(self, rect):
        if rect.size != self.client_size():
            # SDL owns the client area and its backing surface. With the same
            # software-window flags, set_mode resizes that window in place.
            flags = pygame.NOFRAME
            if not self.is_visible():
                flags |= pygame.HIDDEN
            pygame.display.set_mode(rect.size, flags)
        if rect.topleft == self.bounds().topleft:
            return
        no_size, no_zorder, no_activate = 0x0001, 0x0004, 0x0010
        if not self._move(self.handle, None, rect.x, rect.y, 0, 0, no_size | no_zorder | no_activate):
            raise ctypes.WinError(ctypes.get_last_error())

    def pointer(self):
        point = wintypes.POINT()
        if not self._get_cursor(ctypes.byref(point)):
            raise ctypes.WinError(ctypes.get_last_error())
        return point.x, point.y

    def monitor_bounds(self, *, work_area):
        nearest_monitor = 2
        monitor = self._monitor_from_window(self.handle, nearest_monitor)
        info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
        if not self._get_monitor(monitor, ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        return _rect(info.work if work_area else info.monitor)

    def minimize(self):
        minimize = 6
        self._show(self.handle, minimize)
