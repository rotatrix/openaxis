"""AppKit point conversion for live, caller-owned views on the main thread."""
import ctypes as c
from functools import lru_cache
import platform

from .viewport import Rect, WindowRef, clear, desktop_relative


class _Rect(c.Structure):
    _fields_ = [(name, c.c_double) for name in ("x", "y", "width", "height")]


_P = c.c_void_p


@lru_cache(maxsize=1)
def _runtime():
    lib = c.CDLL("/usr/lib/libobjc.A.dylib")
    for name in ("sel_registerName", "objc_getClass"):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = _P, [c.c_char_p]
    return lib


@lru_cache(maxsize=None)
def _method(name, result, args):
    lib = _runtime()
    selector = lib.sel_registerName(name)
    # Intel returns 32-byte structures in caller-provided storage.
    if result is _Rect and platform.machine() == "x86_64":
        fn = c.CFUNCTYPE(None, c.POINTER(_Rect), _P, _P, *args)(
            c.cast(lib.objc_msgSend_stret, _P).value)

        def invoke(obj, *values):
            rect = _Rect()
            fn(c.byref(rect), obj, selector, *values)
            return rect
        return invoke
    fn = c.CFUNCTYPE(result, _P, _P, *args)(c.cast(lib.objc_msgSend, _P).value)
    return lambda obj, *values: fn(obj, selector, *values)


def _get(obj, name, result=_P):
    return _method(name, result, ())(obj)


def capture(handle, is_window, r):
    view = _get(handle, b"contentView") if is_window else handle
    if not view or _get(view, b"isHiddenOrHasHiddenAncestor", c.c_byte):
        return clear()
    window = _get(view, b"window")
    if not window or not _get(window, b"isVisible", c.c_byte) or _get(window, b"isMiniaturized", c.c_byte):
        return clear()
    number = _get(window, b"windowNumber", c.c_long)
    screens = _get(_runtime().objc_getClass(b"NSScreen"), b"screens")
    primary = _get(screens, b"firstObject")
    if not primary or number <= 0:
        return clear()
    frame = _get(primary, b"frame", _Rect)
    b = _get(view, b"bounds", _Rect)
    if b.width <= 0 or b.height <= 0:
        return clear()
    y = r.y if _get(view, b"isFlipped", c.c_byte) else 1 - r.y - r.height
    local = _Rect(b.x + r.x*b.width, b.y + y*b.height, r.width*b.width, r.height*b.height)
    client = _method(b"convertRect:toView:", _Rect, (_Rect, _P))(view, local, None)
    screen = _method(b"convertRectToScreen:", _Rect, (_Rect,))(window, client)
    if screen.width <= 0 or screen.height <= 0:
        return clear()
    return desktop_relative(Rect(screen.x, frame.y + frame.height - (screen.y + screen.height),
                                 screen.width, screen.height), WindowRef("macos-window-number", str(number)))
