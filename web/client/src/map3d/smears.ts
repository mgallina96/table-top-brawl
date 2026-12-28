// The blood of the bodies dragged about (map-3d-smears): what each of their parts carries, what it lays on the floor, the low
// tops and the sides of what stands, and what it wipes up of the fight's own pools. It watches the solver (drag.ts) after each
// of its steps and changes nothing of it. Kept with what the hand moved (hand.ts), outside the scene: both views draw
// the same rasters (onepool.ts's tones in 3D, mosaic.ts's characters on the flat map: smearlayer.ts), so nothing moves or comes
// back when the view switches. Nothing here is sent or saved.
//
// A level's rasters are POOL_PX pixels a cell, made for the cells touched alone, and kept by body: the thicker of two bodies'
// smears shows, and a body undone takes its own away. The fight's marks aren't touched: a body keeps the share of their blood it
// left on each pixel, and what it pushed about. Marks are told apart by when the page first had them (`epoch`): one
// made after a wipe isn't wiped by it.
import { stained, STEPS, type StainLook } from "../bloodied";
import { sceneOf } from "../gore";
import { AGE_ROUNDS, AGED, goreInks, reach, shapes, type Box, type GroundMark, type LiquidCells, type Located, type MakeCanvas, type MarkStyle } from "../ground";
import { type Bled, bledSig, pixelsOf, POOL_PX } from "../onepool";
import { WetSurface, type WetField } from "../wet";
import { PAD, STEP, type Rag, type V } from "./drag";
import { BONES, CELL, HALF } from "./ragdoll";
import { CUT_FROM, heightOf, SMALL, type Facing, type Solids } from "./solids";
import { DRIP_BY_MAT, sideKey } from "./stains";

/** The amounts, approved by eye on the change's prototype page: don't tune them without looking. */
export const SMEAR = {
  lasts: 4, // a full load, in cells of sliding
  streaks: 0.5, // the trail breaks into streaks from this load down
  width: 1, // how wide what touches lays, times its own size
  stump: 3, // the loads a stump holds
  pick: 0.05, // the blood that soaks a part, in cells of full pool
  wipe: 0.3, // the share of a pool's blood a part wipes off where it passes once
  drip: 0.25, // seconds between drops at a full load ...
  dripEnd: 1.2, // ... and near the end
  drops: 12, // drops to a full load
  hit: 2, // a print from this speed, cells a second
  spray: 5, // drops round it from this one
  print: 0.6, // the biggest print of one part, in cells
  cost: 0.2, // of a load, for a print
  runs: 0.5, // the longest run down a wall, in cells
};
const PX = POOL_PX;
const CELL_PX = PX * PX;
export const FILM = 0.22; // what no wiping takes: the floor stays stained
const WET = 0.1; // a pool this much thicker than that is one a part slides in: it lays nothing there
const FALLS = 1300 / CELL; // a drop's, cells a second each second
const RUN_S = 1.5; // the longest run's time down
const AGAIN = 0.25; // seconds between two prints of one point
const WAVE = 14; // how far ahead (pixels) a part pushes what it can't take ...
const WAVES = [0, 1, -1, 2, -2]; // ... and to its sides
const DOT = 0.71; // the least a dab reaches, in pixels: one
const SPENT = 0.004; // a load under this is none
const WIDE = 4096; // more columns than a map has

/** A colour, 0 to 255 each, and how far it ages as blood does (1; ichor and oil: 0). */
export type Ink = [number, number, number, number];

const mix = (a: Ink, b: Ink, k: number): Ink => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k, a[3] + (b[3] - a[3]) * k];
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const idOf = (c: number, r: number) => r * WIDE + c;
const cellOf = (id: number): [number, number] => [id % WIDE, Math.floor(id / WIDE)];

/** Pixels with how much blood is on each (0 to 1), its ink and the round it was laid in. */
class Raster {
  readonly much: Float32Array;
  readonly ink: Float32Array;
  readonly round: Uint16Array;

  constructor(
    readonly w = PX,
    readonly h = PX,
  ) {
    this.much = new Float32Array(w * h);
    this.ink = new Float32Array(4 * w * h);
    this.round = new Uint16Array(w * h);
  }

  put(i: number, much: number, ink: ArrayLike<number>, round: number, from = 0): void {
    this.much[i] = much;
    for (let k = 0; k < 4; k++) this.ink[4 * i + k] = ink[from + k];
    this.round[i] = round;
  }
}

/** What one body, its pieces with it, laid and wiped on a level. */
export class Laid {
  readonly floor = new Map<number, Raster>();
  readonly tops = new Map<number, Raster>();
  readonly sides = new Map<string, Raster>(); // a side's rows from the top of what stands to its foot
  /** The share of the ground's blood left on each pixel, by the epoch it was wiped in and the cell. */
  readonly left = new Map<number, Map<number, Float32Array>>();
  readonly pushed = new Map<number, Raster>(); // blood of the pools, pushed about: still pool
  /** The share left of what other bodies pushed there. */
  readonly took = new Map<string, Map<number, Float32Array>>();

  constructor(readonly key: string) {}
}

/** `map`'s value at `key`, made when there is none. */
function had<K, T>(map: Map<K, T>, key: K, made: () => T): T {
  let got = map.get(key);
  if (got === undefined) map.set(key, (got = made()));
  return got;
}
const whole = () => new Float32Array(CELL_PX).fill(1);

/** The pools of a cell as they are now, the wiping done: the ground's blood, of what there was, and what bodies pushed there. */
interface Pool {
  raw: Float32Array;
  ground: Float32Array;
  ink: Float32Array;
  pushed: Float32Array;
  by: Float32Array; // the pushed one's ink
}

/** A box of a level's floor (or a top's cell, or a side) to draw. `much` and `ink` (r, g, b a pixel, aged): the smears;
 * `ground`: what is left of the marks' blood on a pixel a body wiped (-1: none did); `pushed` and `by`: the pools' blood pushed there. */
export interface Smeared {
  much: Float32Array;
  ink: Float32Array;
  ground: Float32Array;
  pushed: Float32Array;
  by: Float32Array;
}
const blank = (n: number): Smeared => ({ much: new Float32Array(n), ink: new Float32Array(3 * n), ground: new Float32Array(n).fill(-1), pushed: new Float32Array(n), by: new Float32Array(3 * n) });

/** What a level has that a body can bleed on, wipe up or knock against: its node's fields. */
export interface Stage {
  solids: Solids;
  ground: GroundMark[];
  markStyle: MarkStyle;
  round: number;
  gore: boolean;
  overkill: boolean;
  raised: [number, number][];
  flames: [number, number][];
  cold: [number, number][];
  liquid: LiquidCells | null;
  wet: WetField | null;
}
const FIELDS = ["solids", "ground", "markStyle", "round", "gore", "overkill", "raised", "flames", "cold", "liquid", "wet"] as const;

/** A place something touches, in pixels: of the floor or of a top `high` over it (cells), or of a cell's side. */
interface Place {
  x: number;
  y: number;
  high: number;
  side: string | null;
  tall: number; // that side's height, in cells
}

export interface Drop {
  x: number; // cells, and cells a second
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  size: number; // its spot's radius, in pixels
  ink: Ink;
  of: Laid;
}

interface Run {
  side: string;
  tall: number;
  x: number;
  y: number;
  to: number;
  much: number;
  ink: Ink;
  of: Laid;
}

const TORN = "body ";
const tornId = (b: Bled) => `${TORN}${b.key} ${b.death ?? ""}`;
const markId = (m: GroundMark) => `${m[2]}:${m[3]}@${m[0]},${m[1]}`;

/** The blood of the dragged on one level. */
export class LevelSmears {
  readonly bodies = new Map<string, Laid>();
  drops: Drop[] = [];
  private runs: Run[] = [];
  rev = 0; // goes up with every change; the cells and the sides changed, by the one that changed them
  private readonly floorAt = new Map<number, number>();
  private readonly topsAt = new Map<number, number>();
  private readonly sidesAt = new Map<string, number>();
  private wipedRev = 0; // the last change of what is wiped
  sidesRev = 0;
  private stage: Stage | null = null;
  // the stage's cells by row: the height a body lies at (Infinity: it can't) and that of what stands (cells); its first cell, its columns
  private lies = new Float64Array(0);
  private stands = new Float64Array(0);
  private size = { x0: 0, z0: 0, cols: 0, rows: 0 };
  private marks: { blood: Located; id: string; ages: number }[] | null = null; // the stage's blood, drawn when first asked for
  private surface = new WetSurface(null);
  private liquid = new Set<number>();
  private readonly pools = new Map<number, Pool | null>();
  private epoch = 0;
  private wiped = false; // since this epoch began
  private known = new Set<string>();
  private readonly since = new Map<string, number>(); // the marks first had after a wipe (the others: epoch 0)
  private torn: { bled: Bled; sig: string; box: Box; pixels: number[] }[] = [];
  private scratch: CanvasRenderingContext2D | null = null;

  constructor(private readonly make: MakeCanvas) {}

  // ------------------------------------------------------------------------------------------------------ the level

  /** The level as its node has it now: what stood somewhere else or otherwise takes the blood on it away, a mark that is new is
   * whole. */
  set(s: Stage | null): void {
    const was = this.stage;
    if (s && was && FIELDS.every((k) => was[k] === s[k])) return;
    this.stage = s;
    if (!s?.gore) return this.clear();
    if (was?.solids !== s.solids) this.measure(s.solids);
    if (was && was.solids !== s.solids) this.moved(was.solids, s.solids);
    this.surface = WetSurface.keyFor(s.wet, s.raised) === this.surface.key ? this.surface : new WetSurface(s.wet, s.raised);
    this.liquid = new Set([...(s.liquid?.water ?? []), ...(s.liquid?.lava ?? [])].map(([c, r]) => idOf(c, r)));
    this.meet(s.ground.map(markId));
    this.marks = null;
    this.pools.clear();
    if (this.bodies.size) for (const id of this.wipedCells()) this.touch(id, true);
  }

  /** What the torn bodies on the level bled, as the scene has it now. */
  bled(list: Bled[]): void {
    if (list.length === this.torn.length && list.every((b, i) => b.key === this.torn[i].bled.key && bledSig(b) === this.torn[i].sig)) return;
    const was = this.torn;
    this.torn = list.map((b) => {
      const old = was.find((t) => t.bled.key === b.key && t.sig === bledSig(b));
      return old ?? { bled: { ...b }, sig: bledSig(b), ...pixelsOf(b) };
    });
    for (const t of new Set([...was, ...this.torn]))
      if (!was.includes(t) || !this.torn.includes(t)) for (let r = t.box[1]; r <= t.box[3]; r++) for (let c = t.box[0]; c <= t.box[2]; c++) this.pools.delete(idOf(c, r));
    this.meet([...this.known, ...list.map(tornId)]);
  }

  /** The marks there are now: those the last wipe never saw start an epoch of their own. A torn body's blood is known for good: the
   * scene gives it anew at each switch of view. */
  private meet(ids: string[]): void {
    const now = new Set([...ids, ...[...this.known].filter((id) => id.startsWith(TORN))]);
    for (const id of this.since.keys()) if (!now.has(id)) this.since.delete(id);
    const fresh = ids.filter((id) => !this.known.has(id));
    this.known = now;
    if (!fresh.length) return;
    if (this.wiped) [this.epoch, this.wiped] = [this.epoch + 1, false];
    if (this.epoch) for (const id of fresh) this.since.set(id, this.epoch);
  }

  /** Whether anything is laid here: the gore is on. */
  get gory(): boolean {
    return !!this.stage?.gore;
  }

  private clear(): void {
    for (const key of [...this.bodies.keys()]) this.forget(key);
    this.pools.clear();
    this.marks = null;
  }

  /** What stands is other than it was: its blood goes with it. */
  private moved(was: Solids, now: Solids): void {
    const shape = (s: Solids, c: number, r: number) => {
      const k = s.cells[r - s.at[1]]?.[c - s.at[0]] ?? 0;
      return k ? JSON.stringify(s.shapes[k - 1].slice(0, 3)) : "";
    };
    const other = (c: number, r: number) => shape(was, c, r) !== shape(now, c, r);
    for (const b of this.bodies.values()) {
      for (const id of [...b.tops.keys()])
        if (other(...cellOf(id))) {
          b.tops.delete(id);
          this.topsAt.set(id, ++this.rev);
        }
      for (const key of [...b.sides.keys()]) {
        const [c, r] = key.split(",").map(Number);
        if (!other(c, r)) continue;
        b.sides.delete(key);
        this.sidesAt.set(key, (this.sidesRev = ++this.rev));
      }
    }
    this.runs = this.runs.filter((q) => q.of.sides.has(q.side));
    for (const id of [...this.floorAt.keys()]) if (other(...cellOf(id))) this.floorAt.set(id, ++this.rev);
  }

  /** All that body `key` laid and pushed gone, what it wiped back. */
  forget(key: string): void {
    const b = this.bodies.get(key);
    if (!b) return;
    this.bodies.delete(key);
    this.drops = this.drops.filter((d) => d.of !== b);
    this.runs = this.runs.filter((q) => q.of !== b);
    for (const o of this.bodies.values()) o.took.delete(key);
    for (const id of new Set([...b.floor.keys(), ...cellsWiped(b)])) {
      this.pools.delete(id);
      this.touch(id, true);
    }
    for (const id of b.tops.keys()) this.topsAt.set(id, ++this.rev);
    for (const side of b.sides.keys()) this.sidesAt.set(side, (this.sidesRev = ++this.rev));
  }

  /** What body `key` lays goes here. */
  of(key: string): Laid {
    return had(this.bodies, key, () => new Laid(key));
  }

  private wipedCells(): Set<number> {
    return new Set([...this.bodies.values()].flatMap((b) => [...cellsWiped(b)]));
  }

  private touch(id: number, wiped = false): void {
    this.floorAt.set(id, ++this.rev);
    if (wiped) this.wipedRev = this.rev;
  }

  // ------------------------------------------------------------------------------------------------- what stands

  private measure(s: Solids): void {
    const [cols, rows] = [s.cells[0]?.length ?? 0, s.cells.length];
    this.size = { x0: s.at[0], z0: s.at[1], cols, rows };
    this.stands = Float64Array.from({ length: cols * rows }, (_, i) => heightOf(s, i % cols, Math.floor(i / cols)));
    this.lies = this.stands.map((h) => (h >= CUT_FROM ? Infinity : h));
    // open air and the stairs: a body goes on neither, and nothing stands there to be stained
    for (const [c, r] of [...(s.open ?? []), ...(s.up ?? [])]) {
      const i = (r - s.at[1]) * cols + c - s.at[0];
      [this.lies[i], this.stands[i]] = [Infinity, 0];
    }
  }

  /** A cell's number in the level's rows, -1 off the map. */
  private at(c: number, r: number): number {
    const { x0, z0, cols, rows } = this.size;
    return c < x0 || r < z0 || c >= x0 + cols || r >= z0 + rows ? -1 : (r - z0) * cols + c - x0;
  }

  /** The height a body lies at on a cell, in cells; Infinity where it can't. */
  top(c: number, r: number): number {
    const i = this.at(c, r);
    return i < 0 ? Infinity : this.lies[i];
  }

  /** The height of what stands on a cell (0: the floor, open air, a stair, off the map). */
  tall(c: number, r: number): number {
    const i = this.at(c, r);
    return i < 0 ? 0 : this.stands[i];
  }

  /** A top's own edges in its cell, from 0 to 1 (solids.ts's), and whether it shows its cell's whole drawing squeezed. */
  private edges(c: number, r: number): { x0: number; z0: number; x1: number; z1: number; squeezed: boolean } {
    const { solids: s } = this.stage!;
    const [w, d] = [c - s.at[0], r - s.at[1]];
    const k = s.cells[d]?.[w] ?? 0;
    const [height, inset] = k ? s.shapes[k - 1] : [0, 0];
    const by = (dc: number, dr: number) => (heightOf(s, w + dc, d + dr) === height ? 0 : inset);
    return { x0: by(-1, 0), z0: by(0, -1), x1: 1 - by(1, 0), z1: 1 - by(0, 1), squeezed: inset > SMALL };
  }

  // ------------------------------------------------------------------------------------------------------- laying

  /** A round dab. On the floor or a top it stays on what is as high as its middle, off the liquids and the puddles. */
  dab(of: Laid, p: Place, radius: number, much: number, ink: Ink): void {
    const near = Math.max(DOT, radius);
    if (p.side !== null) {
      const [key, tall] = [p.side, p.tall];
      const h = Math.ceil(tall * PX);
      let made = false;
      for (let y = Math.max(0, Math.floor(p.y - near)); y <= Math.min(h - 1, p.y + near); y++)
        for (let x = Math.max(0, Math.floor(p.x - near)); x <= Math.min(PX - 1, p.x + near); x++) {
          if (Math.hypot(x + 0.5 - p.x, y + 0.5 - p.y) > near) continue;
          const to = had(of.sides, key, () => new Raster(PX, h));
          const i = y * PX + x;
          if (to.much[i] >= much) continue; // the thicker stays, never the sum
          to.put(i, much, ink, this.stage!.round);
          made = true;
        }
      if (made) this.sidesAt.set(key, (this.sidesRev = ++this.rev));
      return;
    }
    const [c0, c1] = [p.x - near, p.x + near].map((v) => Math.floor(v / PX));
    const [r0, r1] = [p.y - near, p.y + near].map((v) => Math.floor(v / PX));
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) if (this.top(c, r) === p.high && !this.liquid.has(idOf(c, r))) this.dabCell(of, p, c, r, near, much, ink);
  }

  private dabCell(of: Laid, p: Place, c: number, r: number, near: number, much: number, ink: Ink): void {
    const id = idOf(c, r);
    const e = p.high > 0 ? this.edges(c, r) : null;
    const squeezed = !!e?.squeezed;
    // from a pixel of the cell to its place on the map: a squeezed top's drawing is laid on it whole
    const [kx, kz] = squeezed ? [e!.x1 - e!.x0, e!.z1 - e!.z0] : [1, 1];
    const [ox, oz] = squeezed ? [(c + e!.x0) * PX, (r + e!.z0) * PX] : [c * PX, r * PX];
    const map = p.high > 0 ? of.tops : of.floor;
    let to = map.get(id);
    let made = false;
    const [x0, x1] = [Math.max(0, Math.floor((p.x - near - ox) / kx)), Math.min(PX - 1, Math.floor((p.x + near - ox) / kx))];
    const [y0, y1] = [Math.max(0, Math.floor((p.y - near - oz) / kz)), Math.min(PX - 1, Math.floor((p.y + near - oz) / kz))];
    for (let y = y0; y <= y1; y++)
      for (let x = x0; x <= x1; x++) {
        if (Math.hypot(ox + (x + 0.5) * kx - p.x, oz + (y + 0.5) * kz - p.y) > near) continue;
        const i = y * PX + x;
        if (to && to.much[i] >= much) continue;
        if (e && !squeezed) {
          const [u, v] = [(x + 0.5) / PX, (y + 0.5) / PX];
          if (u < e.x0 || u > e.x1 || v < e.z0 || v > e.z1) continue;
        }
        if (!e && this.filmed(c, r, i)) continue;
        if (!to) map.set(id, (to = new Raster()));
        to.put(i, much, ink, this.stage!.round);
        made = true;
      }
    if (!made) return;
    if (p.high > 0) this.topsAt.set(id, ++this.rev);
    else this.touch(id);
  }

  /** Whether a pixel of the floor is under a puddle's film. */
  private filmed(c: number, r: number, i: number): boolean {
    return this.surface.any && this.surface.at(c + ((i % PX) + 0.5) / PX, r + (Math.floor(i / PX) + 0.5) / PX).kind !== null;
  }

  // -------------------------------------------------------------------------------------------------------- pools

  /** How much of the pools' blood is on a pixel of the floor. */
  poolAt(x: number, y: number): number {
    const [c, r] = [Math.floor(x / PX), Math.floor(y / PX)];
    const pool = this.pool(c, r);
    const i = (Math.floor(y) - r * PX) * PX + Math.floor(x) - c * PX;
    return pool ? pool.ground[i] + pool.pushed[i] : 0;
  }

  /** All the pools' blood there is on the cells of `box`, in pixels of a full one. */
  poolsIn([c0, r0, c1, r1]: Box): number {
    let all = 0;
    for (let r = r0; r <= r1; r++)
      for (let c = c0; c <= c1; c++) {
        const pool = this.pool(c, r);
        if (pool) for (let i = 0; i < CELL_PX; i++) all += pool.ground[i] + pool.pushed[i];
      }
    return all;
  }

  /** The blood `of` wipes off a pool with a dab that went `far` pixels along (dx, dy): `free` of it (pixels of full pool) it
   * keeps, the rest is pushed ahead as a wave, and what finds no room there stays where it was. How much it kept, and its ink. */
  wipe(of: Laid, p: Place, radius: number, far: number, dx: number, dy: number, free: number): { kept: number; ink: Ink } | null {
    if (p.high) return null; // the fight's blood is on the floor alone
    const share = 1 - Math.pow(1 - Math.min(0.99, SMEAR.wipe), far / (2 * radius));
    const near = Math.max(DOT, radius);
    const n = Math.ceil(radius);
    const from: [Pool, number, number, number][] = []; // each pixel's pool, its cell, its number there, what goes off it
    const ink: Ink = [0, 0, 0, 0];
    let all = 0;
    for (let y = Math.floor(p.y - n); y <= p.y + n; y++)
      for (let x = Math.floor(p.x - n); x <= p.x + n; x++) {
        if (Math.hypot(x + 0.5 - p.x, y + 0.5 - p.y) > near) continue;
        const [c, r] = [Math.floor(x / PX), Math.floor(y / PX)];
        const pool = this.pool(c, r);
        if (!pool) continue;
        const i = (y - r * PX) * PX + x - c * PX;
        const [g, q] = [pool.ground[i], pool.pushed[i]];
        const off = (g + q - FILM) * share;
        if (off <= 0) continue;
        from.push([pool, idOf(c, r), i, off]);
        for (let k = 0; k < 4; k++) ink[k] += (off * (g * pool.ink[4 * i + k] + q * pool.by[4 * i + k])) / (g + q);
        all += off;
      }
    if (!all) return null;
    for (let k = 0; k < 4; k++) ink[k] /= all;
    const kept = Math.min(all, free);
    let left = all - kept;
    for (let k = 1; left > 1e-4 && k <= WAVE; k++)
      for (const side of WAVES) left -= this.push(of, Math.floor(p.x + dx * (radius + k) - dy * side), Math.floor(p.y + dy * (radius + k) + dx * side), left, ink);
    const gone = (all - Math.max(0, left)) / all;
    for (const [pool, id, i, off] of from) this.take(of, pool, id, i, off * gone);
    return { kept, ink };
  }

  /** Up to `much` pushed onto a pixel of the floor: how much there was room for. */
  private push(of: Laid, x: number, y: number, much: number, ink: Ink): number {
    if (much <= 0) return 0;
    const [c, r] = [Math.floor(x / PX), Math.floor(y / PX)];
    const id = idOf(c, r);
    if (this.top(c, r) !== 0 || this.liquid.has(id)) return 0;
    const i = (y - r * PX) * PX + x - c * PX;
    if (this.filmed(c, r, i)) return 0;
    const pool = this.pool(c, r, true)!;
    const by = Math.min(much, Math.max(0, 1 - pool.ground[i] - pool.pushed[i]));
    if (!by) return 0;
    const add = (much: Float32Array, inks: Float32Array) => {
      const k = by / (much[i] + by);
      for (let j = 0; j < 4; j++) inks[4 * i + j] += (ink[j] - inks[4 * i + j]) * k;
      much[i] += by;
    };
    add(pool.pushed, pool.by);
    const own = had(of.pushed, id, () => new Raster());
    add(own.much, own.ink);
    own.round[i] = this.stage!.round;
    this.touch(id, true);
    return by;
  }

  /** `off` less on a pixel of a pool, of the ground's blood and of what each body pushed there alike. */
  private take(of: Laid, pool: Pool, id: number, i: number, off: number): void {
    const f = 1 - off / (pool.ground[i] + pool.pushed[i]);
    if (pool.ground[i]) {
      had(had(of.left, this.epoch, () => new Map()), id, whole)[i] *= f;
      pool.ground[i] *= f;
      this.wiped = true;
    }
    if (pool.pushed[i]) {
      for (const b of this.bodies.values()) {
        const theirs = b.pushed.get(id);
        if (!theirs?.much[i]) continue;
        if (b === of) theirs.much[i] *= f;
        else had(had(of.took, b.key, () => new Map()), id, whole)[i] *= f;
      }
      pool.pushed[i] *= f;
    }
    this.touch(id, true);
  }

  /** The pools of a cell as they are now (null: none; `made`: an empty one instead). */
  private pool(c: number, r: number, made = false): Pool | null {
    const id = idOf(c, r);
    let got = this.pools.get(id);
    if (got === undefined) this.pools.set(id, (got = c < 0 || r < 0 ? null : this.pooled(c, r, id)));
    if (!got && made) this.pools.set(id, (got = empty()));
    return got;
  }

  private pooled(c: number, r: number, id: number): Pool | null {
    if (!this.stage || this.liquid.has(id) || this.top(c, r) !== 0) return null;
    this.marks ??= bloodOf(this.stage);
    const marks = this.marks.filter(({ blood }) => {
      const b = reach(blood);
      return c >= b[0] && c <= b[2] && r >= b[1] && r <= b[3];
    });
    const torn = this.torn.filter(({ box: b }) => c >= b[0] && c <= b[2] && r >= b[1] && r <= b[3]);
    const pushed = [...this.bodies.values()].filter((b) => b.pushed.has(id));
    if (!marks.length && !torn.length && !pushed.length) return null;
    const pool = empty();
    const epochs = [...new Set([...this.bodies.values()].flatMap((b) => [...b.left].filter(([, at]) => at.has(id)).map(([e]) => e)))].sort((a, b) => a - b);
    let from = -1;
    for (const e of [...epochs, Infinity]) {
      const now = (key: string) => {
        const s = this.since.get(key) ?? 0;
        return s > from && s <= e;
      };
      this.lay(pool, c, r, marks.filter((m) => now(m.id)));
      for (const t of torn) if (now(tornId(t.bled))) this.pour(pool, c, r, t);
      for (const b of this.bodies.values()) {
        const left = b.left.get(e)?.get(id);
        if (left) for (let i = 0; i < CELL_PX; i++) pool.ground[i] *= left[i];
      }
      from = e;
    }
    for (let i = 0; i < CELL_PX; i++) if (pool.raw[i] && this.filmed(c, r, i)) pool.raw[i] = pool.ground[i] = 0;
    for (const b of pushed) {
      const theirs = b.pushed.get(id)!;
      const took = [...this.bodies.values()].flatMap((o) => o.took.get(b.key)?.get(id) ?? []);
      for (let i = 0; i < CELL_PX; i++) {
        const much = took.reduce((m, k) => m * k[i], theirs.much[i]);
        if (!much) continue;
        const k = much / (pool.pushed[i] + much);
        for (let j = 0; j < 4; j++) pool.by[4 * i + j] += (theirs.ink[4 * i + j] - pool.by[4 * i + j]) * k;
        pool.pushed[i] += much;
      }
    }
    return pool;
  }

  /** The blood of `marks` on a cell laid over what is there, as the floor's one stain has it. */
  private lay(pool: Pool, c: number, r: number, marks: { blood: Located; ages: number }[]): void {
    if (!marks.length) return;
    this.scratch ??= this.make(PX, PX).getContext("2d", { willReadFrequently: true })!;
    const g = this.scratch;
    // the marks one after another that age alike in one drawing
    for (let k = 0; k < marks.length; ) {
      const { ages } = marks[k];
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.clearRect(0, 0, PX, PX);
      g.setTransform(PX, 0, 0, PX, -c * PX, -r * PX);
      for (; k < marks.length && marks[k].ages === ages; k++) {
        g.globalAlpha = 1;
        g.globalCompositeOperation = "source-over";
        marks[k].blood.under(g, Infinity);
      }
      const { data } = g.getImageData(0, 0, PX, PX);
      for (let i = 0; i < CELL_PX; i++) if (data[4 * i + 3]) over(pool, i, data[4 * i + 3] / 255, [data[4 * i], data[4 * i + 1], data[4 * i + 2], ages]);
    }
  }

  private pour(pool: Pool, c: number, r: number, { bled, pixels }: { bled: Bled; pixels: number[] }): void {
    const ink: Ink = [...bled.ink, bled.ages ? 1 : 0];
    for (let k = 0; k < pixels.length; k += 2) {
      const [x, y] = [pixels[k] - c * PX, pixels[k + 1] - r * PX];
      if (x >= 0 && y >= 0 && x < PX && y < PX) over(pool, y * PX + x, 1, ink);
    }
  }

  // --------------------------------------------------------------------------------------- the drops and the runs

  /** Whether a drop falls or a run goes down. */
  get live(): boolean {
    return this.drops.length > 0 || this.runs.length > 0;
  }

  step(): void {
    if (this.drops.length) this.drops = this.drops.filter((d) => this.fall(d));
    if (!this.runs.length) return;
    this.runs = this.runs.filter((q) => {
      q.y += (SMEAR.runs * PX * STEP) / RUN_S;
      const at = { x: Math.floor(q.x) + 0.5, y: Math.floor(q.y) + 0.5, high: 0, side: q.side, tall: q.tall };
      this.dab(q.of, at, 0, q.much, q.ink);
      const more = q.y < q.to && q.y < Math.ceil(q.tall * PX) - 1;
      if (!more) this.dab(q.of, { ...at, x: q.x, y: q.y }, 1, q.much, q.ink); // its bead
      return more;
    });
  }

  private fall(d: Drop): boolean {
    d.vy -= FALLS * STEP;
    const [wc, wr] = [Math.floor(d.x), Math.floor(d.z)];
    d.x += d.vx * STEP;
    d.y += d.vy * STEP;
    d.z += d.vz * STEP;
    const [c, r] = [Math.floor(d.x), Math.floor(d.z)];
    if (this.at(c, r) < 0) return false;
    const top = this.tall(c, r);
    if (d.y > top) return true;
    if ((wc !== c || wr !== r) && this.tall(wc, wr) < top) {
      const f: Facing = wc < c ? "w" : wc > c ? "e" : wr < r ? "n" : "s";
      this.dab(d.of, this.onSide(c, r, f, d.x, Math.max(d.y, 0), d.z), d.size, 0.8, d.ink);
    } else if (this.top(c, r) < Infinity) this.dab(d.of, { x: d.x * PX, y: d.z * PX, high: this.top(c, r), side: null, tall: 0 }, d.size, 0.9, d.ink);
    return false;
  }

  run(q: Run): void {
    this.runs.push(q);
  }

  /** A place on a cell's side, left to right as it is seen from outside, down from the top of what stands. */
  onSide(c: number, r: number, f: Facing, x: number, y: number, z: number): Place {
    const tall = this.tall(c, r);
    const [a, b] = [x - c, z - r];
    const u = f === "s" ? a : f === "n" ? 1 - a : f === "e" ? 1 - b : b;
    return { x: clamp(u, 0, 0.999) * PX, y: Math.ceil(tall * PX) - y * PX, high: 0, side: sideKey(c, r, f), tall };
  }

  // ------------------------------------------------------------------------------------------------------ drawing

  /** How many cells of the floor, tops and sides hold some of what the bodies laid. */
  get holds(): [number, number, number] {
    const all = (of: (b: Laid) => Iterable<number | string>) => new Set([...this.bodies.values()].flatMap((b) => [...of(b)])).size;
    return [all((b) => [...b.floor.keys()].filter((id) => this.top(...cellOf(id)) === 0)), all((b) => b.tops.keys()), all((b) => b.sides.keys())];
  }

  /** How many cells the bodies wiped or pushed blood on. */
  get wipes(): number {
    return this.wipedCells().size;
  }

  /** The cells of the floor and those of the tops changed after `rev`. */
  changed(rev: number, of: "floor" | "tops"): [number, number][] {
    return [...(of === "floor" ? this.floorAt : this.topsAt)].filter(([, at]) => at > rev).map(([id]) => cellOf(id));
  }

  /** The cells whose tops hold some. */
  topped(): [number, number][] {
    return [...new Set([...this.bodies.values()].flatMap((b) => [...b.tops.keys()]))].map(cellOf);
  }

  /** The sides that hold some, with the change each last had. */
  sided(): [string, number][] {
    return [...new Set([...this.bodies.values()].flatMap((b) => [...b.sides.keys()]))].map((k) => [k, this.sidesAt.get(k) ?? 0]);
  }

  /** The floor of `box`, null where the bodies left it as it was. */
  floor([c0, r0, c1, r1]: Box): Smeared | null {
    let out: Smeared | null = null;
    const w = (c1 - c0 + 1) * PX;
    const wiped = this.wipedCells();
    for (let r = r0; r <= r1; r++)
      for (let c = c0; c <= c1; c++) {
        const id = idOf(c, r);
        if (!this.floorAt.has(id) || this.top(c, r) !== 0) continue;
        const n = w * (r1 - r0 + 1) * PX;
        const at = (i: number) => ((r - r0) * PX + Math.floor(i / PX)) * w + (c - c0) * PX + (i % PX);
        for (const b of this.bodies.values()) {
          const tile = b.floor.get(id);
          if (tile) this.thicker((out ??= blank(n)), tile, at);
        }
        if (!wiped.has(id)) continue;
        const pool = this.pool(c, r);
        if (!pool) continue;
        out ??= blank(n);
        for (let i = 0; i < CELL_PX; i++) {
          if (pool.ground[i] >= pool.raw[i] && !pool.pushed[i]) continue;
          const to = at(i);
          out.ground[to] = pool.ground[i];
          out.pushed[to] = pool.pushed[i];
          for (let k = 0; k < 3; k++) out.by[3 * to + k] = pool.by[4 * i + k];
        }
      }
    return out;
  }

  /** The top of a cell, on its drawing's pixels. */
  on(c: number, r: number): Smeared | null {
    let out: Smeared | null = null;
    for (const b of this.bodies.values()) {
      const tile = b.tops.get(idOf(c, r));
      if (tile) this.thicker((out ??= blank(CELL_PX)), tile, (i) => i);
    }
    return out;
  }

  /** A side as a raster of `rows` cells of pixels, its foot at the bottom. */
  side(key: string, rows: number): Smeared | null {
    let out: Smeared | null = null;
    for (const b of this.bodies.values()) {
      const tile = b.sides.get(key);
      if (tile) this.thicker((out ??= blank(CELL_PX * rows)), tile, (i) => i + (rows * PX - tile.h) * PX);
    }
    return out;
  }

  /** `tile` over `out` where it is the thicker, in its inks as old as they are. */
  private thicker(out: Smeared, tile: Raster, at: (i: number) => number): void {
    const now = this.stage?.round ?? 0;
    for (let i = 0; i < tile.much.length; i++) {
      const much = tile.much[i];
      if (!much) continue;
      const to = at(i);
      if (to < 0 || out.much[to] >= much) continue;
      out.much[to] = much;
      const old = (tile.ink[4 * i + 3] * clamp(now - tile.round[i], 0, AGE_ROUNDS)) / AGE_ROUNDS;
      for (let k = 0; k < 3; k++) out.ink[3 * to + k] = tile.ink[4 * i + k] + (AGED[k] - tile.ink[4 * i + k]) * old;
    }
  }

  /** The share left of the ground's blood on each pixel of a cell (null: all of it). */
  left(c: number, r: number): Float32Array | null {
    const id = idOf(c, r);
    if (![...this.bodies.values()].some((b) => [...b.left.values()].some((at) => at.has(id)))) return null;
    const pool = this.pool(c, r);
    return pool && pool.ground.map((much, i) => (pool.raw[i] ? much / pool.raw[i] : 1));
  }

  /** What tells one wiping of the cells of `box` from another ("": nothing is wiped there; none: anywhere). */
  leftKey(box?: Box): string {
    if (!box) return this.wipedRev ? `|wiped:${this.wipedRev}` : "";
    let most = 0;
    if (this.wipedRev)
      for (const id of this.wipedCells()) {
        const [c, r] = cellOf(id);
        if (c >= box[0] && c <= box[2] && r >= box[1] && r <= box[3]) most = Math.max(most, this.floorAt.get(id) ?? 0);
      }
    return most ? `|wiped:${most}` : "";
  }
}

const cellsWiped = (b: Laid): Set<number> => new Set([...b.pushed.keys(), ...[...b.left.values()].flatMap((at) => [...at.keys()]), ...[...b.took.values()].flatMap((at) => [...at.keys()])]);
const empty = (): Pool => ({ raw: new Float32Array(CELL_PX), ground: new Float32Array(CELL_PX), ink: new Float32Array(4 * CELL_PX), pushed: new Float32Array(CELL_PX), by: new Float32Array(4 * CELL_PX) });

/** `a` of a pixel covered in `ink`, over what is there. */
function over(pool: Pool, i: number, a: number, ink: Ink): void {
  const under = pool.ground[i] * (1 - a);
  for (let k = 0; k < 4; k++) pool.ink[4 * i + k] = (ink[k] * a + pool.ink[4 * i + k] * under) / (a + under);
  pool.ground[i] = a + under;
  pool.raw[i] = a + pool.raw[i] * (1 - a);
}

/** The marks of a level that are liquid blood, as they lie at rest. */
function bloodOf(s: Stage): { blood: Located; id: string; ages: number }[] {
  const ages = new Map(s.ground.map((m) => [markId(m), !m[10]?.gore || m[10].gore === "blood" ? 1 : 0]));
  const scene = sceneOf(s.gore, s.raised, s.flames, s.cold, s.liquid?.water ?? [], s.overkill);
  return shapes(s.ground, s.markStyle, scene, s.ground.length, s.round).flatMap((blood) => {
    if (blood.layer !== "blood" || blood.solid || !blood.cells.length) return [];
    const id = `${blood.keys[0]}@${blood.cells[0]}`;
    return [{ blood, id, ages: ages.get(id) ?? 1 }];
  });
}

// ----------------------------------------------------------------------------------------------------- a body's blood

/** What one part carries: a load from 0 to 1 and its ink; `left`: the loads its raw end still holds. */
export interface Part {
  name: string;
  load: number;
  ink: Ink;
  left: number;
}

type Touch = Place & { key: string };

/** A point of a part's skin, with a luck (the streaks) and a lane (how thick a line it draws) of its own. */
interface Point {
  part: Part;
  at: () => V;
  r: number;
  luck: number;
  lane: number;
  was: V | null;
  v: V;
  on: Touch[];
  hit: number; // when it last left a print
}

/** How a body starts: how bloody it is (0 to 1) on the parts that are (`stained`; none: all), what it bleeds, the parts that
 * end in a raw end. */
export interface Start {
  own: number;
  stained?: ReadonlySet<string>;
  look: StainLook;
  stumps: string[];
}

const LIMBS: [string, string, string, number][] = [
  ["head", "neck", "top", 9],
  ...["left", "right"].flatMap((k): [string, string, string, number][] => [
    [`${k}_upper_arm`, `${k}_shoulder`, `${k}_elbow`, 4],
    [`${k}_lower_arm`, `${k}_elbow`, `${k}_wrist`, 4],
    [`${k}_upper_leg`, `${k}_hip`, `${k}_knee`, 6],
    [`${k}_lower_leg`, `${k}_knee`, `${k}_ankle`, 5],
  ]),
];
const ALONG = 8; // the points of a limb, and as many of a part's as spend all it lays
const [DOWN, ACROSS] = [7, 6]; // a trunk's
const DRY = ["bone", "ash"];

/** A number for `key`: a body's own chances. */
function seedOf(key: string): number {
  let h = 7;
  for (let i = 0; i < key.length; i++) h = (Math.imul(h, 31) + key.charCodeAt(i)) >>> 0;
  return (h % 2147483646) + 1;
}

/** The blood of one body, or of a piece that came off one, that the hand moved. */
export class Bloody {
  readonly parts = new Map<string, Part>();
  readonly points: Point[] = [];
  private readonly own: Ink;
  private readonly runny: number; // how long its runs are, times a splash's of blood
  private seed: number;
  private wait = 0;
  private t = 0;

  /** `unit`: one of `rag`'s units, in cells. */
  constructor(
    readonly rag: Rag,
    private readonly unit: number,
    readonly level: LevelSmears,
    private readonly key: string,
    start: Start,
    style: MarkStyle,
    piece = "",
  ) {
    const { mat, colour } = start.look;
    const dry = DRY.includes(mat);
    this.seed = seedOf(key + piece);
    this.runny = dry ? 1 : (DRIP_BY_MAT[mat] ?? 1);
    const [r, g, b] = goreInks(style, colour, mat === "blood" ? "" : mat, "").blood(Infinity).match(/\d+/g)!.map(Number);
    this.own = [r, g, b, mat === "blood" ? 1 : 0];
    const part = (name: string): Part => {
      const raw = !dry && start.stumps.includes(name);
      const own = dry || (start.stained && !start.stained.has(name)) ? 0 : start.own;
      const q: Part = { name, load: raw ? 1 : own, ink: [...this.own], left: raw ? SMEAR.stump : 0 };
      this.parts.set(name, q);
      return q;
    };
    const point = (q: Part, radius: number, at: () => V) => this.points.push({ part: q, r: radius, at, luck: this.chance(), lane: this.chance(), was: null, v: [0, 0, 0], on: [], hit: -9 });
    this.trunk(part, point);
    const { p } = rag;
    for (const [name, from, to, radius] of LIMBS) {
      if (!rag.limbs.includes(name)) continue;
      const [q, e, f] = [part(name), p[from], p[to]];
      for (let i = 0; i < ALONG; i++) {
        const t = i / (ALONG - 1);
        point(q, radius, () => [e.x + (f.x - e.x) * t, e.y + (f.y - e.y) * t, e.z + (f.z - e.z) * t]);
      }
    }
  }

  /** The trunk's points between the shoulders and the hips; of a half, between those it has and the waist. */
  private trunk(part: (name: string) => Part, point: (q: Part, r: number, at: () => V) => void): void {
    const { p } = this.rag;
    const [chest, hips] = [p.left_shoulder && p.right_shoulder && p.neck, p.left_hip && p.right_hip && p.pelvis];
    if (!(chest && hips) && !(p.waist && (chest || hips))) return;
    const torso = part("torso");
    const [a, b] = chest ? [p.left_shoulder, p.right_shoulder] : [p.left_hip, p.right_hip];
    const rows = chest && hips ? DOWN : Math.ceil(DOWN / 2);
    for (let i = 0; i < rows; i++)
      for (let j = 0; j < ACROSS; j++) {
        const [t, s] = [i / (rows - 1), -0.1 + (1.2 * j) / (ACROSS - 1)];
        const w = [(1 - t) * (1 - s), (1 - t) * s, t * (1 - s), t * s];
        if (chest && hips) {
          const [c, d] = [p.left_hip, p.right_hip];
          point(torso, 5, () => [a.x * w[0] + b.x * w[1] + c.x * w[2] + d.x * w[3], a.y * w[0] + b.y * w[1] + c.y * w[2] + d.y * w[3], a.z * w[0] + b.z * w[1] + c.z * w[2] + d.z * w[3]]);
        } else {
          const k = p.waist; // as wide at the waist as at its other end
          point(torso, 5, () => {
            const side = (u: "x" | "y" | "z") => a[u] + (b[u] - a[u]) * s + (k[u] - (a[u] + b[u]) / 2) * t;
            return [side("x"), side("y"), side("z")];
          });
        }
      }
  }

  private chance(): number {
    this.seed = (this.seed * 16807) % 2147483647;
    return this.seed / 2147483647;
  }

  private get laid(): Laid {
    return this.level.of(this.key);
  }

  private spend(q: Part, by: number): void {
    q.load -= by;
    if (q.left > 0) {
      const k = Math.min(q.left, 1 - q.load);
      q.ink = mix(q.ink, this.own, k / Math.max(q.load + k, 0.01));
      q.load += k;
      q.left -= k;
    }
    if (q.load < SPENT) q.load = 0;
  }

  /** The surfaces a point at (x, y, z) (cells) touches, each by its key. */
  private touched(x: number, y: number, z: number, r: number): Touch[] {
    const { level, unit } = this;
    const out: Touch[] = [];
    const [c, w] = [Math.floor(x), Math.floor(z)];
    const top = level.top(c, w);
    if (top < Infinity && y <= top + (PAD + 1.5) * unit) out.push({ key: "flat", x: x * PX, y: z * PX, high: top, side: null, tall: 0 });
    const near = (r + 2) * unit;
    const look = (cc: number, rr: number, f: Facing, far: number) => {
      if (far > near) return;
      const tall = level.tall(cc, rr);
      if (tall > top && y < tall) {
        const at = level.onSide(cc, rr, f, x, Math.max(y, 0), z);
        out.push({ ...at, key: at.side! });
      }
    };
    look(c - 1, w, "e", x - c);
    look(c + 1, w, "w", c + 1 - x);
    look(c, w - 1, "s", z - w);
    look(c, w + 1, "n", w + 1 - z);
    return out;
  }

  /** After a step of the solver. */
  step(): void {
    const { rag, unit } = this;
    if (!rag.awake || !this.level.gory) return;
    this.t += STEP;
    const moved = new Map<Part, { far: number; n: number; wet: number }>();
    let low: { p: Point; at: V } | null = null;
    let air = true;
    for (const p of this.points) {
      const at = p.at();
      const was = p.was ?? at;
      const v = p.v; // before this step: what it hit with
      p.v = [(at[0] - was[0]) / STEP, (at[1] - was[1]) / STEP, (at[2] - was[2]) / STEP];
      p.was = at;
      const on = this.touched(at[0] * unit, at[1] * unit, at[2] * unit, p.r);
      if (on[0]?.key === "flat") air = false;
      if (!on.length && p.part.load > 0 && (!low || at[1] < low.at[1])) low = { p, at };
      for (let k = 0; k < on.length; k++) on[k] = this.meets(p, on[k], at, v, moved);
      p.on = on;
    }
    for (const [q, m] of moved) {
      const [far, share] = [m.far / m.n / PX, Math.min(1, m.n / ALONG)]; // a part lying on fewer points spends less
      const dry = (m.n - m.wet) / m.n; // what slides in a pool gives none
      if (q.load > 0 && dry) this.spend(q, (far * share * dry) / SMEAR.lasts);
    }
    if (air && low) this.drip(low.p, low.at);
  }

  /** Point `p` on a surface: a print where it hits it, a smear where it slides over it. Where it is taken to be from now on. */
  private meets(p: Point, to: Touch, at: V, v: V, moved: Map<Part, { far: number; n: number; wet: number }>): Touch {
    const { part } = p;
    const from = p.on.find((o) => o.key === to.key);
    if (!from && part.load > 0) {
      const f = to.key.slice(-1);
      const speed = (to.key === "flat" ? -v[1] : f === "s" ? -v[2] : f === "n" ? v[2] : f === "e" ? -v[0] : v[0]) * this.unit;
      if (speed >= SMEAR.hit && this.t - p.hit > AGAIN) {
        p.hit = this.t;
        this.print(p, to, speed, at, v);
      }
    }
    if (!from || from.high !== to.high) return to;
    const far = Math.hypot(to.x - from.x, to.y - from.y);
    if (far < 0.5) return from;
    if (far > PX) return to;
    const m = had(moved, part, () => ({ far: 0, n: 0, wet: 0 }));
    m.far += far;
    m.n++;
    const { level } = this;
    const size = p.r * this.unit * PX * SMEAR.width;
    const pool = to.side === null && !to.high ? level.poolAt(to.x, to.y) : 0;
    if (pool) {
      const full = SMEAR.pick * CELL_PX; // of a load, in pixels of full pool
      const got = level.wipe(this.laid, to, size, far, (to.x - from.x) / far, (to.y - from.y) / far, (1 - part.load) * full);
      if (got?.kept) {
        const by = got.kept / full;
        part.ink = mix(part.ink, got.ink, by / (part.load + by));
        part.load = Math.min(1, part.load + by);
      }
    }
    if (pool > FILM + WET) m.wet++; // where the pool is all but gone it lays its own again
    else if (part.load > 0 && p.luck < part.load / SMEAR.streaks) {
      const radius = size * (0.55 + 0.45 * part.load);
      const much = (0.15 + 0.85 * part.load) * (0.45 + 0.55 * p.lane); // each point draws a line of its own, thick or thin
      for (let i = 1, n = Math.ceil(far * 2); i <= n; i++) level.dab(this.laid, { ...to, x: from.x + ((to.x - from.x) * i) / n, y: from.y + ((to.y - from.y) * i) / n }, radius, much, part.ink);
    }
    return to;
  }

  /** A drop from the lowest bloody part, and now and then from another. */
  private drip(p: Point, at: V): void {
    const wet = [...this.parts.values()].filter((q) => q.load > 0);
    const load = Math.max(...wet.map((q) => q.load));
    this.wait += STEP;
    if (this.wait < SMEAR.dripEnd + (SMEAR.drip - SMEAR.dripEnd) * load) return;
    this.wait = 0;
    let [q, from, v] = [p.part, at, p.v];
    if (this.chance() < 0.5) {
      q = wet[Math.floor(this.chance() * wet.length)];
      const lowest = this.points.filter((o) => o.part === q).sort((a, b) => a.was![1] - b.was![1])[0];
      [from, v] = [lowest.was!, lowest.v];
    }
    this.drop(from, [v[0] * 0.6, Math.min(0, v[1]) * 0.6, v[2] * 0.6], 0.7 + 0.9 * q.load * (0.4 + 0.6 * this.chance()), q.ink);
    this.spend(q, 1 / SMEAR.drops);
  }

  /** A drop from `at` at the speed `v` (the body's units). */
  private drop(at: V, v: V, size: number, ink: Ink): void {
    const { unit: u } = this;
    this.level.drops.push({ x: at[0] * u, y: at[1] * u, z: at[2] * u, vx: v[0] * u, vy: v[1] * u, vz: v[2] * u, size, ink: [...ink], of: this.laid });
  }

  private print(p: Point, to: Touch, speed: number, at: V, v: V): void {
    const { part: q } = p;
    const flat = to.side === null;
    const hard = clamp((speed - SMEAR.hit) / 7, 0, 1);
    const n = this.points.filter((o) => o.part === q).length;
    // each point its share: together they are the part's own shape, and grow past it the harder it lands
    const radius = Math.min((SMEAR.print * PX) / 2, p.r * this.unit * PX * (0.7 + 0.5 * q.load) + hard * SMEAR.print * PX * 0.28 * (0.3 + 0.7 * this.chance()));
    const { load } = q;
    this.level.dab(this.laid, to, radius, 0.35 + 0.65 * load, q.ink);
    if (speed >= SMEAR.spray)
      for (let k = 0; k < 2; k++) {
        if (this.chance() > 0.35 + 0.4 * hard) continue;
        const [a, s] = [this.chance() * 6.283, ((0.4 + this.chance()) * speed * 0.22) / this.unit];
        this.drop([at[0], at[1] + 2, at[2]], [Math.cos(a) * s + v[0] * 0.25, flat ? 60 + 90 * this.chance() : v[1] * 0.3, Math.sin(a) * s + v[2] * 0.25], 0.6 + 0.8 * this.chance(), q.ink);
      }
    if (!flat && to.tall >= CUT_FROM && this.runny && this.chance() < 0.22 * load + 0.05)
      this.level.run({ side: to.side!, tall: to.tall, x: to.x, y: to.y + radius * 0.6, to: to.y + PX * SMEAR.runs * this.runny * (0.3 + 0.7 * this.chance()), much: 0.4 + 0.5 * load, ink: [...q.ink], of: this.laid });
    this.spend(q, SMEAR.cost / (n * 0.6));
  }
}

/** The parts that end in a raw end once `off` came off a body: each of them, and what it hung from. */
export const rawEnds = (off: string[]): string[] => [...new Set(off.flatMap((name) => (name === HALF ? ["torso"] : [name, BONES[name].parent ?? "torso"])))];

/** The level a body starts at: its coat of blood's. */
export const ownBlood = (stain: Parameters<typeof stained>[0]): number => (stain?.coats.find((c) => c.soil === "blood")?.level ?? 0) / STEPS;

/** The blood of the dragged, on every level. */
export class Smears {
  private readonly levels: LevelSmears[] = [];

  constructor(private readonly make: MakeCanvas = canvas) {}

  level(z: number): LevelSmears {
    while (this.levels.length <= z) this.levels.push(new LevelSmears(this.make));
    return this.levels[z];
  }

  forget(key: string, z: number): void {
    this.levels[z]?.forget(key);
  }

  get live(): boolean {
    return this.levels.some((l) => l.live);
  }

  step(): void {
    for (const l of this.levels) if (l.live) l.step();
  }
}

const canvas: MakeCanvas = (w, h) => {
  const c = document.createElement("canvas");
  [c.width, c.height] = [w, h];
  return c;
};
