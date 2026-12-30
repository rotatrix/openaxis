import { parseViewportBoundsValue } from "./protocol/parse.js";
import type { ViewportBounds, ViewportBoundsValue } from "./protocol/types.js";

type Rect = Readonly<ViewportBounds["rect"]>;
type WindowRef = Readonly<NonNullable<ViewportBounds["window"]>>;

export interface ViewportSample {
  readonly coordinateSpace: "desktop-relative" | "client-relative" | null;
  readonly rect: Rect | null;
  readonly window: WindowRef | null;
  equals(other: ViewportSample): boolean;
  fact(): ViewportBoundsValue;
}

function sample(coordinateSpace: ViewportSample["coordinateSpace"], rect: Rect | null,
                window: WindowRef | null): ViewportSample {
  return Object.freeze({
    coordinateSpace, rect, window,
    equals(other: ViewportSample) {
      return coordinateSpace === other.coordinateSpace &&
        rect?.x === other.rect?.x && rect?.y === other.rect?.y &&
        rect?.width === other.rect?.width && rect?.height === other.rect?.height &&
        window?.kind === other.window?.kind && window?.id === other.window?.id;
    },
    fact(): ViewportBoundsValue {
      if (!rect || !coordinateSpace) return { bounds: null };
      return { bounds: { coordinate_space: coordinateSpace, rect: { ...rect },
        ...(window ? { window: { ...window } } : {}) } };
    },
  });
}

function capture(space: NonNullable<ViewportSample["coordinateSpace"]>, rect: Rect, window?: WindowRef) {
  const { bounds } = parseViewportBoundsValue({ bounds: {
    coordinate_space: space, rect, ...(window === undefined ? {} : { window }),
  } });
  return sample(space, Object.freeze(bounds!.rect), bounds!.window ? Object.freeze(bounds!.window) : null);
}

/** Geometry supplied by the native host, in its window system's units. */
export const viewport = Object.freeze({
  clear: () => sample(null, null, null),
  clientRelative: (rect: Rect, window?: WindowRef) => capture("client-relative", rect, window),
  desktopRelative: (rect: Rect, window?: WindowRef) => capture("desktop-relative", rect, window),
});
