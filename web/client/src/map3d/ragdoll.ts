// The fall of a fighter killed standing (map-3d-ragdoll): points at the joints with their masses, bones of fixed length,
// limits at the joints, a floor, in fixed steps. It runs in the card's own plane, y down, the floor at FLOOR, in units of
// a 96th of the figure's height. One killed standing is thrown to their side while the card tips from its lean onto the
// floor; gravity in the plane fades with the tip. One killed lying starts turned a quarter, the card flat: no weight in
// its plane, only the blow's jolt and the limbs letting go.
// What the body wears over its legs hangs on it (garments.ts): it moves nothing of the body, but that a skirt keeps the
// knees within its hem.
// The numbers were tuned by eye with the user on the prototype (openspec: map-3d-ragdoll, prototype/): the falls are what
// they approved, so compare with it before changing one.
//
// No clock and no Math.random: the time comes in, the chance from the seed, and steps are counted, so the same inputs
// give the same body whatever the frames drawn. No three.js and no canvas: bodies.ts draws it, scene.ts places it.
import { Nets, type Garment, type Net } from "./garments";

/** A portrait's body in parts (portraits.py): left and right are the picture's; `joints` and the pieces' places are in
 * the parts' pixels, `scale` of them to one of the portrait's; `stand`: each piece's angle in the portrait's pose;
 * `garments`: what hangs over the legs, from the back to the front. */
export interface Parts {
  scale: number;
  joints: Record<string, [number, number]>;
  stand?: Record<string, number>;
  pieces: Record<string, { x: number; y: number; rows: string[] }>;
  garments?: Garment[];
}

/** How a fighter fell, as the map node's `falls` has it: the side (1 right, -1 left), the force, the seed and, for one
 * killed lying, the push: the way of the blow on the floor, a sign by column and one by row ([0, 0]: none). */
export type FallEntry = [number, string, number, [number, number] | null];

export const FLOOR = 96; // the floor's line, and the figure's height
export const STEP = 1 / 240; // a step, in seconds
export const LONGEST = 2.2; // at rest by then
export const FORCES: Record<string, number> = { light: 0.6, normal: 1, heavy: 1.6 };
const ROUNDS = 14; // the bones and the limits are put right this many times a step
const GRAVITY = 560;
const LIMB_GRAVITY = 0.35; // the arms': with the whole of it the body looks propped up on them
const BLOW = 95; // how fast a normal blow throws the chest
const TIP_AT = 0.1; // the card starts to tip
const SLOW = 1.5; // nothing faster than this: at rest
const RAD = Math.PI / 180;
const HELD = 5; // a limit the starting pose is past is this much wider than that pose, in degrees
const WORN = 1; // a garment's mass, against MASS
const FOLDS = 0.45; // a garment takes its own fold in this long, once the card is halfway down

/** Each part: the one it hangs from, the joint it turns about, the point at its other end; and how far it may turn from
 * its place in the T-pose against the part it hangs from (degrees), measured from the point `from`. */
interface Bone {
  parent: string | null;
  joint: string;
  end: string;
  from: string;
  limit: [number, number] | null;
}
const limb = (parent: string, joint: string, end: string, from: string, limit: [number, number]): Bone => ({ parent, joint, end, from, limit });
export const BONES: Record<string, Bone> = {
  torso: { parent: null, joint: "pelvis", end: "neck", from: "", limit: null },
  head: limb("torso", "neck", "top", "pelvis", [-40, 40]),
  left_upper_arm: limb("torso", "left_shoulder", "left_elbow", "pelvis", [-105, 70]),
  left_lower_arm: limb("left_upper_arm", "left_elbow", "left_wrist", "left_shoulder", [-130, 20]),
  right_upper_arm: limb("torso", "right_shoulder", "right_elbow", "pelvis", [-70, 105]),
  right_lower_arm: limb("right_upper_arm", "right_elbow", "right_wrist", "right_shoulder", [-20, 130]),
  left_upper_leg: limb("torso", "left_hip", "left_knee", "neck", [-30, 65]),
  left_lower_leg: limb("left_upper_leg", "left_knee", "left_ankle", "left_hip", [-105, 35]),
  right_upper_leg: limb("torso", "right_hip", "right_knee", "neck", [-65, 30]),
  right_lower_leg: limb("right_upper_leg", "right_knee", "right_ankle", "right_hip", [-35, 105]),
};
const LIMITED = Object.entries(BONES).flatMap(([name, b]) => (b.limit ? [{ name, ...b, parent: b.parent!, limit: b.limit }] : []));
const TRUNK = ["pelvis", "neck", "left_shoulder", "right_shoulder", "left_hip", "right_hip"]; // rigid: every pair linked
const MASS: Record<string, number> = {
  pelvis: 4, neck: 3, left_shoulder: 2, right_shoulder: 2, left_hip: 2.5, right_hip: 2.5, top: 1.6, left_elbow: 0.8, right_elbow: 0.8,
  left_wrist: 0.5, right_wrist: 0.5, left_knee: 1.5, right_knee: 1.5, left_ankle: 1, right_ankle: 1,
};
const PUSHED: [string, number][] = [ // the blow's share each point takes
  ["neck", 1], ["left_shoulder", 0.95], ["right_shoulder", 0.95], ["top", 1.25], ["pelvis", 0.45], ["left_hip", 0.4], ["right_hip", 0.4],
  ["left_elbow", 0.8], ["right_elbow", 0.8], ["left_wrist", 0.6], ["right_wrist", 0.6],
];
const CHEST = ["neck", "left_shoulder", "right_shoulder", "top"];
const JOLT: [string, number][] = [ // the share of the blow each point of one lying takes: the body bends round it
  ["neck", 1], ["left_shoulder", 1], ["right_shoulder", 1], ["pelvis", 0.75], ["left_hip", 0.7], ["right_hip", 0.7], ["top", 0.35],
  ["left_elbow", 0.5], ["right_elbow", 0.5], ["left_wrist", 0.1], ["right_wrist", 0.1], ["left_knee", 0.5], ["right_knee", 0.5],
  ["left_ankle", 0.1], ["right_ankle", 0.1],
];
const JOLTED = 130; // how fast a normal blow shoves the chest of one lying
const LET_GO: [string, string, number, number][] = [ // their limbs slide off, about the joint before: from and to this fast
  ["left_elbow", "left_shoulder", 120, 420], ["right_elbow", "right_shoulder", 120, 420], ["left_wrist", "left_elbow", 150, 520],
  ["right_wrist", "right_elbow", 150, 520], ["left_knee", "left_hip", 60, 330], ["right_knee", "right_hip", 60, 330],
  ["left_ankle", "left_knee", 80, 420], ["right_ankle", "right_knee", 80, 420], ["top", "neck", 30, 150],
];
const LOOSE: [string, number][] = [ // spread as the card lands: this fast
  ["left_wrist", 430], ["right_wrist", 430], ["left_elbow", 170], ["right_elbow", 170], ["left_ankle", 150], ["right_ankle", 150], ["top", 40],
];
const MIDDLE = ["pelvis", "neck", "top", "left_knee", "right_knee"]; // what the body's middle is the middle of

interface Point {
  x: number;
  y: number;
  w: number; // 1 / its mass
  vx: number;
  vy: number;
  px: number; // where the step found it
  py: number;
  light: boolean; // an arm's
  pad: number; // how far over the floor's line it stays
  grip: number; // how much of its slide the floor takes, a round
}

/** A part's place: the cosine and sine of its turn, its joint now (x, y) and in the T-pose (rx, ry). */
export type Placed = [number, number, number, number, number, number];
export type Pose = Record<string, Placed>;

/** Chances from 0 to 1 from a whole number (mulberry32). */
function chances(seed: number): () => number {
  let s = seed;
  return () => {
    s |= 0;
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A joint's limit, widened to hold the bend it starts with: else the first step throws the limb open. */
function holding([least, most]: [number, number], start: number): [number, number] {
  const a = within180(start);
  return [a < least ? a - HELD : least, a > most ? a + HELD : most];
}

/** An angle in degrees as one from -180 to 180. */
function within180(a: number): number {
  return ((((a + 180) % 360) + 360) % 360) - 180;
}

/** The joints in the T-pose, in the fall's units, with the ends the file doesn't name: the head's top, the wrists (at the
 * figure's edges) and the ankles (on the floor). `tall`: the portrait's rows. */
export function jointsOf(parts: Parts, tall: number): Record<string, [number, number]> {
  const k = parts.scale * (tall / FLOOR);
  const j = Object.fromEntries(Object.entries(parts.joints).map(([n, [x, y]]) => [n, [x / k, y / k] as [number, number]]));
  j.top = [j.neck[0], 0];
  j.left_wrist = [0, j.left_elbow[1]];
  j.right_wrist = [j.right_elbow[0] + j.left_elbow[0], j.right_elbow[1]];
  j.left_ankle = [j.left_knee[0], FLOOR];
  j.right_ankle = [j.right_knee[0], FLOOR];
  return j;
}

/** One fall, from the figure in the portrait's pose (`parts.stand`), standing or lying as the tipped card shows it, to
 * the body at rest. */
export class Fall {
  t = 0;
  still = false;
  readonly flat: boolean; // killed lying
  readonly rest: Record<string, [number, number]>;
  readonly points: Record<string, Point> = {};
  readonly bones: [string, string, number][] = []; // two points and their distance
  private readonly restAngle: Record<string, number> = {};
  private readonly tipFor: number;
  private readonly loose: [number, number];
  private landed = false;
  /** How far each joint may turn, in degrees: BONES' limits, wide enough for the pose the figure starts in. */
  readonly limits: Record<string, [number, number]>;
  private readonly worn: Nets;
  private readonly all: Point[];
  private readonly links: [Point, Point, number][];

  constructor(parts: Parts, tall: number, [side, force, seed, push]: FallEntry) {
    this.flat = !!push;
    const j = (this.rest = jointsOf(parts, tall));
    const stand = parts.stand ?? {};
    this.stand(stand);
    this.limits = Object.fromEntries(LIMITED.map(({ name, limit }) => [name, holding(limit, stand[name] ?? 0)]));
    // the garments' chances are their own: the body's stay what they are without them
    this.worn = new Nets(parts.garments ?? [], parts.scale * (tall / FLOOR), j, push ?? [side, 0], chances(seed * 104729 + 7));
    const p = this.points;
    const r = chances(seed * 7919 + 13);
    const n = () => r() * 2 - 1;
    const link = (a: string, b: string) => this.bones.push([a, b, Math.hypot(j[a][0] - j[b][0], j[a][1] - j[b][1])]);
    TRUNK.forEach((a, i) => TRUNK.slice(i + 1).forEach((b) => link(a, b)));
    for (const [name, { joint, end }] of Object.entries(BONES)) {
      if (name !== "torso") link(joint, end);
      this.restAngle[name] = Math.atan2(j[end][1] - j[joint][1], j[end][0] - j[joint][0]);
    }
    this.all = Object.values(p);
    this.links = this.bones.map(([a, b, l]) => [p[a], p[b], l]);
    if (push) {
      this.jolt(side, FORCES[force] ?? 1, push, chances(seed * 7919 + 13));
      this.loose = [0, 0];
      this.tipFor = 0;
      this.flap(0);
      return;
    }
    // the blow: at the chest and the head, away from the striker; the knees give way, to a side the seed picks
    const blow = FORCES[force] ?? 1;
    for (const [k, f] of PUSHED) p[k].vx += side * blow * BLOW * f + n() * 8;
    for (const k of CHEST) p[k].vy -= 18 * blow * (0.6 + 0.4 * r());
    const knee = r() < 0.7 ? side : -side;
    p.left_knee.vx += knee * (55 + 35 * r());
    p.right_knee.vx += (r() < 0.75 ? knee : -knee) * (55 + 35 * r());
    // the arms fly up a little, each its own way; the whole turns a little more or less
    p.left_wrist.vx += n() * 160;
    p.right_wrist.vx += n() * 160;
    p.left_wrist.vy -= 190 * r();
    p.right_wrist.vy -= 190 * r();
    p.left_elbow.vy -= 60 * r();
    p.right_elbow.vy -= 60 * r();
    p.top.vx += n() * 45;
    const lean = side * (r() * 70 - 15);
    for (const k of CHEST) p[k].vx += lean;
    this.loose = [r(), r()];
    this.tipFor = 0.62 + 0.08 * r();
    this.flap(0);
  }

  /** The garments' nets, as they hang now. */
  get nets(): Net[] {
    return this.worn.all;
  }

  /** The garments `h` seconds on; the speed of their fastest point. */
  private flap(h: number): number {
    if (!this.worn.all.length) return 0;
    const since = this.flat ? this.t : this.t - TIP_AT - this.tipFor / 2;
    const ease = this.flat || this.landed ? Math.min(1, Math.max(0, since / FOLDS)) : 0;
    return this.worn.step(h, this.t, this.pose(), this.points, ease * ease * (3 - 2 * ease));
  }

  /** Killed lying: the figure turned a quarter to `side` about its middle, as the tipped card shows it, and struck. */
  private jolt(side: number, blow: number, [bx, by]: [number, number], r: () => number): void {
    const p = this.points;
    const middle = FLOOR / 2;
    for (const q of this.all) [q.x, q.y] = [-side * (q.y - middle), side * q.x + middle];
    const v = (blow * JOLTED) / (Math.hypot(bx, by) || 1);
    for (const [k, f] of JOLT) {
      p[k].vx += bx * v * f;
      p[k].vy += by * v * f;
    }
    const spin = (r() * 2 - 1) * 1.6 * blow; // it turns a little
    for (const q of this.all) {
      q.vx -= spin * (q.y - p.pelvis.y);
      q.vy += spin * (q.x - p.pelvis.x);
    }
    for (const [k, about, least, most] of LET_GO) {
      const [q, o] = [p[k], p[about]];
      const [x, y] = [q.x - o.x, q.y - o.y];
      const a = ((r() < 0.5 ? -1 : 1) * (least + (most - least) * r()) * (0.4 + 0.5 * blow)) / (Math.hypot(x, y) || 1);
      q.vx -= y * a;
      q.vy += x * a;
    }
    if (bx || by) return;
    // no blow: the limbs that let go don't carry the body off with them
    let [mx, my, m] = [0, 0, 0];
    for (const q of this.all) [mx, my, m] = [mx + q.vx / q.w, my + q.vy / q.w, m + 1 / q.w];
    for (const q of this.all) [q.vx, q.vy] = [q.vx - mx / m, q.vy - my / m];
  }

  /** The points of the figure standing with its parts turned by `angles`, its feet on the floor, its pelvis' T-pose place
   * at x = 0. */
  private stand(angles: Record<string, number>): void {
    const j = this.rest;
    // a part's turn and shift: a point (x, y) of the T-pose goes to (c x - s y + dx, s x + c y + dy)
    const done: Record<string, [number, number, number, number]> = {};
    const place = (name: string): [number, number, number, number] => {
      if (done[name]) return done[name];
      const { parent, joint } = BONES[name];
      const a = (angles[name] ?? 0) * RAD;
      const [c, s] = [Math.cos(a), Math.sin(a)];
      const [x, y] = j[joint];
      const own: [number, number, number, number] = [c, s, x - c * x + s * y, y - s * x - c * y];
      if (!parent) return (done[name] = own);
      const [pc, ps, px, py] = place(parent);
      return (done[name] = [pc * c - ps * s, ps * c + pc * s, pc * own[2] - ps * own[3] + px, ps * own[2] + pc * own[3] + py]);
    };
    const put = (k: string, name: string) => {
      const [c, s, dx, dy] = place(name);
      const [x, y] = j[k];
      const arm = k.endsWith("wrist") || k.endsWith("elbow");
      const foot = k.endsWith("ankle");
      this.points[k] = { x: c * x - s * y + dx, y: s * x + c * y + dy, w: 1 / MASS[k], vx: 0, vy: 0, px: 0, py: 0, light: arm, pad: k === "top" ? 2 : foot ? 0 : 3, grip: foot ? 0.12 : 0.06 };
    };
    for (const k of TRUNK) put(k, "torso");
    for (const [name, { end }] of Object.entries(BONES)) if (name !== "torso") put(end, name);
    const low = Math.max(...Object.values(this.points).map((q) => q.y));
    for (const q of Object.values(this.points)) {
      q.x -= j.pelvis[0];
      q.y += FLOOR - low;
    }
  }

  /** How far the card has tipped at this moment: 0 at its lean, 1 flat (it swings a little past it and back: held at 1). */
  get tip(): number {
    if (this.flat) return 1;
    const u = Math.min(1, Math.max(0, (this.t - TIP_AT) / this.tipFor));
    return Math.min(1, u < 0.85 ? 1.06 * (u / 0.85) ** 2 : 1 + 0.06 * (1 - (u - 0.85) / 0.15) ** 2);
  }

  /** How far a part is turned from the T-pose, in radians. */
  turn(name: string): number {
    const { joint, end } = BONES[name];
    const [a, b] = [this.points[joint], this.points[end]];
    return Math.atan2(b.y - a.y, b.x - a.x) - this.restAngle[name];
  }

  /** How far a part is turned against the one it hangs from, in degrees, from -180 to 180. */
  bend(name: string): number {
    return within180((this.turn(name) - this.turn(BONES[name].parent!)) / RAD);
  }

  /** The fall at `t` seconds from its start (never back), or at rest. */
  at(t: number): this {
    while (this.t < t && !this.still) this.step();
    return this;
  }

  private step(): void {
    const lean = 20 + 70 * this.tip; // the card's, in degrees back from upright (cards.ts's LEAN)
    const up = Math.max(0, Math.cos(lean * RAD)); // the share of gravity along the card
    this.t += STEP;
    const past = this.flat ? this.t : this.t - TIP_AT - this.tipFor; // since the card landed
    const flat = past > 0;
    if (flat && !this.flat && !this.landed) this.land();
    const drag = this.flat ? Math.exp(-STEP * (5 + 16 * this.t)) : flat ? Math.exp(-STEP * (9 + 30 * past)) : Math.exp(-STEP * 0.8);
    for (const q of this.all) {
      q.vy += GRAVITY * (q.light ? LIMB_GRAVITY : 1) * up * STEP;
      q.vx *= drag;
      q.vy *= drag;
      q.px = q.x;
      q.py = q.y;
      q.x += q.vx * STEP;
      q.y += q.vy * STEP;
    }
    for (let i = 0; i < ROUNDS; i++) this.round();
    let most = 0;
    for (const q of this.all) {
      q.vx = (q.x - q.px) / STEP;
      q.vy = (q.y - q.py) / STEP;
      most = Math.max(most, Math.hypot(q.vx, q.vy));
    }
    most = Math.max(most, this.flap(STEP));
    if (flat && (most < SLOW || this.t + STEP > LONGEST)) this.still = true;
  }

  /** The floor stops the card: the loose limbs spread a little from the body's middle. */
  private land(): void {
    this.landed = true;
    const [mx, my] = this.middle(false); // the body's alone: what it wears doesn't change how it falls
    for (const [k, speed] of LOOSE) {
      const q = this.points[k];
      const [x, y] = [q.x - mx, q.y - my];
      const f = (speed * (0.4 + this.loose[k.startsWith("left") ? 0 : 1])) / (Math.hypot(x, y) || 1);
      q.vx += x * f;
      q.vy += y * f;
    }
  }

  /** The bones put back to their length, the joints within their limits, the points over the floor: once. */
  private round(): void {
    const p = this.points;
    for (const [a, b, l] of this.links) {
      const [x, y] = [b.x - a.x, b.y - a.y];
      const d = Math.hypot(x, y) || 1e-6;
      const f = (d - l) / d / (a.w + b.w);
      a.x += x * f * a.w;
      a.y += y * f * a.w;
      b.x -= x * f * b.w;
      b.y -= y * f * b.w;
    }
    this.close();
    for (const { name, joint, end, from } of LIMITED) {
      const limit = this.limits[name];
      const a = this.bend(name);
      const over = a < limit[0] ? a - limit[0] : a > limit[1] ? a - limit[1] : 0;
      if (!over) continue;
      // turned back about the joint by the three points' masses: turning the outer one alone puts energy in from nowhere,
      // and the body flies off (this way its momentum and its spin are kept)
      const [o, B, A] = [p[joint], p[end], p[from]];
      const push = (q: Point): [number, number] => {
        const [x, y] = [q.x - o.x, q.y - o.y];
        const d = x * x + y * y || 1e-6;
        return [-y / d, x / d];
      };
      const gb = push(B);
      const [ax, ay] = push(A);
      const go = [ax - gb[0], ay - gb[1]];
      const l = (-over * RAD * 0.5) / (B.w * (gb[0] ** 2 + gb[1] ** 2) + A.w * (ax ** 2 + ay ** 2) + o.w * (go[0] ** 2 + go[1] ** 2));
      A.x -= l * A.w * ax;
      A.y -= l * A.w * ay;
      B.x += l * B.w * gb[0];
      B.y += l * B.w * gb[1];
      o.x += l * o.w * go[0];
      o.y += l * o.w * go[1];
    }
    if (this.flat) return;
    for (const q of this.all)
      if (q.y > FLOOR - q.pad) {
        q.y = FLOOR - q.pad;
        q.x += (q.px - q.x) * q.grip;
      }
  }

  /** The knees put back within a skirt's hem. */
  private close(): void {
    const { left_knee: a, right_knee: b } = this.points;
    const [x, y] = [b.x - a.x, b.y - a.y];
    const d = Math.hypot(x, y);
    if (d <= this.worn.knees) return;
    const f = (d - this.worn.knees) / d / (a.w + b.w);
    a.x += x * f * a.w;
    a.y += y * f * a.w;
    b.x -= x * f * b.w;
    b.y -= y * f * b.w;
  }

  /** Each part's place now. */
  pose(): Pose {
    const out: Pose = {};
    for (const [name, { joint }] of Object.entries(BONES)) {
      const a = this.turn(name);
      const [q, r] = [this.points[joint], this.rest[joint]];
      out[name] = [Math.cos(a), Math.sin(a), q.x, q.y, r[0], r[1]];
    }
    return out;
  }

  /** The body's middle, what it wears counted (`worn`): what ends on the middle of its cell. */
  middle(worn = true): [number, number] {
    let [x, y, m] = [0, 0, 0];
    if (worn)
      for (const { points } of this.nets)
        for (const q of points) [x, y, m] = [x + (q.x * WORN) / points.length, y + (q.y * WORN) / points.length, m + WORN / points.length];
    for (const k of MIDDLE) {
      const q = this.points[k];
      x += q.x / q.w;
      y += q.y / q.w;
      m += 1 / q.w;
    }
    return [x / m, y / m];
  }
}

/** When the bodies fell (map-3d-ragdoll): one the client had drawn alive at the update before falls from then on; any
 * other (a reload, a pan, another level) lies at rest from the start. */
export class FallClock {
  private alive = new Set<string>();
  private starts = new Map<string, number>();

  /** The map's bodies that fell and its living, in view, at `now` (ms). */
  update(fallen: Iterable<string>, living: Iterable<string>, now: number): void {
    const starts = new Map<string, number>();
    for (const key of fallen) starts.set(key, this.starts.get(key) ?? (this.alive.has(key) ? now : -Infinity));
    this.starts = starts;
    this.alive = new Set(living);
  }

  /** Seconds since `key` started to fall (Infinity: at rest from the start). */
  since(key: string, now: number): number {
    return Math.max(0, now - (this.starts.get(key) ?? -Infinity)) / 1000;
  }
}
