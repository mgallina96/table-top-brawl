// The shoes that come off (torn-clothes): a hit knocks one off, on the living and the dead, by the rips' own seeds; a dead
// one's work loose in the hand (hand.ts) as the foot jerks, or as the body is dragged by the shoe. Off the foot a shoe is a
// thing of its own that flies, bounces and lies still. None of it is an object of the fight, or uses its dice.
//
// The numbers were approved by eye by the user (openspec: torn-clothes, design.md): port them, don't tune them. No clock and
// no Math.random: a knocked off shoe's flight is made of its rip's seed and of what stands, so it lies at the same place when
// the page is loaded again. No three.js (loose.ts draws them).
import type { Room, V } from "./drag";
import type { Rip } from "./tears";

export const FEET = ["left", "right"] as const;
const JOLT = 70; // cells a second, a second: a foot jerked harder than this works out of its shoe
const EACH = 0.045; // so much of the way for each of those over it, a second
const PULL = 0.5; // ... and for a hand that has it by the shoe, for each cell a second it moves
const FASTEST = 6; // the hand counts as this fast at most (cells a second)
const SMOOTH = 0.04; // a foot's speed is smoothed over so long (s): what lasts a hundredth of that takes no shoe off
const [KNOCK, KNOCK_LEG] = [0.012, 0.06]; // a hit's chance for a point of damage; on the foot or the shin
const HOLD = [0.7, 0.6]; // each shoe holds from 0.7 to 1.3 of the portrait's `fit`
const GRAVITY = 22; // cells a second, a second
const STILL = 0.05; // slower than this it lies still (cells a second)
const [BOUNCE, OFF_WALL, RUB, SOFT] = [0.3, 0.35, 7, 1.2]; // what a fall leaves of its speed, a wall; how the floor slows it; no bounce slower than that
const LONGEST = 3; // it lies still by then (s)
export const SHOE_STEP = 1 / 240; // a flight's step (s)

export const chance = (seed: number): number => {
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};

/** How firmly a fighter's two shoes sit, by who they are. */
export function holdsOf(fit: number, key: string): [number, number] {
  let seed = 7;
  for (const ch of key) seed = (seed * 31 + ch.charCodeAt(0)) | 0;
  return [0, 1].map((i) => fit * (HOLD[0] + HOLD[1] * chance(seed * 31 + i))) as [number, number];
}

/** A shoe a hit took off: the rip's number, its seed and the cell it names (null: they stood on none of this map). */
export interface Knock {
  rip: number;
  seed: number;
  cell: [number, number] | null;
}

/** The rip that took off each shoe, the left and the right (null: none did), of rips in their order. */
export function knocked(rips: Rip[], fit: number, slip: number, key: string): (Knock | null)[] {
  const holds = holdsOf(fit, key);
  return FEET.map((side, i) => {
    const on = [`${side}_lower_leg`, `${side}_foot`];
    const n = rips.findIndex(([, hp, seed, part]) => chance(seed * 17 + i) < (hp * (on.includes(part) ? KNOCK_LEG : KNOCK) * slip) / holds[i]);
    return n < 0 ? null : { rip: n, seed: rips[n][2], cell: rips[n][5] };
  });
}

/** The two shoes on a body in the hand: how loose each is, 1 when it is off. */
export class Fit {
  readonly loose: [number, number] = [0, 0];
  private readonly was: (V | null)[] = [null, null];
  private readonly holds: [number, number];

  constructor(fit: number, key: string, off: [boolean, boolean] = [false, false]) {
    this.holds = holdsOf(fit, key);
    off.forEach((v, i) => v && (this.loose[i] = 1));
  }

  /** `dt` seconds of foot `i` going at `v`, cells a second; `pulled`: the hand's speed, if it has it by the shoe. Whether the
   * shoe comes off. */
  feel(i: number, v: V, dt: number, slip: number, pulled = 0): boolean {
    if (this.loose[i] >= 1 || !slip) return false;
    const w = this.was[i];
    if (!w) {
      this.was[i] = [...v];
      return false;
    }
    const by = v.map((q, n) => ((q - w[n]) * dt) / SMOOTH);
    by.forEach((q, n) => (w[n] += q));
    const jolt = Math.hypot(...by) / dt;
    this.loose[i] += ((Math.max(0, jolt - JOLT) * EACH + Math.min(FASTEST, pulled) * PULL) * dt * slip) / this.holds[i];
    return this.loose[i] >= 1;
  }
}

/** A shoe off its foot, in cells over its level's floor. */
export class Loose {
  still = false;
  private t = 0;

  constructor(
    readonly at: V,
    readonly v: V,
    public turn: number,
    public spin: number,
  ) {}

  /** `dt` seconds of its flight over `room`, whose heights are in units of `room.cell` a cell. */
  step(room: Room, dt: number): void {
    if (this.still) return;
    const top = (x: number, z: number) => room.top(Math.floor(x), Math.floor(z)) / room.cell;
    const { at, v } = this;
    v[1] -= GRAVITY * dt;
    for (const n of [0, 2]) {
      const to = [...at];
      to[n] += v[n] * dt;
      if (top(to[0], to[2]) > at[1] + 0.02) v[n] *= -OFF_WALL;
      else at[n] = to[n];
    }
    at[1] += v[1] * dt;
    this.turn += this.spin * dt;
    this.t += dt;
    const under = top(at[0], at[2]);
    if (at[1] > under && this.t < LONGEST) return;
    at[1] = under === Infinity ? Math.max(0, at[1]) : under;
    v[1] = v[1] < -SOFT ? -v[1] * BOUNCE : 0;
    const k = Math.exp(-RUB * dt);
    [v[0], v[2], this.spin] = [v[0] * k, v[2] * k, this.spin * k];
    this.still = this.t >= LONGEST || (!v[1] && Math.hypot(v[0], v[2]) < STILL);
  }
}

const [FOOT_OUT, FOOT_SOUTH, FOOT_HIGH] = [0.13, 0.3, 0.1]; // a standing fighter's foot, from the middle of their cell
const [AWAY, HIGH] = [[0.8, 1.4], [2, 1.4]]; // how fast it leaves the foot, along the floor and up: from, and so much more

const SLOWER = 0.75; // one that would end farther than the next cell leaves so much slower, and again

/** The flight of a shoe a hit took off, from the foot on the rip's cell, over what stands there, to that cell or one beside
 * it; null: the rip has no cell. */
export function flightOf({ seed, cell }: Knock, foot: number, room: Room): Loose | null {
  if (!cell) return null;
  const [way, speed, up, spin] = [0, 1, 2, 3].map((n) => chance(seed * 13 + 7 * foot + n));
  const [x, z] = [cell[0] + 0.5 + (foot ? 1 : -1) * FOOT_OUT, cell[1] + 0.5 + FOOT_SOUTH];
  const under = room.top(cell[0], cell[1]) / room.cell;
  const a = way * 2 * Math.PI;
  const high = under === Infinity ? 0 : under;
  const leaving = (away: number) =>
    new Loose([x, high + FOOT_HIGH, z], [Math.cos(a) * away, HIGH[0] + HIGH[1] * up, Math.sin(a) * away], a, 5 + 7 * spin);
  let away = AWAY[0] + AWAY[1] * speed;
  const far = ({ at }: Loose) => Math.max(Math.abs(Math.floor(at[0]) - cell[0]), Math.abs(Math.floor(at[2]) - cell[1])) > 1;
  while (far(settled(leaving(away), room))) away *= SLOWER;
  return leaving(away);
}

/** ... to its rest. */
export function settled(shoe: Loose, room: Room): Loose {
  while (!shoe.still) shoe.step(room, SHOE_STEP);
  return shoe;
}

/** How a dragged body's shoes stay on: its fit, and those that came off, by foot (null: on, or a hit's). */
export class Shoes {
  readonly off: (Loose | null)[] = [null, null];
  by = -1; // the foot whose shoe the hand has it by (-1: neither's)

  constructor(
    readonly fit: Fit,
    readonly slip: number,
  ) {}

  /** The feet whose shoes the hand shook off. */
  get bare(): [boolean, boolean] {
    return [!!this.off[0], !!this.off[1]];
  }

  /** A step of the body: its points `p` (its own units, `unit` cells each), turned over just now or not. Whether a shoe came
   * off. */
  step(p: Record<string, { x: number; y: number; z: number; vx: number; vy: number; vz: number }>, unit: number, dt: number, held: boolean): boolean {
    let shed = false;
    FEET.forEach((side, i) => {
      const [q, knee] = [p[`${side}_ankle`], p[`${side}_knee`]];
      if (!q) return;
      const v = [q.vx, q.vy, q.vz].map((k) => k * unit) as V;
      if (!this.fit.feel(i, v, dt, this.slip, held && this.by === i ? Math.hypot(v[0], v[2]) : 0)) return;
      // off the way the foot points, clear of it
      const [ox, oz] = knee ? [q.x - knee.x, q.z - knee.z] : [0, 1];
      const out = 2.6 / Math.max(8, Math.hypot(ox, oz));
      this.off[i] = new Loose([q.x * unit, q.y * unit, q.z * unit], [v[0] * 0.7 + ox * out, Math.max(2, v[1] * 0.7), v[2] * 0.7 + oz * out], i * 2, 5 + i * 3);
      shed = true;
    });
    return shed;
  }

  /** The shoes that came off, a step on over what stands. */
  fly(room: Room, dt: number): void {
    for (const shoe of this.off) shoe?.step(room, dt);
  }

  get flying(): boolean {
    return this.off.some((s) => s && !s.still);
  }
}
