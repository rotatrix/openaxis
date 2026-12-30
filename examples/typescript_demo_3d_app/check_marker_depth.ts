// Browser framebuffer check. Bundle this entry and load it in a WebGL2 page.
import * as THREE from "three";
import { DEFAULT_MARKER_STYLES, MarkerStyle } from "@openaxis/sdk";
import { MarkerLayer } from "./marker-layer.js";

const renderer = new THREE.WebGLRenderer();
const scene = new THREE.Scene();
const wall = new THREE.Mesh(new THREE.PlaneGeometry(1, 4), new THREE.MeshBasicMaterial({ color: 0 }));
wall.position.set(-.5, 0, .5);
scene.add(wall);
const layer = new MarkerLayer(scene);
const context = {};
const target = new THREE.WebGLRenderTarget(1, 1);
function check(condition: boolean, message: string) {
  if (!condition) throw Error(message);
}
try {
  for (const camera of [new THREE.PerspectiveCamera(40, 1, .1, 20),
                         new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 20)]) {
    camera.position.z = 3;
    for (const ratio of [1, 2]) {
      const size = 65 * ratio;
      target.setSize(size, size);
      renderer.setRenderTarget(target);
      const sample = (offset: number) => {
        const pixel = new Uint8Array(4);
        renderer.readRenderTargetPixels(target, Math.floor(size / 2 + offset * ratio), Math.floor(size / 2), 1, 1, pixel);
        return pixel;
      };
      for (const role of ["pivot", "anchor"] as const) {
        layer.replace(context, "camera", [{ role, point: [0, 0, 0], style: DEFAULT_MARKER_STYLES[role] }]);
        layer.draw(camera, 65, ratio);
        renderer.render(scene, camera);
        const covered = sample(-3)[1], visible = sample(3)[1];
        check(visible > 80 && Math.abs(covered / visible - .2) < .1, `${role} DPR ${ratio}: ${covered}/${visible}`);
        if (role === "anchor") check(sample(0)[1] === 0, "Anchor center filled");
      }
      const style = new MarkerStyle([255, 0, 0], 0, 6, [0, 0, 0], 1);
      layer.replace(context, "camera", [{role: "pivot", point: [0, 0, 0], style}]);
      layer.draw(camera, 65, ratio);
      renderer.render(scene, camera);
      check(sample(3)[0] > 200 && sample(3)[1] === 0, "Restyle failed");
      layer.replace(context, "camera", []);
      layer.draw(camera, 65, ratio);
      renderer.render(scene, camera);
      check(sample(3)[0] === 0, "Marker survived clear");
    }
  }
  document.body.textContent = "PASS: both projections, DPR 1/2, depth, restyle and cleanup";
} catch (error) {
  document.body.textContent = `FAIL: ${error}`;
  throw error;
} finally {
  layer.dispose();
  wall.geometry.dispose();
  wall.material.dispose();
  target.dispose();
  renderer.dispose();
}
