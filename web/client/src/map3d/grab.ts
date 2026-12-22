// A middle-button drag in the 3D view (web-map-3d): the floor's point under the mouse, so the point pressed stays under
// it while the camera follows (a cell's size in pixels isn't one number in perspective: the far cells are smaller).

/** The floor's point (y 0) seen at (`nx`, `ny`) of the view (-1 to 1, up and right positive), from the point the camera
 * looks at, in cells: the camera `r` away, tilted `tilt` from straight down, `fov` its vertical field of view (radians). */
export function groundAt(nx: number, ny: number, r: number, aspect: number, tilt: number, fov: number): [number, number] {
  const [s, c] = [Math.sin(tilt), Math.cos(tilt)];
  const half = Math.tan(fov / 2);
  const far = (r * c) / Math.max(0.05, c - ny * half * s); // along the ray to the floor
  return [far * nx * half * aspect, r * s - far * (s + ny * half * c)];
}
