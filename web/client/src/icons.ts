// The fighters drawn as their icon (creature-icons, glyph-icons): a map node's `figures`, each its icon's shapes
// (`icons`, data the server read from a restricted SVG: never markup) drawn as a mosaic of terminal characters, 8
// across a cell and 4 lines down it: full and shade blocks and quadrant blocks for the body, braille cells (2 x 4
// dots) for its thin parts, its ragged edges and the shapes marked `dots` (wings, weapons). The view box maps onto
// the whole footprint, unscaled, shifted down or up so the icon's own baseline (`baselines`, view box units, 100 by
// default: where its feet are) lands on the bottom row's baseline, `(size - 1) x lh + ascent` from the footprint's
// top; what lies below it hangs into the bottom row's descender band, as a g's tail does, clipped to the footprint.
// The mosaic is worked out once per icon, size and shift (mosaicOf(), cached): the shapes rasterised (8 x 16 samples a
// character: the silhouette S, the ink I, the dots mask M), then each character's mark chosen from its quadrants
// (markOf()).
//
// Drawing: a figure takes its label's look from its footprint's cells (the server gives them the label's style,
// reverse and flashes and markers included, and the FIGURE flag): each cell draws its own characters in its own ink
// (MapCanvas.drawCell() through paintFigureCell()), the shading scaling it; a cell without the flag draws the figure in
// its `colour`. The rim (the paths' black rim, 60%, one layer; the actor's at ACTOR_RIM_ALPHA, its keyline) is an image every cell slices. A figure lying down
// (its key in the lying angles) is drawn whole into that image instead: the standing figure's image as drawn (full
// size, baseline shift included) turned about the footprint's centre, as a label turns, in its top-left cell's ink. Bodies (figures whose key isn't living) go on one layer, drawn
// under the cells' glyphs; the living on another, over them.

import type { MakeCanvas, Place } from "./ground";

/** A figure's stain (gore-effects): given its mask (its marks drawn opaque), the stain alone over that shape
 * (bloodied.stainShape()). */
export type FigureStain = (mask: HTMLCanvasElement) => HTMLCanvasElement;

/** One shape on the wire: its class, its tag, its attributes (`d` path data, the rest numbers), drawn in dots. */
export type ShapeClass = "body" | "shade" | "line" | "cut";
export type IconShape = [ShapeClass, "path" | "circle" | "ellipse" | "rect", Record<string, number | string>, boolean?];
/** A figure on the wire: its footprint's top-left in the node's cells, its cells per side, its key, its icon, its
 * colour. */
export type FigureEntry = [number, number, number, string, string, string];

export const VIEW = 100; // an icon's view box: 0 0 100 100
export const BASELINE = 100; // an icon's baseline when it names none (view box units)
export const ACROSS = 8; // mosaic characters across a cell
export const DOWN = 4; // mosaic lines down a cell
export const SW = 8; // raster samples across a character
export const SH = 16; // and down it
export const SHADE_ALPHA = 0.4; // a `shade` shape: black at this much over the body
export const LINE_ALPHA = 0.85; // a `line` stroke: black at this much ...
export const LINE_UNITS = 2.6; // ... this many view box units wide
export const DOTS_OVER = 0.35; // a character more than this much in the dots mask is braille
export const ON = 0.5; // a quadrant this much covered is on
export const CLEAN_HI = 0.62; // a quadrant block only where every quadrant is over CLEAN_HI or under CLEAN_LO ...
export const CLEAN_LO = 0.38; // ... (a clean edge); else braille
export const TONES: [number, number][] = [
  [0.82, 1], // █
  [0.58, 0.78], // ▓
  [0.35, 0.55], // ▒
  [-Infinity, 0.32], // ░
];
export const CUT_TONE = 0.15; // a full character darker than this is drawn as nothing (a cut: eyes, visors)
export const DOT_ON = 0.42; // a braille dot is on when its box's mean ink is over this
export const DOT_R = 0.36; // a dot's radius: this much of the smaller dot pitch
export const RIM = 0.06; // the rim: a block grown by this much of a cell ...
export const DOT_RIM = 0.6; // ... a dot by this much of that
export const RIM_ALPHA = 0.6;
export const ACTOR_RIM_ALPHA = 0.85; // the acting fighter's rim: as dark as the side overlay's keyline (grid.ts KEYLINE)

/** A character of the mosaic: its column and line in the footprint, and what it draws. */
export interface Mark {
  col: number;
  row: number;
  /** blocks: upper left, upper right, lower left, lower right, each on or off, at `level` alpha */
  quads?: boolean[];
  level: number;
  /** braille: the 2 x 4 dots, row by row */
  dots?: boolean[];
  tone: number; // the shading: the ink scaled by 0.5 + 0.5 x tone
}

/** A figure's mosaic: the footprint's characters (`cols` x `lines`) and their marks. */
export interface Mosaic {
  cols: number;
  lines: number;
  marks: Mark[];
}

const paths = new Map<string, Path2D>(); // a shape's Path2D, by its tag and attributes

/** A shape as a Path2D in view box units (null: one that can't be drawn). */
export function shapePath(shape: IconShape): Path2D | null {
  const [, tag, a] = shape;
  const key = `${tag} ${JSON.stringify(a)}`;
  const had = paths.get(key);
  if (had) return had;
  const n = (k: string) => Number(a[k] ?? 0);
  let p: Path2D;
  try {
    if (tag === "path") p = new Path2D(String(a.d ?? ""));
    else {
      p = new Path2D();
      if (tag === "circle") p.arc(n("cx"), n("cy"), n("r"), 0, 2 * Math.PI);
      else if (tag === "ellipse") p.ellipse(n("cx"), n("cy"), n("rx"), n("ry"), 0, 0, 2 * Math.PI);
      else if (tag === "rect") {
        const [x, y, w, h, r] = [n("x"), n("y"), n("width"), n("height"), Math.min(n("rx"), n("width") / 2, n("height") / 2)];
        if (r > 0 && "roundRect" in p) p.roundRect(x, y, w, h, r);
        else p.rect(x, y, w, h);
      } else return null;
    }
  } catch {
    return null;
  }
  paths.set(key, p);
  return p;
}

/** The view box's shift down, in raster samples, that puts `baseline` (view box units) of a footprint of `size` cells
 * of height `h` on the bottom row's baseline (`ascent` device pixels below its top). */
export function shiftOf(size: number, h: number, ascent: number, baseline: number): number {
  const target = (size - 1) * h + ascent; // device pixels from the footprint's top
  const at = (baseline / VIEW) * size * h;
  return Math.round(((target - at) / (h / DOWN)) * SH);
}

/** Where a figure's bottom row's baseline is, in device pixels from the canvas's top: the line shiftOf() puts the
 * icon's `data-baseline` on (icon-preview's guides). */
export function baselineY(at: Place, fig: FigureEntry, ascent: number): number {
  const [, row, size] = fig;
  return at.oy + (row + size - 1) * at.h + ascent;
}

/** The icon's shapes rasterised over `cols` x `lines` characters, the view box on all of them moved `shift` samples
 * down: the silhouette S, the ink I and the dots mask M. */
export function raster(shapes: IconShape[], cols: number, lines: number, shift: number, make: MakeCanvas): { W: number; S: Float32Array; I: Float32Array; M: Float32Array } {
  const [W, H] = [cols * SW, lines * SH];
  const cv = make(W, H);
  const g = cv.getContext("2d", { willReadFrequently: true }) as CanvasRenderingContext2D;
  const parts = shapes.map((s) => [s, shapePath(s)] as const).filter((p): p is [IconShape, Path2D] => p[1] !== null);
  const place = () => {
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, W, H);
    g.translate(0, shift);
    g.scale(W / VIEW, H / VIEW);
    g.lineCap = "round";
    g.lineJoin = "round";
    g.lineWidth = LINE_UNITS;
  };
  place();
  for (const [[cls], p] of parts) {
    if (cls === "line") {
      g.strokeStyle = `rgba(0, 0, 0, ${LINE_ALPHA})`;
      g.stroke(p);
      continue;
    }
    g.fillStyle = cls === "body" ? "#fff" : cls === "shade" ? `rgba(0, 0, 0, ${SHADE_ALPHA})` : "#000";
    g.fill(p);
  }
  const d = g.getImageData(0, 0, W, H).data;
  const [S, I, M] = [new Float32Array(W * H), new Float32Array(W * H), new Float32Array(W * H)];
  for (let i = 0; i < W * H; i++) {
    S[i] = d[i * 4 + 3] / 255;
    I[i] = S[i] * (d[i * 4] / 255);
  }
  // the dots mask: the shapes marked `dots` white, the other body and cut shapes black, in order (a body drawn over a
  // wing hides it); shade and line shapes not marked left out
  place();
  for (const [[cls, , , dots], p] of parts) {
    if (dots) {
      if (cls === "line") {
        g.strokeStyle = "#fff";
        g.stroke(p);
      } else {
        g.fillStyle = "#fff";
        g.fill(p);
      }
    } else if (cls === "body" || cls === "cut") {
      g.fillStyle = "#000";
      g.fill(p);
    }
  }
  const md = g.getImageData(0, 0, W, H).data;
  for (let i = 0; i < W * H; i++) M[i] = (md[i * 4 + 3] / 255) * (md[i * 4] / 255);
  return { W, S, I, M };
}

type Raster = ReturnType<typeof raster>;

/** The sums of S and I over a box of samples of character (`col`, `row`). */
function sums(r: Raster, col: number, row: number, x0: number, y0: number, w: number, h: number): { s: number; t: number } {
  let [s, t] = [0, 0];
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const k = (row * SH + y0 + y) * r.W + col * SW + x0 + x;
      s += r.S[k];
      t += r.I[k];
    }
  return { s, t };
}

/** Character (`col`, `row`) in braille: a dot on where its box's mean ink is over DOT_ON (null: none on). */
function braille(r: Raster, col: number, row: number): Mark | null {
  const dots: boolean[] = [];
  let [tt, tn] = [0, 0];
  const [w, h] = [SW / 2, SH / 4];
  for (let j = 0; j < 4; j++)
    for (let i = 0; i < 2; i++) {
      const { s, t } = sums(r, col, row, i * w, j * h, w, h);
      const on = t / (w * h) > DOT_ON;
      dots.push(on);
      if (on) {
        tt += s > 0 ? t / s : 0;
        tn++;
      }
    }
  return tn ? { col, row, dots, level: 1, tone: tt / tn } : null;
}

/** Character (`col`, `row`)'s mark (design: a character's mark; the prototype's SETS[0].mark()), null: nothing. */
export function markOf(r: Raster, col: number, row: number): Mark | null {
  let m = 0;
  for (let y = 0; y < SH; y++) for (let x = 0; x < SW; x++) m += r.M[(row * SH + y) * r.W + col * SW + x];
  if (m / (SW * SH) > DOTS_OVER) return braille(r, col, row);
  const [w, h] = [SW / 2, SH / 2];
  const q = [0, 1, 2, 3].map((k) => {
    const { s, t } = sums(r, col, row, (k % 2) * w, (k >> 1) * h, w, h);
    return { s: s / (w * h), t: s > 0 ? t / s : 0 };
  });
  const on = q.map((v) => v.s > ON);
  if (!on.some(Boolean)) return braille(r, col, row); // thin parts
  if (!q.every((v) => v.s > CLEAN_HI || v.s < CLEAN_LO)) return braille(r, col, row); // a ragged edge
  if (on.every(Boolean)) {
    const t = q.reduce((a, v) => a + v.t, 0) / 4;
    if (t < CUT_TONE) return null; // a cut
    const level = TONES.find(([over]) => t > over)![1];
    return { col, row, quads: [true, true, true, true], level, tone: 1 };
  }
  const t = q.filter((_, i) => on[i]).reduce((a, v) => a + v.t, 0) / on.filter(Boolean).length;
  return { col, row, quads: on, level: 1, tone: t };
}

const mosaics = new Map<string, Mosaic>();
const signatures = new WeakMap<IconShape[], string>();

/** The mosaic of `shapes` on a footprint of `size` cells, the view box `shift` samples down (shiftOf()), cached per
 * icon, size and shift. */
export function mosaicOf(shapes: IconShape[], size: number, shift: number, make: MakeCanvas): Mosaic {
  const [cols, lines] = [ACROSS * size, DOWN * size];
  let sig = signatures.get(shapes);
  if (sig === undefined) {
    sig = JSON.stringify(shapes);
    signatures.set(shapes, sig);
  }
  const key = `${size} ${shift} ${sig}`;
  const had = mosaics.get(key);
  if (had) return had;
  const r = raster(shapes, cols, lines, shift, make);
  const marks: Mark[] = [];
  for (let row = 0; row < lines; row++)
    for (let col = 0; col < cols; col++) {
      const mk = markOf(r, col, row);
      if (mk) marks.push(mk);
    }
  const out = { cols, lines, marks };
  if (mosaics.size > 256) mosaics.clear();
  mosaics.set(key, out);
  return out;
}

/** `hex` (#rrggbb) scaled by the shading of `tone` (0.5 + 0.5 x tone). */
export function shaded(hex: string, tone: number): string {
  const k = 0.5 + 0.5 * Math.min(1, Math.max(0, tone));
  const n = parseInt(hex.slice(1, 7), 16);
  if (Number.isNaN(n)) return hex;
  const ch = (s: number) => Math.round(((n >> s) & 255) * k);
  return `rgb(${ch(16)}, ${ch(8)}, ${ch(0)})`;
}

/** Draw `marks` with their character boxes from (`x`, `y`), `cw` x `lh` device pixels each: their rim in black,
 * grown by `rim` pixels (`ink` null), or their ink in `ink` shaded. */
export function drawMarks(g: CanvasRenderingContext2D, marks: Mark[], x: number, y: number, cw: number, lh: number, ink: string | null, rim: number): void {
  const dr = Math.min(cw / 2, lh / 4) * DOT_R;
  for (const m of marks) {
    const [mx, my] = [x + m.col * cw, y + m.row * lh];
    g.fillStyle = ink === null ? "#000" : shaded(ink, m.tone);
    if (m.quads) {
      if (ink !== null) g.globalAlpha = m.level;
      m.quads.forEach((on, i) => {
        if (!on) return;
        const [qx, qy] = [mx + ((i % 2) * cw) / 2, my + ((i >> 1) * lh) / 2];
        if (ink === null) g.fillRect(qx - rim, qy - rim, cw / 2 + 2 * rim, lh / 2 + 2 * rim);
        else {
          // on whole device pixels: neighbours share their edge exactly, with no anti-aliased seam or overlap
          const [x0, y0] = [Math.round(qx), Math.round(qy)];
          g.fillRect(x0, y0, Math.round(qx + cw / 2) - x0, Math.round(qy + lh / 2) - y0);
        }
      });
      g.globalAlpha = 1;
    } else if (m.dots) {
      g.beginPath();
      m.dots.forEach((on, k) => {
        if (!on) return;
        const [cx, cy] = [mx + (((k % 2) + 0.5) * cw) / 2, my + (((k >> 1) + 0.5) * lh) / 4];
        const rr = ink === null ? dr + rim * DOT_RIM : dr;
        g.moveTo(cx + rr, cy);
        g.arc(cx, cy, rr, 0, 2 * Math.PI);
      });
      g.fill();
    }
  }
}

/** A footprint cell's share of a figure: its characters, where the footprint starts, the bottom row's or not. */
export interface CellPart {
  marks: Mark[];
  x: number; // the footprint's left in device pixels
  y: number; // and its top
  cw: number; // a mosaic character's width
  lh: number; // and height
  colour: string; // the figure's own colour (a cell without the FIGURE flag draws it in this)
  bottom: boolean; // the cell is on the footprint's bottom row (the underline's)
}

/** A layer of figures: the image every cell slices (the rims, the lying figures whole), each cell's parts, and the
 * upright figures' stains (gore-effects: an image each cell slices over its parts; null: none stained). */
export interface FigureLayer {
  image: HTMLCanvasElement;
  cells: Map<string, CellPart[]>;
  stains?: HTMLCanvasElement | null;
}

/** The centre a figure turns about: its footprint's, in device pixels. */
export function figureCentre(at: Place, fig: FigureEntry): { cx: number; cy: number } {
  const [col, row, size] = fig;
  return { cx: at.ox + col * at.w + (size * at.w) / 2, cy: at.oy + row * at.h + (size * at.h) / 2 };
}

/** How drawFigures() places the figures: the cells (`at`), a glyph's ascent in device pixels, each icon's baseline. */
export interface FigurePlace {
  at: Place;
  ascent: number;
  baselines: Record<string, number>;
}

/**
 * Lay out `figures` on `canvas` (cleared first), each its `icons` shapes as a mosaic: the rims on the image, the
 * upright figures' characters per cell, a figure turned by `tilts` (key to radians, clockwise) drawn whole on the
 * image in `inkAt(col, row)` of its top-left cell (null there: its colour). `stains` (key to its FigureStain,
 * gore-effects): a figure's stain over its shape, on the turned image or on the layer's `stains` image. Returns the
 * layer (null: nothing drawn).
 */
export function drawFigures(
  canvas: HTMLCanvasElement,
  where: FigurePlace,
  figures: FigureEntry[],
  icons: Record<string, IconShape[]>,
  tilts: Map<string, number>,
  inkAt: (col: number, row: number) => string | null,
  make: MakeCanvas,
  stains?: Map<string, FigureStain>,
  actorAt?: (col: number, row: number) => boolean,
): FigureLayer | null {
  const { at, ascent, baselines } = where;
  const g = canvas.getContext("2d")!;
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, canvas.width, canvas.height);
  if (!at.w || !at.h) return null;
  const cells = new Map<string, CellPart[]>();
  let drawn = false;
  let stained: HTMLCanvasElement | null = null; // the upright figures' stains, made with the first
  const rim = RIM * at.w;
  const pad = Math.ceil(2 * rim) + 1;
  const [cw, lh] = [at.w / ACROSS, at.h / DOWN];
  for (const fig of figures) {
    const shapes = icons[fig[4]];
    if (!shapes?.length) continue;
    const [col, row, size, key, icon, colour] = fig;
    const tilt = tilts.get(key) ?? 0;
    const base = Number(baselines[icon] ?? BASELINE);
    const mo = mosaicOf(shapes, size, shiftOf(size, at.h, ascent, Number.isFinite(base) ? base : BASELINE), make);
    // the figure on its own canvas, the footprint plus a margin for the rim: the rim one layer, at 60%
    const [fw, fh] = [Math.ceil(size * at.w) + 2 * pad, Math.ceil(size * at.h) + 2 * pad];
    const own = make(fw, fh);
    drawMarks(own.getContext("2d")!, mo.marks, pad, pad, cw, lh, null, rim);
    const one = make(fw, fh);
    const u = one.getContext("2d")!;
    u.globalAlpha = actorAt?.(col, row) ? ACTOR_RIM_ALPHA : RIM_ALPHA; // the actor's rim is its keyline
    u.drawImage(own, 0, 0);
    u.globalAlpha = 1;
    const [x0, y0] = [at.ox + col * at.w, at.oy + row * at.h];
    const stain = stains?.get(key);
    let over: HTMLCanvasElement | null = null; // the figure's stain alone, over its shape (gore-effects)
    if (stain) {
      const mask = make(fw, fh);
      drawMarks(mask.getContext("2d")!, mo.marks, pad, pad, cw, lh, "#ffffff", 0);
      over = stain(mask);
    }
    if (tilt) {
      drawMarks(u, mo.marks, pad, pad, cw, lh, inkAt(col, row) ?? colour, rim);
      if (over) u.drawImage(over, 0, 0);
      const { cx, cy } = figureCentre(at, fig);
      g.save();
      g.beginPath();
      g.rect(x0, y0, size * at.w, size * at.h);
      g.clip();
      g.translate(cx, cy);
      g.rotate(tilt); // the standing image as it is, turned like a label: no refit
      g.drawImage(one, -fw / 2, -fh / 2);
      g.restore();
    } else {
      const [ox, oy] = [Math.round(x0) - pad, Math.round(y0) - pad];
      g.save();
      g.beginPath();
      g.rect(x0 - pad, y0 - pad, size * at.w + 2 * pad, size * at.h + pad); // nothing below the footprint
      g.clip();
      g.drawImage(one, ox, oy);
      g.restore();
      if (over) {
        stained ??= make(canvas.width, canvas.height);
        const s = stained.getContext("2d")!;
        s.save();
        s.beginPath();
        s.rect(x0 - pad, y0 - pad, size * at.w + 2 * pad, size * at.h + pad);
        s.clip();
        s.drawImage(over, ox, oy);
        s.restore();
      }
      const parts = new Map<string, CellPart>();
      const partOf = (c: number, r: number) => {
        const k = `${c},${r}`;
        let part = parts.get(k);
        if (!part) {
          part = { marks: [], x: ox + pad, y: oy + pad, cw, lh, colour, bottom: r === row + size - 1 };
          parts.set(k, part);
          const list = cells.get(k) ?? [];
          list.push(part);
          cells.set(k, list);
        }
        return part;
      };
      for (const m of mo.marks) partOf(col + Math.floor(m.col / ACROSS), row + Math.floor(m.row / DOWN)).marks.push(m);
      for (let i = 0; i < size; i++) partOf(col + i, row + size - 1); // the bottom row carries the underline
    }
    drawn = true;
  }
  return drawn ? { image: canvas, cells, stains: stained } : null;
}

/** Draw a cell's `parts` of the figures in `ink` (null: each figure's colour) clipped to its `box`; `underline` (the
 * cell's flag on): a glyph's underline, `thick` pixels at `y`, on a bottom-row part's cell. */
export function paintFigureCell(
  g: CanvasRenderingContext2D,
  parts: CellPart[],
  ink: string | null,
  box: [number, number, number, number],
  underline: { y: number; thick: number } | null,
): void {
  const [x0, y0, x1, y1] = box;
  g.save();
  g.beginPath();
  g.rect(x0, y0, x1 - x0, y1 - y0);
  g.clip();
  for (const p of parts) {
    if (!p.marks.length) continue;
    // the cell's characters on its own (rounded) edges, not the footprint's fractional grid: at some zooms the two
    // differ by a pixel, and the clip would leave a seam (the rim under it) along the cell's border
    const [c0, r0] = [Math.floor(p.marks[0].col / ACROSS), Math.floor(p.marks[0].row / DOWN)];
    const [cw, lh] = [(x1 - x0) / ACROSS, (y1 - y0) / DOWN];
    drawMarks(g, p.marks, x0 - c0 * ACROSS * cw, y0 - r0 * DOWN * lh, cw, lh, ink ?? p.colour, 0);
  }
  const bottom = parts.find((p) => p.bottom);
  if (underline && bottom) {
    g.fillStyle = ink ?? bottom.colour;
    g.fillRect(x0, underline.y, x1 - x0, underline.thick);
  }
  g.restore();
}

/** The cells of `figures`' footprints ("col,row") whose footprint holds one of `starts` (a path starting under them). */
export function startCells(figures: FigureEntry[], starts: Set<string>): Set<string> {
  const out = new Set<string>();
  for (const [col, row, size] of figures) {
    const cells: string[] = [];
    for (let j = 0; j < size; j++) for (let i = 0; i < size; i++) cells.push(`${col + i},${row + j}`);
    if (cells.some((c) => starts.has(c))) cells.forEach((c) => out.add(c));
  }
  return out;
}
