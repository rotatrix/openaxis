import json
from pathlib import Path
import sys

import pytest

from openaxis import viewport as vp


CASES = json.loads((Path(__file__).resolve().parents[3] / "fixtures/openaxis-1.0/viewport-samples.json").read_text())


def capture(fact):
    b = fact["bounds"]
    if b is None:
        return vp.clear()
    make = vp.client_relative if b["coordinate_space"] == "client-relative" else vp.desktop_relative
    return make(vp.Rect(**b["rect"]), vp.WindowRef(**b["window"]) if "window" in b else None)


def test_samples():
    seen = set()
    for fact in CASES["valid"]:
        sample = capture(fact)
        if sample.rect:
            sample.fact()["bounds"]["rect"]["width"] = 0
        assert sample.fact() == fact and sample == capture(fact)
        assert sample not in seen
        seen.add(sample)
    for fact in CASES["invalid"]:
        with pytest.raises(ValueError):
            capture(fact)
    for width in (True, "1", float("inf"), float("nan")):
        with pytest.raises(ValueError):
            vp.client_relative(vp.Rect(0, 0, width, 1))


def test_missing_handles_and_invalid_regions():
    for make, args in [(vp.from_hwnd, (0,)), (vp.from_nsview, (0,)), (vp.from_nswindow, (0,)),
                       (vp.from_x11_window, (0, 0))]:
        assert make(*args) == vp.clear()
        with pytest.raises(ValueError):
            make(*args, vp.Rect(.5, 0, .75, 1))


@pytest.mark.skipif(sys.platform != "win32", reason="requires a Win32 desktop")
def test_child_client_region():
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL("user32")
    user.CreateWindowExW.restype = w.HWND
    user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.c_int, c.c_int,
                                      c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p]
    user.DestroyWindow.argtypes = [w.HWND]
    user.ShowWindow.argtypes = [w.HWND, c.c_int]
    user.SetThreadDpiAwarenessContext.argtypes = [w.HANDLE]
    user.SetThreadDpiAwarenessContext.restype = user.GetThreadDpiAwarenessContext.restype = w.HANDLE
    previous = user.SetThreadDpiAwarenessContext(-3)
    root = user.CreateWindowExW(0, "STATIC", "", 0x80000000, 0, 0, 400, 300, None, None, None, None)
    try:
        child = user.CreateWindowExW(0, "STATIC", "", 0x50000000, 25, 30, 201, 160, root, None, None, None)
        assert child and root
        assert vp.from_hwnd(child) == vp.clear()
        user.ShowWindow(root, 4)
        user.SetThreadDpiAwarenessContext(-1)
        before = user.GetThreadDpiAwarenessContext()
        sample = vp.from_hwnd(child, vp.Rect(.5, 0, .5, 1))
        assert user.GetThreadDpiAwarenessContext() == before
        assert sample == vp.client_relative(vp.Rect(125.5, 30, 100.5, 160), vp.WindowRef("win32-hwnd", str(root)))
    finally:
        user.DestroyWindow(root)
        user.SetThreadDpiAwarenessContext(previous)
