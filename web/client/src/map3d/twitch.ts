// What a body does by itself where it lies (map-3d-ragdoll): one down for good twitches, one lying awake stirs slowly, and the
// dead twitch for a few seconds after the kill, weaker and rarer, then never again. The movements are offsets of the joints
// from the pose the fall ended in (spine.ts bends it), never the solver's. Each starts where the one before left the joint
// and ends somewhere else, so the pose changes over time; the share of the max HP the blow took makes them stronger.
//
// The seed, the state, the share and the time since the body came to rest decide them, whatever the frames drawn: they are
// worked out one from another, forward only, and the dead's end. The numbers were tuned by eye with the user on the prototype
// (openspec: twitching-bodies, prototype/): don't change one without looking. No Math.random, no three.js; the page's clock
// comes in.
import { CELL, chances, FAR, FLOOR, FOOT, GAP, HALF, type Fall, type FallEntry, type LostEntry } from "./ragdoll";
import { bent, castOf, SPINE, type Bends, type Bent, type Cast } from "./spine";

export type State = "dead" | "out" | "awake";
/** How a body in `falls` moves, as the map node's `twitches` has it: its state, the share of the max HP the blow took, and
 * for one killed as an earlier fall left them that fall's. */
export type TwitchEntry = [state: State, share: number, first?: number];

/** The approved numbers. */
export const TWITCH = {
  most: 34, // the bend of an unconscious one's twitch at 100% damage, degrees
  least: 5, // ... a living one's at none
  every: 3, // seconds between an unconscious one's twitches, on average
  stir: 26, // the bend of an awake one's stir at 100% damage
  stirEvery: 3.5,
  throes: 5, // how long the twitches after a kill go on at 100% damage, seconds
  throesMost: 45, // their bend at 100% damage, at the start
  keep: 100, // how much of a movement stays, at the most, in % of its bend
  torso: 40, // how many of the movements take the torso, in %
  torsoBend: 90, // the torso's bend, in % of a limb's
  curve: 18, // the spine's curve a fall leaves at 100% damage, degrees
  fps: 12, // pictures a second of one body
} as const;

const [UP, BACK, AGAIN] = [0.07, 0.32, 0.17]; // a jerk: there, back, and the next of the same twitch after
const [SLOW_UP, HOLD, SLOW_BACK] = [0.8, 0.35, 1.1]; // a stir
export const SPINE_MOST = 17; // each node of the spine turns this far at the most, degrees
export const SHOULDER_MOST = 22; // ... and a collarbone
const WAVE = [0.04, 0.16]; // a jerk, a stir goes up the spine: each node this much after the one below
type Limb = [name: string, often: number, share: number]; // how often it is the one, and its share of the bend
const JERKS: Limb[] = [
  ["left_lower_arm", 3, 1], ["right_lower_arm", 3, 1], ["left_lower_leg", 2, 0.7], ["right_lower_leg", 2, 0.7],
  ["left_upper_arm", 2.2, 0.75], ["right_upper_arm", 2.2, 0.75], ["head", 1.2, 0.45],
  ["left_upper_leg", 2, 0.6], ["right_upper_leg", 2, 0.6], ["left_shoulder", 1.2, 0.6], ["right_shoulder", 1.2, 0.6],
];
const STIRS: Limb[] = [
  ["left_lower_leg", 2, 1], ["right_lower_leg", 2, 1], ["left_lower_arm", 2, 1], ["right_lower_arm", 2, 1],
  ["left_upper_arm", 2, 0.8], ["right_upper_arm", 2, 0.8], ["head", 2, 0.6],
  ["left_upper_leg", 2, 0.8], ["right_upper_leg", 2, 0.8], ["left_shoulder", 1.2, 0.7], ["right_shoulder", 1.2, 0.7],
];
const DRAWN = 0.6; // how often a thigh takes its knee along, the other way: the leg is drawn up
const TAKEN = ["left_upper_arm", "right_upper_arm", "left_shoulder", "right_shoulder", "head"]; // what the torso's jerk shakes with it
const HALVINGS = 4; // a movement into something solid is made half as wide so many times, then left out

const ease = (u: number): number => {
  const v = Math.min(1, Math.max(0, u));
  return v * v * (3 - 2 * v);
};
const clamp = (v: number, [low, high]: Range): number => Math.min(high, Math.max(low, v));
type Range = [low: number, high: number];

/** One movement of one joint: from where it was, `kick` degrees out and back, to where it stays. */
interface Move {
  at: number;
  from: number;
  to: number;
  kick: number;
  times: number;
  slow: boolean;
  before?: Move;
}
const lasts = (m: Move): number => (m.slow ? SLOW_UP + HOLD + SLOW_BACK : UP + BACK + (m.times - 1) * AGAIN);

function valueOf(m: Move, t: number): number {
  const u = t - m.at;
  if (u <= 0) return m.before ? valueOf(m.before, t) : m.from; // the one before goes on until this one starts
  if (u >= lasts(m)) return m.to;
  let v = 0;
  if (m.slow) v = u < SLOW_UP ? ease(u / SLOW_UP) : 1 - ease((u - SLOW_UP - HOLD) / SLOW_BACK);
  else
    for (let i = 0; i < m.times; i++) {
      const w = u - i * AGAIN;
      if (w > 0) v = Math.max(v, (w < UP ? w / UP : 1 - ease((w - UP) / BACK)) * (1 - 0.25 * i));
    }
  return m.from + (m.to - m.from) * ease(u / lasts(m)) + m.kick * v;
}

/** When a movement is at its widest, and when it ends. */
const marks = (m: Move): number[] => [...(m.slow ? [SLOW_UP, SLOW_UP + HOLD] : Array.from({ length: m.times }, (_, i) => UP + i * AGAIN)), lasts(m)].map((u) => m.at + u);

/** How far joint `name` may be turned from the pose `fall` has, the pose itself within it. */
function rangeOf(fall: Fall, name: string): Range {
  if (name.endsWith("shoulder")) return [-SHOULDER_MOST, SHOULDER_MOST];
  if (SPINE.includes(name)) return [-SPINE_MOST, SPINE_MOST];
  const now = fall.bend(name);
  return [Math.min(0, fall.limits[name][0] - now), Math.max(0, fall.limits[name][1] - now)];
}

/** What a body's movements start from beside its fall. */
interface Start {
  /** The share of the blow that threw it from standing: its spine took a curve (null: none did). */
  curve: number | null;
  /** The bends of an earlier fall it goes on from. */
  held?: Bends | null;
  /** Whether a pose is clear of what is solid. */
  clear?: ((bends: Bends) => boolean) | null;
}

/** The movements of one body, from its rest on. Time only goes forward. */
export class Mover {
  private moves: Record<string, Move> = {};
  private readonly limits: Record<string, Range> = {}; // from the resting pose
  private readonly gaps: () => number;
  private readonly start: Bends = {}; // the spine's curve, and what an earlier fall's movements left
  private readonly own: Set<string>; // the joints that move: what came off doesn't
  private readonly held: Bends | null;
  private readonly clear: ((bends: Bends) => boolean) | null;
  private hurt: number;
  private next: number;
  private n = 0;

  /** `fall`: at rest. */
  constructor(
    private state: State,
    private readonly seed: number,
    share: number,
    fall: Fall,
    { curve, held = null, clear = null }: Start,
  ) {
    this.hurt = Math.min(1, share);
    this.held = held;
    this.clear = clear;
    this.gaps = chances(seed * 31 + 5);
    this.next = state === "dead" ? 0.05 : this.gap();
    const gone = new Set(fall.loose.flatMap((l) => l.parts));
    const halved = gone.has(HALF);
    this.own = new Set([...JERKS.map(([name]) => name), ...SPINE].filter((name) => !gone.has(name) && !(halved && (SPINE.includes(name) || name.endsWith("shoulder")))));
    for (const name of this.own) this.limits[name] = rangeOf(fall, name);
    if (curve !== null && !halved) this.start = this.curved(Math.min(1, curve));
    for (const [name, a] of Object.entries(held ?? {})) this.start[name] = this.limits[name] ? clamp(a, this.limits[name]) : a;
  }

  /** The spine's curve, or an S, that a fall by this share leaves. */
  private curved(share: number): Bends {
    const r = chances(this.seed * 911 + 71);
    const [way, twist] = [r() < 0.5 ? -1 : 1, r() < 0.3 ? -1 : 1];
    return Object.fromEntries(
      SPINE.map((name, i) => {
        const bend = (way * (i ? 1 : twist) * TWITCH.curve * (0.25 + 0.75 * share) * (0.6 + 0.4 * r())) / SPINE.length;
        return [name, clamp(bend, [-SPINE_MOST, SPINE_MOST])];
      }),
    );
  }

  /** Another state, or another share: the pose stays, what comes next is that one's. */
  turn(state: State, share: number): void {
    [this.state, this.hurt] = [state, Math.min(1, share)];
  }

  private gap(): number {
    return (this.state === "awake" ? TWITCH.stirEvery : TWITCH.every) * (0.4 + 1.2 * this.gaps());
  }

  private now(name: string, t: number): number {
    const m = this.moves[name];
    return m ? valueOf(m, t) : (this.start[name] ?? 0);
  }

  /** A joint sent `by` degrees one way (0: the way there is more room), from `at` on; some of it stays. */
  private send(r: () => number, name: string, at: number, by: number, way: number, times: number): number {
    const slow = this.state === "awake";
    const from = this.now(name, at);
    const [low, high] = this.limits[name];
    const [down, up] = [Math.max(0, from - low), Math.max(0, high - from)];
    const go = way || (r() * (down + up) < down ? -1 : 1);
    const kick = go * Math.min(by, go < 0 ? down : up);
    // mostly on the side it went to, now and then past where it came from
    const to = clamp(from + go * by * (TWITCH.keep / 100) * (1.35 * r() - 0.35), [low, high]);
    // the two together stay within the limit too
    const most = go < 0 ? low : high;
    const over = Math.max(0, Math.max(go * from, go * to) + go * kick - go * most);
    const last = this.moves[name];
    this.moves[name] = { before: last && { ...last, before: undefined }, at, from, to, kick: kick - go * Math.min(over, Math.abs(kick)), times, slow };
    return go;
  }

  /** The next movement, at `at`: one or two limbs, and the torso in some. */
  private beat(at: number, bend: number, n: number): void {
    const r = chances(this.seed * 6151 + n * 97 + 3);
    const slow = this.state === "awake";
    const from = (slow ? STIRS : JERKS).filter(([name]) => this.own.has(name));
    if (!from.length) return;
    const pick = () => {
      let c = r() * from.reduce((s, l) => s + l[1], 0);
      return from.find((l) => (c -= l[1]) < 0) ?? from[0];
    };
    const times = slow ? 1 : 1 + Math.floor(r() * 3);
    const busy = new Set<string>();
    if (r() * 100 < TWITCH.torso && this.own.has(SPINE[0])) {
      const way = r() < 0.5 ? -1 : 1;
      const twist = r() < 0.35 ? -1 : 1;
      SPINE.forEach((name, i) => this.send(r, name, at + i * WAVE[slow ? 1 : 0], (bend * (TWITCH.torsoBend / 100) * (0.7 + 0.3 * r())) / SPINE.length, way * (i ? 1 : twist), times));
      for (const name of TAKEN) {
        if (!this.own.has(name) || r() >= 0.6) continue;
        this.send(r, name, at + 3 * WAVE[slow ? 1 : 0], bend * 0.35 * (0.5 + 0.5 * r()), 0, times);
        busy.add(name);
      }
    }
    for (let i = 0, many = r() < (slow ? 0.5 : 0.3) ? 2 : 1; i < many; i++) {
      const [name, , share] = pick();
      if (busy.has(name)) continue;
      busy.add(name);
      const go = this.send(r, name, at, bend * share * (0.7 + 0.3 * r()), 0, times);
      const knee = name.replace("upper", "lower");
      if (name.endsWith("upper_leg") && this.own.has(knee) && r() < DRAWN && !busy.has(knee)) {
        this.send(r, knee, at, bend * share * (0.9 + 0.5 * r()), -go, times);
        busy.add(knee);
      }
    }
  }

  /** beat(), half as wide until nothing of it goes into what is solid, or not at all. */
  private fitted(at: number, bend: number): void {
    const n = this.n++;
    const was = this.moves;
    for (let i = 0, by = bend; i <= HALVINGS; i++, by /= 2) {
      this.moves = { ...was };
      this.beat(at, by, n);
      if (!this.clear) return;
      const times = new Set(Object.values(this.moves).flatMap(marks).filter((t) => t > at));
      if ([...times].every((t) => this.clear!(this.all(t)))) return;
    }
    this.moves = was;
  }

  private all(t: number): Bends {
    const out: Bends = { ...this.start };
    for (const name of Object.keys(this.moves)) out[name] = this.now(name, t);
    return out;
  }

  /** How far each joint is from the pose the fall left, `t` seconds after the body came to rest (Infinity: for good, the
   * dead alone). */
  at(t: number): Bends {
    const long = TWITCH.throes * this.hurt;
    while (this.next <= t && (this.state !== "dead" || this.next < long)) {
      const at = this.next;
      if (this.state === "dead") {
        // closer together at the start, weaker and rarer to the end
        this.fitted(at, TWITCH.throesMost * this.hurt * (1 - 0.8 * (at / long)));
        this.next += (0.25 + 0.35 * this.gaps()) * (1 + 2.5 * (at / long));
      } else {
        const most = this.state === "awake" ? TWITCH.stir : TWITCH.most;
        this.fitted(at, TWITCH.least + (most - TWITCH.least) * this.hurt);
        this.next += this.gap();
      }
    }
    return this.all(t);
  }

  /** The bends as the body still falls, `share` of the way to its rest: the spine takes its curve, or an earlier fall's stay,
   * within the joints' limits in the pose `fall` has now. */
  falling(share: number, fall: Fall): Bends {
    if (!this.held) return Object.fromEntries(Object.entries(this.start).map(([name, a]) => [name, a * ease(share)]));
    return Object.fromEntries(Object.entries(this.held).map(([name, a]) => [name, this.own.has(name) ? clamp(a, rangeOf(fall, name)) : a]));
  }
}

/** Whether a pose of `fall`, at rest, keeps its joints off the solid cells `room` tells of, or as near as `start` has them. */
export function clearOf(fall: Fall, room: FallEntry[5], start: Bends): ((bends: Bends) => boolean) | null {
  if (room.every((free) => free >= FAR)) return null;
  const [west, north, east, south] = room.map((free) => (free >= FAR ? Infinity : (free + 0.5) * CELL - GAP));
  const down = fall.flat ? -FLOOR / 2 : FOOT + fall.carry - FLOOR; // from the card's plane to the map's rows
  const off = new Set(fall.loose.flatMap((l) => l.keys));
  const joints = ({ points }: Bent) => Object.entries(points).filter(([k]) => !off.has(k));
  const least = new Map(joints(bent(fall, start)).map(([k, { x, y }]) => [k, [Math.min(x, -west), Math.min(y + down, -north), Math.max(x, east), Math.max(y + down, south)]]));
  return (bends) =>
    joints(bent(fall, bends)).every(([k, { x, y }]) => {
      const [x0, y0, x1, y1] = least.get(k)!;
      return x >= x0 && x <= x1 && y + down >= y0 && y + down <= y1;
    });
}

const idOf = (entry: FallEntry): string => JSON.stringify(entry);

/** A body as its movements have it: the pose it is drawn in, and since when it lies there. */
export class Twitch {
  pictures = 0; // how many of its movements were drawn (Body.stir())
  private bends: Bends; // as last drawn at rest
  private next: Bends; // ... and as they are now
  private asked = NaN; // the time `next` is of
  private waits: number | null = null; // since when `next` isn't drawn
  private readonly cast: Cast;
  private readonly mover: Mover;
  private readonly rest: number; // how long it fell, in seconds
  private readonly from: number; // when it came to rest, on the page's clock (ms)
  readonly id: string;

  /** `make`: the fall worked out from its start, without what came off (`whole`) or as it is; `since`: seconds since it
   * started (Infinity: before the page saw it); `held`: the bends of the fall before it, as drawn. */
  constructor(
    entry: FallEntry,
    readonly lost: string,
    private readonly make: (whole?: boolean) => Fall,
    [state, share, first]: TwitchEntry,
    readonly held: Bends | null,
    since: number,
    now: number,
  ) {
    this.id = idOf(entry);
    const fall = make().at(Infinity);
    const [, , seed, , stood, , after] = entry;
    const start = { curve: stood ? share : after ? (first ?? share) : null, held };
    const still = new Mover(state, seed, share, fall, start).at(0);
    this.mover = new Mover(state, seed, share, fall, { ...start, clear: clearOf(fall, fall.room, still) });
    this.cast = held && fall.loose.length ? castOf(fall, make(true), held) : {};
    this.rest = fall.t;
    this.from = since < Infinity ? now - (since - fall.t) * 1000 : state === "dead" ? -Infinity : now;
    this.bends = this.next = still;
  }

  /** The state and the share as they are now. */
  turn([state, share]: TwitchEntry): void {
    this.mover.turn(state, share);
  }

  /** The bends at `now`, a picture's time at a time. */
  private at(now: number): Bends {
    const t = Math.max(0, Math.floor(((now - this.from) / 1000) * TWITCH.fps) / TWITCH.fps);
    if (t !== this.asked) [this.asked, this.next] = [t, this.mover.at(t)];
    return this.next;
  }

  /** Since when (ms) a new picture of the body at rest waits to be drawn, at `now`; null: it lies as it is drawn. */
  due(now: number): number | null {
    const next = this.at(now);
    if (Object.keys(next).every((name) => next[name] === (this.bends[name] ?? 0))) this.waits = null;
    else this.waits ??= now;
    return this.waits;
  }

  /** The pose of `fall` as it is drawn at `now`, falling or at rest. */
  pose(fall: Fall, now: number): Bent {
    if (!fall.still) return bent(fall, this.mover.falling(fall.t / this.rest, fall), this.cast);
    [this.bends, this.waits] = [this.at(now), null];
    return bent(fall, this.bends, this.cast);
  }

  /** The bends a death goes on from. */
  get left(): Bends {
    return this.bends;
  }
}

/** What each body on the map does by itself. The page's (kit/Map.svelte), lent to each scene it makes as the hand is
 * (hand.ts): the pose goes on over a card made again, the tactical view and a kill, and is lost with the page. */
export class Twitches {
  private readonly all = new Map<string, Twitch>();

  /** Those of `keys`, who still lie as they fell, kept: any other is forgotten. */
  keep(keys: Set<string>): void {
    for (const key of [...this.all.keys()]) if (!keys.has(key)) this.all.delete(key);
  }

  /** The movements of fighter `key`'s fall: the ones they had, or from now on the ones of a new fall, which starts in the
   * pose the one before was drawn in when it goes on from there. The rest as Twitch's. */
  of(key: string, entry: FallEntry, lost: LostEntry | null, make: (whole?: boolean) => Fall, how: TwitchEntry, since: number, now: number): Twitch {
    const [had, id, cut] = [this.all.get(key), idOf(entry), JSON.stringify(lost)];
    if (had?.id === id && had.lost === cut) return had;
    const goes = !!entry[6] && had?.id === idOf(entry[6]) && since < Infinity;
    const made = new Twitch(entry, cut, make, how, had?.id === id ? had.held : goes ? had!.left : null, since, now);
    this.all.set(key, made);
    return made;
  }
}
