import * as THREE from "three";
import { describe, expect, it } from "vitest";
import { groundAt } from "../src/map3d/grab";
import { FOV, TILT } from "../src/map3d/morph";

const RAD = Math.PI / 180;

describe("the floor's point under the mouse", () => {
  it('Scenario "A drag holds the floor": as a ray through the camera hits the floor', () => {
    const cam = new THREE.PerspectiveCamera(FOV, 1.7, 0.5, 600);
    const r = 40;
    cam.position.set(0, r * Math.cos(TILT * RAD), r * Math.sin(TILT * RAD));
    cam.lookAt(0, 0, 0);
    cam.updateMatrixWorld();
    const ray = new THREE.Raycaster();
    const floor = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    for (const [x, y] of [[0, 0], [1, 1], [-1, -1], [0.4, -0.7], [-0.9, 0.95]]) {
      ray.setFromCamera(new THREE.Vector2(x, y), cam);
      const hit = ray.ray.intersectPlane(floor, new THREE.Vector3())!;
      const [c, z] = groundAt(x, y, r, 1.7, TILT * RAD, FOV * RAD);
      expect(c).toBeCloseTo(hit.x, 6);
      expect(z).toBeCloseTo(hit.z, 6);
    }
  });
});
