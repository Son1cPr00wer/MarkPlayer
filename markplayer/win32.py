"""Вспомогательные функции Win32 для окна приложения.

Окно делается безрамочным снятием стилей, а не через overrideredirect:
во втором случае Windows не создаёт запись в панели задач и ломается Alt+Tab.
"""

from __future__ import annotations

import ctypes
import sys
from typing import Optional

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_DLGFRAME = 0x00400000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_BORDER = 0x00800000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020
SW_MINIMIZE = 6
GA_ROOT = 2

_border_styles = (WS_CAPTION | WS_THICKFRAME | WS_DLGFRAME | WS_BORDER |
                  WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)


class _Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


_USER32 = None


def is_supported() -> bool:
    return sys.platform == "win32"


def _user32():
    """user32 с явными типами: HWND — указатель, иначе на 64-бит он обрезается."""
    global _USER32
    if _USER32 is None:
        lib = ctypes.windll.user32
        lib.GetAncestor.argtypes = (ctypes.c_void_p, ctypes.c_uint)
        lib.GetAncestor.restype = ctypes.c_void_p
        lib.GetWindowLongW.argtypes = (ctypes.c_void_p, ctypes.c_int)
        lib.GetWindowLongW.restype = ctypes.c_long
        lib.SetWindowLongW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_long)
        lib.SetWindowLongW.restype = ctypes.c_long
        lib.SetWindowPos.argtypes = (ctypes.c_void_p, ctypes.c_void_p,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_uint)
        lib.SetWindowPos.restype = ctypes.c_int
        lib.GetWindowRect.argtypes = (ctypes.c_void_p, ctypes.POINTER(_Rect))
        lib.GetWindowRect.restype = ctypes.c_int
        lib.ShowWindow.argtypes = (ctypes.c_void_p, ctypes.c_int)
        lib.ShowWindow.restype = ctypes.c_int
        _USER32 = lib
    return _USER32


def root_hwnd(widget) -> Optional[int]:
    """HWND верхнего уровня, содержащий данный виджет Tk (результат кэшируется)."""
    if not is_supported():
        return None
    cached = getattr(widget, "_hwnd_cache", None)
    if cached:
        return cached
    try:
        widget.update_idletasks()
        hwnd = _user32().GetAncestor(int(widget.winfo_id()), GA_ROOT)
    except Exception:
        return None
    if not hwnd:
        return None
    try:
        setattr(widget, "_hwnd_cache", hwnd)
    except Exception:
        pass
    return hwnd


def make_frameless(widget) -> None:
    """Убирает системную рамку и заголовок, оставляя окно обычным top-level."""
    hwnd = root_hwnd(widget)
    if not hwnd:
        return
    user32 = _user32()
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    user32.SetWindowLongW(hwnd, GWL_STYLE, style & ~_border_styles)
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)


def ensure_taskbar(widget) -> None:
    """Гарантирует запись в панели задач: снимает TOOLWINDOW, ставит APPWINDOW."""
    hwnd = root_hwnd(widget)
    if not hwnd:
        return
    user32 = _user32()
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    style = (style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)


def window_rect(widget) -> Optional[tuple]:
    """Реальный прямоугольник окна (x, y, width, height) в экранных координатах.

    После снятия рамки Tk продолжает считать, что заголовок на месте, поэтому
    winfo_rootx/rooty врут на высоту заголовка — берём значения у Windows.
    """
    hwnd = root_hwnd(widget)
    if not hwnd:
        return None
    rect = _Rect()
    if not _user32().GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)


def set_rect(widget, x: int, y: int, width: int, height: int) -> None:
    """Задаёт точный прямоугольник окна в экранных координатах."""
    hwnd = root_hwnd(widget)
    if not hwnd:
        widget.geometry(f"{width}x{height}+{x}+{y}")
        return
    _user32().SetWindowPos(hwnd, None, int(x), int(y), int(width), int(height), SWP_NOZORDER)


def minimize(widget) -> bool:
    """Сворачивает окно в панель задач."""
    hwnd = root_hwnd(widget)
    if not hwnd:
        return False
    return bool(_user32().ShowWindow(hwnd, SW_MINIMIZE))
