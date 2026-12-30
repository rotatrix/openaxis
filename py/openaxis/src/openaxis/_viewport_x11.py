"""Read a live Xlib drawable without changing the host's X event selections."""
import ctypes as c
from functools import lru_cache

from .viewport import Rect, WindowRef, clear, client_relative

_P, _W, _I = c.c_void_p, c.c_ulong, c.c_int


class _Attributes(c.Structure):
    # XWindowAttributes uses native longs for XIDs and event masks.
    _fields_ = [
        ("x", _I), ("y", _I), ("width", _I), ("height", _I), ("border", _I), ("depth", _I),
        ("visual", _P), ("root", _W), ("klass", _I), ("bit_gravity", _I), ("gravity", _I),
        ("backing", _I), ("planes", _W), ("pixel", _W), ("save", _I), ("colormap", _W),
        ("installed", _I), ("map_state", _I), ("all", _W), ("ours", _W), ("mask", _W),
        ("override", _I), ("screen", _P),
    ]


@lru_cache(maxsize=1)
def _xlib():
    lib = c.CDLL("libX11.so.6")
    lib.XGetWindowAttributes.argtypes = [_P, _W, c.POINTER(_Attributes)]
    lib.XInternAtom.argtypes = [_P, c.c_char_p, _I]
    lib.XInternAtom.restype = _W
    lib.XGetWindowProperty.argtypes = [_P, _W, _W, c.c_long, c.c_long, _I, _W, _P, _P, _P, _P, _P]
    lib.XQueryTree.argtypes = [_P, _W, _P, _P, _P, _P]
    lib.XTranslateCoordinates.argtypes = [_P, _W, _W, _I, _I, _P, _P, _P]
    lib.XFree.argtypes = [_P]
    return lib


def capture(display, drawable, r):
    try:
        lib = _xlib()
    except OSError:
        return clear()
    a = _Attributes()
    if (not lib.XGetWindowAttributes(display, drawable, c.byref(a)) or a.map_state != 2
            or a.width <= 0 or a.height <= 0 or drawable == a.root):
        return clear()
    state = lib.XInternAtom(display, b"WM_STATE", True)
    top = drawable
    while True:
        # Stop at the managed client, before reaching any decoration frame.
        if state:
            kind, fmt, count, extra, data = _W(), _I(), _W(), _W(), _P()
            status = lib.XGetWindowProperty(display, top, state, 0, 0, False, 0, c.byref(kind),
                                            c.byref(fmt), c.byref(count), c.byref(extra), c.byref(data))
            if data:
                lib.XFree(data)
            if status:
                return clear()
            if kind.value == state:
                break
        root, parent, children, n = _W(), _W(), _P(), c.c_uint()
        ok = lib.XQueryTree(display, top, c.byref(root), c.byref(parent), c.byref(children), c.byref(n))
        if children:
            lib.XFree(children)
        if not ok or root.value != a.root or not parent.value:
            return clear()
        if parent.value == a.root:
            break
        top = parent.value
    x, y, child = _I(), _I(), _W()
    if not lib.XTranslateCoordinates(display, drawable, top, 0, 0, c.byref(x), c.byref(y), c.byref(child)):
        return clear()
    return client_relative(Rect(x.value + r.x*a.width, y.value + r.y*a.height,
                                r.width*a.width, r.height*a.height), WindowRef("x11-xid", str(top)))
