// The levels of a map in the 3D view (map-3d-levels), with no three.js: where each stands, which are drawn, the holes
// in their floors, the edges of the slabs, the stairs, what is over a cell, and the clock of the turn to another level.
//
// The level shown is the plane y = 0 whichever it is, and the others move round it: level `z` stands `z - shown`
// storeys up, `shown` a number that glides from one level to the next while the view turns (Turn). So the camera, the
// drag, the zoom, the fit and the tactical transition know nothing of levels. The levels at or below the one shown are
// drawn whole; those above are cut away (their fighters stay, as ghosts).
import { STALL_MS } from "../player";
import type { Quad, Shape, Solids, V2, V3 } from "./solids";
import { SIDE_SHADES } from "./solids";

export const STOREY = 1.6; // cells from a level's floor to the next: over a card's top (1.36) and a wall's (1.15)
export const SLAB = 0.15; // a floor's edge: this thick, down from the floor
export const TURN_MS = 220; // the move to another level
export const BELOW_LIGHT = 0.8; // a level below the one shown is drawn at this much of its light
export const STEPS = 4; // a stair cell's steps
export const STAIR_CUT = 0.6; // the steps' height where the level they lead to is cut away
export const GHOST = 0.4; // a fighter's card on a level above the one shown: its opacity
export const SILHOUETTE = 0.35; // a hidden card's silhouette: its opacity
export const FLOOR_DPR_STACKED = 2; // the floors' device pixels a CSS pixel on a map of ...
export const STACKED = 3; // ... this many levels or more
export const THROUGH = 0.75; // ... and a body's that fell from a level to another: its own picture's
/** The slab's edge and the steps' sides as shapes of the face atlas: [height, inset, face, fg, bg]. */
export const SLAB_SHAPE: Shape = [SLAB, 0, "plain", "#6d747c", "#3a4047"];
export const STAIR_SHAPE: Shape = [STOREY, 0, "plain", "#7b7f86", "#43474e"];

/** Level `z`'s height with `shown` (maybe between two levels) at 0. */
export function heightOf(z: number, shown: number): number {
  return (z - shown) * STOREY;
}

/** How much of level `z` shows with `shown` at 0: whole at or below it, gone a level above, between them on the way. */
export function veilOf(z: number, shown: number): number {
  return Math.min(1, Math.max(0, 1 - (z - shown)));
}

/** The light level `z` is drawn at with `shown` at 0: its own on the level shown, BELOW_LIGHT a level under it and
 * deeper. */
export function dimOf(z: number, shown: number): number {
  return 1 - (1 - BELOW_LIGHT) * Math.min(1, Math.max(0, shown - z));
}

/** Cells as a set of "col,row". */
export function cellSet(cells: readonly V2[]): Set<string> {
  return new Set(cells.map(([c, r]) => `${c},${r}`));
}

/** The window `win` [col, row, cols, rows] less its open-air cells, as boxes [col, row, cols, rows]: the runs of a
 * row, joined to the same run of the row before. No open cell: the window itself. */
export function floorQuads(win: [number, number, number, number], open: ReadonlySet<string>): [number, number, number, number][] {
  const [c0, r0, cw, rh] = win;
  const out: [number, number, number, number][] = [];
  let before = new Map<string, [number, number, number, number]>();
  for (let r = r0; r < r0 + rh; r++) {
    const now = new Map<string, [number, number, number, number]>();
    for (let c = c0; c < c0 + cw; ) {
      if (open.has(`${c},${r}`)) {
        c++;
        continue;
      }
      const from = c;
      while (c < c0 + cw && !open.has(`${c},${r}`)) c++;
      const key = `${from},${c}`;
      const over = before.get(key);
      if (over) over[3]++;
      const box = over ?? [from, r, c - from, 1];
      if (!over) out.push(box);
      now.set(key, box);
    }
    before = now;
  }
  return out;
}

/** The edges of a level's slab, SLAB down from its floor: along every side between open air and any other cell, looking
 * into the hole, and round the window (`win`), looking out. Each side's cell is the floor cell it ends. */
export function slabEdges(win: [number, number, number, number], open: ReadonlySet<string>): Quad[] {
  const [c0, r0, cw, rh] = win;
  const out: Quad[] = [];
  const inside = (c: number, r: number) => c >= c0 && r >= r0 && c < c0 + cw && r < r0 + rh;
  for (let r = r0; r < r0 + rh; r++)
    for (let c = c0; c < c0 + cw; c++) {
      if (open.has(`${c},${r}`)) continue;
      const side = (dc: number, dr: number, a: V2, b: V2, shade: number, face: Quad["face"]) => {
        if (inside(c + dc, r + dr) && !open.has(`${c + dc},${r + dr}`)) return;
        out.push(upright(a, b, -SLAB, 0, shade, [c + 0.5, r + 0.5], [c, r], face));
      };
      side(0, 1, [c, r + 1], [c + 1, r + 1], SIDE_SHADES.s, "s");
      side(0, -1, [c + 1, r], [c, r], SIDE_SHADES.n, "n");
      side(1, 0, [c + 1, r + 1], [c + 1, r], SIDE_SHADES.e, "e");
      side(-1, 0, [c, r], [c, r + 1], SIDE_SHADES.w, "w");
    }
  return out;
}

/** An upright quad from `a` to `b` (x, z), `low` to `high`, lit as the floor at `lit`. */
function upright(a: V2, b: V2, low: number, high: number, shade: number, lit: V2, cell: V2, face: Quad["face"]): Quad {
  const p: V3[] = [
    [a[0], low, a[1]],
    [b[0], low, b[1]],
    [b[0], high, b[1]],
    [a[0], high, a[1]],
  ];
  const uv: V2[] = [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ];
  return { p, uv, lit: [lit, lit, lit, lit], shade: Array(4).fill(shade), own: 0, cell, shape: 0, face };
}

/** The stair cells `up` as STEPS steps rising to the north, `height` cells to the last one's top: each step's top (its
 * own strip of the cell's drawing) and its sides (its riser, and its east and west sides down to the floor). */
export function stairQuads(up: readonly V2[], height: number): { tops: Quad[]; sides: Quad[] } {
  const tops: Quad[] = [];
  const sides: Quad[] = [];
  for (const [x, z] of up)
    for (let i = 0; i < STEPS; i++) {
      const [low, h] = [(height * i) / STEPS, (height * (i + 1)) / STEPS];
      const [south, north] = [z + 1 - i / STEPS, z + 1 - (i + 1) / STEPS];
      const lit: V2 = [x + 0.5, z + 0.5];
      const flat: V2[] = [
        [x, south],
        [x + 1, south],
        [x + 1, north],
        [x, north],
      ];
      const bright = 0.9 + (0.25 * (i + 1)) / STEPS; // the higher step the lighter: they read as steps from above
      tops.push({ p: flat.map(([a, b]): V3 => [a, h, b]), uv: flat, lit: flat, shade: Array(4).fill(bright), own: 0, cell: [x, z], shape: 0 });
      sides.push(
        upright([x, south], [x + 1, south], low, h, SIDE_SHADES.s, lit, [x, z], "s"),
        upright([x + 1, south], [x + 1, north], 0, h, SIDE_SHADES.e, lit, [x, z], "e"),
        upright([x, north], [x, south], 0, h, SIDE_SHADES.w, lit, [x, z], "w"),
      );
      if (i === STEPS - 1) sides.push(upright([x + 1, north], [x, north], 0, h, SIDE_SHADES.n, lit, [x, z], "n"));
    }
  return { tops, sides };
}

/** The steps' height on a level: up to the next one when that is drawn, else cut. */
export function stairHeight(aboveDrawn: boolean): number {
  return aboveDrawn ? STOREY : STAIR_CUT;
}

/** The cells of `below` with a drawn floor over them: those `above` (the next level's `solids`, null: not drawn) isn't
 * open air on. */
export function roofed(below: Solids, above: Solids | null): Set<string> {
  const out = new Set<string>();
  if (!above) return out;
  const open = cellSet(above.open ?? []);
  const [c0, r0] = above.at;
  const [ax, ay] = below.at;
  below.cells.forEach((row, r) =>
    row.forEach((_, c) => {
      const [x, z] = [ax + c, ay + r];
      const covers = z - r0 >= 0 && x - c0 >= 0 && above.cells[z - r0]?.[x - c0] !== undefined;
      if (covers && !open.has(`${x},${z}`)) out.add(`${x},${z}`);
    }),
  );
  return out;
}

/** What is over cell (`c`, `r`) of level `z` up to level `shown`: "open" air alone, or a "floor". `open`: each level's
 * open-air cells. The level shown and those above have nothing over them. */
export function overhead(c: number, r: number, z: number, shown: number, open: (z: number) => ReadonlySet<string> | undefined): "open" | "floor" {
  for (let k = z + 1; k <= shown; k++) if (!open(k)?.has(`${c},${r}`)) return "floor";
  return "open";
}

/** The move of the view from one level to another: `at` glides from where it was to `to` on the display's clock, a
 * display frame counting for STALL_MS at most. */
export class Turn {
  at: number;
  readonly from: number;
  private t = 0;
  private last: number | null = null;

  constructor(
    from: number,
    readonly to: number,
  ) {
    this.from = this.at = from;
  }

  /** A display frame at `now` (the first one starts the clock); whether it is over. */
  step(now: number): boolean {
    if (this.last !== null) this.t += Math.min(STALL_MS, Math.max(0, now - this.last));
    this.last = now;
    const k = Math.min(1, this.t / TURN_MS);
    this.at = k >= 1 ? this.to : this.from + (this.to - this.from) * k * k * (3 - 2 * k);
    return k >= 1;
  }
}
