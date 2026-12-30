/** Keep the requested logical size even when the SDK caps a raster at 256 pixels. */
export function markerBitmap(style, pixelRatio) {
  const radius = style.shape === 'crosshair' ? Math.max(.5, style.outerRadiusPx) : style.outerRadiusPx;
  const side = 2 * (radius + style.outlineWidthPx);
  if (!Number.isFinite(side)) return;
  return style.rasterize(Math.min(pixelRatio, 256 * (1 - Number.EPSILON) / side));
}
