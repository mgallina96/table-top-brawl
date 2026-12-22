// The mouse in the 3D view (web-map-3d): the level's cell under a point of the floor.

/** The node's cell under a point of the scene's floor (x, z in cells), or null outside `win` [col, row, cols, rows]. */
export function floorCell(x: number, z: number, win: [number, number, number, number]): [number, number] | null {
  const [c, r] = [Math.floor(x), Math.floor(z)];
  const [c0, r0, cols, rows] = win;
  return c >= c0 && r >= r0 && c < c0 + cols && r < r0 + rows ? [c, r] : null;
}
