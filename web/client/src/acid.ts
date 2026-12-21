// Acid (acid-splash): the node's `spills.acid` cells drawn as a fizzing film, and a motion's spray and burns.
//
// The film is the wet floors' (wet.ts): the cells' occupancy interpolated and roughened into one puddle over
// adjacent cells, its edge where the field crosses 0.5, the same cells the same edge on every load. Inked acid
// (a sickly yellow-green, a darker olive rim, frothy specks), each cell's part as strong as `0.5 + 0.5 * left /
// turns`, so a puddle thins before it dries; rastered once (AcidSurface.film()) and composited at ACID_FILM by
// ground.ts. Only the bubbles move: a few a cell, seeded by the cell, stepped every FIZZ_MS (fizzAt()).
//
// The spray and the burns are a `play`'s effects (`acid`, `acid_puff`), drawn on a canvas of their own over the
// map's (AcidLayer): droplets in a fan from the spitter's mouth across the area's cells (and a little past its
// edge), splatting where they land; a puff of pale fizz on a fighter the acid burns. Seeded from the effect, so every
// viewer sees the same; a key cutting the motion short drops them (drop()), as the flames.
import type { Box, CellRect } from "./ground";
import { rng } from "./ground";
import { mosaicOfImage, type Inked } from "./mosaic";
import { WetSurface, fbm, hash, sstep, vnoise } from "./wet";

/** A spill on the wire: its column and row in the node's cells, the turns it has left and its lifetime. */
export type SpillEntry = [number, number, number, number];
/** A node's `spills`: by kind. */
export interface SpillsField {
  acid?: SpillEntry[];
}

export const ACID_FILM = 0.55; // the film composited at this over the floor and the stains (water's is 0.32)
export const INK = { dark: "#9ccc2c", light: "#6a9a10" }; // the acid's ink, by the tileset's floor
export const RIM = { dark: "#4f5f12", light: "#38480a" }; // the darker olive at its edge
export const GLOW = { dark: "#c4f040", light: "#8cc018" }; // the brighter swirls in it
const FROTH = "#eaffa0"; // the pale specks of froth on it
export const FIZZ_MS = 120; // the bubbles step at most this often
export const FADE_IN_MS = 400; // a new or changed film comes in over this
export const FADE_OUT_MS = 800; // a cell that dried goes over this (its etch shows through)
export const BUBBLES = 2; // bubbles a cell at full strength (1 when thinner)
const BUBBLE_STEPS = [6, 11]; // a bubble's life in steps: from this to that
const FROTH_SEED = 71;
const SWIRL_SEED = 59;
const BITE_SEED = 113; // the edge's own bite, raggeder than a water puddle's ...
const BITE = 0.6; // ... (fbm - 0.5) times this added to the field
const SPATTER_SEED = 131; // the stray drops round it

type RGB = [number, number, number];
const rgbOf = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB;
const mix = (x: RGB, y: RGB, k: number): RGB => x.map((v, i) => v + (y[i] - v) * k) as RGB;
const clamp01 = (t: number) => Math.max(0, Math.min(1, t));

/** How strong a spill's film is with `left` of `turns` to go: 1 fresh, 0.5 on its last turn. */
export function strength(left: number, turns: number): number {
  return 0.5 + 0.5 * clamp01(turns > 0 ? left / turns : 1);
}

/** One bubble at a step: where (node cells), its radius (cells) and whether it is popping (a ring of specks). */
export interface Bubble {
  x: number;
  y: number;
  r: number;
  pop: boolean;
}

/** The acid's film: the wet floors' field over the spill cells, inked acid, each cell as strong as its spill. */
export class AcidSurface {
  readonly key: string;
  readonly box: Box | null;
  readonly light: boolean;
  private field: WetSurface;
  private power = new Map<string, number>(); // "col,row" -> strength()
  private inked: Inked[] | null = null;
  /** How many times its film's characters were made (for the tests: once). */
  rasters = 0;

  constructor(spills: SpillsField | null | undefined, shift: [number, number] = [0, 0], light = false, raised: [number, number][] = []) {
    const cells = spills?.acid ?? [];
    for (const [c, r, left, turns] of cells) this.power.set(`${c},${r}`, strength(left, turns));
    this.field = new WetSurface({ water: cells.map(([c, r]) => [c, r]), shift, light }, raised);
    this.box = this.field.box;
    this.light = light;
    this.key = AcidSurface.keyFor(spills, shift, light, raised);
  }

  /** The key of the surface: its cells and their strength, the shift, the tone and the raised cells near them. */
  static keyFor(spills: SpillsField | null | undefined, shift: [number, number] = [0, 0], light = false, raised: [number, number][] = []): string {
    const cells = spills?.acid ?? [];
    if (!cells.length) return "[]";
    const near = raised.filter(([c, r]) => cells.some(([x, y]) => Math.abs(x - c) <= 2 && Math.abs(y - r) <= 2));
    return JSON.stringify([cells, shift, light, near]);
  }

  /** Whether there is any acid. */
  get any(): boolean {
    return this.box !== null;
  }

  /** The spill cells ("col,row"). */
  get cells(): string[] {
    return [...this.power.keys()];
  }

  /** How strong the film is at cell (c, r): its spill's, else the strongest of the spills round it (the edge that
   * spills over), 0 far from any. */
  strengthAt(c: number, r: number): number {
    const own = this.power.get(`${c},${r}`);
    if (own !== undefined) return own;
    let best = 0;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) best = Math.max(best, this.power.get(`${c + dx},${r + dy}`) ?? 0);
    return best;
  }

  /** The film's soft mask at point (x, y) (node cells), 0..1. */
  at(x: number, y: number): number {
    return this.field.at(x, y).m;
  }

  /** The film's characters over its box (from its corner), made once: acid from the rim's olive to the ink deeper in,
   * brighter swirls and pale froth on it, its edge bitten ragged (BITE) with a spatter of drops round it, its alpha
   * deeper inside and a wet rim, times each cell's strength. */
  film(): Inked[] {
    if (this.inked) return this.inked;
    this.rasters++;
    const { box } = this;
    const { W, H } = this.field;
    if (!box) return (this.inked = []);
    const tone = this.light ? "light" : "dark";
    const [ink, rim, glow, froth] = [rgbOf(INK[tone]), rgbOf(RIM[tone]), rgbOf(GLOW[tone]), rgbOf(FROTH)];
    const [sx, sy] = [W / (box[2] - box[0] + 1), H / (box[3] - box[1] + 1)];
    const [shx, shy] = this.field.shift;
    const rgba = new Uint8ClampedArray(W * H * 4);
    for (let y = 0; y < H; y++)
      for (let x = 0; x < W; x++) {
        const i = y * W + x;
        const [px, py] = [box[0] + (x + 0.5) / sx, box[1] + (y + 0.5) / sy];
        const k = this.strengthAt(Math.floor(px), Math.floor(py));
        if (k <= 0) continue;
        const [mx, my] = [px - shx, py - shy]; // the map's own cells: the same puddle, the same look
        const f0 = this.field.kind[i] ? this.field.f[i] : this.field.point(px, py).f;
        const f = f0 + (fbm(mx * 3.1, my * 3.1, BITE_SEED, 2) - 0.5) * BITE;
        let m = sstep(0.46, 0.54, f);
        const stray = m <= 0 && f > 0.25 && vnoise(mx * 9, my * 9, SPATTER_SEED) > 0.82; // a drop flung past the edge
        if (stray) m = 0.9;
        if (m <= 0) continue;
        const depth = stray ? 0.7 : sstep(0.5, 0.95, f);
        const edge = stray ? 0 : 1 - sstep(0.5, 0.62, f);
        let c = mix(rim, ink, depth);
        c = mix(c, glow, 0.55 * sstep(0.48, 0.68, fbm(mx * 1.6, my * 1.6, SWIRL_SEED, 3)) * depth);
        c = mix(c, froth, 0.5 * sstep(0.62, 0.74, fbm(mx * 2.4, my * 2.4, FROTH_SEED, 2)) * depth);
        const a = (m * (0.7 + 0.3 * depth) + 0.4 * edge * m) * k;
        rgba[i * 4] = c[0];
        rgba[i * 4 + 1] = c[1];
        rgba[i * 4 + 2] = c[2];
        rgba[i * 4 + 3] = Math.min(1, a) * 255;
      }
    return (this.inked = mosaicOfImage({ width: W, height: H, data: rgba }, 1, true));
  }

  /** The bubbles at fizz step `step` (fizzAt()): a few a cell, seeded by the cell in the map's cells, each rising a
   * little and swelling over its life, then a pop; fewer in a thin puddle; none off the film. */
  bubbles(step: number): Bubble[] {
    const out: Bubble[] = [];
    const [shx, shy] = this.field.shift;
    for (const cell of this.power.keys()) {
      const [c, r] = cell.split(",").map(Number);
      const k = this.power.get(cell)!;
      const n = k >= 0.75 ? BUBBLES : BUBBLES - 1;
      for (let b = 0; b < n; b++) {
        const seed = Math.floor(hash(c - shx, r - shy, 97 + b) * 2 ** 31);
        const rand = rng(seed);
        const life = BUBBLE_STEPS[0] + Math.floor(rand() * (BUBBLE_STEPS[1] - BUBBLE_STEPS[0] + 1));
        const rest = 2 + Math.floor(rand() * 4); // still steps between two bubbles of this one
        const period = life + rest;
        const t = (step + Math.floor(rand() * period)) % period;
        if (t >= life) continue;
        const cycle = Math.floor((step + Math.floor(rand() * period)) / period); // a new place every bubble
        const at = rng(seed ^ Math.imul(cycle + 1, 2654435761));
        const [x, y] = [c + 0.18 + at() * 0.64, r + 0.25 + at() * 0.6];
        if (this.at(x, y) < 0.5) continue;
        const u = t / (life - 1);
        out.push({ x: x + (at() - 0.5) * 0.04 * u, y: y - 0.1 * u, r: 0.035 + 0.05 * u * k, pop: t === life - 1 });
      }
    }
    return out;
  }
}

/** The fizz's step at `now` (ms): it changes every FIZZ_MS. */
export const fizzAt = (now: number) => Math.floor(now / FIZZ_MS);

/** Draw `bubbles` on `g` (canvas cells by `rect`): a ring of bright acid round a darker middle with a glint, a pop
 * as specks flung round where it was; snapped to the mosaic's grain (a 16th of a cell), `alpha` over them all. */
export function drawBubbles(g: CanvasRenderingContext2D, bubbles: Bubble[], rect: CellRect, alpha: number): void {
  if (alpha <= 0) return;
  for (const b of bubbles) {
    const [x0, y0, x1, y1] = rect(Math.floor(b.x), Math.floor(b.y));
    const [gw, gh] = [Math.max(1, (x1 - x0) / GRAIN), Math.max(1, (y1 - y0) / GRAIN)];
    const px = (v: number) => x0 + Math.round((v - Math.floor(b.x)) * GRAIN) * gw;
    const py = (v: number) => y0 + Math.round((v - Math.floor(b.y)) * GRAIN) * gh;
    if (b.pop) {
      g.fillStyle = `rgba(234,255,160,${0.75 * alpha})`;
      for (const [dx, dy] of [[-1, -0.6], [1, -0.6], [-0.5, 0.8], [0.6, 0.7]]) g.fillRect(px(b.x + dx * 0.1), py(b.y + dy * 0.1), gw, gh);
      continue;
    }
    const n = Math.max(1, Math.round(b.r * 2 * GRAIN)); // grains across
    const [bx, by] = [px(b.x - b.r), py(b.y - b.r)];
    g.fillStyle = `rgba(200,240,90,${0.8 * alpha})`; // the ring
    g.fillRect(bx, by - gh, n * gw, gh);
    g.fillRect(bx, by + n * gh, n * gw, gh);
    g.fillRect(bx - gw, by, gw, n * gh);
    g.fillRect(bx + n * gw, by, gw, n * gh);
    g.fillStyle = `rgba(70,96,12,${0.5 * alpha})`; // the middle, darker: the film seen through the bubble
    g.fillRect(bx, by, n * gw, n * gh);
    g.fillStyle = `rgba(255,255,225,${0.85 * alpha})`; // the glint
    g.fillRect(bx, by, gw, gh);
  }
}

// ------------------------------------------------------------------------------------------------------ the spray

/** A `play`'s acid effect: a spray (`acid`: from `origin` over `cells`, toward `aim`, for `ms`) or a burn
 * (`acid_puff` on `cell`), from `at` ms into the motion. */
export interface AcidEffect {
  at: number;
  kind: string;
  origin?: [number, number];
  cells?: [number, number][];
  aim?: [number, number] | null;
  ms?: number;
  cell?: [number, number];
}

export const SPRAY = "acid";
export const PUFF = "acid_puff";
export const PUFF_MS = 700;
export const SPLAT_MS = 450; // a landed drop lingers this long past the spray's end, as the film comes in
export const GRAIN = 16; // the droplets' and specks' grain: this many a cell across (the mosaic's)
export const DROPS = 7; // droplets a cell of the area
export const PAST = 0.3; // a share of the drops fly up to this far past the cell they aim at
const MOUTH = 0.4; // the drops leave this far from the spitter's cell's centre toward the aim
// the spray's and the burn's colours (the 3D view's pieces take them too: map3d/vfx/acid.ts)
export const DROP_INK = "rgba(200,240,80,0.95)"; // a droplet in flight
export const TRAIL_RGB = "106,154,16"; // its trail, at 0.5 less 0.12 a step back
export const SPLAT_RGB = "156,204,44"; // a landed drop's blot, at 0.85 of its fade ...
export const SPLAT_CORE_RGB = "226,245,138"; // ... its pale middle at 0.7
export const HISS_RGB = "150,210,50"; // a burn's green flush on its cell, at 0.28 fading over HISS_MS
export const HISS_MS = 260;
export const FIZZ_RGB = "206,240,140"; // a burn's specks, at 0.8 fading over their life
export const TRAIL_STEP_MS = 14; // a droplet's trail: where it was this many ms ago, and twice and three times that

type Pt = [number, number];

/** A droplet: where it leaves and lands (cells), when (ms from the spray's start), its size in grains. */
export interface Drop {
  from: Pt;
  to: Pt;
  leave: number;
  land: number;
  size: number;
}

/** A speck of a burn's fizz: where it starts, its drift (cells a second), its life (ms). */
export interface Fizz {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
}

export interface PlannedAcid {
  effect: AcidEffect;
  start: number; // ms on the layer's clock
  drops: Drop[];
  specks: Fizz[];
  ends: number; // ms after `start` it is gone
}

const seedOf = (e: AcidEffect) => {
  const [c, r] = e.cell ?? e.origin ?? [0, 0];
  const [ac, ar] = e.aim ?? e.cells?.[0] ?? [0, 0];
  return (c * 73856093) ^ (r * 19349663) ^ (ac * 83492791) ^ (ar * 2654435761) ^ (e.kind === PUFF ? 31 : 7);
};

/** A spray's or a burn's plan from `start`: a spray's droplets (DROPS a cell, leaving over its first half, each
 * landing in its cell or a little past it), a burn's rising specks. */
export function planAcid(effect: AcidEffect, start: number): PlannedAcid {
  const r = rng(seedOf(effect));
  const drops: Drop[] = [];
  const specks: Fizz[] = [];
  if (effect.kind === SPRAY && effect.origin && effect.cells?.length) {
    const ms = effect.ms ?? 450;
    const [ox, oy] = [effect.origin[0] + 0.5, effect.origin[1] + 0.5];
    const aim = effect.aim ?? null;
    const [ax, ay] = aim ? [aim[0] + 0.5 - ox, aim[1] + 0.5 - oy] : [0, 0];
    const len = Math.hypot(ax, ay) || 1;
    const mouth: Pt = aim ? [ox + (ax / len) * MOUTH, oy + (ay / len) * MOUTH] : [ox, oy];
    for (const [c, rr] of effect.cells) {
      for (let i = 0; i < DROPS; i++) {
        let to: Pt = [c + 0.12 + r() * 0.76, rr + 0.12 + r() * 0.76];
        if (r() < 0.25) {
          const k = 1 + r() * PAST; // a few overshoot the edge
          to = [mouth[0] + (to[0] - mouth[0]) * k, mouth[1] + (to[1] - mouth[1]) * k];
        }
        const dist = Math.hypot(to[0] - mouth[0], to[1] - mouth[1]);
        const leave = r() * ms * 0.45;
        const fly = Math.min(ms - leave, ms * (0.22 + 0.08 * dist + r() * 0.1));
        drops.push({ from: [mouth[0] + (r() - 0.5) * 0.12, mouth[1] + (r() - 0.5) * 0.12], to, leave, land: leave + fly, size: r() < 0.3 ? 2 : 1 });
      }
    }
    return { effect, start, drops, specks, ends: ms + SPLAT_MS };
  }
  if (effect.kind === PUFF && effect.cell) {
    const [cx, cy] = [effect.cell[0] + 0.5, effect.cell[1] + 0.7];
    for (let i = 0; i < 14; i++) {
      const ang = -Math.PI / 2 + (r() - 0.5) * 2.2;
      const sp = 0.35 + r() * 0.6;
      specks.push({ x: cx + (r() - 0.5) * 0.5, y: cy + (r() - 0.5) * 0.25, vx: Math.cos(ang) * sp * 0.5, vy: Math.sin(ang) * sp, life: 350 + r() * (PUFF_MS - 350) });
    }
  }
  return { effect, start, drops, specks, ends: PUFF_MS };
}

/** Where a drop is at `t` ms into its spray (null before it leaves), and whether it has landed. */
export function dropAt(d: Drop, t: number): { at: Pt; landed: boolean } | null {
  if (t < d.leave) return null;
  const u = clamp01((t - d.leave) / Math.max(1, d.land - d.leave));
  const e = 1 - (1 - u) * (1 - u); // fast out of the mouth, slowing as it lands
  return { at: [d.from[0] + (d.to[0] - d.from[0]) * e, d.from[1] + (d.to[1] - d.from[1]) * e], landed: u >= 1 };
}

/** The sprays and burns on their canvas, on the layer's clock while one plays. */
export class AcidLayer {
  private playing: PlannedAcid[] = [];
  private running = false;
  private rect: CellRect = (c, r) => [c, r, c + 1, r + 1];
  /** The clock its effects run on, from the wall clock's ms (the motion's player's effect clock). */
  clock: (now: number) => number = (now) => now;
  /** When a spray's drops land, the film comes in (ground.ts): told each spray's end on the wall clock. */
  onLanded: (at: number) => void = () => {};

  constructor(
    private canvas: HTMLCanvasElement,
    private schedule: (fn: (now: number) => void) => void = (fn) => requestAnimationFrame(fn),
  ) {}

  /** Where the node's cells are on the canvas. */
  setPlace(rect: CellRect): void {
    this.rect = rect;
  }

  /** Play the sprays and burns of `effects` (the others are another layer's), each from `t0 + at` (on `clock`). */
  start(effects: AcidEffect[], t0: number): void {
    const mine = effects.filter((e) => (e.kind === SPRAY && Array.isArray(e.cells)) || (e.kind === PUFF && Array.isArray(e.cell)));
    if (!mine.length) return;
    this.playing.push(...mine.map((e) => planAcid(e, t0 + e.at)));
    if (this.running) return;
    this.running = true;
    const tick = (now: number) => {
      if (!this.draw(this.clock(now))) {
        this.running = false;
        return;
      }
      this.schedule(tick);
    };
    this.schedule(tick);
  }

  /** Everything gone at once (a key cut the motion short). */
  drop(): void {
    this.playing = [];
    this.clear();
  }

  /** The effects still to play or playing at `now`. */
  active(now: number): PlannedAcid[] {
    return this.playing.filter((p) => now < p.start + p.ends);
  }

  private clear(): void {
    const g = this.canvas.getContext("2d");
    if (!g) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  /** One frame at `now`: every effect that has started; whether one still plays. */
  draw(now: number): boolean {
    this.playing = this.active(now);
    this.clear();
    const g = this.canvas.getContext("2d");
    if (!g || !this.playing.length) return this.playing.length > 0;
    for (const p of this.playing) {
      const t = now - p.start;
      if (t < 0) continue;
      if (p.effect.kind === SPRAY) drawSpray(g, p, t, this.rect);
      else drawPuff(g, p, t, this.rect);
    }
    return true;
  }
}

/** A point (cells) on the canvas, snapped to the grain, and the grain's size there. */
function grainAt(rect: CellRect, x: number, y: number): [number, number, number, number] {
  const [c, r] = [Math.floor(x), Math.floor(y)];
  const [x0, y0, x1, y1] = rect(c, r);
  const [gw, gh] = [Math.max(1, (x1 - x0) / GRAIN), Math.max(1, (y1 - y0) / GRAIN)];
  return [x0 + Math.floor((x - c) * GRAIN) * gw, y0 + Math.floor((y - r) * GRAIN) * gh, gw, gh];
}

function drawSpray(g: CanvasRenderingContext2D, p: PlannedAcid, t: number, rect: CellRect): void {
  const ms = p.effect.ms ?? 450;
  const fade = t <= ms ? 1 : 1 - (t - ms) / SPLAT_MS; // the splats fade as the film comes in
  for (const d of p.drops) {
    const now = dropAt(d, t);
    if (!now) continue;
    if (now.landed) {
      const [x, y, gw, gh] = grainAt(rect, now.at[0], now.at[1]);
      g.fillStyle = `rgba(${SPLAT_RGB},${0.85 * fade})`; // a splat: a blot of grains round where it hit
      g.fillRect(x - gw, y, (d.size + 2) * gw, (d.size + 1) * gh);
      g.fillRect(x, y - gh, (d.size + 1) * gw, (d.size + 2) * gh);
      g.fillStyle = `rgba(${SPLAT_CORE_RGB},${0.7 * fade})`;
      g.fillRect(x, y, gw, gh);
      continue;
    }
    for (let k = 3; k >= 1; k--) {
      const back = dropAt(d, t - k * TRAIL_STEP_MS); // its trail: where it was a few ms ago
      if (!back) continue;
      const [x, y, gw, gh] = grainAt(rect, back.at[0], back.at[1]);
      g.fillStyle = `rgba(${TRAIL_RGB},${0.5 - k * 0.12})`;
      g.fillRect(x, y, d.size * gw, d.size * gh);
    }
    const [x, y, gw, gh] = grainAt(rect, now.at[0], now.at[1]);
    g.fillStyle = DROP_INK;
    g.fillRect(x, y, (d.size + 1) * gw, (d.size + 1) * gh);
  }
}

function drawPuff(g: CanvasRenderingContext2D, p: PlannedAcid, t: number, rect: CellRect): void {
  const cell = p.effect.cell!;
  if (t < HISS_MS) {
    const [x0, y0, x1, y1] = rect(cell[0], cell[1]);
    g.fillStyle = `rgba(${HISS_RGB},${0.28 * (1 - t / HISS_MS)})`; // the hiss: a green flush on the cell
    g.fillRect(x0, y0, x1 - x0, y1 - y0);
  }
  for (const s of p.specks) {
    if (t >= s.life) continue;
    const k = 1 - Math.exp((-2 * t) / 1000);
    const [x, y, gw, gh] = grainAt(rect, s.x + (s.vx * k) / 2, s.y + (s.vy * k) / 2);
    g.fillStyle = `rgba(${FIZZ_RGB},${(1 - t / s.life) * 0.8})`;
    g.fillRect(x, y, gw, gh);
  }
}

/** The fade of a film arriving at `born` (FADE_IN_MS) at `now`, 0..1. */
export const fadeIn = (born: number, now: number) => clamp01((now - born) / FADE_IN_MS);
