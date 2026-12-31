// A fallen body in the player's hand (map-3d-drag): dragged, lifted, swung, thrown and dropped, its joints in space (x
// east, y up, z south), so it bends over what it lies on and nothing of it goes into a wall. It starts from a Fall at rest
// (ragdoll.ts), whole, without what came off it, or one of the pieces: the same solver with fewer points.
//
// A second solver, not a bigger first one: every old death must keep its pose. Units: the fall's (Room.cell of them to a
// cell), seconds, fixed steps. No clock and no chance: the same drag moves a body alike.
//
// The feel was approved by the user on a page of its own (openspec: drag-the-fallen, prototype/drag.html), numbers
// included: don't tune one without looking. Pitfall, twice complained of: a way worked out afresh at each step has a pose
// where it turns over, and there the body twitches. So three ways are remembered and carried along: how a limb faces
// (`fronts`), how a part's picture looks (`looks`), and a garment's two sides, which follow the hips. Keep all three.
//
// No three.js and no canvas: dragpicture.ts draws it, hand.ts moves the mouse's end, scene.ts places it.
import type { Shown } from "./bodies";
import { NET, type Garment, type NetPoint } from "./garments";
import { BONES, HALF, type Fall, type Loose } from "./ragdoll";
import { CUT_FROM, type Solids } from "./solids";

/** The approved numbers. */
export const FEEL = {
  speed: 10, // the fastest the hand goes, cells a second
  brake: 1100, // how hard the hand starts and stops a lifted body: the less, the heavier
  haul: 1400, // ... and one on the floor
  strength: 9000, // the most it pulls, as an acceleration of the whole body
  grip: 1500, // what the floor takes of a sliding point's speed, a second
  gravity: 1300,
  stiff: 10, // how much the joints resist turning
  air: 2, // how fast a swing dies
  face: 20, // how hard it turns its front to the camera
  hoist: 3.2, // how fast it is lifted, cells a second
  carry: 2, // how high it is carried, in cells
  lean: 15, // how far from upright it hangs, toward the camera, in degrees
  toss: 9, // the fastest it is thrown, cells a second
} as const;

export type V = [number, number, number];
export const add = (a: V, b: V, k = 1): V => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
export const sub = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const dot = (a: V, b: V): number => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a: V, b: V): V => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const unit = (a: V): V => {
  const d = Math.hypot(a[0], a[1], a[2]) || 1e-9;
  return [a[0] / d, a[1] / d, a[2] / d];
};
const times = (a: V, k: number): V => [a[0] * k, a[1] * k, a[2] * k];
const clamp = (v: number, a: number, b: number): number => Math.min(b, Math.max(a, v));

export const STEP = 1 / 480; // a step, in seconds
const H = STEP;
const ROUNDS = 8;
export const PAD = 3; // a limb's half: how far over what it lies on a point stays
const RAD = Math.PI / 180;
const TILT = 38 * RAD; // the camera's (morph.ts), from straight down
const EYE: V = [0, Math.cos(TILT), Math.sin(TILT)]; // toward the camera
const UP: V = [0, 1, 0];
const WORLD: [V, V, V] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
const TOP_SPEED = 1700;
const LOOK = 12; // how fast a part's picture turns, radians a second
const FOLLOW = [120, 60] as const; // ... the trunk's while it turns over: how soon, and how fast at the most
const DRY = 220; // the joints' friction, whatever their speed
const EASE = 150; // how fast a joint past its limit comes back, degrees a second: put right at once it was flung
const EASE_OUT = 90; // ... and a part that starts inside something solid comes out of it, units a second
export const WAIST = 0.42; // where the spine bends: this share of the way from the pelvis to the neck
// a body with a back, approved by eye as FEEL was (openspec: real-backs)
const FACE = 32; // it looks at the camera, or away (lying: up or down), to within this, in degrees
const END_ON = 57; // off the floor its trunk's length is this near to square to the camera at the most (it hangs at 52)
const TURN = { slow: 7, more: 15, late: 0.35, on: 14 }; // a turn over: radians a second at its ends, and more edge on; held back, it goes on for so long (s) this fast
const HELD_SPIN = [2.5, 7] as const; // how fast it stops spinning in the hand, with no back and with one
/** ... and what a still hand takes off that spin besides (radians a second, a second), less and less up to a hand this fast (cells a second):
 * a body that lies across the hand is pushed to its side for ever, and went round like a needle. */
const STILL = { spin: 8, hand: 1 };
/** When the hand rolls a lying body over: it moves this fast (cells a second), and holds it this far off its side (degrees)
 * for so long (seconds); then not again for `rest`. */
const URGE = { speed: 1.5, angle: 30, time: 0.2, rest: 1.2 };
const SPINE = { bend: 40, turn: 28 }; // the chest against the hips, degrees
const CHEST = ["neck", "left_shoulder", "right_shoulder", "waist", "sternum"];
const HIPS = ["pelvis", "left_hip", "right_hip", "waist", "belly"];
const TRUNK = [...new Set([...CHEST, ...HIPS])];
const ABOVE = ["neck", "left_shoulder", "right_shoulder", "waist:up"]; // the fall's points of a body's upper half
const DEEP = 13; // how thick the trunk is: with all its points in one plane it bent like card
const STRAIGHT = Math.PI / 2;
// a person's weights: the trunk half of it, a leg a sixth, an arm a twentieth
const KG: Record<string, number> = {
  top: 5, neck: 4, left_shoulder: 5, right_shoulder: 5, waist: 7, sternum: 6, pelvis: 5, belly: 6, left_hip: 5.5, right_hip: 5.5,
  left_elbow: 2.2, right_elbow: 2.2, left_wrist: 1.4, right_wrist: 1.4, left_knee: 6, right_knee: 6, left_ankle: 3.2, right_ankle: 3.2,
};
const LIMBS = Object.keys(BONES).filter((name) => name !== "torso"); // each after the one it hangs from
// Each limb within a cone: about a way of the part it hangs from ([right, down, forward]), so wide (degrees). A cone has no
// pose where it turns over, as an angle measured in a plane has: that made limbs twitch.
const CONES: [name: string, about: V, half: number][] = [
  ["head", [0, -1, 0.1], 42],
  ["left_upper_arm", [-0.75, 0.35, 0.55], 100], ["right_upper_arm", [0.75, 0.35, 0.55], 100],
  ["left_upper_leg", [-0.15, 1, 0.55], 62], ["right_upper_leg", [0.15, 1, 0.55], 62],
];
// ... the elbows bend forward, the knees back, and neither past these
const BENDS: [name: string, way: number, half: number, fold: number][] = [
  ["left_lower_arm", 1, 112, 142], ["right_lower_arm", 1, 112, 142], ["left_lower_leg", -1, 110, 135], ["right_lower_leg", -1, 110, 135],
];
// the joints' resistance: how fast these pairs near or part is damped
const TIED: [string, string][] = ["left", "right"].flatMap((k): [string, string][] => {
  const o = k === "left" ? "right" : "left";
  return [
    [`${k}_knee`, `${o}_hip`], [`${k}_knee`, "waist"], [`${k}_ankle`, `${k}_hip`], [`${k}_ankle`, "pelvis"], [`${k}_elbow`, `${o}_shoulder`],
    [`${k}_elbow`, "waist"], [`${k}_wrist`, `${k}_shoulder`], [`${k}_wrist`, "neck"], ["top", `${k}_shoulder`], [`${k}_shoulder`, `${o}_hip`],
    [`${k}_shoulder`, `${k}_hip`],
  ];
});
TIED.push(["top", "waist"], ["neck", "pelvis"]);
// the places between two points that are kept off what stands: so far along, so thick
const BETWEEN: [string, string, number, number[]][] = [
  ["neck", "top", 6, [0.55]], ["pelvis", "waist", 8, [0.5]], ["waist", "neck", 8, [0.35, 0.7]],
  ...["left", "right"].flatMap((k): [string, string, number, number[]][] => [
    [`${k}_shoulder`, `${k}_elbow`, 4, [0.5]], [`${k}_elbow`, `${k}_wrist`, 4, [0.5]],
    [`${k}_hip`, `${k}_knee`, 5, [0.33, 0.67]], [`${k}_knee`, `${k}_ankle`, 4, [0.33, 0.67]],
  ]),
];

/** What stands on a level, as a body meets it: each cell's height, in the body's units. */
export class Room {
  /** `cell`: a cell's side in those units; `tops`: the heights by row, Infinity what nothing passes; `x0`, `z0`: the first
   * cell's column and row. */
  constructor(
    readonly cell: number,
    readonly cols: number,
    readonly rows: number,
    readonly tops: Float64Array,
    readonly x0 = 0,
    readonly z0 = 0,
  ) {}

  /** A level's: `solids` says what stands, not the drawing (a wall cut low still stops a body). A cell CUT_FROM tall, open
   * air, a stair and all past the map's edge are walls. */
  static of(solids: Solids, cell: number): Room {
    const [rows, cols] = [solids.cells.length, solids.cells[0]?.length ?? 0];
    const [x0, z0] = solids.at;
    const tops = new Float64Array(cols * rows);
    solids.cells.forEach((row, r) =>
      row.forEach((k, c) => {
        const h = k ? solids.shapes[k - 1][0] : 0;
        tops[r * cols + c] = h >= CUT_FROM ? Infinity : h * cell;
      }),
    );
    for (const [c, r] of [...(solids.open ?? []), ...(solids.up ?? [])]) tops[(r - z0) * cols + c - x0] = Infinity;
    return new Room(cell, cols, rows, tops, x0, z0);
  }

  /** A cell's height: Infinity for a wall. */
  top(c: number, r: number): number {
    const [x, z] = [c - this.x0, r - this.z0];
    return x < 0 || z < 0 || x >= this.cols || z >= this.rows ? Infinity : this.tops[z * this.cols + x];
  }

  /** The height at a place. */
  at(x: number, z: number): number {
    return this.top(Math.floor(x / this.cell), Math.floor(z / this.cell));
  }

  /** Whether `other` has the same heights in the cells from (`c0`, `r0`) to (`c1`, `r1`). */
  alike(other: Room, c0: number, r0: number, c1: number, r1: number): boolean {
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) if (this.top(c, r) !== other.top(c, r)) return false;
    return true;
  }
}

/** A joint in space: `w`, 1 / its weight; `on`, it lies on something; the step found it at (px, py, pz). */
export interface Point {
  key: string;
  x: number;
  y: number;
  z: number;
  w: number;
  vx: number;
  vy: number;
  vz: number;
  px: number;
  py: number;
  pz: number;
  on: number;
}
/** A place of the body kept off what stands, `r` round it: a point, or the share `t` of the way from `a` to `b`. `out`: one
 * that started inside something solid counts as this far from where it is, less and less, till it is out. */
export interface Sample {
  a: Point;
  b: Point | null;
  t: number;
  r: number;
  out: V | null;
}
/** A part in space: its joint, the T-pose's right and down as it is turned, its length's way and the way it faces, and its
 * joint in the T-pose. */
export interface Frame {
  len: V;
  o: V;
  ex: V;
  ey: V;
  face: V;
  rx: number;
  ry: number;
}
/** A garment's point: where it hung a step ago (`t...`, none at first) and what it is of the garment's net. */
export interface ClothPoint {
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  tx?: number;
  ty?: number;
  tz?: number;
  out: V | null;
  src: NetPoint;
}
/** A way remembered: how a part faced with its length at `d`. */
interface Way {
  d: V;
  face: V;
}
type Axes = [right: V, down: V, forward: V];

const pos = (q: Point): V => [q.x, q.y, q.z];
/** A way given as right, down and forward of a frame. */
const way = (f: Axes, v: V): V => [
  f[0][0] * v[0] + f[1][0] * v[1] + f[2][0] * v[2],
  f[0][1] * v[0] + f[1][1] * v[1] + f[2][1] * v[2],
  f[0][2] * v[0] + f[1][2] * v[1] + f[2][2] * v[2],
];
/** ... and back. */
const own = (f: Axes, v: V): V => [dot(v, f[0]), dot(v, f[1]), dot(v, f[2])];
/** A way `v` carried along by the shortest turn that takes `r` to `d`. */
const carried = (v: V, r: V, d: V): V => {
  const h = add(r, d);
  const k = 1 + dot(r, d);
  if (k < 0.02) return unit(add(v, d, -dot(v, d)));
  return add(add(v, h, -dot(v, h) / k), d, 2 * dot(v, r));
};
/** `v` turned about `d`, square to it, by `a` radians. */
const spun = (v: V, d: V, a: number): V => unit(add(times(v, Math.cos(a)), cross(d, v), Math.sin(a)));

/** The points of a fall that go with a piece that came off it, or (null) with the body that is left. */
function pointsOf(fall: Fall, piece: Loose | null): string[] {
  const of = ({ root, keys }: Loose) => (root === HALF ? [...keys, ...ABOVE] : keys);
  const off = new Set((piece ? [piece] : fall.loose).flatMap(of));
  return Object.keys(fall.points).filter((k) => off.has(k) === !!piece);
}

/** A body, or a piece of one, that is moved by the hand and by its weight. */
export class Rag {
  readonly pts: Point[];
  /** The points by the joints' names, a piece's cut end by that of the joint it was cut at. */
  readonly p: Record<string, Point> = {};
  readonly links: [Point, Point, number][];
  readonly samples: Sample[];
  readonly nets: { garment: Garment; points: ClothPoint[] }[];
  /** The limbs it has, each after the one it hangs from. */
  readonly limbs: string[];
  awake = false;
  /** It has a back, and a trunk to tell its sides by: it is held to the one it is on. */
  readonly backed: boolean;
  /** The side it shows, all of it: 1 its front, -1 its back. A state, that nothing but a turn over changes. */
  shows: 1 | -1;
  /** It is turning over: which way about `axis`, how much is left and how much there was, to which side, for how long it was held back. */
  over: { way: number; left: number; all: number; axis: V; to: 1 | -1; late: number } | null = null;
  private pressed = 0; // for how long the hand has been rolling it off its side, and which way
  private rested = 1; // seconds since it last turned over
  grip: [Point, number][] | null = null;
  lifting = false;
  /** Where the mouse has the hand, east and south. */
  goal: [number, number] = [0, 0];
  hand: V = [0, 0, 0];
  private hv: V = [0, 0, 0];
  private free = 9; // seconds since it was let go
  private quiet = 0;
  private lies = true;
  private ease = 1; // how much of its fold each garment has
  readonly mass: number;
  private readonly upper: Point[]; // the chest's points (none: it has no chest)
  private readonly lower: Point[]; // ... and the hips'
  private readonly trunk: Point[];
  private readonly tied: [Point, Point][];
  private readonly fronted: { name: string; low: string | null; bend: number }[]; // the limbs whose front is remembered
  private readonly fronts: Record<string, Way> = {}; // in the terms of what they hang from
  private looks: Record<string, Way> = {};
  private readonly cones: { name: string; about: V; half: number }[];
  private readonly folds: { name: string; way: number; half: number; fold: number }[];
  private readonly nearest: [Point, Point, number][]; // a folding limb's two ends, and the least between them
  private near: number[] = [];
  private readonly knees: [Point, Point] | null;
  private allowed: Record<string, number> = {};
  private measuring = false;
  private hit: V = [0, 0, 0]; // out()'s answer

  /** `fall`: at rest; `at`: what its plane's zero is on the map, east and south; `piece`: one of `fall.loose` (null: the
   * body that is left); `y`: how high over the floor it lies; `as`: how it is drawn, its own movements in it (spine.ts). */
  constructor(
    readonly fall: Fall,
    [dx, dz]: [number, number],
    public room: Room,
    readonly piece: Loose | null = null,
    y = 0,
    as: Pick<Shown, "points" | "nets" | "along"> = fall,
  ) {
    const p = this.p;
    this.shows = fall.shows;
    const mine = (name: string) => (piece ? piece.parts.includes(name) : !fall.loose.some((l) => l.parts.includes(name)));
    this.limbs = LIMBS.filter(mine);
    const cut = piece && piece.root !== HALF ? piece.root : null; // a limb or the head by itself
    this.pts = pointsOf(fall, piece).map((k) => {
      const key = k.startsWith("waist:") ? "waist" : k === piece?.keys[0] && cut ? BONES[cut].joint : k;
      const [px, py] = fall.place(as.points[k].x, as.points[k].y);
      const [x, z] = [px + dx, py + dz];
      return (p[key] = { key, x, y: PAD, z, w: 1, vx: 0, vy: 0, vz: 0, px: x, py: PAD, pz: z, on: 1 });
    });
    const [chested, hipped] = [!!p.left_shoulder && !cut, !!p.pelvis];
    const put = (key: string, y: number, x: number, z: number) => this.pts.push((p[key] = { key, x, y, z, w: 1, vx: 0, vy: 0, vz: 0, px: x, py: y, pz: z, on: 1 }));
    if (chested && hipped) {
      const mix = (k: "x" | "z") => p.pelvis[k] + WAIST * (p.neck[k] - p.pelvis[k]);
      const along = as.along?.(WAIST);
      const on = along && fall.place(...along);
      put("waist", PAD, on ? on[0] + dx : mix("x"), on ? on[1] + dz : mix("z"));
    }
    // the front of the chest and of the hips
    const front = (key: string, a: Point, b: Point) => put(key, PAD + DEEP * this.shows, (a.x + b.x) / 2, (a.z + b.z) / 2);
    if (chested) front("sternum", p.neck, p.waist);
    if (hipped) front("belly", p.pelvis, p.waist);
    for (const q of this.pts) q.w = 1 / KG[q.key];
    if (cut) p[BONES[cut].joint].w = p[BONES[cut].end].w;
    this.mass = this.pts.reduce((s, q) => s + 1 / q.w, 0);

    // how far apart the points are, from the T-pose
    const { rest: t } = fall;
    const half = (a: V, b: V): V => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, DEEP];
    const rest: Record<string, V> = Object.fromEntries(Object.entries(t).map(([k, [x, y]]): [string, V] => [k, [x, y, 0]]));
    if (chested && hipped) rest.waist = [t.pelvis[0] + WAIST * (t.neck[0] - t.pelvis[0]), t.pelvis[1] + WAIST * (t.neck[1] - t.pelvis[1]), 0];
    else if (p.waist) rest.waist = rest["waist:up"];
    if (chested) rest.sternum = half(rest.neck, rest.waist);
    if (hipped) rest.belly = half(rest.pelvis, rest.waist);
    const link = (a: string, b: string): [Point, Point, number] => [p[a], p[b], Math.hypot(rest[a][0] - rest[b][0], rest[a][1] - rest[b][1], rest[a][2] - rest[b][2])];
    const rigid = (g: string[]) => g.flatMap((a, i) => g.slice(i + 1).map((b) => link(a, b)));
    this.links = [...(chested ? rigid(CHEST) : []), ...(hipped ? rigid(HIPS) : []), ...this.limbs.map((n) => link(BONES[n].joint, BONES[n].end))];
    [this.upper, this.lower] = [chested ? CHEST.map((k) => p[k]) : [], hipped ? HIPS.map((k) => p[k]) : []];
    this.trunk = chested || hipped ? TRUNK.flatMap((k) => (p[k] ? [p[k]] : [])) : [];
    this.backed = fall.backed && this.trunk.length > 0;
    this.tied = TIED.flatMap(([a, b]): [Point, Point][] => (p[a] && p[b] ? [[p[a], p[b]]] : []));
    this.knees = p.left_knee && p.right_knee && fall.worn.knees < Infinity ? [p.left_knee, p.right_knee] : null;
    this.samples = [
      ...this.pts.map((a): Sample => ({ a, b: null, t: 0, r: a.key === "neck" || a.key === "pelvis" ? 6 : 4, out: null })),
      ...BETWEEN.flatMap(([a, b, r, ts]) => (p[a] && p[b] ? ts.map((s): Sample => ({ a: p[a], b: p[b], t: s, r, out: null })) : [])),
    ];

    // the limits, as wide as the pose it starts in needs
    this.fronted = this.limbs.flatMap((name) => {
      const upper = name.includes("_upper_");
      if (!upper && this.hangs(name)) return []; // the head and the lower limbs go with what they hang from
      const bend = BENDS.find(([n]) => BONES[n].parent === name && this.limbs.includes(n));
      return [{ name, low: bend?.[0] ?? null, bend: bend?.[1] ?? 0 }];
    });
    const [c, h] = this.halves();
    const apart = (a: V, b: V) => Math.acos(clamp(dot(a, b), -1, 1)) / RAD + 4;
    this.cones = CONES.filter(([n]) => this.limbs.includes(n) && this.hangs(n)).map(([name, about, wide]) => ({
      name,
      about: unit(about),
      half: Math.max(wide, apart(this.along(name), way(this.base(name, c, h), unit(about)))),
    }));
    this.folds = BENDS.filter(([n]) => this.limbs.includes(n) && this.hangs(n)).map(([name, w, wide, fold]) => {
      const parent = BONES[name].parent!;
      const [d, up] = [this.along(name), this.along(parent)];
      return { name, way: w, half: Math.max(wide, apart(d, times(this.front(parent, up, c, h), w))), fold: Math.max(fold, apart(d, up)) };
    });
    this.nearest = this.folds.map(({ name, fold }) => {
      const [a, m, b] = [p[BONES[BONES[name].parent!].joint], p[BONES[name].joint], p[BONES[name].end]];
      const [l, k] = [Math.hypot(a.x - m.x, a.y - m.y, a.z - m.z), Math.hypot(m.x - b.x, m.y - b.y, m.z - b.z)];
      return [a, b, Math.sqrt(l * l + k * k + 2 * l * k * Math.cos(fold * RAD))];
    });
    this.nets = !hipped ? [] : as.nets.map(({ garment, points }) => ({
      garment,
      points: points.map((q): ClothPoint => {
        const [x, z] = fall.place(q.x, q.y);
        return { x: x + dx, y: PAD, z: z + dz, vx: 0, vy: 0, vz: 0, out: null, src: q };
      }),
    }));
    // face down it lies on its front, so much higher: as far south as the camera needs to see it where the card had it
    const high = this.shows < 0 && this.trunk.length ? DEEP : 0;
    if (y || high) {
      const south = high * Math.tan(TILT);
      for (const q of this.pts) [q.y, q.z] = [(q.py += y + high), (q.pz += south)];
      for (const { points } of this.nets) for (const q of points) [q.y, q.z] = [q.y + y + high, q.z + south];
    }
    this.sunk();
  }

  // ------------------------------------------------------------ what it is made of

  /** Whether `name` hangs from another part of it (else it is a piece's first). */
  private hangs(name: string): boolean {
    const { parent } = BONES[name];
    if (parent !== "torso") return this.limbs.includes(parent!);
    return (name.endsWith("leg") ? this.lower : this.upper).length > 0;
  }

  /** The way a limb goes. */
  private along(name: string): V {
    const { joint, end } = BONES[name];
    return unit(sub(pos(this.p[end]), pos(this.p[joint])));
  }

  private axes(top: Point, low: Point, left: Point, right: Point): Axes {
    const down = unit(sub(pos(low), pos(top)));
    const face = unit(cross(down, sub(pos(right), pos(left))));
    return [cross(face, down), down, face];
  }

  /** The chest's and the hips' right, down and forward (of a half: its own twice; of a limb: the world's). */
  private halves(): [Axes, Axes] {
    const p = this.p;
    const chest = this.upper.length ? this.axes(p.neck, p.waist, p.left_shoulder, p.right_shoulder) : null;
    const hips = this.lower.length ? this.axes(p.waist, p.pelvis, p.left_hip, p.right_hip) : null;
    return [chest ?? hips ?? WORLD, hips ?? chest ?? WORLD];
  }

  /** The trunk's, the chest and the hips together. */
  axesNow(): Axes {
    return this.both(...this.halves());
  }

  private both(a: Axes, b: Axes): Axes {
    if (a === b) return a;
    const down = unit(add(a[1], b[1]));
    const f = add(a[2], b[2]);
    const face = unit(add(f, down, -dot(f, down)));
    return [cross(face, down), down, face];
  }

  /** What a limb hangs from, of the two halves (a piece's first part: the world). */
  private base(name: string, c: Axes, h: Axes): Axes {
    return !this.hangs(name) ? WORLD : name.endsWith("leg") ? h : c;
  }

  /** Its middle, by weight: the trunk's, or the whole of a piece with none. */
  middle(): V {
    let [m, all]: [V, number] = [[0, 0, 0], 0];
    for (const q of this.trunk.length ? this.trunk : this.pts) [m, all] = [add(m, pos(q), 1 / q.w), all + 1 / q.w];
    return [m[0] / all, m[1] / all, m[2] / all];
  }

  // ------------------------------------------------------------ how its parts face

  /** The way the front of a limb looks, its length being `d`. It is remembered, and goes along as the limb moves: worked out
   * afresh from the trunk it has no answer for a limb pointing away from where it hangs in the T-pose (a leg straight
   * up), and turned over there at every step. */
  private front(name: string, d: V, c: Axes, h: Axes): V {
    const f = this.base(name, c, h);
    const was = (this.fronts[name] ??= this.fresh(name, d, f));
    return carried(way(f, was.face), way(f, was.d), d);
  }

  private fresh(name: string, d: V, f: Axes): Way {
    // a piece by itself lies as the fall left it: looking up, or down
    const face = f === WORLD ? times(unit(add(UP, d, -dot(UP, d))), this.shows) : this.neutral(name, d, f).face;
    return { d: own(f, d), face: own(f, face) };
  }

  /** Where a limb faces with no twist, and how sure that is. */
  private neutral(name: string, d: V, f: Axes): { face: V; sure: number } {
    const a = this.fall.restAngle[name] - STRAIGHT;
    const r = way(f, [-Math.sin(a), Math.cos(a), 0]);
    return { face: carried(f[2], r, d), sure: clamp((1 + dot(r, d)) / 0.6, 0, 1) };
  }

  /** Once a step: a limb turns about its length to where its knee or elbow bends, as far as a hip or a shoulder lets it. */
  private twists(): void {
    const [c, h] = this.halves();
    for (const { name, low, bend } of this.fronted) {
      const f = this.base(name, c, h);
      const d = this.along(name);
      let face = this.front(name, d, c, h);
      const angle = (to: V) => Math.atan2(dot(cross(face, to), d), dot(face, to));
      if (low) {
        const shin = this.along(low);
        const bent = times(add(shin, d, -dot(shin, d)), bend);
        const size = Math.hypot(...bent);
        if (size > 1e-3) face = spun(face, d, clamp(angle(bent), -1, 1) * Math.min(1, 40 * size * size * H));
      }
      if (f !== WORLD) {
        const { face: mid, sure } = this.neutral(name, d, f);
        const off = angle(mid);
        const most = (60 + 120 * (1 - sure)) * RAD;
        if (Math.abs(off) > most) face = spun(face, d, Math.sign(off) * Math.min(Math.abs(off) - most, 6 * H));
      }
      this.fronts[name] = { d: own(f, d), face: own(f, face) };
    }
  }

  /** The parts in space as they truly are turned. */
  private turned(): Record<string, Frame> {
    const out: Record<string, Frame> = {};
    const { rest, restAngle } = this.fall;
    const p = this.p;
    const [c, h] = this.halves();
    const spine = Math.atan2(rest.pelvis[1] - rest.neck[1], rest.pelvis[0] - rest.neck[0]);
    if (this.upper.length) out.chest = framed(pos(p.neck), c[1], c[2], spine, rest.neck);
    if (this.lower.length) out.hips = framed(pos(p.pelvis), h[1], h[2], spine, rest.pelvis);
    for (const name of this.limbs) {
      const { joint, parent } = BONES[name];
      const a = restAngle[name];
      const d = this.along(name);
      const hung = this.hangs(name);
      let face: V;
      if (!hung || name.includes("_upper_")) face = this.front(name, d, c, h);
      else {
        const from = parent === "torso" ? out.chest : out[parent!];
        face = carried(from.face, add(times(from.ex, Math.cos(a)), from.ey, Math.sin(a)), d); // along from its way in the T-pose
      }
      out[name] = framed(pos(p[joint]), d, face, a, rest[joint]);
    }
    return out;
  }

  /** The parts as the picture has them: a limb never edge on (it is round, its picture is flat), each looking the way its
   * picture last did. `aims`: the way each should look instead. */
  frames(truly = this.turned(), aims = false): Record<string, Frame> {
    const out: Record<string, Frame> = {};
    for (const [name, f] of Object.entries(truly)) {
      const was = aims ? undefined : this.looks[name];
      const face = was ? carried(was.face, was.d, f.len) : seen(f.face, f.len, this.least(name), this.shows);
      out[name] = framed(f.o, f.len, face, this.fall.restAngle[name] ?? this.spineAngle, [f.rx, f.ry]);
    }
    return out;
  }

  private get spineAngle(): number {
    const { rest } = this.fall;
    return Math.atan2(rest.pelvis[1] - rest.neck[1], rest.pelvis[0] - rest.neck[0]);
  }

  /** Once a step: each part's picture turns toward the way it should look, no faster than the eye follows. */
  private turnLooks(truly: Record<string, Frame>): void {
    const swapped = this.passes();
    for (const [name, { len: d, face: way }] of Object.entries(truly)) {
      const flat = this.over && LEAST[name]; // turning over: as it truly is, through edge on and out the other side
      const aim = flat ? way : seen(way, d, this.least(name), this.shows);
      let was = this.looks[name];
      if (was && swapped && !LEAST[name]) was = { d, face: mirrored(carried(was.face, was.d, d), d) }; // a limb is round: its other side at once
      const face = was ? carried(was.face, was.d, d) : aim;
      const off = Math.atan2(dot(cross(face, aim), d), dot(face, aim));
      const [soon, most] = flat ? FOLLOW : [30, LOOK];
      this.looks[name] = { d, face: spun(face, d, Math.sign(off) * Math.min(Math.abs(off) * soon, most) * H) };
    }
  }

  private least(name: string): number {
    return this.backed && LEAST[name] ? SQUARE : (LEAST[name] ?? 1);
  }

  /** Once a step: whether a body that turns over comes to its other side now, its trunk's picture going through edge on. */
  private passes(): boolean {
    const look = this.over && this.over.to !== this.shows ? (this.looks.chest ?? this.looks.hips) : null;
    if (!look) return false;
    const best = add(EYE, look.d, -dot(EYE, look.d));
    if (Math.hypot(...best) <= 0.15 || dot(look.face, best) * this.shows >= 0) return false;
    this.shows = this.over!.to;
    return true;
  }

  // ------------------------------------------------------------ the hand

  /** Where the part held is. */
  held(): V {
    let at: V = [0, 0, 0];
    for (const [q, w] of this.grip ?? []) at = add(at, pos(q), w);
    return at;
  }

  /** The part `name` taken at a place of the map: the body stays as it is. */
  take(name: string, at: V): void {
    const p = this.p;
    const share = (a: Point, b: Point, axis: V) => dot(sub(at, pos(a)), axis) / dot(sub(pos(b), pos(a)), axis);
    if (name === "torso" || name === HALF) {
      const [ex, ey] = this.axesNow();
      const [a, b] = [this.upper.length ? p.neck : p.waist, this.lower.length ? p.left_hip : p.waist];
      const [l, r] = this.upper.length ? [p.left_shoulder, p.right_shoulder] : [p.left_hip, p.right_hip];
      const down = clamp(share(a, b, ey), 0, 1);
      const o = pos(a);
      const [from, to] = [dot(sub(pos(l), o), ex), dot(sub(pos(r), o), ex)];
      const right = clamp((dot(sub(at, o), ex) - from) / (to - from), 0, 1);
      const wide = (x: Point, y: Point, w: number): [Point, number][] => [[x, w * (1 - right)], [y, w * right]];
      this.grip = [
        ...(this.upper.length ? wide(p.left_shoulder, p.right_shoulder, 1 - down) : ([[p.waist, 1 - down]] as [Point, number][])),
        ...(this.lower.length ? wide(p.left_hip, p.right_hip, down) : ([[p.waist, down]] as [Point, number][])),
      ];
    } else {
      const { joint, end } = BONES[name];
      const d = sub(pos(p[end]), pos(p[joint]));
      const t = clamp(dot(sub(at, pos(p[joint])), d) / dot(d, d), 0, 1);
      this.grip = [[p[joint], 1 - t], [p[end], t]];
    }
    this.hand = this.held();
    this.hv = [0, 0, 0];
    this.goal = [this.hand[0], this.hand[2]];
    [this.awake, this.quiet] = [true, 0];
  }

  /** It turns over, `way` round its length (0: the shorter); nothing for a body with no back, or one that is at it. */
  flip(way = 0): void {
    if (!this.backed || this.over) return;
    const lifted = !!this.grip && this.lifting;
    const [, down, face] = this.axesNow();
    // it hangs: about the way it hangs, so its weight has nothing to put right after; it lies: about its length
    const hang = FEEL.lean * RAD;
    const plumb: V = lifted ? [0, Math.cos(hang), -Math.sin(hang)] : UP;
    const axis = !this.lies && Math.abs(dot(plumb, down)) > 0.5 ? times(plumb, Math.sign(dot(plumb, down))) : down;
    const to = times(this.lies ? UP : EYE, -this.shows);
    const flat = (v: V) => add(v, axis, -dot(v, axis));
    const [a, b] = [flat(face), flat(to)];
    let angle = Math.atan2(dot(cross(a, b), axis), dot(a, b));
    if (Math.abs(angle) < 0.5) angle = Math.PI;
    const turn = way || Math.sign(angle);
    if (Math.sign(angle) !== turn) angle += turn * 2 * Math.PI;
    const all = clamp(Math.abs(angle), 1.8, 4.2);
    this.over = { way: turn, left: all, all, axis, to: -this.shows as 1 | -1, late: 0 };
    this.wakes();
  }

  /** One step of turning over: the whole body, as one, about its middle or the hand. It is moved, not pushed: no limb flies
   * out, and it is there in a quarter of a second whatever the hand does. Quickest where it is edge on. */
  private rolls(): void {
    const o = this.over!;
    if (this.lies) o.axis = this.axesNow()[1];
    const { axis } = o;
    const done = 1 - o.left / o.all;
    // held back by what it lies against, it goes on till it is over, and till its picture is too, which is a little behind
    const [, down, face] = this.axesNow();
    const to = add(times(this.lies ? UP : EYE, o.to), down, -o.to * dot(this.lies ? UP : EYE, down));
    const there = this.shows === o.to && (Math.hypot(...to) < 0.2 || dot(face, unit(to)) > 0.8);
    if (o.left <= 0) o.late += H;
    const by = o.left > 0 ? Math.min(o.left, (TURN.slow + TURN.more * Math.sin(Math.PI * done) ** 2) * H) : there ? 0 : TURN.on * H;
    o.left -= by;
    const g = this.grip ? this.held() : this.middle();
    const [c, k] = [Math.cos(by), Math.sin(by) * o.way];
    const turned = (v: V): V => add(add(times(v, c), cross(axis, v), k), axis, dot(axis, v) * (1 - c));
    const put = (q: Point | ClothPoint) => {
      [q.x, q.y, q.z] = add(turned(sub([q.x, q.y, q.z], g)), g);
      [q.vx, q.vy, q.vz] = turned([q.vx, q.vy, q.vz]);
    };
    for (const q of this.pts) put(q);
    // off the floor it rolls on
    let up = 0;
    for (const q of this.samples) {
      const at = placeOf(q);
      const top = this.under(at);
      if (at[1] < top + PAD && top + PAD - at[1] < 30) up = Math.max(up, top + PAD - at[1]);
    }
    for (const q of this.pts) q.y += up;
    if (this.grip && !this.lifting) this.hand[1] = Math.max(this.hand[1], this.held()[1]); // the hand with it, or it holds the body down
    for (const { points } of this.nets)
      for (const q of points) {
        put(q);
        q.y += up;
        if (q.tx !== undefined) [q.tx, q.ty, q.tz] = add(add(turned(sub([q.tx, q.ty!, q.tz!], g)), g), UP, up);
      }
    this.sunk();
    if (o.left > 1e-6 || (!there && o.late < TURN.late)) return;
    this.over = null;
    this.rested = this.pressed = 0;
  }

  /** The angle its front is off its side, about its length: 0 square on. */
  private off(): number {
    const [, down, face] = this.axesNow();
    const to = this.facing();
    if (!to) return 0;
    return Math.atan2(dot(cross(to, face), down), dot(to, face));
  }

  /** Once a step: whether the hand is turning it over. Only a hand that moves does, and only if it keeps at it. */
  private urged(): void {
    this.rested += H;
    const v = Math.hypot(this.hv[0], this.hv[2]) / this.room.cell;
    // held up it keeps its side; so it does being lowered, when the mouse's point goes over the floor and the hand with it
    const down = this.grip && this.lies && this.hand[1] - this.under(this.hand) < 3 * PAD;
    const off = down && v > URGE.speed ? this.off() : 0;
    if (Math.abs(off) < URGE.angle * RAD || off * this.pressed < 0) this.pressed = 0;
    else this.pressed += Math.sign(off) * H;
    if (Math.abs(this.pressed) > URGE.time && this.rested > URGE.rest) this.flip(Math.sign(off));
  }

  /** It moves again. */
  private wakes(): void {
    [this.awake, this.quiet] = [true, 0];
    if (!this.grip) this.free = 0;
  }

  /** Let go, with the speed it has, at most FEEL.toss. */
  release(): void {
    if (!this.grip) return;
    this.grip = null;
    this.free = 0;
    this.slowed(FEEL.toss * this.room.cell);
  }

  /** What stands has changed: it moves again if that is under it or beside it. */
  within(room: Room): void {
    const was = this.room;
    this.room = room;
    const [xs, zs] = [this.pts.map((q) => q.x), this.pts.map((q) => q.z)];
    const at = (v: number, by: number) => Math.floor(v / room.cell) + by;
    if (room.alike(was, at(Math.min(...xs), -1), at(Math.min(...zs), -1), at(Math.max(...xs), 1), at(Math.max(...zs), 1))) return;
    this.sunk();
    if (!this.awake) for (const q of this.pts) [q.vx, q.vy, q.vz] = [0, 0, 0];
    this.wakes();
  }

  /** No point faster than `most`. */
  private slowed(most: number): void {
    for (const q of this.pts) {
      const v = Math.hypot(q.vx, q.vy, q.vz);
      if (v > most) [q.vx, q.vy, q.vz] = [(q.vx * most) / v, (q.vy * most) / v, (q.vz * most) / v];
    }
  }

  /** The height of what a place is over (a wall: nothing). */
  under([x, , z]: V): number {
    const h = this.room.at(x, z);
    return h === Infinity ? 0 : h;
  }

  /** The hand after the mouse: never faster than it can still stop, so it never goes past. */
  private reach(): void {
    const { cell } = this.room;
    const [gx, gz] = this.goal;
    const brake = this.lifting ? FEEL.brake : FEEL.haul;
    const [x, z] = [gx - this.hand[0], gz - this.hand[2]];
    const d = Math.hypot(x, z);
    const v = d < 1e-3 ? 0 : Math.min(16 * d, Math.sqrt(2 * brake * 0.85 * d), FEEL.speed * cell);
    const [wx, wz] = d < 1e-3 ? [0, 0] : [(x / d) * v, (z / d) * v];
    const [ax, az] = [wx - this.hv[0], wz - this.hv[2]];
    const a = Math.hypot(ax, az);
    const k = Math.min(1, (brake * 1.6 * H) / (a || 1));
    [this.hv[0], this.hv[2]] = [this.hv[0] + ax * k, this.hv[2] + az * k];
    // how high: over whatever is under it and just ahead
    let top = this.under(this.hand);
    if (this.lifting) for (const s of [0.4, 0.9]) top = Math.max(top, this.under(add(this.hand, unit([this.hv[0], 0, this.hv[2]]), s * cell)));
    const to = this.lifting ? top + FEEL.carry * cell : this.held()[1] < this.under(this.hand) ? PAD + 1 : top + PAD + 1;
    const vy = clamp((to - this.hand[1]) * 5, -260, FEEL.hoist * cell);
    this.hv[1] += clamp(vy - this.hv[1], -900 * H, 900 * H);
    this.hand = add(this.hand, this.hv, H);
    // what the wall holds back holds the hand back too
    const off = sub(this.hand, this.held());
    const far = Math.hypot(...off);
    const leash = 0.35 * cell;
    if (far > leash) {
      this.hand = add(this.held(), off, leash / far);
      const out = unit(off);
      const on = dot(this.hv, out);
      if (on > 0) this.hv = add(this.hv, out, -on * 0.2);
    }
  }

  // ------------------------------------------------------------ a step

  /** One step on: STEP seconds. Nothing while it sleeps. */
  step(): void {
    if (!this.awake) return;
    if (this.grip) this.reach();
    else this.free += H;
    const lifted = !!this.grip && this.lifting;
    const hang = lifted ? FEEL.lean * RAD : 0;
    const [gy, gz] = [-FEEL.gravity * Math.cos(hang), FEEL.gravity * Math.sin(hang)];
    const k = lifted ? Math.exp(-FEEL.air * H) : 1;
    const [ox, oz] = this.grip ? [this.hv[0], this.hv[2]] : [0, 0];
    for (const q of this.pts) {
      q.vx = ox + (q.vx - ox) * k;
      q.vy = q.vy * k + gy * H;
      q.vz = oz + (q.vz - oz) * k + (q.on ? 0 : gz * H);
    }
    if (this.backed) {
      if (this.over) this.rolls();
      else this.urged();
    }
    this.turn();
    this.resist();
    this.near = this.nearest.map(([a, b, l]) => Math.min(l, Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) + 90 * H));
    this.twists();
    this.measuring = true;
    this.limits();
    this.measuring = false;
    this.slowed(TOP_SPEED);
    for (const q of this.pts) {
      [q.px, q.py, q.pz] = [q.x, q.y, q.z];
      q.x += q.vx * H;
      q.y += q.vy * H;
      q.z += q.vz * H;
      q.on = 0;
    }
    this.surface();
    let left = this.mass * FEEL.strength * H * H;
    for (let i = 0; i < ROUNDS; i++) {
      if (this.grip) left = this.pull(left);
      this.bones();
      this.limits();
      this.solid();
    }
    // the last word: the bones, then what stands
    this.bones();
    this.solid();
    const most = this.speeds();
    const truly = this.turned();
    this.turnLooks(truly);
    if (this.nets.length) this.hangNets(this.frames(truly));
    this.quiet = !this.grip && !this.over && most < 9 ? this.quiet + H : 0;
    // what lies askew on an edge never stops by itself: it is held once it has all but stopped
    if (this.quiet > 0.3 || (!this.grip && !this.over && this.free > 3.5 && most < 40 + (this.free - 3.5) * 60)) this.awake = false;
  }

  /** The points' speeds from where they came to, less what the floor and the time since it was let go take; the most. */
  private speeds(): number {
    let most = 0;
    const settle = this.grip ? 0 : Math.min(40, 14 * Math.max(0, this.free - 1.4));
    const [down, still] = [this.pts.some((q) => q.on), Math.exp(-settle * H)];
    for (const q of this.pts) {
      [q.vx, q.vy, q.vz] = [(q.x - q.px) / H, (q.y - q.py) / H, (q.z - q.pz) / H];
      if (q.on) {
        const v = Math.hypot(q.vx, q.vz);
        const k = Math.max(0, 1 - (FEEL.grip * H) / Math.max(v, 1e-6)) * still;
        [q.vx, q.vz, q.vy] = [q.vx * k, q.vz * k, q.vy * still];
      } else if (!this.grip) {
        const k = Math.exp(-H * (down ? settle : 0.1));
        [q.vx, q.vy, q.vz] = [q.vx * k, q.vy * k, q.vz * k];
      }
      most = Math.max(most, Math.hypot(q.vx, q.vy, q.vz));
    }
    return most;
  }

  /** The joints' resistance: a body isn't a chain, its joints give slowly. */
  private resist(): void {
    const k = 1 - Math.exp(-FEEL.stiff * H);
    for (const [a, b] of this.tied) {
      const [x, y, z] = [b.x - a.x, b.y - a.y, b.z - a.z];
      const l = Math.hypot(x, y, z) || 1;
      const v = ((b.vx - a.vx) * x + (b.vy - a.vy) * y + (b.vz - a.vz) * z) / l;
      const j = (Math.sign(v) * Math.min(Math.abs(v), Math.abs(v) * k + DRY * H)) / (a.w + b.w) / l; // and a little that never lets go: it comes to a stop
      a.vx += x * j * a.w;
      a.vy += y * j * a.w;
      a.vz += z * j * a.w;
      b.vx -= x * j * b.w;
      b.vy -= y * j * b.w;
      b.vz -= z * j * b.w;
    }
  }

  /** The picture has one side: a gentle twist that brings its front round, on the trunk alone (on the limbs too, it stirred a
   * hanging leg for ever once the hip could turn no further). It works about the upright while the body hangs (its weight
   * never pulls against that), about its own length once it is down. A piece with no trunk only slows down. */
  private turn(): void {
    let [axis, push]: [V, number] = [UP, 0];
    if (this.trunk.length) {
      const [, down, face] = this.axesNow();
      const lies = (this.lies = !(this.grip && this.lifting) && this.trunk.some((q) => q.y - PAD - this.under(pos(q)) < 14));
      if (lies) axis = down;
      const flat = (v: V) => add(v, axis, -dot(v, axis));
      const to = this.facing();
      const [a, b] = [flat(face), to ? flat(to) : ([0, 0, 0] as V)];
      const size = Math.hypot(...a) * Math.hypot(...b);
      if (size < 0.02 && !this.backed) return;
      const c = clamp(dot(a, b) / size, -1, 1);
      const s = dot(cross(a, b), axis) / size;
      const off = Math.abs(c) > 0.999 && c < 0 ? 1 : Math.atan2(s, c);
      const pull = Math.min(1, size * 2) * FEEL.face * clamp(Math.abs(off) < 0.35 ? 0 : off - Math.sign(off) * 0.35, -1.2, 1.2);
      push = size < 0.02 ? 0 : pull * (lies ? 3 : 1) * H;
    }
    const g = this.middle();
    // how fast it turns about it now
    let [spin, inertia] = [0, 0];
    for (const q of this.pts) {
      const r = sub(pos(q), g);
      const f = add(r, axis, -dot(r, axis));
      const m = 1 / q.w;
      spin += m * dot(cross(f, [q.vx, q.vy, q.vz]), axis);
      inertia += m * dot(f, f);
    }
    const hangs = this.backed && this.grip && this.lifting;
    const rate = spin / Math.max(inertia, 1);
    let slow = rate * HELD_SPIN[hangs ? 1 : 0] * H;
    if (hangs && !this.over) {
      const calm = Math.max(0, 1 - Math.hypot(this.hv[0], this.hv[2]) / this.room.cell / STILL.hand);
      slow = clamp(slow + Math.sign(rate) * STILL.spin * calm * H, -Math.abs(rate), Math.abs(rate));
    }
    for (const q of this.pts) {
      const w = (this.trunk.includes(q) ? push : 0) - slow;
      const v = cross(axis, sub(pos(q), g));
      q.vx += v[0] * w;
      q.vy += v[1] * w;
      q.vz += v[2] * w;
    }
  }

  /** The way the trunk's front is brought to, as near as its length lets it (null: any will do): the camera, up once it lies,
   * or on its back's side away from them. */
  private facing(): V | null {
    const up = this.lies ? UP : EYE;
    if (!this.backed) return up;
    // end on to it there is no way to turn to
    const [, down] = this.axesNow();
    const best = add(up, down, -dot(up, down));
    return this.over || Math.hypot(...best) < 0.2 ? null : times(unit(best), this.shows);
  }

  /** The part held brought to the hand, with what is `left` of its strength in this step; what is left then. */
  private pull(left: number): number {
    const c = sub(this.hand, this.held());
    const d = Math.hypot(...c);
    if (d < 1e-6 || left <= 0) return left;
    let give = 0;
    for (const [q, w] of this.grip!) give += w * w * q.w;
    const l = Math.min(d / give, left);
    for (const [q, w] of this.grip!) {
      const k = (w * q.w * l) / d;
      q.x += c[0] * k;
      q.y += c[1] * k;
      q.z += c[2] * k;
    }
    return left - l;
  }

  /** The bones at their length, a knee or an elbow folded no further than it goes, the knees within a skirt's hem. */
  private bones(): void {
    for (let i = 0; i < this.nearest.length; i++) {
      const [a, b] = this.nearest[i];
      if (Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) < this.near[i]) tie(a, b, this.near[i]);
    }
    for (const l of this.links) tie(l[0], l[1], l[2]);
    if (!this.knees) return;
    const [a, b] = this.knees;
    const most = this.fall.worn.knees;
    if (Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) > most) tie(a, b, most);
  }

  /** `d` of the points A kept within `half` degrees of `about`, which the points B carry (none: nothing gives but A). */
  private keep(key: string, A: Point[], B: Point[], d: V, about: V, most: number): void {
    const c = dot(d, about);
    if (this.measuring) {
      this.allowed[key] = Math.max(most, Math.acos(clamp(c, -1, 1)) / RAD - EASE * H);
      return;
    }
    const half = this.allowed[key]; // past its limit already, a joint is stopped and eased back
    if (c >= Math.cos(half * RAD)) return;
    const axis = cross(d, about);
    if (Math.hypot(...axis) < 1e-3) return;
    twist(A, B, unit(axis), Math.min(0.2, (Math.acos(clamp(c, -1, 1)) - half * RAD) * 0.5));
  }

  private pair(name: string): Point[] {
    const { joint, end } = BONES[name];
    return [this.p[joint], this.p[end]];
  }

  /** Every joint within its limits. */
  private limits(): void {
    const [c, h] = this.halves();
    if (this.upper.length && this.lower.length) {
      this.keep("bend", this.upper, this.lower, c[1], h[1], SPINE.bend);
      this.keep("turn", this.upper, this.lower, c[0], h[0], SPINE.turn);
    }
    if (this.trunk.length) {
      const [, down, face] = this.axesNow();
      const to = this.facing();
      // nor end on to the camera: there it is all foreshortened, and past there its front is its back
      const flat = add(down, EYE, -dot(down, EYE));
      if (this.backed && !this.lies && !this.over && Math.hypot(...flat) > 0.02) this.keep("end", this.trunk, [], down, unit(flat), END_ON);
      if (to) this.keep("face", this.trunk, [], face, to, this.backed ? FACE : this.lies ? 35 : 78);
    }
    for (const { name, about, half } of this.cones) {
      const leg = name.endsWith("leg");
      this.keep(name, this.pair(name), leg ? this.lower : this.upper, this.along(name), way(leg ? h : c, about), half);
    }
    for (const { name, way: bend, half } of this.folds) {
      const parent = BONES[name].parent!;
      const d = this.along(name);
      this.keep(`${name}:way`, this.pair(name), this.pair(parent), d, times(this.front(parent, this.along(parent), c, h), bend), half);
    }
  }

  // ------------------------------------------------------------ what stands

  /** What is inside something solid now: it isn't put out at once, which would fling it, but eased out. */
  private sunk(): void {
    const way = (at: V, r: number): V | null => {
      if (!this.out(at[0], at[1], at[2], at[0], at[1], at[2], r)) return null;
      const by = sub(this.hit, at);
      return Math.hypot(...by) > 0 ? by : null;
    };
    for (const s of this.samples) s.out = way(placeOf(s), s.r);
    for (const { points } of this.nets) for (const q of points) q.out = way([q.x, q.y, q.z], CLOTH);
  }

  /** Once a step: what started inside something solid comes a little further out. */
  private surface(): void {
    const less = (s: { out: V | null }, at: V, r: number) => {
      const far = Math.hypot(...s.out!);
      if (far <= EASE_OUT * H || !this.out(at[0], Math.max(at[1], PAD), at[2], at[0], Math.max(at[1], PAD), at[2], r)) s.out = null;
      else s.out = times(s.out!, 1 - (EASE_OUT * H) / far);
    };
    for (const s of this.samples) if (s.out) less(s, placeOf(s), s.r);
    for (const { points } of this.nets) for (const q of points) if (q.out) less(q, [q.x, q.y, q.z], CLOTH);
  }

  /** Every part off the floor, the furniture and the walls: out the way it came. */
  private solid(): void {
    for (const s of this.samples) {
      const { a, b, t, out } = s;
      let x: number, y: number, z: number;
      if (b) {
        const u = 1 - t;
        [x, y, z] = [a.x * u + b.x * t, a.y * u + b.y * t, a.z * u + b.z * t];
      } else [x, y, z] = [a.x, a.y, a.z];
      if (out) {
        if (y < PAD) this.move(s, 0, PAD - y, 0, true);
        [x, y, z] = placeOf(s);
        [x, y, z] = [x + out[0], y + out[1], z + out[2]];
      } else if (this.clear(x, y, z, s.r)) continue;
      let [px, py, pz] = b ? [a.px * (1 - t) + b.px * t, a.py * (1 - t) + b.py * t, a.pz * (1 - t) + b.pz * t] : [a.px, a.py, a.pz];
      if (out) [px, py, pz] = [px + out[0], py + out[1], pz + out[2]];
      const hit = this.out(x, y, z, px, py, pz, s.r);
      if (hit) this.move(s, this.hit[0] - x, this.hit[1] - y, this.hit[2] - z, (hit & ON) > 0);
    }
  }

  /** A sample moved by moving its points; `on`: it lies on something. */
  private move({ a, b, t }: Sample, x: number, y: number, z: number, on: boolean): void {
    const u = 1 - t;
    const give = b ? u * u * a.w + t * t * b.w : a.w;
    const k = (u * a.w) / give;
    a.x += x * k;
    a.y += y * k;
    a.z += z * k;
    if (on && u > 0.3) a.on = 1;
    if (!b) return;
    const l = (t * b.w) / give;
    b.x += x * l;
    b.y += y * l;
    b.z += z * l;
    if (on && t > 0.3) b.on = 1;
  }

  /** Whether nothing stands round a place, nor the floor under it reaches it. */
  private clear(x: number, y: number, z: number, r: number): boolean {
    if (y < PAD) return false;
    const { room } = this;
    const { cell } = room;
    const [r0, r1, c0, c1] = [Math.floor((z - r) / cell), Math.floor((z + r) / cell), Math.floor((x - r) / cell), Math.floor((x + r) / cell)];
    for (let row = r0; row <= r1; row++)
      for (let col = c0; col <= c1; col++) {
        const top = room.top(col, row);
        if (top && y < top + PAD) return false;
      }
    return true;
  }

  /** The place nearest to (x, y, z), a step ago at (px, py, pz), that what stands and the floor leave free: `hit`. How it
   * was moved: ON (up), BESIDE; 0: it is free. */
  private out(x: number, y: number, z: number, px: number, py: number, pz: number, r: number): number {
    const { room } = this;
    const { cell } = room;
    let how = 0;
    if (y < PAD) [y, how] = [PAD, ON];
    for (let pass = 0; pass < 2; pass++) {
      let moved = false;
      const [r1, c1] = [Math.floor((z + r) / cell), Math.floor((x + r) / cell)];
      for (let row = Math.floor((z - r) / cell); row <= r1; row++)
        for (let col = Math.floor((x - r) / cell); col <= c1; col++) {
          const top = room.top(col, row);
          if (!top || y >= top + PAD) continue;
          const [x0, x1, z0, z1] = [col * cell - r, (col + 1) * cell + r, row * cell - r, (row + 1) * cell + r];
          if (x <= x0 || x >= x1 || z <= z0 || z >= z1) continue;
          // over it a moment ago: it lies on it
          if (top < Infinity && py >= top + PAD - 1.5) {
            [y, how, moved] = [top + PAD, how | ON, true];
            continue;
          }
          const best = this.side(x, y, z, px, pz, col, row, top, [x0, x1, z0, z1]);
          if (!best) continue;
          how |= best[1] !== y ? ON : BESIDE;
          [x, y, z] = best;
          moved = true;
        }
      if (!moved) break;
    }
    if (how) this.hit = [x, y, z];
    return how;
  }

  /** The way out of the cell (`col`, `row`), `top` tall, whose sides are at `box`: the side it came from, else the nearest
   * that is open, or its top. */
  private side(x: number, y: number, z: number, px: number, pz: number, col: number, row: number, top: number, [x0, x1, z0, z1]: number[]): V | null {
    const { room } = this;
    const open = (c: number, w: number) => room.top(c, w) < top && room.top(c, w) + PAD <= y + 1;
    const ways: { far: number; to: V; open: boolean; came: boolean }[] = [
      { far: x - x0, to: [x0, y, z], open: open(col - 1, row), came: px <= x0 + 1.5 },
      { far: x1 - x, to: [x1, y, z], open: open(col + 1, row), came: px >= x1 - 1.5 },
      { far: z - z0, to: [x, y, z0], open: open(col, row - 1), came: pz <= z0 + 1.5 },
      { far: z1 - z, to: [x, y, z1], open: open(col, row + 1), came: pz >= z1 - 1.5 },
    ];
    const free = ways.filter((w) => w.open);
    const came = free.filter((w) => w.came);
    let best: (typeof ways)[0] | null = null;
    for (const w of came.length ? came : free) if (!best || w.far < best.far) best = w;
    if (!came.length && top < Infinity && (!best || top + PAD - y < best.far)) return [x, top + PAD, z];
    return best && best.to;
  }

  // ------------------------------------------------------------ what it wears

  /** The garments: garments.ts's nets, hung in space. The cloth is as wide as the hips, across the hips: its sides never
   * change places, however the legs turn. */
  private hangNets(f: Record<string, Frame>): void {
    const p = this.p;
    const lies = p.pelvis.on || p.left_hip.on || p.right_hip.on ? 1 : 0;
    this.ease += (lies - this.ease) * (1 - Math.exp(-H * 5));
    const { rest, worn } = this.fall;
    const at = ({ o, ex, ey, rx, ry }: Frame, [a, b]: [number, number]): V => add(add(o, ex, a - rx), ey, b - ry);
    const waist = rest.pelvis[1] + WAIST * (rest.neck[1] - rest.pelvis[1]);
    const [u, ey] = [f.hips.ex, f.hips.ey];
    const legs = ["left", "right"].map((k) => {
      const [o, e] = [pos(p[`${k}_hip`]), pos(p[`${k}_knee`])];
      const [ro, re] = [rest[`${k}_hip`], rest[`${k}_knee`]];
      const long = Math.hypot(re[0] - ro[0], re[1] - ro[1]);
      return { o, d: unit(sub(e, o)), e, ro, r: [(re[0] - ro[0]) / long, (re[1] - ro[1]) / long] };
    });
    const by = ({ o, d, ro, r }: (typeof legs)[0], [a, b]: [number, number]): V => {
      const down = (b - ro[1]) / r[1]; // so far down the leg, and beside it
      return add(add(o, d, down), u, a - ro[0] - r[0] * down);
    };
    const mixed = (a: V, b: V, k: number): V => add(times(a, 1 - k), b, k);
    for (const { garment, points } of this.nets) {
      const places = points.map(({ src: q }): V => {
        const e = f.chest ? smooth(clamp((q.rest[1] - waist) / BLEND + 0.5, 0, 1)) : 1;
        const top = e < 1 ? mixed(at(f.chest, q.rest), at(f.hips, q.rest), e) : at(f.hips, q.rest);
        const to = mixed(top, mixed(by(legs[0], q.rest), by(legs[1], q.rest), q.right), q.leg);
        return add(add(to, u, this.ease * q.fold[0]), ey, this.ease * q.fold[1]);
      });
      if (garment.closed)
        for (let i = 1; i <= NET; i++) {
          const row = places.slice(i * (NET + 1), (i + 1) * (NET + 1));
          const across = row.map((q) => dot(q, u));
          const k = Math.min(1, (i / NET) * 1.02) * worn.long;
          const over = legs.map(({ o, e }) => dot(add(o, sub(e, o), k), u));
          const from = Math.min(across[0], across[NET], ...over.map((v) => v - 8));
          const to = Math.max(across[0], across[NET], ...over.map((v) => v + 8));
          row.forEach((q, j) => (places[i * (NET + 1) + j] = add(q, u, from + ((to - from) * j) / NET - across[j])));
        }
      points.forEach((q, i) => this.sway(q, places[i]));
    }
  }

  /** A garment's point pulled to its place, softer toward the hem, off what stands. */
  private sway(q: ClothPoint, [x, y, z]: V): void {
    const { down } = q.src;
    if (!down) {
      [q.x, q.y, q.z, q.vx, q.vy, q.vz] = [x, y, z, 0, 0, 0];
      return;
    }
    const k = 2600 - 2200 * down;
    const drag = 2 * Math.sqrt(k) * 0.85;
    const was: V = [q.x, q.y, q.z];
    const go = q.tx === undefined ? [0, 0, 0] : [((x - q.tx) / H) * 0.9, ((y - q.ty!) / H) * 0.9, ((z - q.tz!) / H) * 0.9];
    [q.tx, q.ty, q.tz] = [x, y, z];
    q.vx += ((x - q.x) * k - (q.vx - go[0]) * drag) * H;
    q.vy += ((y - q.y) * k - (q.vy - go[1]) * drag) * H;
    q.vz += ((z - q.z) * k - (q.vz - go[2]) * drag) * H;
    q.x += q.vx * H;
    q.y += q.vy * H;
    q.z += q.vz * H;
    const [a, b, c] = q.out ?? [0, 0, 0];
    if (q.out && q.y < PAD) q.y = PAD;
    if (this.out(q.x + a, q.y + b, q.z + c, was[0] + a, was[1] + b, was[2] + c, CLOTH)) [q.x, q.y, q.z] = [this.hit[0] - a, this.hit[1] - b, this.hit[2] - c];
  }
}

const [ON, BESIDE] = [1, 2]; // what out() did
const CLOTH = 2; // how thick a garment is
export const BLEND = 22; // the chest and the hips go into one another over this much of the trunk, in the T-pose
const LEAST: Record<string, number> = { head: 0.75, chest: 0.6, hips: 0.6 }; // how much a part's picture looks at the camera at least (the limbs, round: all)
const SQUARE = 0.93; // ... and with a back: its side is never seen
export const smooth = (t: number): number => t * t * (3 - 2 * t);

/** Where a sample is. */
function placeOf({ a, b, t }: Sample): V {
  const u = 1 - t;
  return b ? [a.x * u + b.x * t, a.y * u + b.y * t, a.z * u + b.z * t] : pos(a);
}

/** `face` as it is on the other side of the plane edge on to the camera. */
function mirrored(face: V, d: V): V {
  const best = add(EYE, d, -dot(EYE, d));
  if (Math.hypot(...best) < 0.1) return times(face, -1);
  const to = unit(best);
  return unit(add(face, to, -2 * dot(face, to)));
}

/** The way a picture looks: `face`, turned toward the camera till it is at least `least` toward it; as the camera has it, for
 * what is round (1). On its back's `side` (-1) as much away from it. */
function seen(face: V, d: V, least: number, side: 1 | -1): V {
  if (side < 0) return times(seen(times(face, -1), d, least, 1), -1);
  const best = add(EYE, d, -dot(EYE, d));
  if (Math.hypot(...best) < 0.1) return face;
  const to = unit(best);
  if (least === 1) return to;
  const c = dot(face, to);
  return c >= least ? face : unit(add(times(unit(add(face, to, -c)), Math.sqrt(1 - least * least)), to, least));
}

/** A part's frame: its joint at `o`, its length `d`, facing `face`; in the T-pose it lies at `angle` from its joint at `rx`,
 * `ry`. */
function framed(o: V, d: V, face: V, angle: number, [rx, ry]: [number, number]): Frame {
  const across = cross(d, face); // a quarter turn on from its length, as the picture has it (right to down)
  const [c, s] = [Math.cos(angle), Math.sin(angle)];
  return { o, len: d, face, rx, ry, ex: add(times(d, c), across, -s), ey: add(times(d, s), across, c) };
}

/** Two points brought to `l` from one another. */
function tie(a: Point, b: Point, l: number): void {
  const x = b.x - a.x;
  const y = b.y - a.y;
  const z = b.z - a.z;
  const d = Math.hypot(x, y, z) || 1e-6;
  const f = (d - l) / d / (a.w + b.w);
  a.x += x * f * a.w;
  a.y += y * f * a.w;
  a.z += z * f * a.w;
  b.x -= x * f * b.w;
  b.y -= y * f * b.w;
  b.z -= z * f * b.w;
}

/** Two groups of points turned about `axis`, each about its own middle and against the other, `angle` between them. */
function twist(A: Point[], B: Point[], axis: V, angle: number): void {
  const of = (g: Point[]) => {
    let [m, all]: [V, number] = [[0, 0, 0], 0];
    for (const q of g) [m, all] = [add(m, pos(q), 1 / q.w), all + 1 / q.w];
    m = [m[0] / all, m[1] / all, m[2] / all];
    let inertia = 0;
    for (const q of g) {
      const r = cross(axis, sub(pos(q), m));
      inertia += dot(r, r) / q.w;
    }
    return { m, inertia };
  };
  const [a, b] = [of(A), B.length ? of(B) : { m: [0, 0, 0] as V, inertia: 1e12 }]; // against nothing: the picture's own rule
  const all = a.inertia + b.inertia;
  if (all < 1e-6) return;
  const turn = (g: Point[], m: V, k: number) => {
    for (const q of g) {
      const r = cross(axis, sub(pos(q), m));
      q.x += r[0] * k;
      q.y += r[1] * k;
      q.z += r[2] * k;
    }
  };
  turn(A, a.m, (angle * b.inertia) / all);
  turn(B, b.m, (-angle * a.inertia) / all);
}
