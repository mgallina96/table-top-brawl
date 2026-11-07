// The flames of a fiery area (web-fire-areas): a `play`'s `fire` effects drawn on the effects canvas, over the map's
// and under the fog's. Each cell of an effect starts burning after a delay proportional to its distance from the
// origin (Chebyshev, the area's own metric), so the fire spreads out from the dragon's mouth or the bottle's landing;
// it flares and dies down in FLARE_MS. Its tongues point from the origin toward the aim for a cone or a line, outward
// from the origin for a burst. Everything is clipped to the effect's own cells: no flame behind a wall the area
// stopped at, or behind the dragon. The tongues are a cached soft sprite, stretched and added (`lighter`), seeded from
// the effect so every viewer sees the same fire. The canvas takes no mouse events and is cleared when the flames end.
// Drawn as characters (mosaic-effects): the tongues rastered at the mosaic's resolution every frame, then a mosaic of
// block, shade and braille characters over a faint soft glow (the raster at 35%, blurred), as the ground marks are.
// prefers-reduced-motion is never read: the user wants the effects whatever the system says.
import type { CellRect, Glow, MakeCanvas, Place } from "./ground";
import { rng } from "./ground";
import { RX, RY, drawInked, mosaicOfImage, type Inked } from "./mosaic";
import { measure } from "./perf";

/** A `play`'s fire effect: when it starts in the motion (ms), its origin, its cells and its aim (null: a burst). */
export interface FireEffect {
  at: number;
  kind: string;
  origin: [number, number];
  cells: [number, number][];
  aim: [number, number] | null;
}

export const FIRE_MS = 900; // the motion's hold for the flames (the server's FIRE_MS): the last cell dies down by then
export const FLARE_MS = 450; // how long one cell burns, flaring then dying down
export const STEP_MS = 70; // the front's delay a cell farther from the origin (shorter on a long area, to fit FIRE_MS)
export const TONGUES = 4; // tongues of flame a cell
export const GLOW_ALPHA = 0.35; // the soft glow under the flames' characters: the raster at this much ...
export const GLOW_BLUR = 0.15; // ... blurred by this much of a cell
export const FIRE_STEP_MS = 40; // the flames are drawn again at most this often: the canvas keeps a step in between
const SPRITE = 64; // the sprite's side in pixels
const TAU = Math.PI * 2;

type G = CanvasRenderingContext2D;

/** Chebyshev distance between two cells. */
export const distance = (a: [number, number], b: [number, number]) => Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]));

/** The front's step for `effect` (ms a cell): STEP_MS, less when the farthest cell would burn past FIRE_MS. */
export function stepOf(effect: FireEffect): number {
  const far = Math.max(1, ...effect.cells.map((c) => distance(effect.origin, c)));
  return Math.min(STEP_MS, (FIRE_MS - FLARE_MS) / far);
}

/** How hot a cell is `t` ms after it caught (0 before and after FLARE_MS): a fast flare, then a slow dying down. */
export function heat(t: number): number {
  if (t <= 0 || t >= FLARE_MS) return 0;
  const k = t / FLARE_MS;
  const rise = 0.22;
  return k < rise ? k / rise : Math.pow(1 - (k - rise) / (1 - rise), 1.6);
}

/** A cell's heat in `effect`, `t` ms after the effect started. */
export function cellHeat(effect: FireEffect, cell: [number, number], t: number): number {
  return heat(t - distance(effect.origin, cell) * stepOf(effect));
}

/** How long `effect` burns (ms from its start): its farthest cell's delay and its flare. */
export function lasts(effect: FireEffect): number {
  return Math.max(0, ...effect.cells.map((c) => distance(effect.origin, c))) * stepOf(effect) + FLARE_MS;
}

/** The effect's seed: its origin and its cells, hashed (the same fire for every viewer). */
function seedOf(effect: FireEffect): number {
  let h = 2166136261;
  for (const v of [effect.origin[0], effect.origin[1], ...effect.cells.flat()]) h = Math.imul(h ^ (v + 7919), 16777619);
  return h >>> 0;
}

interface Tongue {
  dx: number; // its base in the cell, from the centre (cells)
  dy: number;
  turn: number; // its angle off the cell's direction
  len: number; // its length at full heat (cells)
  wide: number;
  phase: number; // its flicker
  alpha: number;
}

interface Burning {
  effect: FireEffect;
  start: number; // ms on the client's clock
  step: number;
  cells: { at: [number, number]; d: number; angle: number; tongues: Tongue[] }[];
}

/** The tongues of `effect`, seeded, each cell's direction from the origin (to the aim for a cone or a line). */
function plan(effect: FireEffect, start: number): Burning {
  const r = rng(seedOf(effect));
  const [ox, oy] = effect.origin;
  const aimed = effect.aim && (effect.aim[0] !== ox || effect.aim[1] !== oy) ? Math.atan2(effect.aim[1] - oy, effect.aim[0] - ox) : null;
  const cells = effect.cells.map((at) => {
    const away = at[0] === ox && at[1] === oy ? r() * TAU : Math.atan2(at[1] - oy, at[0] - ox);
    const tongues = Array.from({ length: TONGUES }, () => ({
      dx: (r() - 0.5) * 0.6,
      dy: (r() - 0.5) * 0.6,
      turn: (r() - 0.5) * 0.7,
      len: 0.95 + r() * 0.6,
      wide: 0.55 + r() * 0.3,
      phase: r() * TAU,
      alpha: 0.5 + r() * 0.35,
    }));
    return { at, d: distance(effect.origin, at), angle: aimed ?? away, tongues };
  });
  return { effect, start, step: stepOf(effect), cells };
}

/** The flames' canvas: the effects playing, drawn on every display frame while one burns, then cleared. */
export class FireLayer {
  private burning: Burning[] = [];
  private sprite: HTMLCanvasElement | null = null;
  private raster: HTMLCanvasElement | null = null;
  /** The last frame's characters (the raster's top-left cell and its marks; null: none drawn), for the tests. */
  mosaic: { c0: number; r0: number; marks: Inked[] } | null = null;
  private step: { at: number; lit: number } | null = null; // the step drawn last: when, and how many effects burnt
  private running = false;
  private place: Place = { w: 1, h: 1, ox: 0, oy: 0 };
  private rect: CellRect = (c, r) => [c, r, c + 1, r + 1];

  constructor(
    private canvas: HTMLCanvasElement,
    private make: MakeCanvas,
    private schedule: (fn: (now: number) => void) => void = (fn) => requestAnimationFrame(fn),
  ) {}

  /** Where the node's cells are on the canvas (its cells' size and corner, each cell's box in device pixels). */
  setPlace(place: Place, rect: CellRect): void {
    this.place = place;
    this.rect = rect;
  }

  /** Burn `effects`, each from `t0 + at` (ms on the client's clock), the clock running while one burns. */
  start(effects: FireEffect[], t0: number): void {
    const fires = effects.filter((e) => e.kind === "fire" && e.cells.length);
    if (!fires.length) return;
    this.burning.push(...fires.map((e) => plan(e, t0 + e.at)));
    if (this.running) return;
    this.running = true;
    const tick = (now: number) => {
      if (!measure("flames", () => this.draw(now))) {
        this.running = false;
        return;
      }
      this.schedule(tick);
    };
    this.schedule(tick);
  }

  /** The flames gone at once (a key cut the motion short): the canvas cleared. */
  drop(): void {
    this.burning = [];
    this.step = null;
    this.clear();
  }

  /** Whether an effect is still to burn or burning at `now`. */
  active(now: number): boolean {
    return this.burning.some((b) => now < b.start + lasts(b.effect));
  }

  /** The burning cells' light at `now`, for the fog over them: their centres, a radius and their heat. */
  glows(now: number): Glow[] {
    const out: Glow[] = [];
    for (const b of this.burning)
      for (const c of b.cells) {
        const h = heat(now - b.start - c.d * b.step);
        if (h > 0.05) out.push([c.at[0] + 0.5, c.at[1] + 0.5, 1.3, 0.5 * h]);
      }
    return out;
  }

  /** The canvas emptied. */
  clear(): void {
    const g = this.canvas.getContext("2d");
    if (!g) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  /** The soft tongue: white-yellow at its heart, orange, then nothing. */
  private tongue(): HTMLCanvasElement {
    if (this.sprite) return this.sprite;
    const c = this.make(SPRITE, SPRITE);
    const g = c.getContext("2d")!;
    const m = SPRITE / 2;
    const gr = g.createRadialGradient(m, m, 0, m, m, m);
    gr.addColorStop(0, "rgba(255,244,190,1)");
    gr.addColorStop(0.3, "rgba(255,196,80,0.85)");
    gr.addColorStop(0.65, "rgba(240,104,24,0.45)");
    gr.addColorStop(1, "rgba(200,40,8,0)");
    g.fillStyle = gr;
    g.fillRect(0, 0, SPRITE, SPRITE);
    this.sprite = c;
    return c;
  }

  /**
   * One frame at `now` (ms): every burning cell's tongues, clipped to its effect's cells, rastered over the burning
   * cells' box at RX x RY samples a cell; then on the canvas, clipped to the burning cells, that raster scaled at
   * GLOW_ALPHA and blurred by GLOW_BLUR of a cell (the soft glow; unblurred where `filter` isn't supported), and its
   * mosaic of characters added. Whether one still burns. A step is drawn at most every FIRE_STEP_MS, unless another
   * effect has caught since: in between the canvas keeps the last one (the raster and its characters cost a dozen
   * milliseconds a step on a dragon's breath, too much for every display frame).
   */
  draw(now: number): boolean {
    this.burning = this.burning.filter((b) => now < b.start + lasts(b.effect));
    if (!this.burning.length) {
      this.clear();
      this.mosaic = null;
      this.step = null;
      return false;
    }
    const lit = this.burning.filter((b) => now > b.start);
    if (this.step && now >= this.step.at && now - this.step.at < FIRE_STEP_MS && lit.length === this.step.lit) return true;
    this.step = { at: now, lit: lit.length };
    this.clear();
    this.mosaic = null;
    const g = this.canvas.getContext("2d");
    if (!g) return true;
    const cells = lit.flatMap((b) => b.effect.cells);
    if (!cells.length) return true;
    const box = [Math.min(...cells.map((c) => c[0])), Math.min(...cells.map((c) => c[1])), Math.max(...cells.map((c) => c[0])), Math.max(...cells.map((c) => c[1]))];
    const [W, H] = [(box[2] - box[0] + 1) * RX, (box[3] - box[1] + 1) * RY];
    if (!this.raster || this.raster.width !== W || this.raster.height !== H) this.raster = this.make(W, H);
    const r = this.raster.getContext("2d", { willReadFrequently: true }) as G;
    r.setTransform(1, 0, 0, 1, 0, 0);
    r.clearRect(0, 0, W, H);
    for (const b of lit) this.tongues(r, b, now - b.start, [RX, RY, -box[0] * RX, -box[1] * RY]);
    r.setTransform(1, 0, 0, 1, 0, 0);
    r.globalAlpha = 1;
    r.globalCompositeOperation = "source-over";
    const marks = mosaicOfImage(r.getImageData(0, 0, W, H));
    this.mosaic = { c0: box[0], r0: box[1], marks };
    const { w, h, ox, oy } = this.place;
    g.save();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.beginPath();
    for (const [col, row] of cells) {
      const [x0, y0, x1, y1] = this.rect(col, row);
      g.rect(x0, y0, x1 - x0, y1 - y0);
    }
    g.clip(); // only the area's cells, the glow's blur included
    g.globalAlpha = GLOW_ALPHA;
    const blur = "filter" in g;
    if (blur) g.filter = `blur(${GLOW_BLUR * w}px)`;
    g.drawImage(this.raster, ox + box[0] * w, oy + box[1] * h, (box[2] - box[0] + 1) * w, (box[3] - box[1] + 1) * h);
    if (blur) g.filter = "none";
    g.globalAlpha = 1;
    g.globalCompositeOperation = "lighter";
    drawInked(g, marks, box[0], box[1], this.rect, 1);
    g.restore();
    return true;
  }

  /** `b`'s tongues `t` ms in on `g`, a cell `w` x `h` with the first cell's corner at `ox`, `oy`, clipped to its
   * cells. */
  private tongues(g: G, b: Burning, t: number, [w, h, ox, oy]: [number, number, number, number]): void {
    const sprite = this.tongue();
    g.save();
    g.setTransform(w, 0, 0, h, ox, oy);
    g.beginPath();
    for (const [col, row] of b.effect.cells) g.rect(col, row, 1, 1);
    g.clip(); // only the area's cells: not behind the wall it stopped at, not behind the dragon
    g.globalCompositeOperation = "lighter";
    for (const c of b.cells) {
      const local = t - c.d * b.step;
      const k = heat(local);
      if (k <= 0) continue;
      const cx = c.at[0] + 0.5;
      const cy = c.at[1] + 0.5;
      g.setTransform(w, 0, 0, h, ox, oy); // the cell's own glow under its tongues: the area reads as one sheet
      g.globalAlpha = 0.55 * k;
      g.drawImage(sprite, cx - 0.85, cy - 0.85, 1.7, 1.7);
      for (const tg of c.tongues) {
        const flicker = Math.sin(local / 45 + tg.phase);
        const an = c.angle + tg.turn + flicker * 0.12;
        const len = tg.len * (0.45 + 0.55 * k) * (1 + flicker * 0.08);
        const wide = tg.wide * (0.6 + 0.4 * k);
        // the tongue's base at the cell (back a little toward the origin), its body along the direction
        const bx = cx + tg.dx - Math.cos(an) * 0.35;
        const by = cy + tg.dy - Math.sin(an) * 0.35;
        const mx = bx + (Math.cos(an) * len) / 2;
        const my = by + (Math.sin(an) * len) / 2;
        g.setTransform(w, 0, 0, h, ox, oy);
        g.translate(mx, my);
        g.rotate(an);
        g.scale(len, wide);
        g.globalAlpha = Math.min(1, tg.alpha * k);
        g.drawImage(sprite, -0.5, -0.5, 1, 1);
      }
    }
    g.restore();
  }
}
