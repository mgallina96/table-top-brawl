// The blood of a body that lost parts (dismemberment): the stumps spurt, less with each beat, the pieces trail drops, and
// both leave a pool where they lie. Worked out from the fall and its seed alone, in steps of its own, never remembered: a
// body opened again has the same blood on the floor. It is the scene's: the fight's marks don't have it. Its time is the
// landing's: one who falls from another level bleeds on no floor on the way (bodies.ts's bledAt()).
//
// The floor is a picture of one shade's number a pixel, one of the fall's units each, the body's cell in the middle;
// bodies.ts gives the shades their colours. The numbers are the approved prototype's.
import { LEAN } from "./cards";
import { CELL, chances, FAR, FLOOR, FOOT, HALF, type Fall, type FallEntry, type Loose } from "./ragdoll";

export const SIDE = 512; // the floor's picture, in the fall's units: past the farthest a piece lies with its pool
export const SHADES = 4;
export const DRY = 3; // nothing bleeds after this, in seconds
const HZ = 1 / 60;
const RAD = Math.PI / 180;
const BEAT = 22; // the heart's, in radians a second ...
const SPENT = 0.75; // ... its last one by then
const SPURT = { limb: 5, half: 9 }; // drops a step at a beat's height
const [TRAIL_S, TRAIL] = [0.55, 0.55]; // a piece trails for this long, a drop at this share of the steps
const POOL_S = 1.8; // a pool spreads for this long, once what bleeds lies
const [LAIN, FALLEN] = [0.45, 0.85]; // ... from then on: one killed lying, one standing
const POOL = { stump: 17, piece: 8, half: 24 }; // how far it spreads
const DABS = 9; // of the pool, a step
const PULL = 420; // what brings a drop down

/** A drop in the air: its place over the floor and its speed (x east, y south, z up; the fall's units), its size and its
 * shade. */
export interface Drop {
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  size: number;
  shade: number;
}

/** One body's blood. */
export class Bleeding {
  /** A shade's number (1 to SHADES) by pixel, 0 a clean one. */
  readonly floor = new Uint8Array(SIDE * SIDE);
  drops: Drop[] = [];
  t = 0;
  done = false;
  painted = 0; // how many dabs so far: the picture changed when it did
  readonly box = [SIDE, SIDE, 0, 0]; // what of the picture they are in: from, to
  private readonly r: () => number;

  constructor(private readonly entry: FallEntry) {
    this.r = chances(entry[2] * 13 + 77);
  }

  /** The blood `t` seconds after the landing (never back); `fallAt` gives the fall then, asked for later and later times. */
  at(t: number, fallAt: (t: number) => Fall): this {
    while (!this.done && this.t + HZ <= t) this.step(fallAt);
    return this;
  }

  private step(fallAt: (t: number) => Fall): void {
    this.t += HZ;
    const fall = fallAt(this.t);
    for (const piece of fall.loose) this.bleed(fall, piece);
    this.drops = this.drops.filter((d) => this.flies(d));
    this.done = this.t >= DRY || (!this.drops.length && this.t > (fall.flat ? LAIN : FALLEN) + POOL_S);
  }

  /** A step of one piece's blood and of its stump's. */
  private bleed(fall: Fall, piece: Loose): void {
    const { r, t } = this;
    const half = piece.root === HALF;
    const { joint, end } = fall.bone[piece.root];
    const [stump, cut, tip] = [piece.stump, joint, end].map((k) => spotOf(fall, k));
    // the stump spurts, less each beat; the piece trails some, backwards
    const beat = Math.max(0, Math.sin(t * BEAT)) * Math.max(0, 1 - t / SPENT);
    for (let k = r() + (half ? SPURT.half : SPURT.limb) * beat; k >= 1; k--) this.spill(stump, [cut[0] - stump[0], cut[1] - stump[1]], 0.4 + beat);
    if (t < TRAIL_S && r() < TRAIL) this.spill(cut, [cut[0] - tip[0], cut[1] - tip[1]], 0.25);
    // then both bleed out where they lie
    const u = (t - (fall.flat ? LAIN : FALLEN)) / POOL_S;
    if (u <= 0 || u >= 1) return;
    for (const [at, size] of [[stump, half ? POOL.half : POOL.stump], [cut, half ? POOL.half : POOL.piece]] as const)
      for (let k = 0; k < DABS; k++) {
        const [a, d] = [r() * 7, Math.sqrt(r()) * size * Math.sqrt(u)];
        this.dab(at[0] + Math.cos(a) * d * 1.2, at[1] + Math.sin(a) * d * 0.9, 2 + Math.floor(r() * 2), this.shade());
      }
  }

  private spill([x, y, z]: Spot, away: [number, number], hard: number): void {
    const { r } = this;
    const a = Math.atan2(away[1], away[0]) + (r() - 0.5) * 1.1;
    const v = hard * (30 + 110 * r());
    this.drops.push({ x, y, z: Math.max(1, z), vx: Math.cos(a) * v, vy: Math.sin(a) * v, vz: 30 + 90 * r(), size: 1 + Math.floor(r() * 2.4), shade: this.shade() });
  }

  /** A drop a step on: whether it still flies (else it hit a wall, or it is on the floor). */
  private flies(d: Drop): boolean {
    d.vz -= PULL * HZ;
    d.x += d.vx * HZ;
    d.y += d.vy * HZ;
    d.z += d.vz * HZ;
    if (this.walled(d.x, d.y)) return false;
    if (d.z > 0) return true;
    this.dab(d.x, d.y, d.size + 1, d.shade);
    if (d.size > 1) this.dab(d.x + d.vx * 0.02, d.y + d.vy * 0.02, d.size, d.shade);
    return false;
  }

  private shade(): number {
    return 1 + Math.floor(this.r() * SHADES);
  }

  /** Whether a place is behind a solid cell the fall knows of: no blood goes through a wall. */
  private walled(x: number, y: number): boolean {
    const [west, north, east, south] = this.entry[5].map((free) => (free < FAR ? (free + 0.5) * CELL : Infinity));
    return x < -west || x > east || y < -north || y > south;
  }

  /** A square of `size` on the floor round (x, y). */
  private dab(x: number, y: number, size: number, shade: number): void {
    if (this.walled(x, y)) return;
    const [left, top] = [Math.round(SIDE / 2 + x - size / 2), Math.round(SIDE / 2 + y - size / 2)];
    const { box } = this;
    [box[0], box[1]] = [Math.max(0, Math.min(box[0], left)), Math.max(0, Math.min(box[1], top))];
    [box[2], box[3]] = [Math.min(SIDE, Math.max(box[2], left + size)), Math.min(SIDE, Math.max(box[3], top + size))];
    for (let v = Math.max(0, top); v < Math.min(SIDE, top + size); v++)
      this.floor.fill(shade, v * SIDE + Math.min(SIDE, Math.max(0, left)), v * SIDE + Math.min(SIDE, Math.max(0, left + size)));
    this.painted++;
  }
}

/** A place over the map: from the cell's middle, east and south, and how high, in the fall's units. */
export type Spot = [number, number, number];

/** Where a point of the fall is over the map, with the piece it is on (scene.ts's collapse() tips the card so). */
export function spotOf(fall: Fall, key: string): Spot {
  const { x, y } = fall.points[key];
  return placeOf(fall, ...fall.place(x, y, fall.pieceOf(key)), fall.liftOf(key));
}

/** Where a place of the card's plane, `lift` over it, is over the map. */
export function placeOf(fall: Fall, x: number, y: number, lift: number): Spot {
  const a = (LEAN + (90 - LEAN) * fall.tip) * RAD;
  const up = FLOOR - y;
  return [x, (fall.flat ? FLOOR / 2 : FOOT + fall.carry) - up * Math.sin(a) + lift * Math.cos(a), up * Math.cos(a) + lift * Math.sin(a)];
}
