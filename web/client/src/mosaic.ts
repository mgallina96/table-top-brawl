// A colour image as a mosaic of terminal characters (mosaic-effects): the ground marks and the flames drawn as the
// creature figures are (icons.ts), 8 characters across a cell and 4 lines down it, each 8 x 16 raster samples. The
// figures' markOf() reads a white silhouette (coverage over a half is on), which turns a soft stain into solid blocks;
// here the alpha is the shade instead: a character whose four quadrants all hold ink is a shade block of their mean,
// one with a clean edge a quadrant block, anything ragged, thin or faint braille dots. Each character's ink is the
// alpha-weighted mean colour of its samples. The picker is the prototype's pick() and mosaicOfImage()
// (openspec/changes/mosaic-effects/prototype/main.ts), the setting the user chose.
import type { CellRect } from "./ground";
import { ACROSS, DOWN, SH, SW, drawMarks, type Mark } from "./icons";

export const RX = ACROSS * SW; // raster samples across a cell (64)
export const RY = DOWN * SH; // and down it (64)
export const FAINT = 0.07; // a quadrant under this holds no ink: every quadrant under it, nothing
export const SOLID = 0.5; // every quadrant over this: a full block at its shade
export const CLEAN = 0.62; // every quadrant over this or under FAINT: a quadrant block of those over
export const DOT = 0.2; // a braille dot where its box's mean alpha is over this
const EMPTY = 0.02; // the sparse scan's "some ink here"

/** The shade block a mean alpha draws (its alpha): █ over 0.8, ▓ over 0.55, ▒ over 0.3, else ░. */
export function level(a: number): number {
  return a > 0.8 ? 1 : a > 0.55 ? 0.75 : a > 0.3 ? 0.5 : 0.25;
}

/** A character of a colour image's mosaic: its mark (tone 1) and its ink (#rrggbb). */
export interface Inked extends Mark {
  ink: string;
}

/** An RGBA image, as getImageData() gives it (unpremultiplied). */
export interface Image {
  width: number;
  height: number;
  data: ArrayLike<number>;
}

const hex2 = (v: number) =>
  Math.round(Math.max(0, Math.min(255, v)))
    .toString(16)
    .padStart(2, "0");

/** Character (`col`, `row`)'s mark from the alpha `S` (`W` samples a line); null: nothing. */
function pick(S: Float32Array, W: number, col: number, row: number): Mark | null {
  const box = (x0: number, y0: number, w: number, h: number) => {
    let s = 0;
    for (let y = 0; y < h; y++) {
      const k = (row * SH + y0 + y) * W + col * SW + x0;
      for (let x = 0; x < w; x++) s += S[k + x];
    }
    return s / (w * h);
  };
  const q = [0, 1, 2, 3].map((k) => box((k % 2) * (SW / 2), (k >> 1) * (SH / 2), SW / 2, SH / 2));
  if (Math.max(...q) < FAINT) return null;
  if (q.every((v) => v > SOLID)) return { col, row, quads: [true, true, true, true], level: level((q[0] + q[1] + q[2] + q[3]) / 4), tone: 1 };
  if (q.every((v) => v > CLEAN || v < FAINT) && q.some((v) => v > CLEAN)) {
    const on = q.map((v) => v > CLEAN);
    const over = q.filter((_, i) => on[i]);
    return { col, row, quads: on, level: level(over.reduce((a, b) => a + b) / over.length), tone: 1 };
  }
  const dots: boolean[] = [];
  let [sum, n] = [0, 0];
  for (let j = 0; j < 4; j++)
    for (let i = 0; i < 2; i++) {
      const a = box(i * (SW / 2), j * (SH / 4), SW / 2, SH / 4);
      dots.push(a > DOT);
      if (a > DOT) [sum, n] = [sum + a, n + 1];
    }
  return n ? { col, row, dots, level: level(sum / n), tone: 1 } : null;
}

/**
 * The mosaic of `img` (a whole number of characters, SW x SH samples each), its alpha scaled by `scale`: each
 * character's mark and ink, the empty characters skipped by a sparse scan before any sum.
 */
export function mosaicOfImage(img: Image, scale = 1): Inked[] {
  const { width: W, height: H, data: d } = img;
  const S = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) S[i] = (d[i * 4 + 3] / 255) * scale;
  const out: Inked[] = [];
  const [cols, lines] = [Math.floor(W / SW), Math.floor(H / SH)];
  for (let row = 0; row < lines; row++)
    for (let col = 0; col < cols; col++) {
      let any = false;
      for (let y = 0; y < SH && !any; y += 2)
        for (let x = 0; x < SW; x += 2)
          if (S[(row * SH + y) * W + col * SW + x] > EMPTY) {
            any = true;
            break;
          }
      if (!any) continue;
      const m = pick(S, W, col, row);
      if (!m) continue;
      let [rr, gg, bb, ww] = [0, 0, 0, 0];
      for (let y = 0; y < SH; y++)
        for (let x = 0; x < SW; x++) {
          const k = ((row * SH + y) * W + col * SW + x) * 4;
          const a = d[k + 3];
          rr += d[k] * a;
          gg += d[k + 1] * a;
          bb += d[k + 2] * a;
          ww += a;
        }
      if (ww) out.push({ ...m, ink: `#${hex2(rr / ww)}${hex2(gg / ww)}${hex2(bb / ww)}` });
    }
  return out;
}

/**
 * Draw `marks` (characters of a raster whose top-left is cell `c0`, `r0`) on `g`, each on its cell's own rounded
 * edges (`rect`), as paintFigureCell() does: a block at its shade's alpha (drawMarks() sets it), braille dots at
 * `alpha` times their shade's.
 */
export function drawInked(g: CanvasRenderingContext2D, marks: Inked[], c0: number, r0: number, rect: CellRect, alpha: number): void {
  for (const m of marks) {
    const [lc, lr] = [Math.floor(m.col / ACROSS), Math.floor(m.row / DOWN)];
    const [x0, y0, x1, y1] = rect(c0 + lc, r0 + lr);
    const [cw, lh] = [(x1 - x0) / ACROSS, (y1 - y0) / DOWN];
    g.globalAlpha = alpha * (m.dots ? m.level : 1);
    drawMarks(g, [m], x0 - lc * ACROSS * cw, y0 - lr * DOWN * lh, cw, lh, m.ink, 0);
  }
  g.globalAlpha = 1;
}
