import * as THREE from "three";
import { markerBitmap } from "../demos/lib/marker-bitmap.js";
import type { MarkerStyle, NavigationMarker, NavigationTarget } from "@openaxis/sdk";

type Card = ReturnType<typeof createCard>;

function createCard(style: MarkerStyle, ratio: number) {
  const bitmap = markerBitmap(style, ratio);
  if (!bitmap) return;
  const texture = new THREE.DataTexture(bitmap.pixels, bitmap.width, bitmap.height);
  texture.flipY = true; // The SDK's first row is the top row.
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.magFilter = texture.minFilter = THREE.LinearFilter;
  texture.needsUpdate = true;
  const geometry = new THREE.PlaneGeometry(bitmap.logicalWidth, bitmap.logicalHeight);
  const group = new THREE.Group();
  // Both passes read the scene depth. Only covered fragments use reduced opacity.
  const meshes = [false, true].map((covered) => {
    const material = new THREE.MeshBasicMaterial({
      map: texture, transparent: true, toneMapped: false, depthWrite: false,
      depthFunc: covered ? THREE.GreaterDepth : THREE.LessEqualDepth,
      opacity: covered ? 0.2 : 1,
    });
    const mesh = new THREE.Mesh(geometry, material);
    mesh.renderOrder = covered ? 1001 : 1000;
    group.add(mesh);
    return mesh;
  });
  return {
    group,
    dispose() {
      group.removeFromParent();
      geometry.dispose();
      texture.dispose();
      meshes.forEach((mesh) => mesh.material.dispose());
    },
  };
}

/** Holds GPU resources for the active markers in one viewport. */
export class MarkerLayer {
  private snapshots = new Map<NavigationTarget, { context: object; markers: readonly NavigationMarker[] }>();
  private cards = new Map<string, { style: MarkerStyle; ratio: number; card?: Card }>();

  constructor(private scene: THREE.Scene) {}

  replace(context: object, target: NavigationTarget, markers: readonly NavigationMarker[]) {
    if (markers.length) this.snapshots.set(target, { context, markers });
    else if (this.snapshots.get(target)?.context === context) this.snapshots.delete(target);
  }

  draw(camera: THREE.PerspectiveCamera | THREE.OrthographicCamera, height: number, ratio: number) {
    if (!this.snapshots.size && !this.cards.size) return;
    const active = new Set<string>();
    camera.updateMatrixWorld();
    for (const [target, { markers }] of this.snapshots) {
      for (const marker of markers) {
        const key = target + "." + marker.role;
        active.add(key);
        let entry = this.cards.get(key);
        if (!entry || entry.style !== marker.style || entry.ratio !== ratio) {
          entry?.card?.dispose();
          entry = { style: marker.style, ratio };
          this.cards.set(key, entry);
          entry.card = createCard(marker.style, ratio);
          if (entry.card) {
            entry.card.group.name = key;
            this.scene.add(entry.card.group);
          }
        }
        if (!entry.card) continue;
        const { group } = entry.card;
        group.position.set(...marker.point);
        group.quaternion.copy(camera.quaternion);
        const depth = -new THREE.Vector3(...marker.point).applyMatrix4(camera.matrixWorldInverse).z;
        group.visible = depth >= camera.near && depth <= camera.far;
        const span = camera instanceof THREE.PerspectiveCamera ? depth : 1;
        group.scale.setScalar(2 * span / (height * camera.projectionMatrix.elements[5]));
      }
    }
    for (const [key, entry] of this.cards) {
      if (active.has(key)) continue;
      entry.card?.dispose();
      this.cards.delete(key);
    }
  }

  dispose() {
    for (const entry of this.cards.values()) entry.card?.dispose();
    this.cards.clear();
    this.snapshots.clear();
  }
}
