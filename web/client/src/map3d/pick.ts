// The mouse in the 3D view (web-map-3d): the cell the scene finds under the pointer (a card where it has ink, a
// standing cell's top or side, the floor) sent as the flat map sends a place, its first character on the map's text,
// so the host's map_mouse() and MapState.cell_at() take it as they always did.

/** The place on the map's text of the node's cell (`col`, `row`): the offset, then `cw` characters a cell. */
export function textPlace(cell: [number, number], offset: [number, number], cw: number): [number, number] {
  return [offset[0] + cell[0] * cw, offset[1] + cell[1]];
}

/** The node's cell under a point of the scene's floor (x, z in cells), or null outside `win` [col, row, cols, rows]. */
export function floorCell(x: number, z: number, win: [number, number, number, number]): [number, number] | null {
  const [c, r] = [Math.floor(x), Math.floor(z)];
  const [c0, r0, cols, rows] = win;
  return c >= c0 && r >= r0 && c < c0 + cols && r < r0 + rows ? [c, r] : null;
}
