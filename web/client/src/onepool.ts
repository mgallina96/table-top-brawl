// The 3D view's blood (web-map-3d, "One pool of blood"): the ground's marks, what the torn bodies bled and the walls' stains
// drawn as one stain on square pixels, POOL_PX a cell, rather than each in characters of its own (mosaic.ts, the flat map's).
// All the blood goes into one raster; its thickness, worked out from how much blood lies round a pixel, picks one of a few flat
// tones of its own ink: a thin film the floor shows through at the edge, then the blood, then the deep of it. So new blood
// joins the old. What the dragged bodies laid and what they wiped (map3d/smears.ts) is read beside them, in the same tones. Soot, etches, glass, bone and ash are no liquid: they keep their shapes, on the same pixels.
import type { Box, CellRect, MakeCanvas } from "./ground";
import type { LevelSmears, Smeared } from "./map3d/smears";
export type { Smeared };

export const POOL_PX = 16; // pixels a cell: the effects' grain (vfx: GRAIN), so a drop lands on pixels of its size
const FULL = 0.65; // the marks' usual opacity (a tileset's style): at it the tones are as opaque as TONES says
const MARGIN = 1; // cells round a changed box that its blood's thickness reaches, and that are worked out again with it
type G = CanvasRenderingContext2D;
type RGB = [number, number, number];

/** One thing to draw: `draw` its shape in cell units; `flesh`, only the pieces of flesh in it. */
export interface Blot {
  kind: "blood" | "solid" | "grit"; // grit lies on under a puddle's water as it is
  draw(g: G): void;
  flesh?(g: G): void;
}

/** What a body that lost parts bled (map3d/bleeding.ts): a picture of `side` x `side` of the fall's units, `unit` cells each,
 * its middle at (x, z), 0 where it is clean; what of it is inked (`box`: from, to), how far on it is, its ink. */
export interface Bled {
  key: string;
  floor: Uint8Array;
  side: number;
  box: readonly number[];
  painted: number;
  x: number;
  z: number;
  unit: number;
  ink: RGB;
  death?: string; // the fall it bled from: another one of the same body is other blood
  ages?: boolean; // it is blood, which darkens by the rounds: what a dragged body takes of it does (map3d/smears.ts)
}

/** The rasters blots are drawn into: the blood, the flesh on it, what is no liquid, over both, and the grit on top. */
export class Rasters {
  readonly blood: G;
  readonly flesh: G;
  readonly solid: G;
  readonly grit: G;
  fleshy = false;
  solids = false;
  gritty = false;

  constructor(
    readonly w: number,
    readonly h: number,
    make: MakeCanvas,
  ) {
    [this.blood, this.flesh, this.solid, this.grit] = [0, 1, 2, 3].map(() => make(w, h).getContext("2d", { willReadFrequently: true }) as G);
  }

  /** The cells drawn from here on: the way from cell units to pixels. */
  place(a: number, d: number, e: number, f: number): this {
    for (const g of [this.blood, this.flesh, this.solid, this.grit]) g.setTransform(a, 0, 0, d, e, f);
    return this;
  }

  /** `from`'s part at (x, y) laid here first. */
  lay(from: Rasters, x: number, y: number): this {
    for (const k of ["blood", "flesh", "solid", "grit"] as const) this[k].drawImage(from[k].canvas, -x, -y);
    [this.fleshy, this.solids, this.gritty] = [from.fleshy, from.solids, from.gritty];
    return this;
  }

  /** A blot over those before: blood covers the flesh and the soot it lands on. */
  add(blot: Blot): void {
    if (blot.kind !== "blood") {
      plain(this[blot.kind], blot.draw);
      if (blot.kind === "grit") this.gritty = true;
      else this.solids = true;
      return;
    }
    plain(this.blood, blot.draw);
    if (this.fleshy) plain(this.flesh, blot.draw, "destination-out");
    if (this.solids) plain(this.solid, blot.draw, "destination-out");
    if (blot.flesh) {
      plain(this.flesh, blot.flesh);
      this.fleshy = true;
    }
  }
}

function plain(g: G, draw: (g: G) => void, how: GlobalCompositeOperation = "source-over"): void {
  g.globalAlpha = 1;
  g.globalCompositeOperation = how;
  draw(g);
  g.globalAlpha = 1;
  g.globalCompositeOperation = "source-over";
}

/** The bodies' blood over a raster: how much of a pixel (0 or 1) and its ink, by pixel. */
export interface Wet {
  on: Float32Array;
  ink: [Float32Array, Float32Array, Float32Array];
}

/** A pixel's chance in [0, 1) by its place on the map and `salt`: the same blood on every load. */
function chance(x: number, y: number, salt: number): number {
  let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(salt, 1540483477);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

/** Smooth noise in [0, 1), a lump `k` pixels wide. */
function noise(x: number, y: number, k: number, salt: number): number {
  const i = Math.floor(x / k);
  const j = Math.floor(y / k);
  let u = x / k - i;
  let v = y / k - j;
  u *= u * (3 - 2 * u);
  v *= v * (3 - 2 * v);
  const n = chance(i, j, salt) * (1 - u) + chance(i + 1, j, salt) * u;
  return n * (1 - v) + (chance(i, j + 1, salt) * (1 - u) + chance(i + 1, j + 1, salt) * u) * v;
}

/** `from` (`w` across) averaged over 2r + 1 pixels each way, twice (`passes`: across and down count one each): how much lies
 * round a pixel. Every pixel of a floor goes through here a dozen times: plain loops, nothing made in them. */
function spread(from: Float32Array, w: number, h: number, r: number, passes = 4): Float32Array {
  let a = from;
  let b: Float32Array = new Float32Array(w * h);
  const k = 1 / (2 * r + 1);
  for (let pass = 0; pass < passes; pass++) {
    const across = pass % 2 === 0;
    const [n, m, step, line] = across ? [w, h, 1, w] : [h, w, w, 1];
    for (let j = 0; j < m; j++) {
      const first = j * line;
      const last = first + (n - 1) * step;
      let sum = a[first] * (r + 1);
      for (let i = 1; i <= r; i++) sum += a[Math.min(last, first + i * step)];
      for (let i = 0, at = first; i < n; i++, at += step) {
        b[at] = sum * k;
        sum += (i + r + 1 < n ? a[at + (r + 1) * step] : a[last]) - (i >= r ? a[at - r * step] : a[first]);
      }
    }
    const done = b;
    b = pass === 0 ? new Float32Array(w * h) : a; // `from` is kept as it is
    a = done;
  }
  return a;
}

// how far a pixel looks for the blood's edge, for its depth and for a body's blood, in pixels
const [EDGE_R, DEEP_R, WET_R] = [1, 4, 2];
// the tones: the ink's share, what is added to it, how opaque. The first the thin film, then deeper past each of DEPTHS
const TONES: [number, RGB, number][] = [
  [1.05, [0, 6, 4], 0.62],
  [1.07, [0, 1, 1], 0.86],
  [0.79, [0, 0, 0], 0.93],
  [0.56, [0, 0, 0], 0.96],
];
const DEPTHS = [0.3, 0.55, 0.85];
const RIM: [number, RGB, number] = [0.79, [0, 0, 0], 0.8]; // what dried along the edge
const SHINE: [number, RGB, number] = [1.35, [8, 13, 12], 0.95]; // a glint on the deep of it
const [SMEAR_R, FILMED] = [3, 0.3]; // a smear's pixel looks this far round it, and one with less than that is a film whatever lies there
const STEPS = 4; // what is no liquid is this many shades of see-through

/** The picture of `r` (with the bodies' blood `wet`), `cut` (1: nothing is drawn there), (x0, y0) its corner on the map, at the
 * marks' `opacity`; `laid`: what the dragged bodies laid and wiped there. */
export function toned(r: Rasters, wet: Wet | null, cut: Uint8Array | null, x0: number, y0: number, opacity: number, laid: Smeared | null = null): ImageData {
  const { w, h } = r;
  const n = w * h;
  const read = (g: G) => g.getImageData(0, 0, w, h);
  const image = read(r.blood);
  const blood = image.data;
  const flesh = r.fleshy ? read(r.flesh).data : null;
  const solids = [r.solids && r.solid, r.gritty && r.grit].flatMap((g) => (g ? [read(g).data] : []));
  const out = r.blood.createImageData(w, h);
  const o = out.data;
  const strength = Math.min(1, opacity / FULL);
  const put = (k: number, red: number, green: number, blue: number, a: number) => {
    const under = (o[k + 3] / 255) * (1 - a);
    const all = a + under;
    o[k] = (red * a + o[k] * under) / all;
    o[k + 1] = (green * a + o[k + 1] * under) / all;
    o[k + 2] = (blue * a + o[k + 2] * under) / all;
    o[k + 3] = all * 255;
  };
  // the blood, how much of a pixel, and its ink times that
  const mask = new Float32Array(n);
  const inked = new Float32Array(n);
  const inks = [new Float32Array(n), new Float32Array(n), new Float32Array(n)];
  let any = false;
  for (let i = 0, k = 0; i < n; i++, k += 4) {
    if (cut?.[i]) continue;
    const a = blood[k + 3] / 255;
    mask[i] = wet?.on[i] ? 1 : a;
    if (!mask[i]) continue;
    any = true;
    if (flesh?.[k + 3]) continue; // a clot's colours are its own: they don't tint the blood round it
    inked[i] = a;
    for (let j = 0; j < 3; j++) inks[j][i] = blood[k + j] * a;
  }
  if (any) {
    const near = spread(mask, w, h, EDGE_R);
    const far = spread(mask, w, h, DEEP_R);
    // each pixel's ink is the mean of the blood's round it: a pixel past a mark's edge has one too, and two inks blend
    const [red, green, blue] = inks.map((c) => spread(c, w, h, WET_R));
    const share = spread(inked, w, h, WET_R);
    const pooled = wet && spread(wet.on, w, h, WET_R);
    const pools = wet && wet.ink.map((c) => spread(c, w, h, WET_R));
    // a clot's and a bone's own colours, not its dark foot
    const meat = (i: number) => {
      if (!flesh || i < 0 || i >= n || flesh[i * 4 + 3] <= 150 || wet?.on[i]) return false;
      return flesh[i * 4 + 1] > 34 && flesh[i * 4] + flesh[i * 4 + 1] + flesh[i * 4 + 2] > 175;
    };
    for (let i = 0, k = 0; i < n; i++, k += 4) {
      if (cut?.[i] || (near[i] < 0.3 && mask[i] <= 0.5)) continue;
      const x = x0 + (i % w);
      const y = y0 + Math.floor(i / w);
      if (mask[i] <= 0.5) {
        const edge = near[i] * 0.85 + far[i] * 0.15 + (noise(x, y, POOL_PX / 6, 3) - 0.5) * 0.25 + (chance(x, y, 4) - 0.5) * 0.12;
        if (edge <= 0.5) continue;
      }
      if (flesh && meat(i)) {
        // lit from above: pale on top, its foot dark
        const lit = !meat(i + w) || !meat(i + 2 * w) ? 0.42 : !meat(i - w) ? 0.92 : 0.68 + 0.14 * chance(x, y, 11);
        const raw = flesh[k] > flesh[k + 1] && flesh[k] > flesh[k + 2] ? 0.75 : 1; // blood's is redder than the lump's colour in characters
        put(k, flesh[k] * lit, flesh[k + 1] * lit * raw, flesh[k + 2] * lit * raw, 0.97 * strength);
        continue;
      }
      const bled = pooled ? pooled[i] : 0;
      const own = share[i] > 0.01;
      const fresh = own || !bled ? Math.min(1, bled * 1.6) : 1;
      const deep = far[i] * 0.55 + bled * 0.75 + (noise(x, y, POOL_PX / 3, 5) - 0.5) * 0.4 + (chance(x, y, 6) - 0.5) * 0.08;
      let tone = TONES[deep < DEPTHS[0] ? 0 : deep < DEPTHS[1] ? 1 : deep < DEPTHS[2] ? 2 : 3];
      if (near[i] < 0.62 && near[i] > 0.3 && deep < 0.6) tone = RIM;
      else if (deep > 0.62 && noise(x, y * 1.6, POOL_PX / 8, 8) > 0.94) tone = SHINE;
      const [by, plus, opaque] = tone;
      const mine = own ? (1 - fresh) / share[i] : 0;
      const theirs = pools && bled ? fresh / bled : 0;
      const ink = (c: Float32Array, j: number) => {
        const v = (own ? c[i] * mine : blood[k + j] * (1 - fresh)) + (theirs ? pools![j][i] * theirs : 0);
        return Math.min(255, v * by + plus[j]);
      };
      put(k, ink(red, 0), ink(green, 1), ink(blue, 2), opaque * strength);
    }
  }
  if (laid) smeared(o, laid, w, h, x0, y0, strength, (i) => (cut?.[i] || flesh?.[4 * i + 3] ? -1 : mask[i]), (i, j) => (wet?.on[i] ? wet.ink[j][i] : blood[4 * i + j]));
  for (const solid of solids)
    for (let k = 0; k < n * 4; k += 4) {
      const a = Math.round((solid[k + 3] / 255) * STEPS) / STEPS;
      if (a && !cut?.[k / 4]) put(k, solid[k], solid[k + 1], solid[k + 2], a * strength);
    }
  return out;
}

/** What the dragged bodies laid over the picture `o` (`w` x `h`) of the marks, and the pools they wiped as they are now: a pixel's
 * own thickness and how much lies round it pick its tone, a thin one the film's. `pool`: how much of the marks' blood is on a pixel (-1:
 * it keeps its picture), `inkOf` its colours. Where no body passed the picture stays as it was. Glints are the pools' alone. */
function smeared(o: Uint8ClampedArray, laid: Smeared, w: number, h: number, x0: number, y0: number, strength: number, pool: (i: number) => number, inkOf: (i: number, j: number) => number): void {
  const n = w * h;
  const all = new Float32Array(n);
  const ground = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const was = Math.max(0, pool(i));
    ground[i] = laid.ground[i] < 0 ? was : Math.min(was, laid.ground[i]); // a mark still growing is there as far as it has come
    all[i] = Math.max(laid.much[i], Math.min(1, ground[i] + laid.pushed[i]));
  }
  const near = spread(all, w, h, SMEAR_R, 2);
  for (let i = 0, k = 0; i < n; i++, k += 4) {
    const still = Math.min(1, ground[i] + laid.pushed[i]);
    const mine = laid.much[i] > still;
    if ((!mine && laid.ground[i] < 0) || pool(i) < 0) continue;
    if (all[i] < SPOTLESS) {
      o[k + 3] = 0;
      continue;
    }
    const x = x0 + (i % w);
    const y = y0 + Math.floor(i / w);
    const deep = all[i] < FILMED ? 0 : near[i] * 0.6 + all[i] * 0.4 + (noise(x, y, POOL_PX / 3, 5) - 0.5) * 0.4 + (chance(x, y, 6) - 0.5) * 0.08;
    let tone = TONES[deep < DEPTHS[0] ? 0 : deep < DEPTHS[1] ? 1 : deep < DEPTHS[2] ? 2 : 3];
    if (!mine && deep > 0.62 && noise(x, y * 1.6, POOL_PX / 8, 8) > 0.94) tone = SHINE;
    const [by, plus, opaque] = tone;
    const share = laid.pushed[i] / (ground[i] + laid.pushed[i] || 1);
    for (let j = 0; j < 3; j++) {
      const ink = mine ? laid.ink[3 * i + j] : (ground[i] ? inkOf(i, j) * (1 - share) : 0) + laid.by[3 * i + j] * share;
      o[k + j] = Math.min(255, ink * by + plus[j]);
    }
    o[k + 3] = opaque * strength * 255;
  }
}
const SPOTLESS = 0.02; // a pixel with less is clean

/** The picture of what the bodies laid alone, `w` x `h` (a low top's, over its drawing). */
export function tonedSmear(g: G, laid: Smeared, w: number, h: number, x0: number, y0: number, opacity: number): ImageData {
  const out = g.createImageData(w, h);
  smeared(out.data, laid, w, h, x0, y0, Math.min(1, opacity / FULL), () => 0, () => 0);
  return out;
}

/** Everything one compose needs to know of the floor. */
export interface FloorNow {
  cols: number;
  rows: number;
  look: string; // what changes every mark: the style, the round, the cells cut
  opacity: number;
  cut: [number, number][]; // the cells no blood is drawn on (raised, water, lava)
  film(box: Box): HTMLCanvasElement | null; // a puddle's cover over a box, stretched to it: marks are cut along it
  make: MakeCanvas;
  smears?: LevelSmears | null; // what the dragged bodies laid and wiped
}

/** A mark for the floor: its blot at its age now, and the cells it reaches. */
export interface Lying extends Blot {
  id: string;
  box: Box;
}

const grown = ([a, b, c, d]: Box, by: number, cols: number, rows: number): Box => [Math.max(0, a - by), Math.max(0, b - by), Math.min(cols - 1, c + by), Math.min(rows - 1, d + by)];
const meets = (a: Box, b: Box) => a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3];

/** `boxes` with those that meet made one. */
function merged(boxes: Box[]): Box[] {
  const out: Box[] = [];
  for (let b of boxes) {
    for (let i = out.length - 1; i >= 0; i--)
      if (meets(out[i], b)) {
        const [o] = out.splice(i, 1);
        b = [Math.min(o[0], b[0]), Math.min(o[1], b[1]), Math.max(o[2], b[2]), Math.max(o[3], b[3])];
        i = out.length; // a bigger box may meet one already passed
      }
    out.push(b);
  }
  return out;
}

/** A level's floor of blood, kept between its drawings: only what changed is worked out again. */
export class PooledFloor {
  private key = "";
  private settled: Rasters | null = null; // the marks at rest, drawn once
  private ids: string[] = [];
  private image: HTMLCanvasElement | null = null; // the picture, POOL_PX a cell
  private live: Box[] = []; // what the marks still moving reached at the last update
  private pools = new Map<string, { sig: string; box: Box; at: Bled; pixels: number[] }>();
  private smeared: [LevelSmears | null, number] = [null, 0]; // whose smears it shows, as of which change
  worked = 0; // how many cells were worked out so far (for the tests)

  /** The floor as it is now: `rest` the marks that no longer change, `moving` those after them, `bled` the bodies' blood. The
   * boxes of cells that changed. */
  update(rest: Lying[], moving: Lying[], bled: Bled[], f: FloorNow): Box[] {
    const { cols, rows, make } = f;
    if (!cols || !rows) return [];
    const changed: Box[] = [...this.live];
    const key = `${cols},${rows}|${f.look}`;
    if (key !== this.key || this.ids.length > rest.length || this.ids.some((id, i) => rest[i].id !== id)) {
      this.key = key;
      this.settled = new Rasters(cols * POOL_PX, rows * POOL_PX, make).place(POOL_PX, POOL_PX, 0, 0);
      this.image = make(cols * POOL_PX, rows * POOL_PX);
      this.ids = [];
      changed.push([0, 0, cols - 1, rows - 1]);
    }
    for (const m of rest.slice(this.ids.length)) {
      this.settled!.add(m);
      this.ids.push(m.id);
      changed.push(m.box);
    }
    this.live = moving.map((m) => m.box);
    changed.push(...this.live, ...this.setPools(bled));
    const smears = f.smears ?? null;
    if (smears !== this.smeared[0]) this.smeared = [smears, 0];
    if (smears) changed.push(...smears.changed(this.smeared[1], "floor").map(([c, r]): Box => [c, r, c, r]));
    this.smeared[1] = smears?.rev ?? 0;
    const out = merged(changed.map((b) => grown(b, MARGIN, cols, rows)).filter((b) => b[0] <= b[2] && b[1] <= b[3]));
    for (const box of out) this.work(box, moving, f);
    return out;
  }

  /** The bodies' blood as it is now: the boxes where it changed. */
  private setPools(bled: Bled[]): Box[] {
    const out: Box[] = [];
    const has = new Set(bled.map((b) => b.key));
    for (const [key, { box }] of [...this.pools])
      if (!has.has(key)) {
        this.pools.delete(key);
        out.push(box);
      }
    for (const b of bled) {
      const sig = bledSig(b);
      const was = this.pools.get(b.key);
      if (was?.sig === sig) continue;
      if (was) out.push(was.box);
      const pool = { sig, at: b, ...pixelsOf(b) };
      this.pools.set(b.key, pool);
      out.push(pool.box);
    }
    return out;
  }

  /** `box`'s picture worked out again, from the marks and the pools a margin round it. */
  private work(box: Box, moving: Lying[], f: FloorNow): void {
    const from = grown(box, MARGIN, f.cols, f.rows);
    const [w, h] = [(from[2] - from[0] + 1) * POOL_PX, (from[3] - from[1] + 1) * POOL_PX];
    const [x0, y0] = [from[0] * POOL_PX, from[1] * POOL_PX];
    this.worked += (w / POOL_PX) * (h / POOL_PX);
    const r = new Rasters(w, h, f.make).lay(this.settled!, x0, y0).place(POOL_PX, POOL_PX, -x0, -y0);
    for (const m of moving) if (meets(m.box, from)) r.add(m);
    const film = f.film(from);
    if (film)
      for (const g of [r.blood, r.flesh, r.solid]) {
        g.setTransform(1, 0, 0, 1, 0, 0);
        g.globalCompositeOperation = "destination-out";
        g.drawImage(film, 0, 0, w, h);
        g.globalCompositeOperation = "source-over";
      }
    const cut = new Uint8Array(w * h);
    for (const [c, l] of f.cut) {
      if (c < from[0] || c > from[2] || l < from[1] || l > from[3]) continue;
      const [x, y] = [c * POOL_PX - x0, l * POOL_PX - y0];
      for (let v = y; v < y + POOL_PX; v++) cut.fill(1, v * w + x, v * w + x + POOL_PX);
    }
    let wet: Wet | null = null;
    for (const { box: b, at, pixels } of this.pools.values()) {
      if (!meets(b, from)) continue;
      wet ??= { on: new Float32Array(w * h), ink: [new Float32Array(w * h), new Float32Array(w * h), new Float32Array(w * h)] };
      for (let i = 0; i < pixels.length; i += 2) {
        const [x, y] = [pixels[i] - x0, pixels[i + 1] - y0];
        if (x < 0 || y < 0 || x >= w || y >= h || cut[y * w + x]) continue;
        wet.on[y * w + x] = 1;
        at.ink.forEach((v, j) => (wet!.ink[j][y * w + x] = v));
      }
    }
    const g = this.image!.getContext("2d")!;
    const [bw, bh] = [(box[2] - box[0] + 1) * POOL_PX, (box[3] - box[1] + 1) * POOL_PX];
    const [dx, dy] = [(box[0] - from[0]) * POOL_PX, (box[1] - from[1]) * POOL_PX];
    const [x, y] = [box[0] * POOL_PX, box[1] * POOL_PX];
    const all = toned(r, wet, cut, x0, y0, f.opacity, f.smears?.floor(from)).data;
    const image = g.createImageData(bw, bh); // without the margin
    for (let v = 0; v < bh; v++) image.data.set(all.subarray(((v + dy) * w + dx) * 4, ((v + dy) * w + dx + bw) * 4), v * bw * 4);
    g.putImageData(image, x, y);
  }

  /** `box`'s cells of the picture on `u`, each on its own rounded edges, over nothing. */
  blit(u: G, box: Box, rect: CellRect): void {
    if (this.image) blitCells(u, this.image, 0, 0, box, rect);
  }
}

/** What tells one state of a body's blood from another. */
export const bledSig = (b: Bled): string => `${b.painted},${b.x},${b.z},${b.unit},${b.ink}`;

/** The cells of `box` of `image` (POOL_PX a cell, its corner the cell c0, r0) on `u`, their pixels kept square; `clear`: over
 * nothing. */
export function blitCells(u: G, image: HTMLCanvasElement, c0: number, r0: number, box: Box, rect: CellRect, clear = true): void {
  const smooth = u.imageSmoothingEnabled;
  u.imageSmoothingEnabled = false;
  for (let r = box[1]; r <= box[3]; r++)
    for (let c = box[0]; c <= box[2]; c++) {
      const [x, y, x1, y1] = rect(c, r);
      if (clear) u.clearRect(x, y, x1 - x, y1 - y);
      u.drawImage(image, (c - c0) * POOL_PX, (r - r0) * POOL_PX, POOL_PX, POOL_PX, x, y, x1 - x, y1 - y);
    }
  u.imageSmoothingEnabled = smooth;
}

const COVERED = 0.3; // a pixel is a body's blood when this much of it is

/** The map's pixels under a body's blood (x, y, x, y, ...), and the cells they are in. */
export function pixelsOf(b: Bled): { box: Box; pixels: number[] } {
  const [left, top, right, bottom] = b.box;
  const unit = b.unit * POOL_PX; // in pixels
  const at = (v: number, mid: number) => Math.floor(mid * POOL_PX + (v + 0.5 - b.side / 2) * unit);
  if (left >= right || top >= bottom) return { box: [0, 0, -1, -1], pixels: [] };
  const [x0, y0] = [at(left, b.x), at(top, b.z)];
  const w = at(right - 1, b.x) - x0 + 1;
  const parts = new Float32Array(w * (at(bottom - 1, b.z) - y0 + 1));
  for (let v = top; v < bottom; v++) {
    const line = (at(v, b.z) - y0) * w - x0;
    for (let u = left; u < right; u++) if (b.floor[v * b.side + u]) parts[line + at(u, b.x)] += unit * unit;
  }
  const pixels: number[] = [];
  parts.forEach((p, i) => p > COVERED && pixels.push(x0 + (i % w), y0 + Math.floor(i / w)));
  const cell = (v: number) => Math.floor(v / POOL_PX);
  return { box: [cell(x0), cell(y0), cell(x0 + w), cell(y0 + parts.length / w)], pixels };
}
