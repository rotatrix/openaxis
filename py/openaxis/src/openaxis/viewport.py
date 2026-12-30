"""Immutable samples for the viewport.bounds query. Native imports are lazy."""
from __future__ import annotations

from dataclasses import dataclass
import sys
from typing import NamedTuple

from .types import _viewport_bounds_value

__all__ = ["Rect", "WindowRef", "ViewportSample", "client_relative", "desktop_relative",
           "clear", "from_hwnd", "from_nsview", "from_nswindow", "from_x11_window"]


class Rect(NamedTuple):
    x: float
    y: float
    width: float
    height: float


class WindowRef(NamedTuple):
    kind: str
    id: str


@dataclass(frozen=True, slots=True)
class ViewportSample:
    coordinate_space: str | None = None
    rect: Rect | None = None
    window: WindowRef | None = None

    def __post_init__(self):
        if self.coordinate_space is None and self.rect is None and self.window is None:
            return
        if self.coordinate_space not in ("client-relative", "desktop-relative") or not isinstance(self.rect, Rect):
            raise ValueError("expected a coordinate space and Rect")
        if self.window is not None and not isinstance(self.window, WindowRef):
            raise ValueError("expected a WindowRef")
        bounds = _viewport_bounds_value(self.fact())["bounds"]
        object.__setattr__(self, "rect", Rect(**bounds["rect"]))

    def fact(self) -> dict:
        if self.rect is None:
            return {"bounds": None}
        bounds = {"coordinate_space": self.coordinate_space, "rect": self.rect._asdict()}
        if self.window is not None:
            bounds["window"] = self.window._asdict()
        return {"bounds": bounds}


def clear() -> ViewportSample:
    return ViewportSample()


def client_relative(rect: Rect, window: WindowRef | None = None) -> ViewportSample:
    return ViewportSample("client-relative", rect, window)


def desktop_relative(rect: Rect, window: WindowRef | None = None) -> ViewportSample:
    return ViewportSample("desktop-relative", rect, window)


def _region(region: Rect) -> Rect:
    rect = client_relative(region).rect
    if rect.x < 0 or rect.y < 0 or rect.x + rect.width > 1 or rect.y + rect.height > 1:
        raise ValueError("region must be inside the unit square")
    return rect


def _handle(value: int, bits: int = sys.maxsize.bit_length() + 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 1 << bits:
        raise ValueError("invalid native handle")
    return value


_FULL = Rect(0, 0, 1, 1)


def from_hwnd(drawable: int, region: Rect = _FULL) -> ViewportSample:
    """Capture a local Win32 drawing window on its UI thread."""
    region = _region(region)
    if sys.platform != "win32" or not _handle(drawable):
        return clear()
    from ._viewport_win import capture
    return capture(drawable, region)


def from_nsview(view: int, region: Rect = _FULL) -> ViewportSample:
    """Borrow a live NSView pointer on the AppKit main thread."""
    region = _region(region)
    if sys.platform != "darwin" or not _handle(view):
        return clear()
    from ._viewport_mac import capture
    return capture(view, False, region)


def from_nswindow(window: int, region: Rect = _FULL) -> ViewportSample:
    """Borrow a live NSWindow pointer and measure its content view."""
    region = _region(region)
    if sys.platform != "darwin" or not _handle(window):
        return clear()
    from ._viewport_mac import capture
    return capture(window, True, region)


def from_x11_window(display: int, drawable: int, region: Rect = _FULL) -> ViewportSample:
    """Borrow a live Display* and XID on the Xlib owner thread."""
    region = _region(region)
    if sys.platform != "linux" or not _handle(display) or not _handle(drawable, 32):
        return clear()
    from ._viewport_x11 import capture
    return capture(display, drawable, region)
