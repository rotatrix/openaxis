import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { encode } from "@msgpack/msgpack";
import { DEFAULT_MARKER_STYLES, MarkerStyle, pivotMarkers, resolveStyles } from "@openaxis/sdk";
import { decodeMessage, packMessage } from "@openaxis/sdk/protocol";

const fixture = JSON.parse(readFileSync(new URL("../../../fixtures/openaxis-1.0/markers.json", import.meta.url)));
const decode = message => decodeMessage(encode(message));

test("public marker wire and resolved styles match shared fixtures", () => {
  for (const [role,v] of Object.entries(fixture.defaults)) {
    assert.deepEqual(DEFAULT_MARKER_STYLES[role], new MarkerStyle(v.color, v.inner_radius_px, v.outer_radius_px,
      v.outline_color, v.outline_width_px, v.shape));
  }
  assert.deepEqual(packMessage(decode(fixture.styles)), fixture.styles);
  const styles = resolveStyles(decode(fixture.styles).roles);
  assert.equal(styles.anchor, DEFAULT_MARKER_STYLES.anchor);
  assert.deepEqual(Object.keys(styles), Object.keys(fixture.defaults));
  for (const { message, roles } of fixture.pivot_snapshots) {
    const decoded = decode(message);
    assert.deepEqual(packMessage(decoded), message);
    const markers = pivotMarkers(decoded, styles);
    assert.deepEqual(markers.map(m => m.role), roles);
    for (const m of markers) {
      assert.deepEqual(m.point, m.role === "pivot" ? message.point : message.anchor);
      assert.equal(m.style, styles[m.role]);
      assert.ok(Object.isFrozen(m.point) && Object.isFrozen(m));
    }
  }
  for (const message of fixture.invalid_messages) assert.throws(() => decode(message));

  // MessagePack can encode an integral channel value as a floating-point tag.
  const floatColors = encode({ type: "navigation.marker_styles", roles: { pivot: fixture.styles.roles.pivot } },
    { forceIntegerToFloat: true });
  assert.equal(resolveStyles(decodeMessage(floatColors).roles).pivot, DEFAULT_MARKER_STYLES.pivot);
});

test("public rasterizer uses centered straight RGBA at logical-pixel sizes", () => {
  const custom = resolveStyles(fixture.styles.roles);
  for (const sample of [...fixture.bitmaps, fixture.custom_bitmap]) {
    const styles = sample === fixture.custom_bitmap ? custom : DEFAULT_MARKER_STYLES;
    const bitmap = styles[sample.role].rasterize(sample.ratio);
    assert.deepEqual([bitmap.width,bitmap.height], [sample.side,sample.side]);
    assert.deepEqual([bitmap.logicalWidth,bitmap.logicalHeight], [sample.logical_side,sample.logical_side]);
    assert.equal(bitmap.pixels.length, 4 * sample.side ** 2);
    for (const [x,y,rgba] of sample.samples ?? []) {
      const i = 4 * (y * bitmap.width + x);
      assert.deepEqual([...bitmap.pixels.subarray(i,i+4)], rgba);
    }
  }
  const pivot = DEFAULT_MARKER_STYLES.pivot;
  for (const v of fixture.invalid_pivot_ratios) {
    const ratio = v?.$number === "nan" ? NaN : v?.$number === "positive_infinity" ? Infinity : v;
    assert.throws(() => pivot.rasterize(ratio));
  }
  assert.equal(pivot.rasterize(fixture.max_bitmap_side / 11).width, fixture.max_bitmap_side);
});

test("native fill and outline rectangles cover exactly the rasterized crosshair", () => {
  for (const style of [DEFAULT_MARKER_STYLES.anchor, new MarkerStyle([1,2,3], .25, 2, [7,8,9], .75, "crosshair")]) {
    assert.equal(style.tickRectangles().length, 4);
    const layers = style.tickLayers();
    const bitmap = style.rasterize(4);
    for (let y = 0; y < bitmap.height; y++) for (let x = 0; x < bitmap.width; x++) {
      const dx = (x + .5 - bitmap.width/2) / 4, dy = (y + .5 - bitmap.height/2) / 4;
      const colors = layers.flatMap(([color, rects]) =>
        rects.filter(([l,b,r,t]) => l <= dx && dx < r && b <= dy && dy < t).map(() => color));
      assert.ok(colors.length <= 1);
      const i = 4 * (y * bitmap.width + x);
      assert.deepEqual([...bitmap.pixels.subarray(i,i+4)], colors.length ? [...colors[0],255] : [0,0,0,0]);
    }
  }
  const flat = new MarkerStyle([1,2,3], 2, 4, [0,0,0], 0, "crosshair");
  assert.deepEqual(flat.tickLayers(), [[flat.color, flat.tickRectangles()]]);
});
