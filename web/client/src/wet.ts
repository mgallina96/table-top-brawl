// Shallow wet floors (wet-surfaces): the node's `wet` cells (a puddle, meltwater, an oil spill) drawn as one still,
// see-through film per liquid over the floor the server draws under them, in the marks' mosaic. The puddle's shape is
// a field, not cells (the prototype's field.ts, openspec/changes/wet-surfaces/prototype/): each liquid's cells'
// occupancy interpolated between the cell centres with the quintic fade, roughened by a noise seeded by the liquid
// and the map's own cells (the node's less `shift`), its edge where it crosses 0.5. Two wet cells side by side make
// one puddle, a lone one a round drop, and the same cells have the same edge in every window and on every load.
// The film is rastered once (WetSurface: its samples, its characters) and never moves: no clock, no loop. The marks
// meet it in ground.ts (a stain is cut along the film's soft edge and its part on the puddle treated: bloom, bead).
import type { Box, MakeCanvas } from "./ground";
import { RX, RY, mosaicOfImage, type Inked } from "./mosaic";

export type WetKind = "water" | "oil";
/** A node's `wet` field: the cells of each liquid in its own cells, the colours their film is inked from, and the
 * node's cells' shift from the map's (node = map + shift). */
export interface WetField {
  water?: [number, number][];
  oil?: [number, number][];
  fg?: Partial<Record<WetKind, string>>;
  shift?: [number, number];
  light?: boolean;
}

export const WET_KINDS: WetKind[] = ["water", "oil"];
export const FILM = 0.32; // the film's characters composited at this over the floor and the stains
export const SX = RX / 2; // the film's samples across a cell (the mosaic's half samples: 32) ...
export const SY = RY / 2; // ... and down it (32)
export const SEEDS: Record<WetKind, number> = { water: 11, oil: 29 }; // the ragged edge's noise, per liquid
export const RAGGED = 0.55; // the edge's noise: (fbm - 0.5) times this added to the occupancy
export const EDGE: [number, number] = [0.46, 0.54]; // the soft mask: the field from the first (0) to the second (1)
const FG: Record<WetKind, string> = { water: "#5a8ab0", oil: "#c09040" }; // when the node names none
// the thin-film colours oil shows in still bands: magenta, gold, green, blue, round again
const THIN = ["#b0408a", "#c8a030", "#40a060", "#3060b8"];
const NEAR = 2; // a liquid's field is worked out within this many cells of one of its cells (else dry)

type RGB = [number, number, number];
const rgbOf = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB;
const mix = (x: RGB, y: RGB, k: number): RGB => x.map((v, i) => v + (y[i] - v) * k) as RGB;
const BLACK: RGB = [0, 0, 0];

// ------------------------------------------------------------------------------------------------------ noise

/** A stable hash of a lattice point and a seed, 0..1. */
export function hash(ix: number, iy: number, seed: number): number {
  let h = Math.imul(ix, 374761393) ^ Math.imul(iy, 668265263) ^ Math.imul(seed, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
/** The quintic fade (smootherstep) of `t` in 0..1. */
export const fade = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);
/** Value noise at (x, y), 0..1. */
export function vnoise(x: number, y: number, seed: number): number {
  const [ix, iy] = [Math.floor(x), Math.floor(y)];
  const [fx, fy] = [fade(x - ix), fade(y - iy)];
  const a = hash(ix, iy, seed);
  const b = hash(ix + 1, iy, seed);
  const c = hash(ix, iy + 1, seed);
  const d = hash(ix + 1, iy + 1, seed);
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}
/** Fractal value noise of `oct` octaves, 0..1. */
export function fbm(x: number, y: number, seed: number, oct = 3): number {
  let [s, amp, f, n] = [0, 0.5, 1, 0];
  for (let i = 0; i < oct; i++) {
    s += vnoise(x * f, y * f, seed + i * 17) * amp;
    n += amp;
    amp *= 0.5;
    f *= 2.03;
  }
  return s / n;
}
/** Smoothstep from `a` to `b`. */
export const sstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// ------------------------------------------------------------------------------------------------------ the surface

/** A point of the film: its liquid (null: dry), its soft mask 0..1 and the field there (0.5 on the edge). */
export interface WetPoint {
  kind: WetKind | null;
  m: number;
  f: number;
}

/** The node's wet cells as a field and its film: the samples over the cells' box (one cell round them), worked out
 * once, and their characters, made once. `key` names it: the cells, the shift, the colours and the raised cells. */
export class WetSurface {
  readonly key: string;
  readonly box: Box | null = null; // node cells: the wet cells' box grown by one (null: no wet cell)
  readonly W: number = 0; // its samples (SX x SY a cell)
  readonly H: number = 0;
  readonly kind: Uint8Array; // 0 dry, 1 water, 2 oil
  readonly m: Float32Array; // the soft mask
  readonly f: Float32Array; // the field
  readonly fg: Record<WetKind, string>;
  readonly shift: [number, number];
  readonly light: boolean; // a light tileset's: the stains' inks on the film are its (ground.ts DILUTE)
  private occ = new Map<string, WetKind>();
  private grid: { x0: number; y0: number; w: number; codes: Uint8Array } | null = null; // the occupancy, fast
  private near: Record<WetKind, Set<string>> = { water: new Set(), oil: new Set() };
  private raised: Set<string>;
  private inked: Inked[] | null = null;
  private masks = new Map<string, HTMLCanvasElement | null>();
  /** How many times its film's characters were made (for the tests: once). */
  rasters = 0;

  constructor(wet: WetField | null | undefined, raised: [number, number][] = []) {
    this.fg = { water: wet?.fg?.water ?? FG.water, oil: wet?.fg?.oil ?? FG.oil };
    this.shift = [wet?.shift?.[0] ?? 0, wet?.shift?.[1] ?? 0];
    const cells: [number, number][] = [];
    for (const k of WET_KINDS)
      for (const [c, r] of wet?.[k] ?? []) {
        this.occ.set(`${c},${r}`, k);
        cells.push([c, r]);
        for (let dy = -NEAR; dy <= NEAR; dy++) for (let dx = -NEAR; dx <= NEAR; dx++) this.near[k].add(`${c + dx},${r + dy}`);
      }
    this.raised = new Set(raised.map(([c, r]) => `${c},${r}`));
    this.light = !!wet?.light;
    this.key = WetSurface.keyFor(wet, raised);
    this.kind = new Uint8Array(0);
    this.m = new Float32Array(0);
    this.f = new Float32Array(0);
    if (!cells.length) return;
    const box: Box = [
      Math.min(...cells.map((c) => c[0])) - 1,
      Math.min(...cells.map((c) => c[1])) - 1,
      Math.max(...cells.map((c) => c[0])) + 1,
      Math.max(...cells.map((c) => c[1])) + 1,
    ];
    const [W, H] = [(box[2] - box[0] + 1) * SX, (box[3] - box[1] + 1) * SY];
    this.box = box;
    this.W = W;
    this.H = H;
    this.kind = new Uint8Array(W * H);
    this.m = new Float32Array(W * H);
    this.f = new Float32Array(W * H);
    const [gw, gh] = [box[2] - box[0] + 3, box[3] - box[1] + 3]; // the occupancy, one cell round the box
    this.grid = { x0: box[0] - 1, y0: box[1] - 1, w: gw, codes: new Uint8Array(gw * gh) };
    for (const [cell, k] of this.occ) {
      const [c, r] = cell.split(",").map(Number);
      this.grid.codes[(r - this.grid.y0) * gw + (c - this.grid.x0)] = k === "water" ? 1 : 2;
    }
    // cell by cell: a raised cell is dry, and only the liquids near the cell are worked out
    for (let cy = box[1]; cy <= box[3]; cy++)
      for (let cx = box[0]; cx <= box[2]; cx++) {
        const cell = `${cx},${cy}`;
        const kinds = this.raised.has(cell) ? [] : WET_KINDS.filter((k) => this.near[k].has(cell));
        if (!kinds.length) continue;
        for (let sy = 0; sy < SY; sy++)
          for (let sx = 0; sx < SX; sx++) {
            const [x, y] = [cx + (sx + 0.5) / SX, cy + (sy + 0.5) / SY];
            let [best, f] = [0, -Infinity];
            for (const k of kinds) {
              const v = this.field(k, x, y);
              if (v > f) [best, f] = [k === "water" ? 1 : 2, v];
            }
            const m = sstep(EDGE[0], EDGE[1], f);
            if (m <= 0) continue;
            const i = ((cy - box[1]) * SY + sy) * W + (cx - box[0]) * SX + sx;
            this.kind[i] = best;
            this.m[i] = m;
            this.f[i] = f;
          }
      }
  }

  /** The key of the surface `wet` and `raised` make: its cells, colours, shift and tone, and the raised cells near
   * its cells (a wall the film stops at). The same key, the same surface: nothing is worked out again. */
  static keyFor(wet: WetField | null | undefined, raised: [number, number][] = []): string {
    const cells = [...(wet?.water ?? []), ...(wet?.oil ?? [])];
    if (!cells.length) return "[]";
    const near = raised.filter(([c, r]) => cells.some(([x, y]) => Math.abs(x - c) <= NEAR && Math.abs(y - r) <= NEAR));
    return JSON.stringify([wet?.water ?? [], wet?.oil ?? [], wet?.fg ?? {}, wet?.shift ?? [0, 0], !!wet?.light, near]);
  }

  /** Whether the node has any wet cell. */
  get any(): boolean {
    return this.box !== null;
  }

  /** How wet point (x, y) (node cells) is for `kind`: 0.5 on the puddle's edge, 1 deep inside it. */
  field(kind: WetKind, x: number, y: number): number {
    const [u, v] = [x - 0.5, y - 0.5];
    const [i, j] = [Math.floor(u), Math.floor(v)];
    const [fx, fy] = [fade(u - i), fade(v - j)];
    const code = kind === "water" ? 1 : 2;
    const g = this.grid;
    const occ = (c: number, r: number) => {
      if (!g) return this.occ.get(`${c},${r}`) === kind ? 1 : 0;
      const [gx, gy] = [c - g.x0, r - g.y0];
      return gx >= 0 && gy >= 0 && gx < g.w && g.codes[gy * g.w + gx] === code ? 1 : 0; // off the grid: dry
    };
    const a = occ(i, j);
    const b = occ(i + 1, j);
    const c = occ(i, j + 1);
    const d = occ(i + 1, j + 1);
    const f = a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
    // the noise by the map's own cells: the same puddle has the same edge in every window
    return f + (fbm((x - this.shift[0]) * 1.3, (y - this.shift[1]) * 1.3, SEEDS[kind]) - 0.5) * RAGGED;
  }

  /** The point (x, y)'s wetness (node cells), worked out: the stronger liquid there, its soft mask and field. Dry on
   * a raised cell (a wall, a shelf) and far from any wet cell. */
  point(x: number, y: number): WetPoint {
    const cell = `${Math.floor(x)},${Math.floor(y)}`;
    if (this.raised.has(cell)) return { kind: null, m: 0, f: 0 };
    let best: WetPoint = { kind: null, m: 0, f: -Infinity };
    for (const k of WET_KINDS) {
      if (!this.near[k].has(cell)) continue;
      const f = this.field(k, x, y);
      if (f > best.f) best = { kind: k, m: 0, f };
    }
    if (!best.kind) return { kind: null, m: 0, f: 0 };
    const m = sstep(EDGE[0], EDGE[1], best.f);
    return m > 0 ? { ...best, m } : { kind: null, m: 0, f: best.f };
  }

  /** The point (x, y)'s wetness (node cells) from the samples (dry off the box). */
  at(x: number, y: number): WetPoint {
    if (!this.box) return { kind: null, m: 0, f: 0 };
    const sx = Math.floor((x - this.box[0]) * SX);
    const sy = Math.floor((y - this.box[1]) * SY);
    if (sx < 0 || sy < 0 || sx >= this.W || sy >= this.H) return { kind: null, m: 0, f: 0 };
    const i = sy * this.W + sx;
    const k = this.kind[i];
    return { kind: k === 1 ? "water" : k === 2 ? "oil" : null, m: this.m[i], f: this.f[i] };
  }

  /** Whether `box` (node cells) holds a sample of the film (of `kind`; any when omitted). */
  reaches(box: Box, kind?: WetKind): boolean {
    if (!this.box) return false;
    const b = this.box;
    if (box[2] < b[0] || box[0] > b[2] || box[3] < b[1] || box[1] > b[3]) return false;
    for (const [cell, k] of this.occ) {
      if (kind && k !== kind) continue;
      const [c, r] = cell.split(",").map(Number);
      if (c >= box[0] - 1 && c <= box[2] + 1 && r >= box[1] - 1 && r <= box[3] + 1) return true; // the edge spills a third of a cell
    }
    return false;
  }

  /** The part of a cluster's cache key the film makes in `box` (node cells): "" where the film doesn't reach, else
   * the box's corner in the map's cells and the wet cells round it, relative (a pan keeps the key). */
  keyOf(box: Box): string {
    if (!this.reaches(box)) return "";
    const near: string[] = [];
    for (const [cell, k] of this.occ) {
      const [c, r] = cell.split(",").map(Number);
      if (c >= box[0] - NEAR && c <= box[2] + NEAR && r >= box[1] - NEAR && r <= box[3] + NEAR) near.push(`${c - box[0]},${r - box[1]}${k[0]}`);
    }
    for (const cell of this.raised) {
      const [c, r] = cell.split(",").map(Number);
      if (c >= box[0] && c <= box[2] && r >= box[1] && r <= box[3]) near.push(`${c - box[0]},${r - box[1]}#`);
    }
    return `|wet:${box[0] - this.shift[0]},${box[1] - this.shift[1]}:${near.sort().join(";")}`;
  }

  /** The film's soft mask over `box` (node cells) at SX x SY a cell, as an image's alpha (any liquid), or null where
   * the film doesn't reach. Made once a box. */
  maskOf(box: Box, make: MakeCanvas): HTMLCanvasElement | null {
    const key = box.join(",");
    if (this.masks.has(key)) return this.masks.get(key)!;
    let out: HTMLCanvasElement | null = null;
    if (this.reaches(box)) {
      const [W, H] = [(box[2] - box[0] + 1) * SX, (box[3] - box[1] + 1) * SY];
      out = make(W, H);
      const g = out.getContext("2d")!;
      const img = g.createImageData(W, H);
      let any = false;
      for (let y = 0; y < H; y++)
        for (let x = 0; x < W; x++) {
          const m = this.at(box[0] + (x + 0.5) / SX, box[1] + (y + 0.5) / SY).m;
          if (m <= 0) continue;
          img.data[(y * W + x) * 4 + 3] = Math.round(m * 255);
          any = true;
        }
      if (any) g.putImageData(img, 0, 0);
      else out = null;
    }
    if (this.masks.size > 256) this.masks.clear();
    this.masks.set(key, out);
    return out;
  }

  /** The film's characters over `box` (from its corner), made once: water inked from its tile's `fg` (the wet rim
   * darker), oil a dark amber from its with still bands of the thin-film colours; alpha deeper inside, a wet rim at
   * the edge. */
  film(): Inked[] {
    if (this.inked) return this.inked;
    this.rasters++;
    const { W, H, box } = this;
    if (!box) return (this.inked = []);
    const rgba = new Uint8ClampedArray(W * H * 4);
    const water = rgbOf(this.fg.water);
    const [we, wd] = [mix(water, BLACK, 0.4), water];
    const [oe, od] = [rgbOf(this.fg.oil), mix(rgbOf(this.fg.oil), BLACK, 0.6)];
    for (let y = 0; y < H; y++)
      for (let x = 0; x < W; x++) {
        const i = y * W + x;
        const k = this.kind[i];
        if (!k) continue;
        const [m, f] = [this.m[i], this.f[i]];
        const depth = sstep(0.5, 0.95, f);
        const rim = 1 - sstep(0.5, 0.6, f);
        let a: number;
        let c: RGB;
        if (k === 1) {
          a = m * (0.6 + 0.4 * depth) + 0.35 * rim * m;
          c = mix(we, wd, depth);
        } else {
          a = m * (0.5 + 0.4 * depth) + 0.3 * rim * m;
          const [cx, cy] = [box[0] + (x + 0.5) / SX - this.shift[0], box[1] + (y + 0.5) / SY - this.shift[1]];
          c = mix(mix(oe, od, depth), thinFilm(fbm(cx * 0.32, cy * 0.32, 53, 2) * 1.6 + depth * 0.25), 0.3 * depth);
        }
        rgba[i * 4] = c[0];
        rgba[i * 4 + 1] = c[1];
        rgba[i * 4 + 2] = c[2];
        rgba[i * 4 + 3] = Math.min(1, a) * 255;
      }
    return (this.inked = mosaicOfImage({ width: W, height: H, data: rgba }, 1, true));
  }
}

/** A thin film's colour at phase `p` (oil on a floor): magenta, gold, green, blue, round again. */
export function thinFilm(p: number): RGB {
  const stops = THIN.map(rgbOf);
  const t = (((p % 1) + 1) % 1) * stops.length;
  const i = Math.floor(t);
  return mix(stops[i], stops[(i + 1) % stops.length], t - i);
}
