"""Navigation markers in world coordinates, with logical-pixel artwork."""
from dataclasses import dataclass, fields
from functools import lru_cache
from math import ceil, isfinite
from types import MappingProxyType
from typing import Literal

NavigationTarget = Literal["camera", "object"]
MarkerRole = Literal["pivot", "anchor", "rail_target"]
RGB = tuple[int, int, int]
MAX_BITMAP_SIDE = 256


def _dimension(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True)
class MarkerBitmap:
    width: int
    height: int
    logical_width: float
    logical_height: float
    pixels: bytes


@dataclass(frozen=True)
class MarkerStyle:
    color: RGB
    inner_radius_px: float
    outer_radius_px: float
    outline_color: RGB
    outline_width_px: float

    shape: Literal["radial", "crosshair"] = "radial"

    def __post_init__(self):
        if self.shape not in ("radial", "crosshair"):
            raise ValueError("unknown marker shape")
        for field in ("color", "outline_color"):
            rgb = getattr(self, field)
            if not isinstance(rgb, (list, tuple)) or len(rgb) != 3 or any(
                    type(c) is not int or not 0 <= c <= 255 for c in rgb):
                raise ValueError(f"{field} requires three sRGB bytes")
            object.__setattr__(self, field, tuple(rgb))
        if not all(_dimension(x) for x in (self.inner_radius_px, self.outer_radius_px, self.outline_width_px)):
            raise ValueError("marker dimensions must be finite numbers")
        if not 0 <= self.inner_radius_px < self.outer_radius_px or self.outline_width_px < 0:
            raise ValueError("invalid marker radii or outline width")

    def tick_rectangles(self):
        """Four screen-aligned ticks in logical pixels, without the outline."""
        inner, outer = self.inner_radius_px, self.outer_radius_px
        return ((inner, -.5, outer, .5), (-outer, -.5, -inner, .5),
                (-.5, inner, .5, outer), (-.5, -outer, .5, -inner))

    @lru_cache(maxsize=32)
    def tick_layers(self):
        """Disjoint rectangles for fill and outline, shared with native renderers."""
        ticks = self.tick_rectangles()
        width = self.outline_width_px
        if width == 0:
            return ((self.color, ticks),)
        outlines = [(l-width, b-width, r+width, t+width) for l,b,r,t in ticks]
        # Partition the union so overlapping tick outlines are drawn exactly once.
        xs = sorted({x for l,_,r,_ in (*ticks, *outlines) for x in (l, r)})
        ys = sorted({y for _,b,_,t in (*ticks, *outlines) for y in (b, t)})
        layers = ([], [])
        for l, r in zip(xs, xs[1:]):
            for b, t in zip(ys, ys[1:]):
                for layer, rectangles in zip(layers, (ticks, outlines)):
                    if any(x0 <= l and r <= x1 and y0 <= b and t <= y1
                           for x0,y0,x1,y1 in rectangles):
                        layer.append((l,b,r,t))
                        break
        return tuple((color, tuple(rectangles)) for color, rectangles in
                     zip((self.color, self.outline_color), layers) if rectangles)

    def rasterize(self, pixel_ratio: float) -> MarkerBitmap:
        """Return centered, straight-alpha RGBA8 pixels, sampled on a 4x4 grid."""
        if not _dimension(pixel_ratio) or pixel_ratio <= 0:
            raise ValueError("pixel_ratio must be positive and finite")
        crosshair = self.shape == "crosshair"
        radius = max(.5, self.outer_radius_px) if crosshair else self.outer_radius_px
        logical = 2 * (radius + self.outline_width_px)
        extent = logical * pixel_ratio
        if not 0 < extent <= MAX_BITMAP_SIDE:
            raise ValueError(f"marker bitmap must fit {MAX_BITMAP_SIDE} device pixels per side")
        side = ceil(extent)
        inner = self.inner_radius_px * pixel_ratio
        outer = self.outer_radius_px * pixel_ratio
        width = self.outline_width_px * pixel_ratio
        hole = max(0, inner - width)
        edge = outer + width
        half_tick = .5 * pixel_ratio

        def sample_tick(x, y):
            return ((inner <= x < outer and y < half_tick or inner <= y < outer and x < half_tick),
                    (hole <= x < edge and y < half_tick + width or hole <= y < edge and x < half_tick + width))

        inner_sq, outer_sq, hole_sq, edge_sq = (v*v for v in (inner, outer, hole, edge))

        def sample_radial(x, y):
            radius_sq = x*x + y*y
            return inner_sq <= radius_sq < outer_sq, hole_sq <= radius_sq < edge_sq

        sample = sample_tick if crosshair else sample_radial
        offsets = [tuple(abs(i + (j + .5) / 4 - side / 2)
                         for j in range(4)) for i in range(side)]
        pixels = bytearray(4 * side * side)
        for y, ys in enumerate(offsets):
            for x, xs in enumerate(offsets):
                fill = covered = 0
                for dy in ys:
                    for dx in xs:
                        colored, visible = sample(dx, dy)
                        fill += colored
                        covered += visible
                if covered:
                    index = 4 * (y * side + x)
                    for channel in range(3):
                        total = fill * self.color[channel] + (covered - fill) * self.outline_color[channel]
                        pixels[index + channel] = (2 * total + covered) // (2 * covered)
                    pixels[index + 3] = (255 * covered + 8) // 16
        return MarkerBitmap(side, side, logical, logical, bytes(pixels))


DEFAULT_STYLES = MappingProxyType({
    "pivot": MarkerStyle((0,255,0), 0, 4, (0,0,0), 1.5),
    "anchor": MarkerStyle((0,255,255), 2.5, 4.5, (0,0,0), 1, "crosshair"),
    "rail_target": MarkerStyle((255,255,255), 0, 4, (0,0,0), 1.5),
})


def resolve_styles(roles):
    styles = dict(DEFAULT_STYLES)
    for role in styles:
        value = roles.get(role)
        if isinstance(value, dict):
            try:
                styles[role] = MarkerStyle(**{f.name: value[f.name] for f in fields(MarkerStyle) if f.name in value})
            except (TypeError, ValueError):
                pass
    return styles


@dataclass(frozen=True)
class NavigationMarker:
    role: MarkerRole
    point: tuple[float, float, float]
    style: MarkerStyle


def pivot_markers(pivot, styles):
    if pivot is None:
        return ()
    primary = NavigationMarker("pivot", tuple(pivot.point), styles["pivot"])
    if pivot.anchor is None or tuple(pivot.anchor) == primary.point:
        return (primary,)
    return (primary, NavigationMarker("anchor", tuple(pivot.anchor), styles["anchor"]))
