import type { CameraPivotMessage, ObjectPivotMessage, Vec3 } from "./protocol/types.js";

/** Server-selected camera references in application world coordinates. */
export interface CameraFeedback {
  readonly point: Vec3;
  readonly anchor?: Vec3;
}

export function samePoint(a?: Vec3, b?: Vec3): boolean {
  return a === b || (!!a && !!b && a.every((v,i) => v === b[i]));
}

/** @internal A separate value keeps wire spelling out of adapter APIs. */
export function cameraFeedback(message: CameraPivotMessage | ObjectPivotMessage): CameraFeedback {
  return { point: message.point, ...(message.anchor == null ? {} : { anchor: message.anchor }) };
}
