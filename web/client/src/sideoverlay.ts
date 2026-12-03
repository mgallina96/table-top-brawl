// The side overlay (side-overlay): every living fighter's side drawn again on a canvas above every other of the map
// (the effects, the fog, the light), from the node's `living` entries (their side colour and label) and `figures`.
// A label is its two characters in the map's bold font, in the side colour, with a dark keyline and a soft glow of
// that colour; a figure is its icon's silhouette (its body shapes, smooth) filled faintly in the side colour, with a
// coloured edge, the keyline and the glow along its outline, clipped to its footprint. No soil, no shade, no fog:
// it is the player's knowledge, not the world. Bodies get none (they aren't in `living`).
//
// The controls (the CONTROL cells: the cursor, the destination, the aim) and the move previews' lines are drawn there
// too, whatever the overlay says; the actor's cells (ACTOR) only while it shows: off, the actor belongs to the world,
// shaded and fogged as everyone (on the map its highlight is over the floor's layers, its glyph clean: grid.ts).
// A control cell is copied from the map's canvas as it was just drawn (identical in place, so it only shows where the
// fog, a flame or the dark covered it), a bare floor one at CONTROL_FLOOR_ALPHA (the aim's tint shows through the fog
// without wiping it off), and the paths' own image whole. A fighter on a control cell (the actor, the one the cursor
// is on) keeps the map's drawing there: no label over it.
//
// While a motion plays the labels follow the frame's cells: a living entry's label is looked for where the entry
// says, else on the SOLID label cell holding the same two characters; a figure follows its `figures` entry.
// prefers-reduced-motion is never read.

import { ACTOR, CellGrid, FLOOR, LABEL, SOLID } from "./grid";
import type { MakeCanvas, Place } from "./ground";
import { DOWN, SH, VIEW, BASELINE, shapePath, shiftOf, figureCentre, type FigureEntry, type IconShape } from "./icons";
import { LAVA, WATER } from "./liquid";
import type { LivingEntry } from "./lying";

export const CONTROL = 2048; // a map cell's flag: a control, drawn again on the overlay whatever it shows
export const KEYLINE = "rgba(10, 10, 10, 0.85)"; // the dark line round a label's strokes and a figure's outline
export const KEYLINE_PX = 1; // its width outside the strokes, in CSS pixels
export const GLOW_ALPHA = 0.5; // the glow: the side colour at this much ...
export const GLOW_BLUR = 1 / 3; // ... blurred by this much of a cell's height
export const FIGURE_FILL = 0.35; // a figure's silhouette filled in the side colour at this much
export const EDGE_PX = 1.5; // a figure's coloured edge, outside its silhouette, in CSS pixels
export const CONTROL_FLOOR_ALPHA = 0.55; // a bare floor control cell (the aim's) copied at this much
const AROUND = 16; // the directions a mask is grown in (dilate())

/** Where the overlay draws: the cells (`at`), a cell's box, the font and its ascent, the device pixel ratio. */
export interface SidePlace {
  at: Place;
  rect: (col: number, row: number) => [number, number, number, number];
  font: string; // the map's bold font at device pixels (MapCanvas.glyphFont)
  ascent: number; // device pixels from a line's top to its baseline
  dpr: number;
}

/** What the overlay shows: the flag, the fighters, the cells drawn (a frame's while a motion plays), the turned
 * labels ("col,row") and figures (by key), the map's canvas (the controls' source) and the paths' image. */
export interface SideInputs {
  on: boolean;
  living: readonly LivingEntry[];
  figures: readonly FigureEntry[];
  icons: Record<string, IconShape[]>;
  baselines: Record<string, number>;
  grid: CellGrid;
  tilts?: Map<string, number>;
  turns?: Map<string, number>;
  source?: CanvasImageSource | null;
  paths?: CanvasImageSource | null;
}

/** What one draw put on the overlay (the tests' hook): the labels and figures by key, the control cells. */
export interface SideDrawn {
  labels: Map<string, [number, number]>;
  figures: Set<string>;
  controls: [number, number][];
}

/** `hex` (#rrggbb) as rgba() at `alpha`. */
export function rgba(hex: string, alpha: number): string {
  const n = parseInt(hex.slice(1, 7), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

/** The cells of `grid` with `flag` set. */
function flagged(grid: CellGrid, flag: number): [number, number][] {
  const out: [number, number][] = [];
  grid.rows.forEach((row, r) => row.forEach((cell, c) => cell && cell[3] & flag && out.push([c, r])));
  return out;
}

/** Where entry `e`'s label is drawn now: its own cell when that holds the label, else the SOLID label cell holding
 * the same characters (a motion's frame moved them), else its own cell. */
export function labelCell(grid: CellGrid, e: LivingEntry): [number, number] {
  const label = e[6] ?? "";
  const own = grid.at(e[0], e[1]);
  if (!own || own[0] === label) return [e[0], e[1]];
  for (let r = 0; r < grid.rows.length; r++) {
    const row = grid.rows[r];
    for (let c = 0; c < row.length; c++) {
      const cell = row[c];
      if (cell && cell[3] & SOLID && cell[3] & LABEL && cell[0] === label) return [c, r];
    }
  }
  return [e[0], e[1]];
}

/** `mask` grown by `r` pixels (drawn at AROUND offsets round a circle), on a new canvas of its size. */
function dilate(mask: HTMLCanvasElement, r: number, make: MakeCanvas): HTMLCanvasElement {
  const out = make(mask.width, mask.height);
  const g = out.getContext("2d")!;
  g.drawImage(mask, 0, 0);
  for (let i = 0; i < AROUND; i++) {
    const a = (2 * Math.PI * i) / AROUND;
    g.drawImage(mask, r * Math.cos(a), r * Math.sin(a));
  }
  return out;
}

/** `mask` in `colour` at `alpha`, on a new canvas of its size. */
function tint(mask: HTMLCanvasElement, colour: string, alpha: number, make: MakeCanvas): HTMLCanvasElement {
  const out = make(mask.width, mask.height);
  const g = out.getContext("2d")!;
  g.drawImage(mask, 0, 0);
  g.globalCompositeOperation = "source-in";
  g.fillStyle = colour;
  g.globalAlpha = alpha;
  g.fillRect(0, 0, out.width, out.height);
  return out;
}

/** The side overlay on its canvas: drawn whole on each draw(), from sprites made once per look. */
export class SideOverlay {
  /** What the last draw put there (the tests read it). */
  drawn: SideDrawn = { labels: new Map(), figures: new Set(), controls: [] };
  private sprites = new Map<string, { image: HTMLCanvasElement; pad: number }>();
  private blank = true;

  constructor(
    private canvas: HTMLCanvasElement,
    private make: MakeCanvas,
  ) {}

  /** Draw the overlay for `inp` at `place` (cleared first); nothing at all when it has nothing to show. */
  draw(inp: SideInputs, place: SidePlace): SideDrawn {
    const g = this.canvas.getContext("2d")!;
    const controls = inp.source ? flagged(inp.grid, CONTROL).filter(([c, r]) => inp.on || !((inp.grid.at(c, r)?.[3] ?? 0) & ACTOR)) : [];
    const drawn: SideDrawn = { labels: new Map(), figures: new Set(), controls: [] };
    if (!inp.on && !controls.length && !inp.paths) {
      if (!this.blank) g.clearRect(0, 0, this.canvas.width, this.canvas.height);
      this.blank = true;
      this.drawn = drawn;
      return drawn;
    }
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.blank = false;
    if (place.at.w && place.at.h) {
      const held = new Set(controls.filter(([c, r]) => (inp.grid.at(c, r)?.[3] ?? 0) & SOLID).map(([c, r]) => `${c},${r}`));
      if (inp.on) this.sides(g, inp, place, held, drawn);
      this.controls(g, inp, place, controls, drawn);
    }
    if (inp.paths) g.drawImage(inp.paths, 0, 0);
    this.drawn = drawn;
    return drawn;
  }

  /** Every living fighter's label or figure in their side colour, but those on a held (control) cell. */
  private sides(g: CanvasRenderingContext2D, inp: SideInputs, place: SidePlace, held: Set<string>, drawn: SideDrawn): void {
    const keys = new Set(inp.living.map((e) => e[2]).filter((k) => k !== undefined));
    const colours = new Map(inp.living.map((e) => [e[2], e[5]]));
    const figured = new Set<string>();
    for (const fig of inp.figures) {
      const [col, row, , key] = fig;
      if (!keys.has(key)) continue; // a body
      figured.add(key);
      const colour = colours.get(key);
      if (!colour || held.has(`${col},${row}`)) continue;
      if (this.figure(g, fig, colour, inp, place)) drawn.figures.add(key);
    }
    for (const e of inp.living) {
      const [key, colour, label] = [e[2], e[5], e[6]];
      if (key === undefined || !colour || !label || figured.has(key)) continue;
      const [col, row] = labelCell(inp.grid, e);
      if (held.has(`${col},${row}`) || !inp.grid.at(col, row)) continue;
      this.label(g, col, row, label, colour, inp.tilts?.get(`${col},${row}`) ?? 0, place);
      drawn.labels.set(key, [col, row]);
    }
  }

  /** A label's sprite: its characters with the glow, the keyline and the fill, a margin round the cell's box. */
  private labelSprite(label: string, colour: string, place: SidePlace): { image: HTMLCanvasElement; pad: number } {
    const { w, h } = place.at;
    const key = `l ${label} ${colour} ${place.font} ${w} ${h} ${place.ascent} ${place.dpr}`;
    const had = this.sprites.get(key);
    if (had) return had;
    const blur = GLOW_BLUR * h;
    const pad = Math.ceil(blur * 1.5) + 2;
    const image = this.make(Math.ceil(w) + 2 * pad, Math.ceil(h) + 2 * pad);
    const g = image.getContext("2d")!;
    g.font = place.font;
    g.textBaseline = "alphabetic";
    const [x, y] = [pad, pad + place.ascent];
    // the glow: the characters' shadow only (drawn far off, the shadow brought back)
    g.shadowColor = rgba(colour, GLOW_ALPHA);
    g.shadowBlur = blur;
    g.shadowOffsetX = 4 * image.width;
    g.fillStyle = colour;
    g.fillText(label, x - 4 * image.width, y);
    g.shadowColor = "transparent";
    g.shadowBlur = 0;
    g.shadowOffsetX = 0;
    g.lineJoin = "round";
    g.lineWidth = 2 * KEYLINE_PX * place.dpr;
    g.strokeStyle = KEYLINE;
    g.strokeText(label, x, y);
    g.fillText(label, x, y);
    const out = { image, pad };
    this.keep(key, out);
    return out;
  }

  /** Label `label` on cell (`col`, `row`) in `colour`, turned by `tilt` about the cell's centre as the map turns it. */
  private label(g: CanvasRenderingContext2D, col: number, row: number, label: string, colour: string, tilt: number, place: SidePlace): void {
    const { image, pad } = this.labelSprite(label, colour, place);
    const [x0, y0, x1, y1] = place.rect(col, row);
    if (!tilt) {
      g.drawImage(image, x0 - pad, y0 - pad);
      return;
    }
    const [w, h] = [x1 - x0, y1 - y0];
    const [c, s] = [Math.abs(Math.cos(tilt)), Math.abs(Math.sin(tilt))];
    const fit = Math.min(1, w / (w * c + h * s), h / (w * s + h * c)); // as MapCanvas.drawLabel() fits it
    const [cx, cy] = [(x0 + x1) / 2, (y0 + y1) / 2];
    g.save();
    g.translate(cx, cy);
    g.rotate(tilt);
    g.scale(fit, fit);
    g.drawImage(image, x0 - pad - cx, y0 - pad - cy);
    g.restore();
  }

  /** A figure's sprite: its silhouette filled faintly, its coloured edge, the keyline and the glow round it. */
  private figureSprite(fig: FigureEntry, shapes: IconShape[], colour: string, inp: SideInputs, place: SidePlace): { image: HTMLCanvasElement; pad: number } | null {
    const [, , size, , icon] = fig;
    const { w, h } = place.at;
    const base = Number(inp.baselines[icon] ?? BASELINE);
    const shift = shiftOf(size, h, place.ascent, Number.isFinite(base) ? base : BASELINE);
    const key = `f ${icon} ${size} ${colour} ${w} ${h} ${shift} ${place.dpr} ${JSON.stringify(shapes)}`;
    const had = this.sprites.get(key);
    if (had) return had;
    const blur = GLOW_BLUR * h;
    const pad = Math.ceil(blur * 1.5) + 4;
    const [fw, fh] = [Math.ceil(size * w) + 2 * pad, Math.ceil(size * h) + 2 * pad];
    const mask = this.make(fw, fh);
    const m = mask.getContext("2d")!;
    m.translate(pad, pad + (shift * h) / (DOWN * SH)); // the raster's shift, from samples to device pixels
    m.scale((size * w) / VIEW, (size * h) / VIEW);
    m.fillStyle = "#ffffff";
    let any = false;
    for (const s of shapes) {
      if (s[0] !== "body") continue; // the silhouette: the body shapes (a cut or a shade is inside it)
      const p = shapePath(s);
      if (!p) continue;
      m.fill(p);
      any = true;
    }
    if (!any) return null;
    const grow = Math.ceil(EDGE_PX * place.dpr); // whole pixels: the keyline's band stays opaque
    const edge = dilate(mask, grow, this.make);
    const outer = dilate(mask, grow + Math.ceil(KEYLINE_PX * place.dpr), this.make);
    const image = this.make(fw, fh);
    const g = image.getContext("2d")!;
    g.shadowColor = rgba(colour, GLOW_ALPHA); // the glow round the outline (the shadow only, as a label's)
    g.shadowBlur = blur;
    g.shadowOffsetX = 4 * fw;
    g.drawImage(tint(outer, colour, 1, this.make), -4 * fw, 0);
    g.shadowColor = "transparent";
    g.shadowBlur = 0;
    g.shadowOffsetX = 0;
    g.globalCompositeOperation = "destination-out";
    g.drawImage(edge, 0, 0);
    g.globalCompositeOperation = "source-over";
    g.drawImage(tint(outer, KEYLINE, 1, this.make), 0, 0);
    g.drawImage(tint(edge, colour, 1, this.make), 0, 0);
    g.globalCompositeOperation = "destination-out";
    g.drawImage(mask, 0, 0);
    g.globalCompositeOperation = "source-over";
    g.drawImage(tint(mask, colour, FIGURE_FILL, this.make), 0, 0);
    const out = { image, pad };
    this.keep(key, out);
    return out;
  }

  /** Figure `fig` in `colour`, clipped to its footprint, turned by its key's angle; false: no shape to draw. */
  private figure(g: CanvasRenderingContext2D, fig: FigureEntry, colour: string, inp: SideInputs, place: SidePlace): boolean {
    const shapes = inp.icons[fig[4]];
    if (!shapes?.length) return false;
    const sprite = this.figureSprite(fig, shapes, colour, inp, place);
    if (!sprite) return false;
    const [col, row, size, key] = fig;
    const { at } = place;
    const [x0, y0] = [at.ox + col * at.w, at.oy + row * at.h];
    const tilt = inp.turns?.get(key) ?? 0;
    g.save();
    g.beginPath();
    g.rect(x0, y0, size * at.w, size * at.h);
    g.clip();
    if (tilt) {
      const { cx, cy } = figureCentre(at, fig);
      g.translate(cx, cy);
      g.rotate(tilt);
      g.drawImage(sprite.image, -sprite.image.width / 2, -sprite.image.height / 2);
    } else g.drawImage(sprite.image, Math.round(x0) - sprite.pad, Math.round(y0) - sprite.pad);
    g.restore();
    return true;
  }

  /** The control cells copied from the map's canvas: whole, a bare floor (or liquid) one at CONTROL_FLOOR_ALPHA. */
  private controls(g: CanvasRenderingContext2D, inp: SideInputs, place: SidePlace, cells: [number, number][], drawn: SideDrawn): void {
    if (!inp.source) return;
    for (const [c, r] of cells) {
      const flags = inp.grid.at(c, r)?.[3] ?? 0;
      const [x0, y0, x1, y1] = place.rect(c, r);
      if (x1 <= x0 || y1 <= y0) continue;
      g.globalAlpha = flags & (FLOOR | WATER | LAVA) ? CONTROL_FLOOR_ALPHA : 1;
      g.drawImage(inp.source, x0, y0, x1 - x0, y1 - y0, x0, y0, x1 - x0, y1 - y0);
      drawn.controls.push([c, r]);
    }
    g.globalAlpha = 1;
  }

  /** A sprite kept for its look (the cache emptied past 256). */
  private keep(key: string, sprite: { image: HTMLCanvasElement; pad: number }): void {
    if (this.sprites.size > 256) this.sprites.clear();
    this.sprites.set(key, sprite);
  }
}
