// The map on a canvas, cell by cell: the grid of cells the server sent, patches applied cell by cell, a glyph cache.
import type { Cell, CellPatch } from "./protocol";

export const CELL_CHARS = 2; // characters per map cell (map_text()); the overview's cells are one
const BOLD = 1;
const ITALIC = 2;
const UNDERLINE = 4;
const STRIKE = 8;

/** The map's cells as the server last sent them (rows of cells), patched in place. */
export class CellGrid {
  rows: Cell[][] = [];

  /** Take a whole map (a view). */
  set(rows: Cell[][]): void {
    this.rows = rows.map((r) => r.map((c) => [...c] as Cell));
  }

  /** Apply a patch's cells; returns those that really changed (a cell outside the grid is ignored). */
  apply(patch: CellPatch[]): CellPatch[] {
    const changed: CellPatch[] = [];
    for (const p of patch) {
      const [x, y, glyph, fg, bg, flags] = p;
      const row = this.rows[y];
      if (!row || x < 0 || x >= row.length) continue;
      const old = row[x];
      if (old[0] === glyph && old[1] === fg && old[2] === bg && old[3] === flags) continue;
      row[x] = [glyph, fg, bg, flags];
      changed.push(p);
    }
    return changed;
  }

  /** The cell at column `x`, row `y` (undefined outside the grid). */
  at(x: number, y: number): Cell | undefined {
    return this.rows[y]?.[x];
  }
}

/** Where the map is drawn: a cell's size in CSS pixels, the device pixel ratio and the window's place in the frame. */
export interface Metrics {
  cw: number; // one character's width
  lh: number; // one line's height
  ascent: number; // the font's ascent (the baseline from a line's top)
  dpr: number;
  font: string; // the CSS font family
  fontSize: number;
}

/** The canvas the map is drawn on: the frame (the window's characters and lines), cells placed with an offset. */
export class MapCanvas {
  private glyphs = new Map<string, HTMLCanvasElement>();
  private ctx: CanvasRenderingContext2D;
  private m: Metrics | null = null;
  private offset: [number, number] = [0, 0];
  private bg = "#121212";
  private width = CELL_CHARS;

  constructor(private canvas: HTMLCanvasElement) {
    this.ctx = canvas.getContext("2d", { alpha: false })!;
  }

  /** Size the canvas for a frame of `chars` x `lines` and place the window's first cell at `offset`. */
  setup(m: Metrics, chars: number, lines: number, offset: [number, number], bg: string, width = CELL_CHARS): void {
    if (this.m && (this.m.dpr !== m.dpr || this.m.cw !== m.cw || this.m.lh !== m.lh)) this.glyphs.clear();
    if (this.width !== width) this.glyphs.clear();
    this.width = width;
    this.m = m;
    this.offset = offset;
    this.bg = bg;
    this.canvas.style.width = `${chars * m.cw}px`;
    this.canvas.style.height = `${lines * m.lh}px`;
    this.canvas.width = Math.round(chars * m.cw * m.dpr);
    this.canvas.height = Math.round(lines * m.lh * m.dpr);
  }

  /** Draw every cell of the grid (the frame's empty part in the pane's background). */
  drawAll(grid: CellGrid): void {
    this.ctx.fillStyle = this.bg;
    this.ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);
    grid.rows.forEach((row, y) => row.forEach((cell, x) => this.drawCell(x, y, cell)));
  }

  /** Draw the cells a patch changed. */
  drawCells(grid: CellGrid, changed: CellPatch[]): void {
    for (const [x, y] of changed) {
      const cell = grid.at(x, y);
      if (cell) this.drawCell(x, y, cell);
    }
  }

  /** One cell: its background, then its glyph from the cache. Edges are rounded to device pixels, so no seam. */
  drawCell(x: number, y: number, cell: Cell): void {
    const m = this.m;
    if (!m) return;
    const [glyph, fg, bg, flags] = cell;
    const col = this.offset[0] + x * this.width;
    const line = this.offset[1] + y;
    const x0 = Math.round(col * m.cw * m.dpr);
    const x1 = Math.round((col + this.width) * m.cw * m.dpr);
    const y0 = Math.round(line * m.lh * m.dpr);
    const y1 = Math.round((line + 1) * m.lh * m.dpr);
    this.ctx.fillStyle = bg;
    this.ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    if (glyph.trim() || flags & (UNDERLINE | STRIKE)) {
      this.ctx.drawImage(this.glyph(glyph, fg, flags), x0, y0);
    }
  }

  /** The pre-rendered bitmap of `glyph` in `fg` with `flags` (transparent around it), made once. */
  private glyph(glyph: string, fg: string, flags: number): HTMLCanvasElement {
    const key = `${glyph}\u0000${fg}\u0000${flags}`;
    let bmp = this.glyphs.get(key);
    if (bmp) return bmp;
    const m = this.m!;
    bmp = document.createElement("canvas");
    bmp.width = Math.ceil(this.width * m.cw * m.dpr) + 1;
    bmp.height = Math.ceil(m.lh * m.dpr) + 1;
    const g = bmp.getContext("2d")!;
    g.scale(m.dpr, m.dpr);
    const weight = flags & BOLD ? "700" : "400";
    const style = flags & ITALIC ? "italic" : "normal";
    g.font = `${style} ${weight} ${m.fontSize}px ${m.font}`;
    g.fillStyle = fg;
    g.textBaseline = "alphabetic";
    // the cell's two characters in one go, so a block glyph joins its neighbour as in the panes; no ligature: each
    // cell is drawn on its own (the tilesets' pairs have none to join), and optimizeSpeed turns them off in the cell
    (g as CanvasRenderingContext2D & { textRendering?: string }).textRendering = "optimizeSpeed";
    g.fillText(glyph, 0, m.ascent);
    if (flags & UNDERLINE) g.fillRect(0, m.ascent + 1, this.width * m.cw, 1);
    if (flags & STRIKE) g.fillRect(0, Math.round(m.lh / 2), this.width * m.cw, 1);
    this.glyphs.set(key, bmp);
    return bmp;
  }
}
