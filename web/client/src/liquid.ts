// The liquids (liquid-surfaces): a map cell flagged WATER or LAVA drawn as a looping mosaic of characters in the
// place of its glyph, over its own background, as the ground marks are (mosaic.ts): 8 characters across a cell and 4
// lines down it, rastered at half the samples (4 x 8 a character). The looks are the ones the user picked on the
// prototype (openspec/changes/liquid-surfaces/prototype/main.ts: the water's "A · crests", the lava's "A · crust").
//
// The loop is made once per liquid for the tab, off the main thread (liquid.worker.ts), as a square of LOOP_CELLS x
// LOOP_CELLS cells whose noise wraps at its edges, so a lake of any size draws the square's cells again (col mod 8,
// row mod 8) and the cost never grows with the map: the prototype rastered every liquid cell of its map for every
// frame and froze the tab on a lake. The time loop is the prototype's cross-fade (the field at t and at t - 1 mixed,
// its contrast made up), so the last frame leads into the first. The loop holds each character's mark and a tone,
// never a colour: the ink is worked out from each cell's own background and foreground (lit, fogged, selected), so one
// loop serves every tileset. The shore is the cell's neighbours', not the square's: foam strips per side and corner.
// prefers-reduced-motion is never read: the user wants them moving.

import { ACROSS, DOT_R, DOWN } from "./icons";
import { RX, RY, mosaicOfImage } from "./mosaic";
import type { CellRect } from "./ground";

export type LiquidKind = "water" | "lava";
export const LIQUID_KINDS: LiquidKind[] = ["water", "lava"];
export const WATER = 512; // a map cell's flag: bare water (spans.py's WATER)
export const LAVA = 1024; // a map cell's flag: bare lava (spans.py's LAVA)
export const LOOP_CELLS = 8; // the loop's square: this many cells a side, repeated over the map
export const LIQUID_FRAMES = 24; // the loop's frames ...
export const LIQUID_LOOP_MS = 3000; // ... over this long (8 steps a second)
export const RIPPLE = 0.2; // a ripple's ink: the cell's background mixed this far toward its foreground ...
export const CREST = 0.46; // ... that foreground lifted toward white by up to this much on a crest
export const FOAM = 0.8; // the foam: the foreground mixed this far toward white
export const CRACK = 0.35; // the lava's crust near a crack: its foreground mixed this far toward its background
export const BUBBLE = 0.6; // a bubble: the background mixed this far toward white
export const BUBBLE_CHANCE = 0.35; // one possible bubble a cell, at this chance
export const DOTS = 1.7; // the loop's braille drawn at this times its level (a ripple is faint ink)
const LEVELS = 24; // the inks quantized to this many levels a channel, so the batches stay few on a lit map
const TONE_STEPS = 3; // a tone in four steps: 0, 1/3, 2/3, 1
const HX = RX / 2; // half samples across a cell (32)
const HY = RY / 2; // and down it (32)

/** A character of a loop: its column and line (in the loop's square, or a strip's cell), its mark, its tone (0 to
 * 1, four steps: a crest's height, a crack's nearness) and `alt` (a lava bubble). */
export interface LoopChar {
  col: number;
  row: number;
  quads?: boolean[];
  dots?: boolean[];
  level: number;
  tone: number;
  alt: boolean;
}
/** A liquid's loop: per frame its square's characters; water's foam strips too, per strip (N, E, S, W, NE, SE, SW,
 * NW) per frame, each one cell. */
export interface Loop {
  kind: LiquidKind;
  frames: LoopChar[][];
  strips: LoopChar[][][];
}

// ------------------------------------------------------------------------------------------------ the noise

function hash(ix: number, iy: number, seed: number): number {
  let h = Math.imul(ix, 374761393) ^ Math.imul(iy, 668265263) ^ Math.imul(seed, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
const fade = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);
const wrap = (a: number, p: number) => ((a % p) + p) % p;

/** A value noise whose lattice repeats every `p` units on both axes. */
function vnoise(x: number, y: number, seed: number, p: number): number {
  const [ix, iy] = [Math.floor(x), Math.floor(y)];
  const [fx, fy] = [fade(x - ix), fade(y - iy)];
  const [x0, x1, y0, y1] = [wrap(ix, p), wrap(ix + 1, p), wrap(iy, p), wrap(iy + 1, p)];
  const a = hash(x0, y0, seed);
  const b = hash(x1, y0, seed);
  const c = hash(x0, y1, seed);
  const d = hash(x1, y1, seed);
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}

/** Three octaves (x1, x2, x4), each repeating every `p` units of the first: the whole repeats every `p`. */
const fbm = (x: number, y: number, seed: number, p: number) =>
  0.6 * vnoise(x, y, seed, p) + 0.3 * vnoise(x * 2, y * 2, seed + 7, 2 * p) + 0.1 * vnoise(x * 4, y * 4, seed + 13, 4 * p);

/**
 * A field at (`x`, `y`) cells drifting by (`vx`, `vy`) cells a loop, at `t` (0 to 1) of the loop: `periods` lattice
 * units over `span` cells (so it wraps every `span` cells), seamless at t = 0 / 1 (the field at t and at t - 1
 * cross-faded, the cross-fade's contrast dip made up).
 */
export function looped(x: number, y: number, t: number, vx: number, vy: number, periods: number, seed: number, span = LOOP_CELLS): number {
  const s = span / periods; // cells a lattice unit
  const A = (u: number) => fbm((x - vx * u) / s, (y - vy * u) / s, seed, periods);
  const v = (1 - t) * A(t) + t * A(t - 1);
  return 0.5 + (v - 0.5) / Math.sqrt((1 - t) ** 2 + t ** 2);
}

const sstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const frac = (x: number) => x - Math.floor(x);

// ------------------------------------------------------------------------------------------------ the looks

/** A sample of a loop: its alpha, its tone, whether it is the other ink (a bubble, the foam). */
type Sample = [number, number, boolean];

/** The water at (`x`, `y`) cells of the square at `t`: the prototype's crests (WP's defaults): ripple lines drifting
 * over two fields, faded out in calm patches, their ink under a half (braille), their tone the crest's height. */
export function waterAt(x: number, y: number, t: number): Sample {
  const w1 = looped(x, y, t, 1.0, 0.35, 5, 1); // the prototype's scale 1.6: 8 / 1.6 = 5 periods a square
  const w2 = looped(x, y, t, -0.6, 0.7, 7, 2); // its 1.1, made 8 / 7
  const w = 0.6 * w1 + 0.4 * w2;
  const d = Math.abs(frac(w * 7) - 0.5) * 2; // 7 ripple lines across the field
  const k = (1 - sstep(0.05, 0.4, d)) * sstep(0.25, 0.65, w2);
  return [k * 0.46, k, false];
}

/** The foam at (`x`, `y`) within a cell (0 to 1) at `t`, `shore` cells from the bank: faint dots along it, its noise
 * wrapping every cell so the strips of neighbours join. */
function foamAt(x: number, y: number, t: number, shore: number): Sample {
  const reach = 0.16;
  if (shore >= reach) return [0, 0, true];
  const n = looped(x, y, t, 0.4, -0.3, 2, 3, 1);
  return [(1 - sstep(0.02, reach, shore)) * sstep(0.45, 0.7, n) * 0.46, 1, true];
}

interface Bubble {
  x: number;
  y: number;
  p: number;
}

/** The lava at (`x`, `y`) cells of the square at `t`: the prototype's crust (a dark crust split by cracks, drifting
 * slowly; the crust near a crack its tone), and the bubbles of `bubbles` swelling and popping once a loop. */
export function lavaAt(x: number, y: number, t: number, bubbles: Bubble[]): Sample {
  const c = looped(x, y, t, 0.3, 0.12, 6, 5); // the prototype's scale 1.4, made 8 / 6
  const d = Math.abs(frac(c * 2.5) - 0.5) * 2; // 0 on a crack's line
  const crack = 1 - sstep(0.12, 0.3, d);
  let out: Sample = [(1 - crack) * 0.95, d < 0.45 ? 1 : 0, false];
  const LIFE = 0.4;
  for (const b of bubbles) {
    const age = frac(t - b.p);
    if (age > LIFE) continue;
    const k = age / LIFE;
    const rad = 0.06 + 0.2 * k;
    const dist = Math.hypot(x - b.x, y - b.y);
    if (k < 0.8 ? dist < rad : Math.abs(dist - rad * 1.2) < 0.04) out = [k < 0.8 ? 0.7 + 0.3 * (dist / rad) : 0.8, 1, true];
  }
  return out;
}

/** The bubbles of the lava's square: one possible bubble a cell, at BUBBLE_CHANCE, somewhere in its middle. */
function bubblesOf(): Bubble[] {
  const out: Bubble[] = [];
  for (let r = 0; r < LOOP_CELLS; r++)
    for (let c = 0; c < LOOP_CELLS; c++)
      if (hash(c, r * 3, 41) < BUBBLE_CHANCE) out.push({ x: c + 0.25 + 0.5 * hash(c, r, 42), y: r + 0.25 + 0.5 * hash(c, r, 43), p: hash(c, r, 44) });
  return out;
}

/** Per cell of the square, the bubbles that may reach it: its own and its neighbours', across the square's edges
 * too (shifted by a square), so a bubble on the edge carries on in the next square. */
function nearBubbles(all: Bubble[]): Bubble[][] {
  const out: Bubble[][] = Array.from({ length: LOOP_CELLS * LOOP_CELLS }, () => []);
  for (let r = 0; r < LOOP_CELLS; r++)
    for (let c = 0; c < LOOP_CELLS; c++)
      for (const b of all)
        for (const ox of [-LOOP_CELLS, 0, LOOP_CELLS])
          for (const oy of [-LOOP_CELLS, 0, LOOP_CELLS]) {
            const [x, y] = [b.x + ox, b.y + oy];
            if (x > c - 0.5 && x < c + 1.5 && y > r - 0.5 && y < r + 1.5) out[r * LOOP_CELLS + c].push({ ...b, x, y });
          }
  return out;
}

// ------------------------------------------------------------------------------------------------ the raster

/** The characters of a `cols` x `rows` cells raster at half the samples, its samples from `at(x, y)` (cells). */
function rasterOf(cols: number, rows: number, at: (x: number, y: number) => Sample): LoopChar[] {
  const [W, H] = [cols * HX, rows * HY];
  const data = new Uint8ClampedArray(W * H * 4);
  for (let j = 0; j < H; j++)
    for (let i = 0; i < W; i++) {
      const [a, tone, alt] = at((i + 0.5) / HX, (j + 0.5) / HY);
      if (a <= 0) continue;
      const k = (j * W + i) * 4;
      data[k] = tone * 255; // the tone and the other ink ride in the colour: the mosaic averages them by alpha
      data[k + 1] = alt ? 255 : 0;
      data[k + 3] = a * 255;
    }
  return mosaicOfImage({ width: W, height: H, data }, 1, true).map((m) => {
    const n = parseInt(m.ink.slice(1), 16);
    const tone = Math.round((((n >> 16) & 255) / 255) * TONE_STEPS) / TONE_STEPS;
    return { col: m.col, row: m.row, quads: m.quads, dots: m.dots, level: m.level, tone, alt: ((n >> 8) & 255) > 127 };
  });
}

// the foam strips' distance to their bank, for a point of a cell (0 to 1): N, E, S, W, then the corners NE, SE,
// SW, NW (the distance to the corner)
const SHORES: ((x: number, y: number) => number)[] = [
  (_x, y) => y,
  (x) => 1 - x,
  (_x, y) => 1 - y,
  (x) => x,
  (x, y) => Math.hypot(1 - x, y),
  (x, y) => Math.hypot(1 - x, 1 - y),
  (x, y) => Math.hypot(x, 1 - y),
  (x, y) => Math.hypot(x, y),
];
/** The neighbour each strip borders: (dx, dy), in SHORES' order. */
export const STRIP_SIDES: [number, number][] = [
  [0, -1],
  [1, 0],
  [0, 1],
  [-1, 0],
  [1, -1],
  [1, 1],
  [-1, 1],
  [-1, -1],
];

/** A liquid's whole loop (its square's frames, water's foam strips), made at once: the worker's job. */
export function buildLoop(kind: LiquidKind): Loop {
  const frames: LoopChar[][] = [];
  const strips: LoopChar[][][] = kind === "water" ? SHORES.map(() => []) : [];
  const bubbles = kind === "lava" ? nearBubbles(bubblesOf()) : [];
  for (let f = 0; f < LIQUID_FRAMES; f++) {
    const t = f / LIQUID_FRAMES;
    if (kind === "water") {
      frames.push(rasterOf(LOOP_CELLS, LOOP_CELLS, (x, y) => waterAt(x, y, t)));
      SHORES.forEach((shore, i) => strips[i].push(rasterOf(1, 1, (x, y) => foamAt(x, y, t, shore(x, y)))));
    } else {
      frames.push(rasterOf(LOOP_CELLS, LOOP_CELLS, (x, y) => lavaAt(x, y, t, bubbles[Math.floor(y) * LOOP_CELLS + Math.floor(x)])));
    }
  }
  return { kind, frames, strips };
}

// ------------------------------------------------------------------------------------------------ made once a tab

/** Where a liquid's loop comes from: `done` is called with it, now or later. */
export type LoopSource = (kind: LiquidKind, done: (loop: Loop) => void) => void;

const made = new Map<LiquidKind, Loop>();
const waiting = new Map<LiquidKind, ((loop: Loop) => void)[]>();

/** The tab's loops: made once each, in a Worker where one exists (liquid.worker.ts, inlined in the bundle), else at
 * once on this thread (the tests); a failed Worker falls back to the synchronous build. */
export const tabLoops: LoopSource = (kind, done) => {
  const had = made.get(kind);
  if (had) return done(had);
  const queue = waiting.get(kind);
  if (queue) return void queue.push(done);
  waiting.set(kind, [done]);
  const arrive = (loop: Loop) => {
    made.set(kind, loop);
    const all = waiting.get(kind) ?? [];
    waiting.delete(kind);
    for (const f of all) f(loop);
  };
  if (typeof Worker === "undefined") return arrive(buildLoop(kind));
  import("./liquid.worker?worker&inline")
    .then(({ default: LiquidWorker }) => {
      const w: Worker = new LiquidWorker();
      w.onmessage = (ev: MessageEvent<Loop>) => {
        arrive(ev.data);
        w.terminate();
      };
      w.onerror = () => {
        w.terminate();
        arrive(buildLoop(kind));
      };
      w.postMessage(kind);
    })
    .catch(() => arrive(buildLoop(kind)));
};

// ------------------------------------------------------------------------------------------------ the paint

/** The liquid a cell's flags name, or null. */
export function liquidOf(flags: number): LiquidKind | null {
  return flags & WATER ? "water" : flags & LAVA ? "lava" : null;
}

/** The loop's frame at `now` (ms). */
export function frameAt(now: number): number {
  return Math.floor((((now % LIQUID_LOOP_MS) + LIQUID_LOOP_MS) % LIQUID_LOOP_MS) / (LIQUID_LOOP_MS / LIQUID_FRAMES)) % LIQUID_FRAMES;
}

type RGB = [number, number, number];
const WHITE: RGB = [255, 255, 255];
const rgbOf = (hex: string): RGB => {
  const n = parseInt(hex.replace("#", "").slice(0, 6), 16) || 0;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
const mix = (a: RGB, b: RGB, k: number): RGB => a.map((v, i) => v + (b[i] - v) * k) as RGB;
const step = 255 / (LEVELS - 1);
const hexOf = (c: RGB) =>
  `#${c
    .map((v) => Math.round(Math.min(255, Math.max(0, Math.round(v / step) * step))).toString(16).padStart(2, "0"))
    .join("")}`;

/** A character's ink on a cell of `kind` with foreground `fg` and background `bg` (#rrggbb), quantized: water's
 * ripple the background mixed RIPPLE toward the foreground lifted toward white by CREST x tone, its foam (`alt`) the
 * foreground mixed FOAM toward white; lava's crust the foreground mixed toward the background by CRACK x tone, a
 * bubble (`alt`) the background mixed BUBBLE toward white. */
export function liquidInk(kind: LiquidKind, c: Pick<LoopChar, "tone" | "alt">, fg: string, bg: string): string {
  const [f, b] = [rgbOf(fg), rgbOf(bg)];
  if (kind === "water") return hexOf(c.alt ? mix(f, WHITE, FOAM) : mix(b, mix(f, WHITE, CREST * c.tone), RIPPLE));
  return hexOf(c.alt ? mix(b, WHITE, BUBBLE) : mix(f, b, CRACK * c.tone));
}

/** A character's alpha: a block at its shade's, braille at DOTS times its level. */
export const charAlpha = (c: LoopChar) => (c.quads ? c.level : Math.min(1, DOTS * c.level));

/** The cells of a map's grid: each one's characters, fg, bg and flags. */
export interface GridLike {
  rows: [string, string, string, number][][];
}

/** One fill of a frame: its ink and alpha and the characters it draws, where (each on its cell's rounded edges). */
export interface LiquidBatch {
  ink: string;
  alpha: number;
  chars: { c: LoopChar; x: number; y: number }[]; // a character and its cell, in the node's cells
  path?: Path2D;
}

type Pathish = Pick<CanvasRenderingContext2D, "rect" | "moveTo" | "arc">;

/** A node's liquids on its canvas: the loops as they arrive, and per frame one batch per (ink, alpha) over the
 * flagged cells, built the first time the frame is shown and kept until the flagged cells, their colours or the cell
 * size change. */
export class LiquidLayer {
  private loops = new Map<LiquidKind, Loop & { byCell: LoopChar[][][] }>();
  private asked = new Set<LiquidKind>();
  private frames: (LiquidBatch[] | undefined)[] = [];
  private sig = "";
  /** The flagged cells of the last prepare(): their column, row and liquid. */
  cells: [number, number, LiquidKind][] = [];
  /** Called when a loop arrives (the map paints its cells again). */
  onReady: () => void = () => {};

  constructor(private source: LoopSource = tabLoops) {}

  /** Whether `kind`'s loop has arrived. */
  has(kind: LiquidKind): boolean {
    return this.loops.has(kind);
  }

  /** The kinds whose loop has arrived. */
  get ready(): Set<LiquidKind> {
    return new Set(this.loops.keys());
  }

  /** Ask for `kind`'s loop (once). */
  private ask(kind: LiquidKind): void {
    if (this.asked.has(kind)) return;
    this.asked.add(kind);
    this.source(kind, (loop) => {
      const byCell = loop.frames.map((chars) => {
        const cells: LoopChar[][] = Array.from({ length: LOOP_CELLS * LOOP_CELLS }, () => []);
        for (const c of chars) cells[Math.floor(c.row / DOWN) * LOOP_CELLS + Math.floor(c.col / ACROSS)].push(c);
        return cells;
      });
      this.loops.set(kind, { ...loop, byCell });
      this.frames = [];
      this.onReady();
    });
  }

  /**
   * Take `grid`'s flagged cells (`water`: the node's `liquid.water` cells, "col,row", which border no foam), asking
   * for the loops they need; returns whether any cell is flagged. The batches are dropped when the cells, their
   * colours, which loops have arrived or `size` (the cell's size and place on the canvas) changed.
   */
  prepare(grid: GridLike, water: Set<string>, size: string): boolean {
    const cells: [number, number, LiquidKind][] = [];
    const parts: string[] = [size, [...this.loops.keys()].join("+")];
    grid.rows.forEach((row, y) =>
      row.forEach((cell, x) => {
        const kind = liquidOf(cell[3]);
        if (!kind) return;
        cells.push([x, y, kind]);
        parts.push(`${x},${y},${kind},${cell[1]},${cell[2]}`);
      }),
    );
    for (const [, , kind] of cells) this.ask(kind);
    const sig = parts.join("|") + `|${[...water].join(";")}`;
    if (sig !== this.sig) {
      this.sig = sig;
      this.frames = [];
      this.water = water;
      this.grid = grid;
    }
    this.cells = cells;
    return cells.length > 0;
  }

  private water: Set<string> = new Set();
  private grid: GridLike = { rows: [] };

  /** Frame `f`'s batches over the flagged cells whose loop has arrived (built once, then kept). */
  batches(f: number): LiquidBatch[] {
    const had = this.frames[f];
    if (had) return had;
    const out = new Map<string, LiquidBatch>();
    const add = (c: LoopChar, x: number, y: number, kind: LiquidKind, fg: string, bg: string) => {
      const ink = liquidInk(kind, c, fg, bg);
      const alpha = charAlpha(c);
      const key = `${ink}|${alpha}`;
      let b = out.get(key);
      if (!b) out.set(key, (b = { ink, alpha, chars: [] }));
      b.chars.push({ c, x, y });
    };
    const isWater = (x: number, y: number) => {
      const cell = this.grid.rows[y]?.[x];
      return (cell !== undefined && liquidOf(cell[3]) === "water") || this.water.has(`${x},${y}`);
    };
    for (const [x, y, kind] of this.cells) {
      const loop = this.loops.get(kind);
      const cell = this.grid.rows[y]?.[x];
      if (!loop || !cell) continue;
      const [, fg, bg] = cell;
      const [tx, ty] = [wrap(x, LOOP_CELLS), wrap(y, LOOP_CELLS)];
      for (const c of loop.byCell[f][ty * LOOP_CELLS + tx]) add({ ...c, col: c.col - tx * ACROSS, row: c.row - ty * DOWN }, x, y, kind, fg, bg);
      if (kind !== "water") continue;
      STRIP_SIDES.forEach(([dx, dy], i) => {
        if (isWater(x + dx, y + dy)) return;
        // a corner's strip only where both its sides are water (else their strips are there already)
        if (dx && dy && !(isWater(x + dx, y) && isWater(x, y + dy))) return;
        for (const c of loop.strips[i][f]) add(c, x, y, kind, fg, bg);
      });
    }
    const list = [...out.values()];
    this.frames[f] = list;
    return list;
  }

  /** Frame `f` of the flagged cells drawn on `g` (cleared first), each character on its cell's `rect`. */
  paint(g: CanvasRenderingContext2D, rect: CellRect, f: number): void {
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.globalCompositeOperation = "source-over";
    g.clearRect(0, 0, g.canvas.width, g.canvas.height);
    const P = typeof Path2D === "undefined" ? null : Path2D;
    for (const b of this.batches(f)) {
      if (P) {
        if (!b.path) {
          const p = new P();
          trace(p, b, rect);
          b.path = p;
        }
        g.globalAlpha = b.alpha;
        g.fillStyle = b.ink;
        g.fill(b.path);
      } else {
        g.beginPath();
        trace(g, b, rect);
        g.globalAlpha = b.alpha;
        g.fillStyle = b.ink;
        g.fill();
      }
    }
    g.globalAlpha = 1;
  }
}

/** A batch's characters as shapes on `p` (drawInked()'s geometry: quadrant blocks, braille dots). */
function trace(p: Pathish, b: LiquidBatch, rect: CellRect): void {
  for (const { c: m, x, y } of b.chars) {
    const [x0, y0, x1, y1] = rect(x, y);
    const [cw, lh] = [(x1 - x0) / ACROSS, (y1 - y0) / DOWN];
    const [mx, my] = [x0 + m.col * cw, y0 + m.row * lh];
    if (m.quads) {
      m.quads.forEach((on, i) => {
        if (!on) return;
        const [qx, qy] = [mx + ((i % 2) * cw) / 2, my + ((i >> 1) * lh) / 2];
        const [bx, by] = [Math.round(qx), Math.round(qy)];
        p.rect(bx, by, Math.round(qx + cw / 2) - bx, Math.round(qy + lh / 2) - by);
      });
    } else if (m.dots) {
      const dr = Math.min(cw / 2, lh / 4) * DOT_R;
      m.dots.forEach((on, k) => {
        if (!on) return;
        const [cx, cy] = [mx + (((k % 2) + 0.5) * cw) / 2, my + (((k >> 1) + 0.5) * lh) / 4];
        p.moveTo(cx + dr, cy);
        p.arc(cx, cy, dr, 0, 2 * Math.PI);
      });
    }
  }
}

// ------------------------------------------------------------------------------------------------ the clock

/**
 * The liquids' own clock: on each display frame (`raf`) a step when the loop's frame index changes (every 125 ms),
 * none while `hidden()` (the tab hidden), until stop(). Apart from the young marks' clock; nothing goes to the server.
 */
export class LiquidClock {
  private running = false;
  private last = -1;
  steps = 0;

  constructor(
    private stepTo: (frame: number, now: number) => void,
    private raf: (fn: (now: number) => void) => void,
    private hidden: () => boolean,
  ) {}

  /** Start ticking (again: a frame shown before is stepped to at once). */
  start(): void {
    if (this.running) return;
    this.running = true;
    this.last = -1;
    const tick = (now: number) => {
      if (!this.running) return;
      if (!this.hidden()) {
        const f = frameAt(now);
        if (f !== this.last) {
          this.last = f;
          this.steps++;
          this.stepTo(f, now);
        }
      }
      this.raf(tick);
    };
    this.raf(tick);
  }

  stop(): void {
    this.running = false;
  }

  get on(): boolean {
    return this.running;
  }
}
