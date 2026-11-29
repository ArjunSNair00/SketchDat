from __future__ import annotations

import ctypes
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QWindow

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


def _get_win32_style(hwnd: int) -> int:
    user32 = ctypes.windll.user32
    if hasattr(user32, "GetWindowLongPtrW"):
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        return int(user32.GetWindowLongPtrW(ctypes.c_void_p(hwnd), GWL_EXSTYLE))
    return int(user32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE))


def _set_win32_style(hwnd: int, style: int) -> None:
    user32 = ctypes.windll.user32
    if hasattr(user32, "SetWindowLongPtrW"):
        user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        user32.SetWindowLongPtrW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_ssize_t,
        ]
        user32.SetWindowLongPtrW(ctypes.c_void_p(hwnd), GWL_EXSTYLE, style)
    else:
        user32.SetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE, style)


def set_overlay_no_activate(window: QWindow | None) -> None:
    if window is None:
        return
    if not (window.flags() & Qt.WindowType.WindowDoesNotAcceptFocus):
        window.setFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
    if sys.platform == "win32":
        hwnd = int(window.winId())
        if hwnd:
            ex_style = _get_win32_style(hwnd)
            new_style = ex_style | WS_EX_LAYERED | WS_EX_NOACTIVATE
            if new_style != ex_style:
                _set_win32_style(hwnd, new_style)


def set_window_click_through(window: QWindow | None, enabled: bool) -> None:
    if window is None:
        return
    has_flag = bool(window.flags() & Qt.WindowType.WindowTransparentForInput)
    if has_flag != enabled:
        window.setFlag(Qt.WindowType.WindowTransparentForInput, enabled)
    if sys.platform == "win32":
        hwnd = int(window.winId())
        if hwnd:
            ex_style = _get_win32_style(hwnd)
            if enabled:
                new_style = ex_style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
            else:
                new_style = (ex_style | WS_EX_LAYERED | WS_EX_NOACTIVATE) & ~WS_EX_TRANSPARENT
            if new_style != ex_style:
                _set_win32_style(hwnd, new_style)


def set_always_on_top(window: QWindow | None, enabled: bool) -> None:
    if window is None:
        return
    has_hint = bool(window.flags() & Qt.WindowType.WindowStaysOnTopHint)
    if has_hint != enabled:
        window.setFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
    if sys.platform == "win32":
        hwnd = int(window.winId())
        if hwnd:
            ctypes.windll.user32.SetWindowPos(
                ctypes.c_void_p(hwnd),
                ctypes.c_void_p(HWND_TOPMOST if enabled else HWND_NOTOPMOST),
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )


def ensure_always_on_top(window: QWindow | None) -> None:
    if window is None:
        return
    if not (window.flags() & Qt.WindowType.WindowStaysOnTopHint):
        window.setFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    if sys.platform == "win32":
        hwnd = int(window.winId())
        if hwnd:
            ctypes.windll.user32.SetWindowPos(
                ctypes.c_void_p(hwnd),
                ctypes.c_void_p(HWND_TOPMOST),
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )


def stack_overlay_below_composer(
    overlay_window: QWindow | None, composer_window: QWindow | None
) -> None:
    ensure_always_on_top(overlay_window)
    ensure_always_on_top(composer_window)
    if composer_window is not None:
        composer_window.raise_()
