import { boxLabelPositions, type DiagnosticPresentation, type NavigationMarker, type NavigationTarget,
  type TickLayer, type TickRectangle, type AsyncNavigationAdapter } from "@openaxis/sdk";
import { NavigationSession, compareObjectPoses, type CameraFeedback, type NavigationAdapter, type NavigationObjectAdapter, type ObjectWriteResult } from "../dist/index.js";
import { createNavigationObserver } from "../dist/index.js";

export const observer = createNavigationObserver({
  gesture_started: values => { const id: number = values.gestureId; void id; },
}, event => { const name: string = event.event; void name; });

const camera: NavigationAdapter<string> = {
  captureContext: () => "viewport",
  isCurrent: context => context === "viewport",
  beginQuery: () => ({ resolve: () => undefined }),
  showCameraFeedback(_context, feedback: CameraFeedback | undefined) {
    if (feedback) {
      const x: number = feedback.point[0];
      const anchor: number | undefined = feedback.anchor?.[0];
      void x; void anchor;
    }
  },
  showNavigationMarkers(context, target: NavigationTarget, markers: readonly NavigationMarker[]) {
    const rectangles: readonly TickRectangle[] | undefined = markers[0]?.style.tickRectangles();
    const layers: readonly TickLayer[] | undefined = markers[0]?.style.tickLayers();
    const pixels: Uint8Array | undefined = markers[0]?.style.rasterize(1.25).pixels;
    void [context, target, layers, rectangles, pixels];
  },
  applyPose(context, pose) {
    const kind: "camera.pose" = pose.type;
    return { success: context.length > 0 && kind === "camera.pose", realizedPose: pose };
  },
};
const object: NavigationObjectAdapter<number> = {
  captureContext: () => 1,
  isCurrent: context => context === 1,
  beginQuery: () => ({ resolve: () => undefined, initialObservation: () => ({ t: [0,0,0], r: [0,0,0] }) }),
  applyPose(context, pose): ObjectWriteResult {
    const kind: "object.pose" = pose.type;
    // @ts-expect-error Object poses do not have a camera field of view.
    pose.fov;
    return { success: context > 0 && kind === "object.pose", realizedPose: pose };
  },
};
export function attach(client: ConstructorParameters<typeof NavigationSession>[0]) {
  const session = new NavigationSession(client, camera, { objectAdapter: object, objectComparison: compareObjectPoses });
  const active: boolean = session.isActive;
  session.viewportChanged();
  return { session, active };
}

export const awaitableObject: AsyncNavigationAdapter<number> = {
  ...object, async showNavigationMarkers(context, target, markers) {
    const point: readonly [number,number,number] | undefined = markers[0]?.point;
    void [context, target, point];
  },
};
export function labels(frame: DiagnosticPresentation) {
  return boxLabelPositions(frame.boxes, ([x,y]) => [x,y], [640,480]);
}
