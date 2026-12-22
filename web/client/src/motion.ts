// What a map does with a change that reaches it while a motion plays (steady-motion): nothing but this client's own
// input or a new view ends the motion. Cells for the map (a `cells` op, a new whole `cells` of its node) wait for the
// frames' end (Player.defer()); a change of its place or size (the offset, the cell width, the background, the measured
// box, the zoom, the device-pixel ratio) draws the frame on show again from the grid, which holds the frames painted
// so far, and the motion plays on. Only a whole `cells` of another shape (another map) can't wait: it ends the motion
// as stale. Map.svelte drives it; kept apart from the component so the tests reach it without a browser.
import type { Player } from "./player";
import type { Cell, CellPatch } from "./protocol";

/** The grid a map draws from (grid.ts's CellGrid). */
export interface Grid {
  rows: Cell[][];
  set(rows: Cell[][]): void;
}

/** A whole map's cells as a patch of every cell, in order. */
export function patchOf(rows: Cell[][]): CellPatch[] {
  const out: CellPatch[] = [];
  rows.forEach((row, y) => row.forEach((c, x) => out.push([x, y, c[0], c[1], c[2], c[3]])));
  return out;
}

/** Whether two maps' cells have the same shape (rows and their lengths). */
function sameShape(a: Cell[][], b: Cell[][]): boolean {
  return a.length === b.length && a.every((row, y) => row.length === b[y].length);
}

/** A map's cells and motion: what reaches the map, deferred, drawn again or set. */
export class MapMotion {
  private shown: Cell[][] | null = null; // the node's whole cells the grid was last given

  constructor(
    private player: () => Player | null,
    private grid: Grid,
    private draw: () => void,
    private paintNow: (cells: CellPatch[]) => void,
  ) {}

  /** A `cells` op of the map: painted after the frames while a motion plays, else now (`on`: its level's node). */
  cells(cells: CellPatch[], on?: string): void {
    const p = this.player();
    if (p?.playing) p.defer(cells, on);
    else this.paintNow(cells);
  }

  /** Another level's cells shown: drawn at once, a motion playing on there. */
  level(rows: Cell[][]): void {
    this.shown = rows;
    this.grid.set(rows);
    this.draw();
  }

  /** The node's whole cells or its place and size changed (`rows`: its cells now): set or deferred, drawn again. */
  whole(rows: Cell[][], on?: string): void {
    const p = this.player();
    if (rows !== this.shown && p?.playing) {
      if (this.shown !== null && sameShape(rows, this.grid.rows)) p.defer(patchOf(rows), on);
      else p.finish("stale"); // another map: it can't wait for the frames
    }
    if (rows !== this.shown && !p?.playing) this.grid.set(rows);
    this.shown = rows;
    this.draw(); // the frame on show at the map's size now (a resize mid-motion keeps the motion)
  }
}
