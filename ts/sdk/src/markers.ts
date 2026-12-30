import type { Vec3, WireMap } from "./protocol/types.js";

export type NavigationTarget = "camera" | "object";
export type MarkerRole = "pivot" | "anchor" | "rail_target";
type RGB = readonly [number, number, number];
export type TickRectangle = readonly [left: number, bottom: number, right: number, top: number];
export type TickLayer = readonly [color: RGB, rectangles: readonly TickRectangle[]];

export interface MarkerBitmap {
  readonly width: number;
  readonly height: number;
  readonly logicalWidth: number;
  readonly logicalHeight: number;
  readonly pixels: Uint8Array;
}

function validateColor(value: RGB): RGB {
  if (!Array.isArray(value) || value.length !== 3 ||
      ![value[0], value[1], value[2]].every(c => Number.isInteger(c) && c >= 0 && c <= 255))
    throw new TypeError("Marker colors require three integer sRGB bytes");
  return Object.freeze([value[0], value[1], value[2]] as const);
}

/** Immutable artwork in logical display pixels. Each rasterization owns its bytes. */
export class MarkerStyle {
  readonly color: RGB;
  readonly outlineColor: RGB;
  constructor(color: RGB, readonly innerRadiusPx: number, readonly outerRadiusPx: number,
              outlineColor: RGB, readonly outlineWidthPx: number, readonly shape: "radial" | "crosshair" = "radial") {
    if (shape !== "radial" && shape !== "crosshair") throw new TypeError("Unknown marker shape");
    if (![innerRadiusPx, outerRadiusPx, outlineWidthPx].every(Number.isFinite) ||
        innerRadiusPx < 0 || innerRadiusPx >= outerRadiusPx || outlineWidthPx < 0)
      throw new RangeError("Invalid marker dimensions");
    this.color = validateColor(color);
    this.outlineColor = validateColor(outlineColor);
    Object.freeze(this);
  }

  /** Screen-aligned crosshair fill in logical display pixels, relative to its center. */
  tickRectangles(): readonly TickRectangle[] {
    const inner = this.innerRadiusPx, outer = this.outerRadiusPx;
    return [[inner, -.5, outer, .5], [-outer, -.5, -inner, .5],
            [-.5, inner, .5, outer], [-.5, -outer, .5, -inner]];
  }

  /** Partition overlapping fill and outline into single-coverage native rectangles. */
  tickLayers(): readonly TickLayer[] {
    const ticks = this.tickRectangles(), width = this.outlineWidthPx;
    if (!width) return [[this.color, ticks]];
    const outlines: TickRectangle[] = ticks.map(([l,b,r,t]) => [l-width, b-width, r+width, t+width]);
    const rectangles = [...ticks, ...outlines];
    const sorted = (values: number[]) => [...new Set(values)].sort((a,b) => a-b);
    const xs = sorted(rectangles.flatMap(([l,,r]) => [l,r]));
    const ys = sorted(rectangles.flatMap(([,b,,t]) => [b,t]));
    const fill: TickRectangle[] = [], outline: TickRectangle[] = [];
    for (let i = 1; i < xs.length; i++) {
      for (let j = 1; j < ys.length; j++) {
        const l = xs[i-1]!, r = xs[i]!, b = ys[j-1]!, t = ys[j]!;
        const covers = ([x0,y0,x1,y1]: TickRectangle) => x0 <= l && r <= x1 && y0 <= b && t <= y1;
        if (ticks.some(covers)) fill.push([l,b,r,t]);
        else if (outlines.some(covers)) outline.push([l,b,r,t]);
      }
    }
    return [[this.color, fill], [this.outlineColor, outline]];
  }

  rasterize(pixelRatio: number): MarkerBitmap {
    if (!Number.isFinite(pixelRatio) || pixelRatio <= 0) throw new RangeError("pixelRatio must be positive and finite");
    const crosshair = this.shape === "crosshair";
    const radius = crosshair ? Math.max(.5, this.outerRadiusPx) : this.outerRadiusPx;
    const logical = 2 * (radius + this.outlineWidthPx);
    const side = Math.ceil(logical * pixelRatio);
    if (!(side > 0 && side <= 256)) throw new RangeError("Marker bitmap must fit 256 device pixels per side");
    const inner = this.innerRadiusPx * pixelRatio, outer = this.outerRadiusPx * pixelRatio;
    const width = this.outlineWidthPx * pixelRatio, halfTick = .5 * pixelRatio;
    const hole = Math.max(0, inner - width), edge = outer + width;
    const samples = Array.from({ length: side * 4 }, (_, i) => Math.abs((i + .5) / 4 - side / 2));
    const pixels = new Uint8Array(side * side * 4);
    for (let y = 0; y < side; y++) for (let x = 0; x < side; x++) {
      let fill = 0, covered = 0;
      for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++) {
        const dx = samples[4*x+i]!, dy = samples[4*y+j]!;
        if (crosshair) {
          if ((inner <= dx && dx < outer && dy < halfTick) || (inner <= dy && dy < outer && dx < halfTick)) fill++;
          if ((hole <= dx && dx < edge && dy < halfTick + width) || (hole <= dy && dy < edge && dx < halfTick + width)) covered++;
        } else {
          const square = dx*dx + dy*dy;
          if (inner*inner <= square && square < outer*outer) fill++;
          if (hole*hole <= square && square < edge*edge) covered++;
        }
      }
      if (!covered) continue;
      const offset = 4 * (y*side + x);
      for (let c = 0; c < 3; c++)
        pixels[offset+c] = Math.round((fill*this.color[c]! + (covered-fill)*this.outlineColor[c]!) / covered);
      pixels[offset+3] = Math.round(255 * covered / 16);
    }
    return { width: side, height: side, logicalWidth: logical, logicalHeight: logical, pixels };
  }
}

export interface NavigationMarker {
  readonly role: MarkerRole;
  readonly point: Readonly<Vec3>;
  readonly style: MarkerStyle;
}

export const DEFAULT_MARKER_STYLES = Object.freeze({
  pivot: new MarkerStyle([0,255,0], 0, 4, [0,0,0], 1.5),
  anchor: new MarkerStyle([0,255,255], 2.5, 4.5, [0,0,0], 1, "crosshair"),
  rail_target: new MarkerStyle([255,255,255], 0, 4, [0,0,0], 1.5),
});

export function resolveStyles(roles?: WireMap): typeof DEFAULT_MARKER_STYLES {
  if (!roles) return DEFAULT_MARKER_STYLES;
  const styles = { ...DEFAULT_MARKER_STYLES };
  for (const role of Object.keys(styles) as MarkerRole[]) {
    const v = roles[role] as WireMap | undefined;
    if (!v || typeof v !== "object") continue;
    try {
      styles[role] = new MarkerStyle(v.color as RGB, v.inner_radius_px as number, v.outer_radius_px as number,
        v.outline_color as RGB, v.outline_width_px as number, v.shape as MarkerStyle["shape"]);
    } catch { /* Each malformed role independently resolves to its default. */ }
  }
  return Object.freeze(styles);
}

/** Resolve a pivot reference into a complete, immutable target snapshot. */
export function pivotMarkers(
  reference: { readonly point: Readonly<Vec3>; readonly anchor?: Readonly<Vec3> | null } | undefined,
  styles: typeof DEFAULT_MARKER_STYLES = DEFAULT_MARKER_STYLES,
): readonly NavigationMarker[] {
  if (!reference) return Object.freeze([]);
  const marker = (role: MarkerRole, point: Readonly<Vec3>): NavigationMarker =>
    Object.freeze({ role, point: Object.freeze([...point] as Vec3), style: styles[role] });
  const markers = [marker("pivot", reference.point)];
  if (reference.anchor?.some((x,i) => x !== reference.point[i]))
    markers.push(marker("anchor", reference.anchor));
  return Object.freeze(markers);
}
