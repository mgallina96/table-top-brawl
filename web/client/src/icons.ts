// The fighters drawn as their icon (creature-icons): a map node's `figures`, each its icon's shapes (`icons`, data
// the server read from a restricted SVG: never markup) scaled from 100 units to 94% of the footprint's box, centred,
// and turned by the lying angle of its key like a lying label (fitted inside the footprint as drawLabel() fits a
// label in its cell). Per figure: a rim (the `body` shapes filled and stroked black, twice the move paths' rim wide in
// device pixels, laid at 60% as one layer so overlaps don't darken twice), then the shapes in the file's order: `body`
// in the figure's colour, `shade` at 30% black, `line` strokes at 35% black, `cut` in the floor's dark. Bodies (figures whose key isn't
// living) go on one image, drawn under the cells' glyphs; the living on another, over them (MapCanvas.drawCell()).

import type { MakeCanvas, Place } from "./ground";
import { LINE_W, OUTLINE_W } from "./paths";

/** One shape on the wire: its class, its tag and its attributes (`d` path data, the rest numbers). */
export type ShapeClass = "body" | "shade" | "line" | "cut";
export type IconShape = [ShapeClass, "path" | "circle" | "ellipse" | "rect", Record<string, number | string>];
/** A figure on the wire: its footprint's top-left in the node's cells, its cells per side, its key, its icon, its
 * colour. */
export type FigureEntry = [number, number, number, string, string, string];

export const VIEW = 100; // an icon's view box: 0 0 100 100
export const BOX = 0.94; // the share of the footprint's box the view box takes, centred
export const RIM = (OUTLINE_W - LINE_W) / 2; // the paths' outline rim round a line, in cells (paths.ts)
export const RIM_ALPHA = 0.6;
export const SHADE = "rgba(0, 0, 0, 0.3)";
export const LINE = "rgba(0, 0, 0, 0.35)";
export const LINE_UNITS = 1.2; // a `line` stroke's width in view box units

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

/** Where a figure's view box goes: the footprint's box centre, the units' scale and the fit of the turned box. */
export function figureBox(at: Place, fig: FigureEntry, tilt: number): { cx: number; cy: number; scale: number } {
  const [col, row, size] = fig;
  const [w, h] = [size * at.w, size * at.h];
  const [c, s] = [Math.abs(Math.cos(tilt)), Math.abs(Math.sin(tilt))];
  const fit = tilt ? Math.min(1, w / (w * c + h * s), h / (w * s + h * c)) : 1; // drawLabel()'s
  return { cx: at.ox + col * at.w + w / 2, cy: at.oy + row * at.h + h / 2, scale: ((Math.min(w, h) * BOX) / VIEW) * fit };
}

/**
 * Draw `figures` on `canvas` (cleared first) at `at`, each with its `icons` shapes, turned by `tilts` (key to radians,
 * clockwise), its cuts in `cut`; `scratch` makes the rim's layer. Returns whether anything was drawn.
 */
export function drawFigures(
  canvas: HTMLCanvasElement,
  at: Place,
  figures: FigureEntry[],
  icons: Record<string, IconShape[]>,
  tilts: Map<string, number>,
  cut: string,
  make: MakeCanvas,
): boolean {
  const g = canvas.getContext("2d")!;
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, canvas.width, canvas.height);
  if (!at.w || !at.h) return false;
  let drawn = false;
  let scratch: HTMLCanvasElement | null = null;
  const rim = 2 * RIM * Math.min(at.w, at.h); // device pixels
  for (const fig of figures) {
    const shapes = icons[fig[4]];
    if (!shapes?.length) continue;
    const tilt = tilts.get(fig[3]) ?? 0;
    const { cx, cy, scale } = figureBox(at, fig, tilt);
    const place = (ctx: CanvasRenderingContext2D) => {
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.translate(cx, cy);
      ctx.rotate(tilt);
      ctx.scale(scale, scale);
      ctx.translate(-VIEW / 2, -VIEW / 2);
    };
    const parts = shapes.map((s) => [s[0], shapePath(s)] as const).filter((p): p is [ShapeClass, Path2D] => p[1] !== null);
    const bodies = parts.filter(([cls]) => cls === "body").map(([, p]) => p);
    // the rim: one layer, so where two body shapes overlap it isn't darker
    if (!scratch || scratch.width !== canvas.width || scratch.height !== canvas.height) scratch = make(canvas.width, canvas.height);
    const r = scratch.getContext("2d")!;
    r.setTransform(1, 0, 0, 1, 0, 0);
    r.clearRect(0, 0, scratch.width, scratch.height);
    place(r);
    r.fillStyle = "#000";
    r.strokeStyle = "#000";
    r.lineJoin = "round";
    r.lineWidth = rim / scale;
    for (const p of bodies) {
      r.fill(p);
      r.stroke(p);
    }
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = RIM_ALPHA;
    g.drawImage(scratch, 0, 0);
    g.globalAlpha = 1;
    place(g);
    for (const [cls, p] of parts) {
      // in the file's order (a cyclops's pupil is a body shape over its eye's cut)
      if (cls === "body") {
        g.fillStyle = fig[5];
        g.fill(p);
      } else if (cls === "shade") {
        g.fillStyle = SHADE;
        g.fill(p);
      } else if (cls === "line") {
        g.strokeStyle = LINE;
        g.lineWidth = LINE_UNITS;
        g.lineCap = "round";
        g.lineJoin = "round";
        g.stroke(p);
      } else if (cls === "cut") {
        g.fillStyle = cut;
        g.fill(p);
      }
    }
    g.setTransform(1, 0, 0, 1, 0, 0);
    drawn = true;
  }
  return drawn;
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
