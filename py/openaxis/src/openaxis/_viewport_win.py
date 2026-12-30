"""Win32 client geometry. Loaded only during native capture."""
import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache
import os

from .viewport import Rect, WindowRef, clear, client_relative


@lru_cache(maxsize=1)
def _user32():
    user = c.WinDLL("user32")
    user.SetThreadDpiAwarenessContext.argtypes = [w.HANDLE]
    user.SetThreadDpiAwarenessContext.restype = w.HANDLE
    user.GetAncestor.argtypes = [w.HWND, w.UINT]
    user.GetAncestor.restype = w.HWND
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = [w.HWND]
    user.GetClientRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
    user.ClientToScreen.argtypes = user.ScreenToClient.argtypes = [w.HWND, c.POINTER(w.POINT)]
    return user


def capture(hwnd, region):
    try:
        user = _user32()
    except (OSError, AttributeError):
        return clear()
    previous = user.SetThreadDpiAwarenessContext(-3)  # per-monitor aware
    if not previous:
        return clear()
    try:
        root = user.GetAncestor(hwnd, 2)  # GA_ROOT
        owner, rect, pt = w.DWORD(), w.RECT(), w.POINT()
        if (not root or not user.IsWindowVisible(hwnd) or user.IsIconic(root)
                or not user.GetWindowThreadProcessId(root, c.byref(owner)) or owner.value != os.getpid()
                or not user.GetClientRect(hwnd, c.byref(rect))
                or not user.ClientToScreen(hwnd, c.byref(pt)) or not user.ScreenToClient(root, c.byref(pt))):
            return clear()
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return clear()
        return client_relative(Rect(pt.x + width * region.x, pt.y + height * region.y,
                                    width * region.width, height * region.height),
                               WindowRef("win32-hwnd", str(root)))
    finally:
        user.SetThreadDpiAwarenessContext(previous)
