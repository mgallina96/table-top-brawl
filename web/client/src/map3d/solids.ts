// The 3D view's standing cells (web-map-3d) as quads, plain arrays with no three.js: a map node's `solids` (the
// server's layers.solid_field(): `at`, the window's first cell in the node's cells; `shapes`, [height, inset, face,
// fg, bg] each; `cells`, the window's rows of 0 or k for shapes[k - 1]) turned into the tops and the sides the scene
// gathers into two geometries (two draw calls for every wall and object of the map).
//
// One cell is one unit: x the node's column, z its row, y up. Two neighbouring standing cells of the same height join:
// no side between them and no inset on that edge, so a wall with a lamp in it is one wall and a row of tables one
// table. A cell at least CUT_FROM tall whose north neighbour (in the window) is not as tall is drawn CUT_HEIGHT tall:
// from this camera a whole wall would hide about three quarters of the cell behind it. One with a drawn floor over it
// (map-3d-levels: `roof`) stands up to that floor and is never cut: the floor hides what the cut would show.

/** A standing cell's look: its height and inset (cells), its sides' pattern, its colours. */
export type Shape = [number, number, string, string, string];

/** A node's `solids`. */
export interface Solids {
  at: [number, number];
  shapes: Shape[];
  cells: number[][];
  open?: V2[]; // map-3d-levels: the level's open-air cells and its stairs (none, or absent, on a map with one level)
  up?: V2[];
}

export type V3 = [number, number, number];
export type V2 = [number, number];

/** The way a side looks: south (toward the camera), north, east, west. */
export type Facing = "s" | "n" | "e" | "w";

/** A quad: its corners (counter-clockwise seen from outside), their place on its texture, where its light is read
 * (a place on the floor, in cells), each corner's shade, how lit it is at least (`own`), its cell, its shape, and a
 * side's way (`face`: a top has none). */
export interface Quad {
  p: V3[];
  uv: V2[];
  lit: V2[];
  shade: number[];
  own: number;
  cell: V2;
  shape: number;
  face?: Facing;
}

export const CUT_FROM = 0.8; // a cell at least this tall ...
export const CUT_HEIGHT = 0.28; // ... with a lower cell north of it is drawn this tall
export const SMALL = 0.15; // an inset over this is a small thing: its top shows its whole cell's drawing, squeezed
export const OWN = 0.75; // a standing cell that gives light or burns: drawn at least this lit
export const LIT_OUT = 0.5; // a side's light is read this far out in front of it, on the floor
export const TOP_SHADE = 1.12; // a top catches more light than the floor
export const FOOT = 0.45; // a side's foot is this much as bright as its top edge
// how bright a side is, by the way it faces: south (toward the camera), north, east and west
export const SIDE_SHADES = { s: 0.95, n: 0.5, e: 0.7, w: 0.7 };

/** The shape index (0: flat) of window cell (`c`, `r`), 0 outside the window. */
export function shapeAt(s: Solids, c: number, r: number): number {
  return s.cells[r]?.[c] ?? 0;
}

/** The height of window cell (`c`, `r`)'s shape (0: flat). */
export function heightOf(s: Solids, c: number, r: number): number {
  const k = shapeAt(s, c, r);
  return k ? s.shapes[k - 1][0] : 0;
}

/** The cells ("col,row", the node's) with a drawn floor over them, and the height of that floor (map-3d-levels): a cell
 * at least CUT_FROM tall there stands up to it. */
export interface Roof {
  cells: ReadonlySet<string>;
  height: number;
}

/** The height window cell (`c`, `r`) is drawn at: its shape's; up to the floor over it (`roof`) for a tall one under
 * it; or CUT_HEIGHT for a tall cell with a lower cell north of it in the window (`cut` false: never cut). */
export function drawnHeight(s: Solids, c: number, r: number, cut = true, roof: Roof | null = null): number {
  const h = heightOf(s, c, r);
  if (roof && h >= CUT_FROM && roof.cells.has(`${s.at[0] + c},${s.at[1] + r}`)) return roof.height;
  if (!cut || h < CUT_FROM || r === 0) return h;
  return heightOf(s, c, r - 1) < h ? Math.min(h, CUT_HEIGHT) : h;
}

/** The window's standing cells as quads: the tops, then the sides. `glow`: the node's cells ("col,row") that give
 * light or burn, drawn at least OWN lit; `roof`: the floor over them (map-3d-levels), if any. */
export function buildSolids(s: Solids, glow: Set<string> = new Set(), cut = true, roof: Roof | null = null): { tops: Quad[]; sides: Quad[] } {
  const tops: Quad[] = [];
  const sides: Quad[] = [];
  const [ax, ay] = s.at;
  s.cells.forEach((row, r) =>
    row.forEach((k, c) => {
      if (!k) return;
      const [height, inset] = s.shapes[k - 1];
      const h = drawnHeight(s, c, r, cut, roof);
      if (h <= 0) return;
      const [x, z] = [ax + c, ay + r];
      const own = glow.has(`${x},${z}`) ? OWN : 0;
      const same = (dc: number, dr: number) => heightOf(s, c + dc, r + dr) === height;
      const x0 = x + (same(-1, 0) ? 0 : inset);
      const x1 = x + 1 - (same(1, 0) ? 0 : inset);
      const z0 = z + (same(0, -1) ? 0 : inset);
      const z1 = z + 1 - (same(0, 1) ? 0 : inset);
      const top: V3[] = [
        [x0, h, z1],
        [x1, h, z1],
        [x1, h, z0],
        [x0, h, z0],
      ];
      // a small thing's top shows its whole cell's drawing, a joined one's its own part of it
      const whole: V2[] = [
        [x, z + 1],
        [x + 1, z + 1],
        [x + 1, z],
        [x, z],
      ];
      const flat = top.map((p): V2 => [p[0], p[2]]);
      tops.push({ p: top, uv: inset > SMALL ? whole : flat, lit: flat, shade: [TOP_SHADE, TOP_SHADE, TOP_SHADE, TOP_SHADE], own, cell: [x, z], shape: k - 1 });
      const side = (dc: number, dr: number, a: V2, b: V2, shade: number, face: Facing) => {
        const low = same(dc, dr) ? drawnHeight(s, c + dc, r + dr, cut, roof) : 0;
        if (low >= h) return;
        const out = (p: V2): V2 => [p[0] + dc * LIT_OUT, p[1] + dr * LIT_OUT]; // lit as the floor before it
        const v = (y: number) => Math.min(1, y / Math.max(height, h));
        sides.push({
          p: [
            [a[0], low, a[1]],
            [b[0], low, b[1]],
            [b[0], h, b[1]],
            [a[0], h, a[1]],
          ],
          uv: [
            [0, v(low)],
            [1, v(low)],
            [1, v(h)],
            [0, v(h)],
          ],
          lit: [out(a), out(b), out(b), out(a)],
          shade: [shade * FOOT, shade * FOOT, shade, shade],
          own,
          cell: [x, z],
          shape: k - 1,
          face,
        });
      };
      side(0, 1, [x0, z1], [x1, z1], SIDE_SHADES.s, "s");
      side(0, -1, [x1, z0], [x0, z0], SIDE_SHADES.n, "n");
      side(1, 0, [x1, z1], [x1, z0], SIDE_SHADES.e, "e");
      side(-1, 0, [x0, z0], [x0, z1], SIDE_SHADES.w, "w");
    }),
  );
  return { tops: mergeTops(tops), sides };
}

/** Tops side by side in a row (one ending where the next starts, the same height, depth and light, neither
 * squeezed) as one quad: a row of tables is one table top. */
export function mergeTops(tops: Quad[]): Quad[] {
  const out: Quad[] = [];
  for (const q of tops) {
    const last = out[out.length - 1];
    const squeezed = (t: Quad) => t.uv[0][0] !== t.p[0][0] || t.uv[0][1] !== t.p[0][2];
    if (
      last &&
      last.p[1][0] === q.p[0][0] &&
      last.p[0][1] === q.p[0][1] &&
      last.p[0][2] === q.p[0][2] &&
      last.p[2][2] === q.p[2][2] &&
      last.own === q.own &&
      !squeezed(last) &&
      !squeezed(q)
    ) {
      const [x1] = q.p[1];
      for (const i of [1, 2]) {
        last.p[i] = [x1, last.p[i][1], last.p[i][2]];
        last.uv[i] = [x1, last.uv[i][1]];
        last.lit[i] = [x1, last.lit[i][1]];
      }
      continue;
    }
    out.push({ ...q, p: q.p.map((p) => [...p] as V3), uv: q.uv.map((p) => [...p] as V2), lit: q.lit.map((p) => [...p] as V2) });
  }
  return out;
}
