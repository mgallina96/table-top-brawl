// The gore bursts of a motion (gore-effects): a `play`'s `crack` and `dust` effects, sent only with the gore flag on
// (marks.bursts() on the server), drawn on a canvas of their own over the map's. A crack is jagged white lines over a
// dark red edge on the held fighter's cell, gone in CRACK_MS; dust is grey specks in the map's mosaic grain spreading
// from the cell (away from a wall, with a few stone chips, when `dir` names what stopped them), gone within DUST_MS.
// Each starts at its `at` from the motion's first frame (the server put it on the first action frame or the last
// frame); a key cutting the motion short drops them (drop()), as the flames. Seeded from the effect, so every viewer
// sees the same; nothing else on the map moves.
import type { CellRect } from "./ground";
import { rng } from "./ground";

/** A `play`'s gore burst: when it starts in the motion (ms), its kind, its cell and what stopped them (dust at a wall). */
export interface BurstEffect {
  at: number;
  kind: string;
  cell: [number, number];
  dir: [number, number] | null;
}

export const CRACK_MS = 400;
export const DUST_MS = 1200;
export const GRAIN = 16; // the specks' grain: this many a cell across (the prototype's mosaic)
export const DUST_RGB = "150,140,124"; // a dust speck's colour ...
export const DUST_ALPHA = 0.55; // ... at this, fading over its life
export const CHIP_INK = "#6e665c"; // a stone chip's
export const CRACK_EDGE = "160,10,20"; // a crack's dark red edge, at 0.7 of its fade ...
export const CRACK_LINE = "255,250,240"; // ... under its white line
const TAU = Math.PI * 2;

type G = CanvasRenderingContext2D;
type Pt = [number, number];

export interface Speck {
  x: number; // where it starts (cells)
  y: number;
  vx: number; // cells a second
  vy: number;
  life: number; // ms
  size: number; // grains
  chip: boolean; // a stone chip (dust at a wall), not dust
}

export interface Planned {
  effect: BurstEffect;
  start: number; // ms on the client's clock
  lines: Pt[][]; // a crack's jagged lines (cells, from the cell's centre)
  specks: Speck[];
}

/** The seed of an effect: its kind and cell, so every viewer draws the same. */
const seedOf = (e: BurstEffect) => (e.cell[0] * 73856093) ^ (e.cell[1] * 19349663) ^ (e.kind === "crack" ? 97 : 13);

/** How long a burst lasts (ms). */
export const lasts = (e: BurstEffect) => (e.kind === "crack" ? CRACK_MS : DUST_MS);

/** A burst's plan from `start`: a crack's six jagged lines, or dust's specks (toward -dir from a wall, with chips). */
export function planBurst(effect: BurstEffect, start: number): Planned {
  const r = rng(seedOf(effect));
  const lines: Pt[][] = [];
  const specks: Speck[] = [];
  if (effect.kind === "crack") {
    for (let i = 0; i < 6; i++) {
      let [ang, x, y] = [r() * TAU, 0, 0];
      const pts: Pt[] = [[0, 0]];
      for (let s = 0; s < 4; s++) {
        ang += (r() - 0.5) * 1.1;
        const st = (0.06 + r() * 0.07) * 1.4;
        [x, y] = [x + Math.cos(ang) * st, y + Math.sin(ang) * st];
        pts.push([x, y]);
      }
      lines.push(pts);
    }
  } else {
    const wall = effect.dir && (effect.dir[0] || effect.dir[1]) ? Math.atan2(-effect.dir[1], -effect.dir[0]) : null;
    const [cx, cy] = [effect.cell[0] + 0.5, effect.cell[1] + 0.5];
    const [ox, oy] = effect.dir && wall !== null ? [cx + effect.dir[0] * 0.4, cy + effect.dir[1] * 0.4] : [cx, cy + 0.2];
    const n = wall !== null ? 14 : 18;
    for (let i = 0; i < n; i++) {
      const ang = wall !== null ? wall + (r() - 0.5) * 2.4 : r() * TAU;
      const sp = 0.4 + r() * 0.9;
      specks.push({ x: ox, y: oy, vx: Math.cos(ang) * sp, vy: Math.sin(ang) * sp, life: 600 + r() * (DUST_MS - 600), size: 1 + Math.floor(r() * 2), chip: false });
    }
    for (let i = 0; i < (wall !== null ? 4 : 0); i++) {
      const ang = wall! + (r() - 0.5) * 1.8;
      const sp = 1.2 + r() * 1.6;
      specks.push({ x: ox, y: oy, vx: Math.cos(ang) * sp * 0.4, vy: Math.sin(ang) * sp * 0.4, life: 500 + r() * 400, size: 1, chip: true });
    }
  }
  return { effect, start, lines, specks };
}

/** Where a speck is `t` ms in (it slows as it spreads), in cells. */
export function speckAt(s: Speck, t: number): Pt {
  const k = 1 - Math.exp((-3 * t) / 1000); // the prototype's drag: v e^(-3t), integrated
  return [s.x + (s.vx * k) / 3, s.y + (s.vy * k) / 3];
}

/** The bursts on their canvas, on the client's clock while one plays. */
export class BurstLayer {
  private playing: Planned[] = [];
  private running = false;
  private rect: CellRect = (c, r) => [c, r, c + 1, r + 1];
  /** The clock its effects run on, from the wall clock's ms (the motion's player's effect clock, Player.clock()). */
  clock: (now: number) => number = (now) => now;

  constructor(
    private canvas: HTMLCanvasElement,
    private schedule: (fn: (now: number) => void) => void = (fn) => requestAnimationFrame(fn),
  ) {}

  /** Where the node's cells are on the canvas. */
  setPlace(rect: CellRect): void {
    this.rect = rect;
  }

  /** Play the crack and dust of `effects` (the others are another layer's), each from `t0 + at` (on `clock`). */
  start(effects: BurstEffect[], t0: number): void {
    const mine = effects.filter((e) => (e.kind === "crack" || e.kind === "dust") && Array.isArray(e.cell));
    if (!mine.length) return;
    this.playing.push(...mine.map((e) => planBurst(e, t0 + e.at)));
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

  /** The bursts gone at once (a key cut the motion short). */
  drop(): void {
    this.playing = [];
    this.clear();
  }

  /** The bursts still to play or playing at `now`. */
  active(now: number): Planned[] {
    return this.playing.filter((p) => now < p.start + lasts(p.effect));
  }

  private clear(): void {
    const g = this.canvas.getContext("2d");
    if (!g) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  /** One frame at `now`: every burst that has started; whether one still plays. */
  draw(now: number): boolean {
    this.playing = this.active(now);
    this.clear();
    const g = this.canvas.getContext("2d");
    if (!g || !this.playing.length) return this.playing.length > 0;
    for (const p of this.playing) {
      const t = now - p.start;
      if (t < 0) continue;
      const [x0, y0, x1, y1] = this.rect(p.effect.cell[0], p.effect.cell[1]);
      const [w, h] = [x1 - x0, y1 - y0];
      const at = (x: number, y: number): Pt => [x0 + (x - p.effect.cell[0]) * w, y0 + (y - p.effect.cell[1]) * h];
      if (p.effect.kind === "crack") drawCrack(g, p, t, at, w);
      else drawDust(g, p, t, at, w / GRAIN, h / GRAIN);
    }
    return true;
  }
}

/** A crack's lines `t` ms in on `g` (`at` a point in cells on the canvas, `w` a cell's width there): white over a dark
 * red edge, fading over CRACK_MS (the 3D view draws it once, at 0, on a square of its own: map3d/scene.ts). */
export function drawCrack(g: G, p: Planned, t: number, at: (x: number, y: number) => Pt, w: number): void {
  const a = 1 - t / CRACK_MS;
  if (a <= 0) return;
  const [cx, cy] = [p.effect.cell[0] + 0.5, p.effect.cell[1] + 0.5];
  const path = (pts: Pt[]) => {
    g.beginPath();
    pts.forEach(([x, y], i) => {
      const [px, py] = at(cx + x, cy + y);
      if (i) g.lineTo(px, py);
      else g.moveTo(px, py);
    });
    g.stroke();
  };
  g.lineCap = "round";
  g.lineWidth = Math.max(1, w / 24);
  g.strokeStyle = `rgba(${CRACK_EDGE},${a * 0.7})`;
  p.lines.forEach(path);
  g.lineWidth = Math.max(1, w / 48);
  g.strokeStyle = `rgba(${CRACK_LINE},${a})`;
  p.lines.forEach(path);
}

function drawDust(g: G, p: Planned, t: number, at: (x: number, y: number) => Pt, gw: number, gh: number): void {
  for (const s of p.specks) {
    if (t >= s.life) continue;
    const [x, y] = speckAt(s, t);
    // snapped to the grain, as the mosaic's characters are
    const [px, py] = at(Math.round(x * GRAIN) / GRAIN, Math.round(y * GRAIN) / GRAIN);
    g.fillStyle = s.chip ? CHIP_INK : `rgba(${DUST_RGB},${(1 - t / s.life) * DUST_ALPHA})`;
    g.fillRect(px, py, gw * s.size, gh * s.size);
  }
}
