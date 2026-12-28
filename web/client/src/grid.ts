// The map on a canvas, cell by cell: the grid of cells the server sent, patches applied cell by cell, a glyph cache.
import { stainGlyph, stainKey, stained, type Stain } from "./bloodied";
import { inkHex } from "./colour";
import { baselineY, paintFigureCell, type FigureEntry, type FigureLayer } from "./icons";
import { liquidOf, type LiquidKind } from "./liquid";
import type { Cell, CellPatch } from "./protocol";

export const CELL_CHARS = 2; // characters per map cell (map_text())
const BOLD = 1;
const ITALIC = 2;
const UNDERLINE = 4;
const STRIKE = 8;
export const FLOOR = 16; // the glyph is bare floor texture: painted under the ground marks (web-ground-layers)
export const LABEL = 32; // the glyph is a fighter's label or a body: a lying one turns; the mover's is over the paths
export const FIGURE = 64; // a blank cell of a figure's footprint in its label's look: the figure is drawn in its ink
export const TOP = 256; // a callout's cell: its background and glyph painted last, over every layer and figure
export const SOLID = 128; // a living fighter stands on it: their background is opaque over the floor's marks and light
export { LAVA, WATER } from "./liquid"; // 512, 1024: bare water or lava, drawn as its loop in the glyph's place (liquid-surfaces)
export const ACTOR = 4096; // the acting fighter's cell: its highlight over the floor's layers, its glyph clean
const LOOK = BOLD | ITALIC | UNDERLINE | STRIKE; // the flags a glyph's bitmap depends on

// The block elements (U+2580..U+259F) as rectangles of a character's box (fractions: left, top, right, bottom,
// alpha), drawn exactly to the device pixels as Windows Terminal's builtin glyphs draw them: the font's own don't
// fill the line (a line is taller than the font), so a sofa's `▄▄` showed a seam between cells and rows.
type Rect = [number, number, number, number, number];
const UL: Rect = [0, 0, 0.5, 0.5, 1];
const UR: Rect = [0.5, 0, 1, 0.5, 1];
const LL: Rect = [0, 0.5, 0.5, 1, 1];
const LR: Rect = [0.5, 0.5, 1, 1, 1];
export const BLOCKS: Record<string, Rect[]> = {
  "▀": [[0, 0, 1, 0.5, 1]],
  "█": [[0, 0, 1, 1, 1]],
  "▐": [[0.5, 0, 1, 1, 1]],
  "▔": [[0, 0, 1, 1 / 8, 1]],
  "▕": [[7 / 8, 0, 1, 1, 1]],
  "▖": [LL],
  "▗": [LR],
  "▘": [UL],
  "▙": [UL, LL, LR],
  "▚": [UL, LR],
  "▛": [UL, UR, LL],
  "▜": [UL, UR, LR],
  "▝": [UR],
  "▞": [UR, LL],
  "▟": [UR, LL, LR],
};
for (let i = 1; i <= 7; i++) {
  BLOCKS[String.fromCodePoint(0x2580 + i)] = [[0, 1 - i / 8, 1, 1, 1]]; // ▁..▇: the lower eighths
  BLOCKS[String.fromCodePoint(0x2588 + i)] = [[0, 0, 1 - i / 8, 1, 1]]; // ▉..▏: the left ones, 7/8 down to 1/8
}

// The shades as Windows Terminal's renderer dots them (shader_ps.hlsl, SHADING_TYPE_TEXT_BUILTIN_GLYPH): dots of
// `dotSize()` device pixels on the screen's grid, not the cell's, so cells side by side and rows above and below
// carry on one diagonal lattice with no seam. ▒ a checkerboard, ░ (x + 2y) % 4 == 0 (2 dots in 4 x 2), ▓ its inverse.
export const SHADES: Record<string, number> = { "░": 25, "▒": 50, "▓": 75 };

/** Whether the dot at (`x`, `y`) (in dots, from the canvas's corner) is lit in a shade of `level`. */
export function shadeLit(level: number, x: number, y: number): boolean {
  if (level === 50) return (x + y) % 2 === 0;
  const light = (x + 2 * y) % 4 === 0;
  return level === 25 ? light : !light;
}

/** A shade's dot in device pixels for a character `cw` x `lh` (BackendD3D: max(1, round(max(w / 12, h / 24)))). */
export function dotSize(cw: number, lh: number): number {
  return Math.max(1, Math.round(Math.max(cw / 12, lh / 24)));
}

// The box-drawing lines a map draws (walls' `══`, a joined counter's heavy `┏━┓`) as Windows Terminal's builtin
// glyphs draw them (BuiltinGlyphs.cpp): rectangles to the character's edges, so neighbours join with no seam. A light
// line is max(1, round(width / 6)) device pixels, a heavy one twice that; a double is two light lines one light
// width either side of the centre. A segment: across (0 a horizontal, 1 a vertical), where it lies across, from, to
// (0 and 1 the edges; "c" the centre, "c-" / "c+" a light width before / after it), heavy.
type At = 0 | 1 | "c" | "c-" | "c+";
type Seg = [0 | 1, At, At, At, boolean];
export const LINES: Record<string, Seg[]> = {};
// light and heavy: the arms each character has (left, up, right, down)
const ARMS: [string, string, string][] = [
  ["─", "━", "1010"],
  ["│", "┃", "0101"],
  ["┌", "┏", "0011"],
  ["┐", "┓", "1001"],
  ["└", "┗", "0110"],
  ["┘", "┛", "1100"],
  ["├", "┣", "0111"],
  ["┤", "┫", "1101"],
  ["┬", "┳", "1011"],
  ["┴", "┻", "1110"],
  ["┼", "╋", "1111"],
];
for (const [light, heavy, arms] of ARMS) {
  const [l, u, r, d] = [...arms].map((a) => a === "1");
  const segs = (h: boolean): Seg[] => [
    ...(l || r ? [[0, "c", l ? 0 : "c", r ? 1 : "c", h] as Seg] : []),
    ...(u || d ? [[1, "c", u ? 0 : "c", d ? 1 : "c", h] as Seg] : []),
  ];
  LINES[light] = segs(false);
  LINES[heavy] = segs(true);
}
const D = (...segs: [0 | 1, At, At, At][]): Seg[] => segs.map(([a, at, f, t]) => [a, at, f, t, false]);
Object.assign(LINES, {
  "═": D([0, "c-", 0, 1], [0, "c+", 0, 1]),
  "║": D([1, "c-", 0, 1], [1, "c+", 0, 1]),
  "╔": D([0, "c-", "c-", 1], [1, "c-", "c-", 1], [0, "c+", "c+", 1], [1, "c+", "c+", 1]),
  "╗": D([0, "c-", 0, "c+"], [1, "c+", "c-", 1], [0, "c+", 0, "c-"], [1, "c-", "c+", 1]),
  "╚": D([0, "c+", "c-", 1], [1, "c-", 0, "c+"], [0, "c-", "c+", 1], [1, "c+", 0, "c-"]),
  "╝": D([0, "c+", 0, "c+"], [1, "c+", 0, "c+"], [0, "c-", 0, "c-"], [1, "c-", 0, "c-"]),
  "╠": D([1, "c-", 0, 1], [1, "c+", 0, "c-"], [1, "c+", "c+", 1], [0, "c-", "c+", 1], [0, "c+", "c+", 1]),
  "╣": D([1, "c+", 0, 1], [1, "c-", 0, "c-"], [1, "c-", "c+", 1], [0, "c-", 0, "c-"], [0, "c+", 0, "c-"]),
  "╦": D([0, "c-", 0, 1], [0, "c+", 0, "c-"], [0, "c+", "c+", 1], [1, "c-", "c+", 1], [1, "c+", "c+", 1]),
  "╩": D([0, "c+", 0, 1], [0, "c-", 0, "c-"], [0, "c-", "c+", 1], [1, "c-", 0, "c-"], [1, "c+", 0, "c-"]),
  "╬": D(
    [0, "c-", 0, "c-"], [0, "c-", "c+", 1], [0, "c+", 0, "c-"], [0, "c+", "c+", 1],
    [1, "c-", 0, "c-"], [1, "c-", "c+", 1], [1, "c+", 0, "c-"], [1, "c+", "c+", 1],
  ),
  "╤": D([0, "c-", 0, 1], [0, "c+", 0, 1], [1, "c", "c+", 1]),
  "╫": D([1, "c-", 0, 1], [1, "c+", 0, 1], [0, "c", 0, 1]),
});

/** A box-drawing line's light width in device pixels for a character `cw` wide (BuiltinGlyphs: round(w / 6)). */
export function lineWidth(cw: number): number {
  return Math.max(1, Math.round(cw / 6));
}

const hasBlock = (glyph: string) => Array.from(glyph).some((c) => c in BLOCKS || c in SHADES || c in LINES);

export const GUIDE_GRID = "rgba(255, 255, 255, 0.35)"; // the guides' cell edges (icon-preview)
export const GUIDE_BASELINE = "#ff00ff"; // a figure's baseline: a colour no tileset or side uses

/** Where the cells are on a canvas, in device pixels: a cell's size and the first cell's corner. */
export interface GuidePlace {
  w: number;
  h: number;
  ox: number;
  oy: number;
}

/** The guides over a map (icon-preview): a one-device-pixel line on every edge of the `cols` x `rows` cells (the
 * last edges inside the cells), then each figure's bottom row's baseline across its footprint (baselineY(), where
 * the icon's `data-baseline` lands). Drawn on a canvas of their own over the map's, cleared first. */
export function drawGuides(g: CanvasRenderingContext2D, at: GuidePlace, cols: number, rows: number, figures: FigureEntry[], ascent: number): void {
  g.clearRect(0, 0, g.canvas.width, g.canvas.height);
  if (!cols || !rows) return;
  const x0 = Math.round(at.ox);
  const y0 = Math.round(at.oy);
  const x1 = Math.round(at.ox + cols * at.w);
  const y1 = Math.round(at.oy + rows * at.h);
  g.fillStyle = GUIDE_GRID;
  for (let c = 0; c <= cols; c++) g.fillRect(Math.min(Math.round(at.ox + c * at.w), x1 - 1), y0, 1, y1 - y0);
  for (let r = 0; r <= rows; r++) g.fillRect(x0, Math.min(Math.round(at.oy + r * at.h), y1 - 1), x1 - x0, 1);
  g.fillStyle = GUIDE_BASELINE;
  for (const fig of figures) {
    const [col, , size] = fig;
    const y = Math.round(baselineY(at, fig, ascent));
    const left = Math.round(at.ox + col * at.w);
    g.fillRect(left, y, Math.round(at.ox + (col + size) * at.w) - left, 1);
  }
}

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

/** The ground marks' images (ground.ts), the canvas's size: a cell paints its own slice of each. */
export interface GroundImages {
  under: CanvasImageSource; // the marks, between the floor glyphs and the others
  over: CanvasImageSource | null; // the glow, the sparks and the sheen, added over everything
  paths?: CanvasImageSource | null; // the move previews' lines (paths.ts, web-path-lines), laid over all of it
  fallen?: FigureLayer | null; // the bodies drawn as their icon (icons.ts, glyph-icons), under the glyphs
  figures?: FigureLayer | null; // the living drawn as their icon, over the glyphs and under the paths
  tops?: { image: CanvasImageSource; cells: ReadonlySet<string> } | null; // blood on low tops (map-3d-smears), over their glyphs
  liquid?: { image: CanvasImageSource; ready: Set<LiquidKind> } | null; // the liquids' loop (liquid.ts), those arrived
}

/** The canvas the map is drawn on: the frame (the window's characters and lines), cells placed with an offset.
 *
 * A cell is painted in passes: its background; a FLOOR glyph, or on a WATER or LAVA cell whose loop has arrived its
 * slice of the liquids' characters (liquid-surfaces: its glyph then isn't drawn); its slice of the marks (`ground`); its slice of the
 * bodies' figures (creature-icons); on a SOLID cell (a living fighter's) the marks' light, so the fighter is
 * drawn over the floor as it shows (surfaces, gore, their glow), never over a cleared cell; on an ACTOR cell (the acting
 * fighter's) its background again, the highlight over every floor layer; any other glyph (the actor's unstained); the
 * dragged bodies' blood on a low top (map-3d-smears), under the label of a fighter there; its slice of the living figures; elsewhere its slice of the marks' light; on a TOP cell (a callout's) its glyph waits for the end;
 * its slice of the paths' lines (on a LABEL cell in `pathStarts`, the mover's, or a cell of `underPaths`, the moving
 * figure's footprint, before its glyph and figure: the paths start under the active fighter and run over everything
 * else). A figure's pass is its layer's slice (the rims, a lying figure) then the cell's own mosaic characters, in the
 * cell's ink on a FIGURE cell (glyph-icons: its label's look), else in the figure's colour; a FIGURE cell draws no
 * glyph, and its underline only on a figure's bottom row. Without `ground`, its background then its glyph. A LABEL cell in `tilts`
 * (web-lying-labels: "col,row" to an angle in radians, clockwise) has its label turned about the cell's centre and
 * scaled to fit inside the cell. */
export class MapCanvas {
  ground: GroundImages | null = null;
  tilts: Map<string, number> = new Map();
  pathStarts: Set<string> = new Set(); // "col,row" of each path's first cell: the active fighter's label is over it
  underPaths: Set<string> = new Set(); // "col,row" of a figure's footprint a path starts in: the figure is over it
  stains: Map<string, Stain> = new Map(); // "col,row" of a bloodied label (gore-effects): its stain (bloodied.ts)
  coverStains: Map<string, Stain> = new Map(); // "col,row" of a stained partial cover (gore-effects): its glyph's stain
  dress: ((x: number, y: number, cell: Cell) => Cell) | null = null; // the view's own looks over a cell (the cursor, a callout)
  onDrawn: (() => void) | null = null; // called after every drawAll() and drawCells() (side-overlay: the overlay follows)
  private glyphs = new Map<string, HTMLCanvasElement>();
  private patterns = new Map<string, CanvasPattern | null>();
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
    this.onDrawn?.();
  }

  /** Draw the cells a patch changed. */
  drawCells(grid: CellGrid, changed: CellPatch[]): void {
    for (const [x, y] of changed) {
      const cell = grid.at(x, y);
      if (cell) this.drawCell(x, y, cell);
    }
    this.onDrawn?.();
  }

  /** Cell (`x`, `y`)'s box in device pixels [x0, y0, x1, y1], its edges rounded so neighbours meet with no seam. */
  cellRect(x: number, y: number): [number, number, number, number] {
    const m = this.m ?? { cw: 0, lh: 0, dpr: 1 };
    const col = this.offset[0] + x * this.width;
    const line = this.offset[1] + y;
    return [
      Math.round(col * m.cw * m.dpr),
      Math.round(line * m.lh * m.dpr),
      Math.round((col + this.width) * m.cw * m.dpr),
      Math.round((line + 1) * m.lh * m.dpr),
    ];
  }

  /** Where the cells are, for the ground's shapes: a cell's size and the first cell's corner, in device pixels. */
  place(): { w: number; h: number; ox: number; oy: number } {
    const m = this.m ?? { cw: 0, lh: 0, dpr: 1 };
    return { w: this.width * m.cw * m.dpr, h: m.lh * m.dpr, ox: this.offset[0] * m.cw * m.dpr, oy: this.offset[1] * m.lh * m.dpr };
  }

  /** The canvas's size in device pixels. */
  get size(): [number, number] {
    return [this.canvas.width, this.canvas.height];
  }

  /** One cell: its background, then its glyph from the cache, with the ground's slices between (the passes). */
  drawCell(x: number, y: number, cell: Cell): void {
    if (!this.m) return;
    const [x0, y0, x1, y1] = this.cellRect(x, y);
    if (x1 <= 0 || y1 <= 0 || x0 >= this.canvas.width || y0 >= this.canvas.height) return; // outside the window
    if (this.dress) cell = this.dress(x, y, cell);
    const [, , bg, flags] = cell;
    this.ctx.fillStyle = bg;
    this.ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    const ground = this.ground;
    const label = (flags & LABEL) !== 0;
    const tilt = label ? (this.tilts.get(`${x},${y}`) ?? 0) : 0; // a callout or a frame's other glyph never turns
    // a bloodied label, a stained cover (gore-effects)
    const stain = flags & ACTOR ? undefined : (label ? this.stains : this.coverStains).get(`${x},${y}`); // the actor's is clean
    if (!ground) {
      this.drawLabel(x, x0, y0, x1, y1, cell, tilt, stain);
      return;
    }
    const slice = (img: CanvasImageSource) => this.ctx.drawImage(img, x0, y0, x1 - x0, y1 - y0, x0, y0, x1 - x0, y1 - y0);
    const kind = liquidOf(flags);
    const liquid = kind !== null && !!ground.liquid?.ready.has(kind); // its loop in the place of its glyph
    if (liquid) slice(ground.liquid!.image);
    else if (flags & FLOOR) this.drawGlyph(x, x0, y0, x1, y1, cell);
    slice(ground.under);
    const at = `${x},${y}`;
    const figure = (flags & FIGURE) !== 0;
    const standing = ground.figures?.cells.get(at);
    const solid = (flags & SOLID) !== 0;
    const light = () => {
      if (!ground.over) return;
      this.ctx.globalCompositeOperation = "lighter";
      slice(ground.over);
      this.ctx.globalCompositeOperation = "source-over";
    };
    if (ground.fallen) {
      slice(ground.fallen.image);
      const parts = ground.fallen.cells.get(at);
      // a body under a living figure's cell keeps its own colour: that cell's look is the living one's
      if (parts) this.paintFigure(parts, figure && !standing ? cell : null, x0, y0, x1, y1);
      if (parts && ground.fallen.stains) slice(ground.fallen.stains); // a body's stain over its shape (gore-effects)
    }
    // the floor's layers end here: a living fighter is drawn over them, the marks' light on the floor under them
    if (solid) light();
    if (flags & ACTOR) {
      // the actor's highlight over every floor layer (marks, films, spills, bodies, their glow); the light still shades it
      this.ctx.fillStyle = bg;
      this.ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    }
    const under = (label && this.pathStarts.has(at)) || this.underPaths.has(at); // the mover: the paths start under it
    if (under && ground.paths) slice(ground.paths);
    const top = (flags & TOP) !== 0;
    const bloody = !!ground.tops?.cells.has(at);
    if (bloody && (label || figure)) slice(ground.tops!.image);
    if (!(flags & FLOOR) && !figure && !top && !liquid) this.drawLabel(x, x0, y0, x1, y1, cell, tilt, stain);
    if (bloody && !label && !figure) slice(ground.tops!.image);
    if (ground.figures) {
      slice(ground.figures.image);
      if (standing) this.paintFigure(standing, figure ? cell : null, x0, y0, x1, y1);
      if (standing && ground.figures.stains) slice(ground.figures.stains); // a bloodied figure (gore-effects)
    }
    if (!solid) light();
    if (!under && ground.paths) slice(ground.paths); // over the light (added, it would wash out the lines' dark outline)
    if (top) {
      // a callout over everything: a figure under it (a dragon's footprint) would otherwise be drawn over its text
      this.ctx.fillStyle = bg;
      this.ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
      this.drawGlyph(x, x0, y0, x1, y1, cell);
    }
  }

  /** A cell's `parts` of the figures in `cell`'s ink (null: each figure's colour), with its underline if it has one. */
  private paintFigure(parts: Parameters<typeof paintFigureCell>[1], cell: Cell | null, x0: number, y0: number, x1: number, y1: number): void {
    const m = this.m!;
    // the cell's colour as sent, not adjusted against its background as a glyph's is: on a checkered floor that
    // would give neighbouring cells of one figure slightly different inks (the figure has its rim for contrast)
    const ink = cell && cell[1] ? cell[1] : null;
    // where and as thick as glyph() draws a glyph's underline (one CSS pixel, not rounded to device pixels)
    const underline = cell && cell[3] & UNDERLINE ? { y: y0 + (m.ascent + 1) * m.dpr, thick: m.dpr } : null;
    paintFigureCell(this.ctx, parts, ink, [x0, y0, x1, y1], underline);
  }

  /** The CSS font the cells' characters are drawn in, at device pixels (a flight's glyph: shots.ts). */
  get glyphFont(): string {
    return this.m ? `700 ${this.m.fontSize * this.m.dpr}px ${this.m.font}` : "16px monospace";
  }

  /** The device pixels from a line's top to its baseline (a figure stands on the bottom row's: icons.ts). */
  get ascent(): number {
    return this.m ? this.m.ascent * this.m.dpr : 0;
  }

  /** drawGlyph() turned by `tilt` radians about the box's centre, scaled so the turned box fits in it (0: as it is). */
  private drawLabel(x: number, x0: number, y0: number, x1: number, y1: number, cell: Cell, tilt: number, stain?: Stain): void {
    if (!tilt) {
      this.drawGlyph(x, x0, y0, x1, y1, cell, stain);
      return;
    }
    const g = this.ctx;
    const cx = (x0 + x1) / 2;
    const cy = (y0 + y1) / 2;
    g.save();
    g.beginPath();
    g.rect(x0, y0, x1 - x0, y1 - y0);
    g.clip();
    const [w, h] = [x1 - x0, y1 - y0];
    const [c, s] = [Math.abs(Math.cos(tilt)), Math.abs(Math.sin(tilt))];
    const fit = Math.min(1, w / (w * c + h * s), h / (w * s + h * c)); // the turned box's bounds inside the cell
    g.translate(cx, cy);
    g.rotate(tilt);
    g.scale(fit, fit);
    g.translate(-cx, -cy);
    this.drawGlyph(x, x0, y0, x1, y1, cell, stain);
    g.restore();
  }

  /** Column `x`'s glyph over the box from (x0, y0) to (x1, y1): blocks, shades and lines as shapes, the rest the font's
   * (stained at `stain`, a bloodied label's level: bloodied.ts). */
  private drawGlyph(x: number, x0: number, y0: number, x1: number, y1: number, cell: Cell, stain?: Stain): void {
    const m = this.m!;
    const [glyph, fg, bg, all] = cell;
    const flags = all & LOOK;
    const col = this.offset[0] + x * this.width; // the cell's first character's column
    const ink = inkHex(fg, bg); // legible on its cell, as the terminal draws it
    if (hasBlock(glyph)) {
      Array.from(glyph).forEach((ch, i) => {
        const cx0 = Math.round((col + i) * m.cw * m.dpr);
        const cx1 = Math.round((col + i + 1) * m.cw * m.dpr);
        const rects = BLOCKS[ch];
        if (rects) this.block(rects, ink, cx0, y0, cx1, y1);
        else if (ch in SHADES) this.shade(SHADES[ch], ink, cx0, y0, cx1, y1);
        else if (ch in LINES) this.lines(LINES[ch], ink, cx0, y0, cx1, y1);
        else if (ch.trim()) this.ctx.drawImage(this.glyph(ch, ink, flags & ~(UNDERLINE | STRIKE)), cx0, y0);
      });
      if (flags & (UNDERLINE | STRIKE)) this.ctx.drawImage(this.glyph(" ", ink, flags & (UNDERLINE | STRIKE)), x0, y0);
    } else if (glyph.trim() || flags & (UNDERLINE | STRIKE)) {
      this.ctx.drawImage(this.glyph(glyph, ink, flags, stain), x0, y0);
    }
  }

  /** A box-drawing character's segments in `ink` over the character box from (x0, y0) to (x1, y1). */
  private lines(segs: Seg[], ink: string, x0: number, y0: number, x1: number, y1: number): void {
    const light = lineWidth(x1 - x0);
    this.ctx.fillStyle = ink;
    for (const [across, at, from, to, heavy] of segs) {
      const w = heavy ? 2 * light : light;
      const [a0, a1, b0, b1] = across === 0 ? [y0, y1, x0, x1] : [x0, x1, y0, y1]; // across the line, along it
      const centre = (lo: number, hi: number, p: At) =>
        p === 0 ? lo : p === 1 ? hi : (lo + hi) / 2 + (p === "c-" ? -light : p === "c+" ? light : 0);
      const lineStart = Math.round(centre(a0, a1, at) - w / 2);
      // an end inside the box reaches half a width past its point, so a corner is closed; an edge is exact
      const start = from === 0 ? b0 : Math.round(centre(b0, b1, from) - w / 2);
      const end = to === 1 ? b1 : Math.round(centre(b0, b1, to) + w / 2);
      if (across === 0) this.ctx.fillRect(start, lineStart, end - start, w);
      else this.ctx.fillRect(lineStart, start, w, end - start);
    }
  }

  /** A shade over the character box from (x0, y0) to (x1, y1): its dots in `ink`, on the canvas's own grid. */
  private shade(level: number, ink: string, x0: number, y0: number, x1: number, y1: number): void {
    const m = this.m!;
    const dot = dotSize(m.cw * m.dpr, m.lh * m.dpr);
    const key = `${level} ${ink} ${dot}`;
    let pattern = this.patterns.get(key);
    if (pattern === undefined) {
      const tile = document.createElement("canvas");
      tile.width = 4 * dot; // the lattice repeats every 4 dots across and 2 down
      tile.height = 2 * dot;
      const g = tile.getContext("2d")!;
      g.fillStyle = ink;
      for (let y = 0; y < 2; y++) for (let x = 0; x < 4; x++) if (shadeLit(level, x, y)) g.fillRect(x * dot, y * dot, dot, dot);
      pattern = this.ctx.createPattern(tile, "repeat");
      this.patterns.set(key, pattern);
    }
    if (!pattern) return;
    this.ctx.fillStyle = pattern; // anchored at the canvas's corner: every cell on the same lattice
    this.ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
  }

  /** A block element's rectangles in `ink` over the character box from (x0, y0) to (x1, y1), in device pixels. */
  private block(rects: Rect[], ink: string, x0: number, y0: number, x1: number, y1: number): void {
    const at = (a: number, b: number, f: number) => Math.round(a + (b - a) * f);
    this.ctx.fillStyle = ink;
    for (const [l, t, r, b, alpha] of rects) {
      this.ctx.globalAlpha = alpha;
      const left = at(x0, x1, l);
      const top = at(y0, y1, t);
      this.ctx.fillRect(left, top, at(x0, x1, r) - left, at(y0, y1, b) - top);
    }
    this.ctx.globalAlpha = 1;
  }

  /** The pre-rendered bitmap of `glyph` in `fg` with `flags` (transparent around it), stained at `stain` (a bloodied
   * label's, bloodied.ts), made once. */
  private glyph(glyph: string, fg: string, flags: number, stain?: Stain): HTMLCanvasElement {
    const key = `${glyph}\u0000${fg}\u0000${flags}`;
    const cached = stained(stain) ? `${key}|stain:${stainKey(stain)}` : key;
    let bmp = this.glyphs.get(cached);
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
    if (stain) stainGlyph(g, bmp.width, bmp.height, glyph, stain);
    this.glyphs.set(cached, bmp);
    return bmp;
  }
}
