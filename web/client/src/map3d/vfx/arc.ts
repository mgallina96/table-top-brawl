// The pieces of the 3D view's effects (map-3d-vfx), with no three.js: the pool every effect writes its pieces into at
// a display frame, the arc a flying piece follows, the mosaic's grain. The pool is made once: preallocated
// Float32Arrays, one a kind of piece (the meshes draw.ts hands them to), a count each, reset every frame, and a cap
// on them all together (MAX_VFX, in the order they are written: the effects' plans' order).
import { GRAIN } from "../../bursts";

export { GRAIN };
export const MAX_VFX = 8192; // the most pieces at once, every kind together
export const ARC = 0.35; // a flight's rise: this times its distance across the floor, at its middle
export const LAUNCH = 0.8; // blood leaves the struck at this height (a medium card is 1.45 tall)

// the kinds of piece: each is drawn by a mesh of its own (draw.ts)
export const TONGUE = 0; // a flame's tongue: standing, turned to the camera about the vertical, additive
export const GLOW = 1; // a burning cell's glow: lying on the floor, additive
export const CUBE = 2; // a cube (or a flat blot, of no height), lit
export const SPECK = 3; // a square turned to the camera, lit
export const TRAIL = 4; // a square turned to the camera, additive (a shot's trail)
export const KINDS = 5;
export const KIND_NAMES = ["tongues", "glows", "cubes", "specks", "trail"];

/** A piece's floats: its place (x, y up, z; cells), its size (sx, sy, sz), its colour (r, g, b, a; 0 to 1) and two
 * of its kind's own (a cube's turn and its axis; a tongue's lean's direction and angle). */
export const FLOATS = 12;

/** The pieces drawn at one display frame, by kind, in buffers made once. */
export class Pieces {
  readonly data: Float32Array[] = Array.from({ length: KINDS }, () => new Float32Array(MAX_VFX * FLOATS));
  readonly counts = new Int32Array(KINDS);
  total = 0; // every kind's together: at most MAX_VFX
  asked = 0; // how many were pushed, the refused too
  room = MAX_VFX; // the most it takes: what the other levels leave of MAX_VFX (map-3d-levels)

  /** Empty again (a new frame). */
  reset(): void {
    this.counts.fill(0);
    this.total = 0;
    this.asked = 0;
  }

  /** One piece of `kind`; false (and nothing written) past `room`. */
  push(kind: number, x: number, y: number, z: number, sx: number, sy: number, sz: number, r: number, g: number, b: number, a: number, s0 = 0, s1 = 0): boolean {
    this.asked++;
    if (this.total >= this.room) return false;
    const d = this.data[kind];
    let i = this.counts[kind] * FLOATS;
    d[i++] = x;
    d[i++] = y;
    d[i++] = z;
    d[i++] = sx;
    d[i++] = sy;
    d[i++] = sz;
    d[i++] = r;
    d[i++] = g;
    d[i++] = b;
    d[i++] = a;
    d[i++] = s0;
    d[i] = s1;
    this.counts[kind]++;
    this.total++;
    return true;
  }

  /** Piece `i` of `kind` as a plain array (the tests'). */
  get(kind: number, i: number): number[] {
    return Array.from(this.data[kind].subarray(i * FLOATS, (i + 1) * FLOATS));
  }

  /** Every piece of `kind` (the tests'). */
  all(kind: number): number[][] {
    return Array.from({ length: this.counts[kind] }, (_, i) => this.get(kind, i));
  }
}

/** A flight's height `k` of the way (0 to 1) from `h0` up, `d` cells across the floor, ending at `h1`: a parabola
 * (constant gravity) that peaks ARC x `d` over the straight line. */
export function arcHeight(h0: number, d: number, k: number, h1 = 0): number {
  return h0 * (1 - k) + h1 * k + ARC * d * 4 * k * (1 - k);
}

/** A flat size (cells) in whole grains (a sixteenth of a cell), rounded up, at least one. */
export function grains(size: number): number {
  return Math.max(1, Math.ceil(size * GRAIN - 1e-6)) / GRAIN;
}

const parsed = new Map<string, [number, number, number, number]>();

/** A CSS colour the flat layers draw in (`#rrggbb`, `rgb(...)`, `rgba(...)`, or bare `r,g,b`) as 0-to-1 channels. */
export function rgbaOf(css: string): [number, number, number, number] {
  const had = parsed.get(css);
  if (had) return had;
  let out: [number, number, number, number];
  if (css.startsWith("#")) out = [1, 3, 5].map((i) => parseInt(css.slice(i, i + 2), 16) / 255).concat(1) as [number, number, number, number];
  else {
    const v = (css.match(/[\d.]+/g) ?? []).map(Number);
    out = [(v[0] ?? 0) / 255, (v[1] ?? 0) / 255, (v[2] ?? 0) / 255, v[3] ?? 1];
  }
  if (parsed.size > 4096) parsed.clear();
  parsed.set(css, out);
  return out;
}
