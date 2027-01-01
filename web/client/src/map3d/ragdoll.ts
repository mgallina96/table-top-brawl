// The fall of a fighter killed standing (map-3d-ragdoll): points at the joints with their masses, bones of fixed length,
// limits at the joints, a floor, in fixed steps. It runs in the card's own plane, y down, the floor at FLOOR, in units of
// a 96th of the figure's height. One killed standing is thrown to their side while the card tips from its lean onto the
// floor about its foot; gravity in the plane fades with the tip, and the blow's share over the map's rows carries the
// whole card (`carry`). Nothing pulls it back to its cell: what is solid round the cell stops it. One killed lying starts turned a quarter, the card flat: no weight in
// its plane, only the blow's jolt and the limbs letting go. One downed alive falls as one killed standing; killed then, they
// start from the pose that fall left them in, and only the jolt moves them.
// A kill far past death takes parts off (dismemberment: `lost`): cut from the joint they hung from before the first step
// and thrown as the overkill has it. They share the plane, the steps and the solid cells with the body, and nothing else:
// nothing of theirs moves it.
// Half the falls end face down (faceDown(), by the seed): the body turns over about its trunk as the card tips. The solver
// knows nothing of it: it works out the fall to the other side, front up, in a room mirrored too, and way() says where that is
// on the card, turned over on the way and mirrored at the end, when the picture is the back's.
// A fall between levels (`drop`) has a time in the air before all that: the body, its middle still in the plane, turns to its side with
// its limbs trailing, over no floor; then the floor is there and it goes on as any fall, with the speed it came down with. Its
// height and its way across are the scene's (moves.ts). `t` counts from the edge, `since` from the landing.
// What the body wears over its legs hangs on it (garments.ts): it moves nothing of the body, but that a skirt keeps the
// knees within its hem.
// The numbers were tuned by eye with the user on the prototypes (openspec: map-3d-ragdoll, free-falls and dismemberment, prototype/): the
// falls are what they approved, so compare with them before changing one.
//
// No clock and no Math.random: the time comes in, the chance from the seed, and steps are counted, so the same inputs
// give the same body whatever the frames drawn. No three.js and no canvas: bodies.ts draws it, scene.ts places it.
import { Nets, type Garment, type Net, type NetPoint } from "./garments";
import { STOREY } from "./levels";

/** A portrait's body in parts (portraits.py): left and right are the picture's; `joints` and the pieces' places are in
 * the parts' pixels, `scale` of them to one of the portrait's; `stand`: each piece's angle in the portrait's pose;
 * `garments`: what hangs over the legs, from the back to the front; `back`: the same body from behind (a fall may end
 * on it, and drag.ts turns one over); `layers`, `shoes` (they start at the T-pose's row `from`, and sit as firmly as `fit`) and `pose` (the portrait's own
 * joints, in its pixels): what its rips tear (tears.ts). */
export interface Parts {
  scale: number;
  joints: Record<string, [number, number]>;
  stand?: Record<string, number>;
  pieces: Record<string, Shape>;
  garments?: Garment[];
  back?: Back;
  layers?: Layer[];
  shoes?: { from: number; fit?: number };
  pose?: Record<string, [number, number]>;
}
/** One layer of the clothes, the outermost first (torn-clothes): the portrait's rows and the pieces' (`back`: from behind) with
 * the garments over it off, each in the portrait's own box (the first's are the portrait's), and what its garment covers of
 * them ("1"; the innermost has none: it never tears). */
export interface Layer {
  name?: string;
  rows?: string[];
  pieces?: Record<string, string[]>;
  back?: Record<string, string[]>;
  covers?: { rows: string[]; pieces: Record<string, string[]> };
}
/** The same body seen from behind, mirrored into the front's places: its pieces, the garments' other sides, as many and in the
 * same order, and the hair that hangs from the head over the back. */
export interface Back {
  pieces: Record<string, Shape>;
  garments?: Shape[];
  hair?: Shape;
}
/** A picture's place and its rows. */
export interface Shape {
  x: number;
  y: number;
  rows: string[];
}

/** How a fighter fell, as the map node's `falls` has it: the side (1 right, -1 left), the force, the seed, the push (the
 * way of the blow on the floor, a sign by column and one by row; [0, 0]: none), whether they were killed standing, and
 * the room: the cells free to the west, the north, the east and the south of theirs. `after`: the fall that downed them, if
 * they were killed as it left them. `drop`: one between levels: the columns and the rows from the cell they landed on to
 * the one they went over, and how many levels. */
export type FallEntry = [side: number, force: string, seed: number, push: [number, number], stood: boolean, room: [number, number, number, number], after?: FallEntry | null, drop?: Drop];
export type Drop = [columns: number, rows: number, levels: number];

/** The first of a fall and those it goes on from. */
export const firstOf = (entry: FallEntry): FallEntry => (entry[6] ? firstOf(entry[6]) : entry);

/** The air's numbers, all of a fall between levels that isn't any other fall's (docs/dev/web.md): change them on the prototype
 * (openspec: falls-between-levels, prototype/). Speeds are in the fall's units (a 96th of the figure's height) a second. */
export const AIR_S = 0.4; // one level takes this long in the air, several that times the root of their number: a storey under the drag's gravity
export const DROP = {
  turn: [26, 52], // how far it turns toward its side on the way, in degrees, one from standing (from, to) ...
  turnLying: [8, 28], // ... and one from lying, flat as it is
  settle: 0.35, // how much of that turning a flat one keeps as it lands
  pitch: 55, // how far a flat one's card tips up on the way, at the middle of it, in degrees: they roll off the edge, their limbs over them
  trail: 1500, // how hard the air holds the limbs back, one from standing (units a second squared at the landing's speed of one level)
  loose: 0.45, // how much of what the blow does to each limb it does in the air: the rest of it waits for the landing
  adrift: 0.2, // how much of their throw the parts that came off have in the air; from the landing on, the rest of it, but none of it up
  land: 0.5, // how much of the speed it comes down with the body has as the floor stops it, one from standing ...
  splay: 230, // ... and how fast that throws out the limbs of one from lying, a level
  buckle: [60, 150], // how fast the knees give way to the landing of a level (from, to)
  cross: 1.5, // a landing beside the hole: over the last level it goes across with this power of the way down
} as const;
export const airOf = (entry: FallEntry): number => (entry[7] ? AIR_S * Math.sqrt(entry[7][2]) : 0);

/** What a kill took off (dismemberment), as the map node's `lost` has it: the harm, the overkill, the parts (pieces'
 * names, or HALF). */
export type LostEntry = [harm: string, over: number, parts: string[]];

export const HALF = "half"; // the body cut in two at the waist: the part that comes off is all that is above it
const WAIST = 0.3; // where: this share of the way from the pelvis to the neck, over the top of every garment
const THROW = [1, 2]; // the least and the most of the throw, else the overkill itself
export const FLOOR = 96; // the floor's line, and the figure's height
export const FAR = 3; // the most free cells `room` tells of on a side (falls.py): this many, and nothing solid is known there
export const STEP = 1 / 240; // a step, in seconds
export const LONGEST = 2.2; // at rest by then, from the landing on
export const FORCES: Record<string, number> = { light: 0.6, normal: 1, heavy: 1.6 };
export const CELL = FLOOR / 1.45; // a cell: a card is cards.ts's PERSON_CELLS of them tall
export const FOOT = 0.3 * CELL; // a standing card's foot: this far south of its cell's middle (scene.ts's FOOT_AHEAD)
const CARRY = [52, 92]; // how fast a normal blow to the north, to the south carries the whole body that way
const SLIGHT = 0.5; // struck straight up or down the map it still goes to its side: at least this share of the blow
export const GAP = 3; // how far off a solid cell the points stay (a limb's half) ...
const SOLE = 2; // ... and the foot's line
const BACK = 0.2 * CELL; // with a solid cell right to the north, the blow carries the foot only this far that way
const RUB = 0.1; // how much of its slide along a solid cell a point loses, a round
const ROUNDS = 14; // the bones and the limits are put right this many times a step
const GRAVITY = 560;
const LIMB_GRAVITY = 0.35; // the arms': with the whole of it the body looks propped up on them
const BLOW = 95; // how fast a normal blow throws the chest
const TIP_AT = 0.1; // the card starts to tip
const SLOW = 1.5; // nothing faster than this: at rest
const RAD = Math.PI / 180;
const HELD = 5; // a limit the starting pose is past is this much wider than that pose, in degrees
const DOWN = 0.5; // how many falls end face down
const THIN = 0.12; // turning over, the body is never seen thinner than this share of its width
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
const ABOVE = ["neck", "left_shoulder", "right_shoulder"]; // the trunk's points over the waist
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
// what came off (dismemberment): how fast it is thrown, how fast it spins, how long and how high one killed lying loses
// flies over the floor (from and to; a standing one's falls with the card), and how it slows in the air, then on the floor
const [THROWN, RISES, SPIN, AIR, HOP] = [[105, 180], [60, 190], [3, 9], [0.34, 0.5], [16, 32]];
const [ASTRAY, ALOFT, LANDED] = [0.6, 0.8, [14, 40]];
const HEAVY = { thrown: 0.6, rises: 0.5, spin: 0.4, hop: 0.35, own: 0.6 }; // half a body: these shares, and its own way kept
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

/** What came off in one piece: its first part and all of them, its points, the joint left on the body, and (killed lying)
 * how long it is in the air and how high it hops. */
export interface Loose {
  root: string;
  parts: string[];
  keys: string[];
  stump: string;
  air: number;
  hop: number;
}

/** A part's place: the cosine and sine of its turn, its joint now (x, y) and in the T-pose (rx, ry). */
export type Placed = [number, number, number, number, number, number];
export type Pose = Record<string, Placed>;
/** (x, y) goes to (a x + b y + c, d x + e y + f). */
export type Affine = [a: number, b: number, c: number, d: number, e: number, f: number];

/** A point and how far the solid cells round the body's let it go. */
interface Held<Q extends { x: number; y: number }> {
  q: Q;
  west: number;
  north: number;
  east: number;
  south: number;
}

/** Chances from 0 to 1 from a whole number (mulberry32). */
export function chances(seed: number): () => number {
  let s = seed;
  return () => {
    s |= 0;
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** The middle of some points and its speed, by their masses. */
function means(points: Point[]): [x: number, y: number, vx: number, vy: number] {
  const m = points.reduce((s, q) => s + 1 / q.w, 0);
  const of = (f: "x" | "y" | "vx" | "vy") => points.reduce((s, q) => s + q[f] / q.w, 0) / m;
  return [of("x"), of("y"), of("vx"), of("vy")];
}

/** The side, the push and the room of a fall seen in a mirror. */
function mirrored([side, , , [x, y], , [west, north, east, south]]: FallEntry): [number, [number, number], FallEntry[5]] {
  return [-side, [-x, y], [east, north, west, south]];
}

/** A joint's limit, widened to hold the bend it starts with: else the first step throws the limb open. */
function holding([least, most]: [number, number], start: number): [number, number] {
  const a = within180(start);
  return [a < least ? a - HELD : least, a > most ? a + HELD : most];
}

/** Whether a fall ends face down: any that throws the body, by its seed; never a body with no back to show. One killed as an
 * earlier fall left it, or gone over an edge so, stays on that one's side; one killed lying on its card isn't thrown over. */
export function faceDown(parts: Parts, [, , seed, , stood, , after]: FallEntry): boolean {
  return after ? faceDown(parts, after) : !!parts.back && stood && chances(seed * 7331 + 41)() < DOWN;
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

/** The waist, where a body is cut in half: a joint of the T-pose `rest`. */
export function waistOf(rest: Record<string, [number, number]>): [number, number] {
  const at = (i: 0 | 1) => rest.pelvis[i] + WAIST * (rest.neck[i] - rest.pelvis[i]);
  return [at(0), at(1)];
}

/** The parts of `lost` that come off this figure: a garment over the legs hides a whole one, so its lower leg does. */
export function partsOff(parts: Parts, lost: LostEntry | null): string[] {
  if (!lost) return [];
  const clad = !!parts.garments?.length;
  return [...new Set(lost[2].map((name) => (clad ? name.replace("upper_leg", "lower_leg") : name)))];
}

/** One fall, from the figure in the portrait's pose (`parts.stand`), standing or lying as the tipped card shows it, to
 * the body at rest. */
export class Fall {
  t = 0; // since its start
  /** How long it is in the air before it lands (0: it starts on the floor). */
  readonly air: number;
  still = false;
  readonly flat: boolean; // killed lying
  readonly rest: Record<string, [number, number]>;
  readonly points: Record<string, Point> = {};
  readonly bones: [string, string, number][] = []; // two points and their distance
  readonly restAngle: Record<string, number> = {};
  private readonly tipFor: number;
  private readonly spread: [number, number];
  private landed = false;
  /** How far each joint may turn, in degrees: BONES' limits, wide enough for the pose the figure starts in. */
  readonly limits: Record<string, [number, number]>;
  readonly worn: Nets;
  private readonly resumed: boolean; // killed as an earlier fall left them
  private readonly all: Point[];
  private readonly links: [Point, Point, number][];
  /** What came off, each in one piece, in `lost`'s order. */
  readonly loose: Loose[] = [];
  /** The parts, as they hang once the lost ones are cut. */
  bone: Record<string, Bone> = BONES;
  private limited: { name: string; joint: string; end: string; from: string }[] = LIMITED;
  private readonly flying = new Map<Point, Loose>();
  private rested: [Point, number, number][] = []; // the body at rest while a piece still moves
  /** How far the blow has carried the whole body over the map's rows (south: more), one killed standing. */
  carry = 0;
  private speed = 0; // the carry's
  /** How far from their cell's middle the solid cells are: west, north, east, south. */
  private readonly solid: [number, number, number, number];
  /** Its portrait has a back. */
  readonly backed: boolean;
  /** The room the solver has: the entry's, mirrored for a fall that ends face down. */
  readonly room: FallEntry[5];
  private held: Held<Point>[] = []; // every point, from the first step on
  private draped: Held<NetPoint>[] = []; // ... and the garments'
  private aloft: { levels: number; way: [number, number]; r: () => number; sunk: number } | null = null; // not landed yet: the throw that waits for the floor
  private thrown = new Map<Loose, [number, number]>(); // ... and that of what came off
  /** One killed standing: the lines in their plane where the solid cells to the north and to the south are. */
  private span: [number, number] = [-Infinity, Infinity];

  /** `down`: it ends face down. */
  constructor(parts: Parts, tall: number, entry: FallEntry, lost: LostEntry | null = null, readonly down = faceDown(parts, entry)) {
    const [, force, seed, , stood, , after] = entry;
    const [side, push, room] = down ? mirrored(entry) : [entry[0], entry[3], entry[5]];
    this.flat = !stood;
    this.air = airOf(entry);
    this.room = room;
    this.backed = !!parts.back;
    this.solid = room.map((free) => (free + 0.5) * CELL) as [number, number, number, number];
    const j = (this.rest = jointsOf(parts, tall));
    const stand = parts.stand ?? {};
    this.stand(stand);
    this.limits = Object.fromEntries(LIMITED.map(({ name, limit }) => [name, holding(limit, stand[name] ?? 0)]));
    // the garments' chances are their own: the body's stay what they are without them
    const was = after ? new Fall(parts, tall, after, null, down).at(Infinity) : null;
    this.resumed = !!was;
    this.worn = was?.worn ?? new Nets(parts.garments ?? [], parts.scale * (tall / FLOOR), j, stood ? [side, 0] : push, chances(seed * 104729 + 7));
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
    if (!stood) {
      if (was) this.resume(was);
      this.jolt(side, FORCES[force] ?? 1, push, chances(seed * 7919 + 13));
      this.spread = [0, 0];
      this.tipFor = 0;
      this.flap(0);
      this.sever(partsOff(parts, lost), push[0] || push[1] ? push : [side, 0], lost?.[1] ?? 0, seed);
      this.launch(side, entry[7], seed);
      return;
    }
    // the blow: at the chest and the head, away from the striker; the knees give way, to a side the seed picks. Its share
    // over the columns throws the body in the card's plane, the one over the rows carries the card
    const blow = FORCES[force] ?? 1;
    const way = Math.hypot(...push);
    const share = way ? Math.max(SLIGHT, Math.abs(push[0]) / way) : 1;
    if (way) this.speed = (push[1] / way) * blow * CARRY[push[1] > 0 ? 1 : 0];
    for (const [k, f] of PUSHED) p[k].vx += side * blow * share * BLOW * f + n() * 8;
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
    this.spread = [r(), r()];
    this.tipFor = 0.62 + 0.08 * r();
    if (down) this.face();
    this.flap(0);
    this.sever(partsOff(parts, lost), [side, 0], lost?.[1] ?? 0, seed);
    this.launch(side, entry[7], seed);
  }

  /** Seconds since it landed, or since its start with no drop (under 0: in the air). */
  get since(): number {
    return this.t - this.air;
  }

  /** The points of the body: all but what came off. */
  private get own(): Point[] {
    return this.all.filter((q) => !this.flying.has(q));
  }

  /** One who will turn over starts where way() shows them as they stood: a stance that isn't straight is another one seen
   * over its trunk's line. */
  private face(): void {
    const [a, b, c, d, e, f] = this.way()!; // it goes back the same way
    for (const q of this.all) [q.x, q.y] = [a * q.x + b * q.y + c, d * q.x + e * q.y + f];
  }

  /** Over the edge: the blow's throw waits for the floor, as the scene has the way across; the body turns to its `side`. Its
   * chances are its own, or every other fall would be another. */
  private launch(side: number, drop: Drop | undefined, seed: number): void {
    if (!drop) return;
    const r = chances(seed * 32452843 + 17);
    const own = this.own;
    const [mx, my, vx, vy] = means(own);
    const [least, most] = this.flat ? DROP.turnLying : DROP.turn;
    const spin = (side * (least + (most - least) * r()) * RAD) / this.air;
    for (const q of own) [q.vx, q.vy] = [(q.vx - vx) * DROP.loose - spin * (q.y - my), (q.vy - vy) * DROP.loose + spin * (q.x - mx)];
    for (const piece of this.loose) {
      const keys = piece.keys.map((k) => this.points[k]);
      const [, , px, py] = means(keys);
      this.thrown.set(piece, [px, py]);
      for (const q of keys) [q.vx, q.vy] = [q.vx - px * (1 - DROP.adrift), q.vy - py * (1 - DROP.adrift)];
    }
    this.aloft = { levels: drop[2], way: [vx, vy], r, sunk: Math.max(0, ...this.all.map((q) => q.y + q.pad - FLOOR)) };
  }

  /** A step in the air: no weight and no floor in the plane; the air holds back what is light, and no point goes under the line
   * the scene lowers to the floor. */
  private float(): void {
    this.t += STEP;
    const own = this.own;
    const upright = this.flat ? Math.sin(this.pitch * RAD) : 1; // the share of the way down that is in its plane
    if (upright) {
      const up = (q: Point) => DROP.trail * upright * (this.t / AIR_S) * STEP * q.w; // the faster it falls and the lighter it is, the more
      const mean = own.reduce((s, q) => s + up(q) / q.w, 0) / own.reduce((s, q) => s + 1 / q.w, 0);
      for (const q of own) q.vy -= up(q) - mean;
    }
    const drag = Math.exp(-STEP * 0.8);
    for (const q of this.all) {
      q.vx *= drag;
      q.vy *= drag;
      [q.px, q.py] = [q.x, q.y];
      q.x += q.vx * STEP;
      q.y += q.vy * STEP;
    }
    for (let i = 0; i < ROUNDS; i++) this.round();
    if (!this.flat)
      for (const some of [own, ...this.loose.map((l) => l.keys.map((k) => this.points[k]))]) {
        const under = Math.max(...some.map((q) => q.y + q.pad)) - FLOOR - this.aloft!.sunk * Math.max(0, 1 - this.t / this.air); // as it started, and the less the nearer the floor
        if (under > 0) for (const q of some) [q.y, q.py] = [q.y - under, q.py - under];
      }
    for (const q of this.all) [q.vx, q.vy] = [(q.x - q.px) / STEP, (q.y - q.py) / STEP];
    this.flap(STEP);
    if (this.since >= 0) this.touch();
  }

  /** The floor is there: the blow's throw goes on, and the body has some of the speed it came down with. */
  private touch(): void {
    const { levels, way, r } = this.aloft!;
    this.aloft = null;
    const speed = ((2 * levels * STOREY * CELL) / this.air) * DROP.land;
    const own = this.own;
    const [mx, my, ux, uy] = means(own);
    if (this.flat) {
      const [turning, heavy] = own.reduce(([l, m], { x, y, vx, vy, w }) => [l + ((x - mx) * (vy - uy) - (y - my) * (vx - ux)) / w, m + ((x - mx) ** 2 + (y - my) ** 2) / w], [0, 0]);
      const spin = (turning / heavy) * (1 - DROP.settle);
      for (const q of own) [q.vx, q.vy] = [q.vx + spin * (q.y - my), q.vy - spin * (q.x - mx)];
    }
    for (const q of own) {
      q.vx += way[0];
      q.vy += way[1] + (this.flat ? 0 : speed);
    }
    for (const [{ keys }, [vx, vy]] of this.thrown)
      for (const k of keys) {
        const q = this.points[k];
        q.vx += vx * (1 - DROP.adrift);
        q.vy += this.flat ? vy * (1 - DROP.adrift) : Math.max(0, vy) + speed / DROP.land;
      }
    const hard = Math.sqrt(levels);
    const between = ([least, most]: readonly [number, number]) => (least + (most - least) * r()) * hard;
    if (this.flat) {
      for (const [k] of LOOSE) {
        const q = this.points[k];
        if (this.flying.has(q)) continue;
        const [x, y] = [q.x - mx, q.y - my];
        const f = (DROP.splay * hard * (0.4 + 0.6 * r())) / (Math.hypot(x, y) || 1);
        q.vx += x * f;
        q.vy += y * f;
      }
      return;
    }
    const knee = r() < 0.5 ? -1 : 1;
    for (const k of ["left_knee", "right_knee"]) if (!this.flying.has(this.points[k])) this.points[k].vx += knee * between(DROP.buckle);
  }

  /** The parts `off` cut from what they hung from, before the first step, and thrown along `way` (the card's plane) as
   * hard as the overkill `over` has it. */
  private sever(off: string[], way: [number, number], over: number, seed: number): void {
    if (!off.length) return;
    this.bone = Object.fromEntries(Object.entries(BONES).map(([k, b]) => [k, { ...b }]));
    const stumps: Record<string, string> = {};
    if (off.includes(HALF)) stumps[HALF] = this.halve();
    for (const name of off) if (name !== HALF) stumps[name] = this.cut(name);
    this.all.push(...Object.values(this.points).slice(this.all.length));
    this.links.splice(0, this.links.length, ...this.bones.map(([a, b, l]): [Point, Point, number] => [this.points[a], this.points[b], l]));
    this.limited = LIMITED.filter(({ name }) => !off.includes(name)).map(({ name }) => ({ name, ...this.bone[name] }));
    const r = chances(seed * 15485863 + 29);
    for (const root of off) {
      const parts = [root];
      for (const [k, b] of Object.entries(this.bone)) if (parts.includes(b.parent!) && !off.includes(k)) parts.push(k);
      this.fling({ root, parts, keys: [this.bone[root].joint, ...parts.map((k) => this.bone[k].end)], stump: stumps[root], air: 0, hop: 0 }, way, Math.min(THROW[1], Math.max(THROW[0], over)), r);
    }
  }

  /** A limb or the head cut at its joint: it gets a point of its own there. The joint left on the body. */
  private cut(name: string): string {
    const p = this.points;
    const b = this.bone[name];
    const [stump, own] = [b.joint, `${name}:cut`];
    p[own] = { ...p[stump], w: p[b.end].w, light: false };
    this.rest[own] = this.rest[stump];
    this.bones.find(([x, y]) => x === stump && y === b.end)![0] = own;
    b.joint = own;
    for (const o of Object.values(this.bone)) if (o.parent === name) o.from = own;
    return stump;
  }

  /** The body cut through the waist: the trunk is two rigid halves, each with a point of its own at the cut. The torso
   * stays the hips'; HALF is the other, and the head and the arms hang from it. The point left on the hips. */
  private halve(): string {
    const [p, rest] = [this.points, this.rest];
    const [up, down] = ["waist:up", "waist:down"];
    const mix = (f: "x" | "y" | "vx" | "vy") => p.pelvis[f] + WAIST * (p.neck[f] - p.pelvis[f]);
    for (const k of [up, down]) {
      p[k] = { ...p.pelvis, x: mix("x"), y: mix("y"), vx: mix("vx"), vy: mix("vy"), w: 1 / 2 };
      rest[k] = waistOf(rest);
    }
    const [above, below] = [TRUNK.filter((k) => ABOVE.includes(k)), TRUNK.filter((k) => !ABOVE.includes(k))];
    const across = ([a, b]: [string, string, number]) => (above.includes(a) && below.includes(b)) || (above.includes(b) && below.includes(a));
    const kept = this.bones.filter((l) => !across(l));
    const own = ([[up, above], [down, below]] as const).flatMap(([k, half]) => half.map((o): [string, string, number] => [k, o, Math.hypot(rest[k][0] - rest[o][0], rest[k][1] - rest[o][1])]));
    this.bones.splice(0, this.bones.length, ...kept, ...own);
    for (const [name, o] of Object.entries(this.bone)) {
      if (o.parent !== "torso") continue;
      const leg = name.endsWith("leg");
      if (!leg) o.parent = HALF;
      o.from = leg ? down : up;
    }
    this.bone.torso.end = down;
    this.bone[HALF] = { parent: "torso", joint: up, end: "neck", from: "", limit: null };
    for (const name of ["torso", HALF]) {
      const { joint, end } = this.bone[name];
      this.restAngle[name] = Math.atan2(rest[end][1] - rest[joint][1], rest[end][0] - rest[joint][0]);
    }
    return down;
  }

  /** A piece thrown, `far` how hard, a little astray and spinning; its place in `loose` and its flight set. */
  private fling(piece: Loose, way: [number, number], far: number, r: () => number): void {
    const between = ([least, most]: number[]) => least + (most - least) * r();
    const half = piece.root === HALF;
    const share = half ? HEAVY : { thrown: 1, rises: 1, spin: 1, hop: 1, own: 0 };
    piece.air = between(AIR);
    piece.hop = between(HOP) * share.hop;
    const a = Math.atan2(way[1], way[0]) + (r() * 2 - 1) * ASTRAY;
    const v = far * between(THROWN) * share.thrown;
    const [vx, vy] = this.flat ? [Math.cos(a) * v, Math.sin(a) * v] : [Math.cos(a) * v, -far * between(RISES) * share.rises];
    const [mx, my] = this.centre(piece);
    const spin = (r() < 0.5 ? -1 : 1) * between(SPIN) * share.spin;
    for (const k of piece.keys) {
      const q = this.points[k];
      [q.vx, q.vy] = [q.vx * share.own + vx - spin * (q.y - my), q.vy * share.own + vy + spin * (q.x - mx)];
      q.light &&= half;
      this.flying.set(q, piece);
    }
    this.loose.push(piece);
  }

  /** The middle of a piece that came off. */
  centre({ keys }: Loose): [number, number] {
    const q = keys.map((k) => this.points[k]);
    return [q.reduce((s, o) => s + o.x, 0) / q.length, q.reduce((s, o) => s + o.y, 0) / q.length];
  }

  /** How high over the floor a piece is, off one killed lying (off a standing one the card's own tip shows it). */
  lift({ air, hop }: Loose): number {
    const u = this.since / air;
    return this.flat && u > 0 && u < 1 ? 4 * hop * u * (1 - u) : 0;
  }

  /** How high over the floor the piece a point is on is (0: the body's). */
  liftOf(key: string): number {
    const piece = this.flying.get(this.points[key]);
    return piece ? this.lift(piece) : 0;
  }

  /** The garments' nets, as they hang now. */
  get nets(): Net[] {
    return this.worn.all;
  }

  /** The garments `h` seconds on; the speed of their fastest point. */
  private flap(h: number): number {
    if (!this.worn.all.length) return 0;
    const since = this.flat ? this.since : this.since - TIP_AT - this.tipFor / 2;
    const ease = this.resumed ? 1 : this.flat || this.landed ? Math.min(1, Math.max(0, since / FOLDS)) : 0;
    this.worn.step(h, this.t, this.pose(), this.points, ease * ease * (3 - 2 * ease));
    let most = 0;
    for (const d of this.draped) {
      const { q } = d;
      const [x, y] = this.free(d);
      if (x !== q.x) [q.x, q.vx] = [x, 0];
      if (y !== q.y) [q.y, q.vy] = [y, 0];
      most = Math.max(most, Math.hypot(q.vx, q.vy));
    }
    return most;
  }

  /** The figure as an earlier fall, at rest, left it: its places from the foot of its card moved to a flat one's, from the
   * middle of the cell. */
  private resume(was: Fall): void {
    const south = was.flat ? 0 : FOOT + was.carry - FLOOR / 2;
    for (const [k, q] of Object.entries(this.points)) [q.x, q.y] = [was.points[k].x, was.points[k].y + south];
    for (const { points } of this.nets) for (const q of points) [q.y, q.vx, q.vy] = [q.y + south, 0, 0];
  }

  /** Killed lying: the figure turned a quarter to `side` about its middle, as the tipped card shows it, and struck. One
   * limp already is only struck, where it lies. */
  private jolt(side: number, blow: number, [bx, by]: [number, number], r: () => number): void {
    const p = this.points;
    const middle = FLOOR / 2;
    if (!this.resumed) for (const q of this.all) [q.x, q.y] = [-side * (q.y - middle), side * q.x + middle];
    else if (!bx && !by) return;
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
    for (const [k, about, least, most] of this.resumed ? [] : LET_GO) {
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
    const u = Math.min(1, Math.max(0, (this.since - TIP_AT) / this.tipFor));
    return Math.min(1, u < 0.85 ? 1.06 * (u / 0.85) ** 2 : 1 + 0.06 * (1 - (u - 0.85) / 0.15) ** 2);
  }

  /** How far up from flat the card of one who fell from lying is tipped, in the air: degrees, about its middle. */
  get pitch(): number {
    return this.flat && this.air && this.since < 0 ? DROP.pitch * Math.sin((Math.PI * this.t) / this.air) : 0;
  }

  /** How much of its front the body shows, turning over: 1 all of it, -1 all of its back. */
  private get shown(): number {
    if (!this.down) return 1;
    const u = this.flat ? 1 : Math.min(1, Math.max(0, (this.since - TIP_AT) / this.tipFor));
    const k = Math.cos(Math.PI * u * u * (3 - 2 * u));
    return Math.abs(k) < THIN ? (k < 0 ? -THIN : THIN) : k;
  }

  /** The side it shows: 1 its front, -1 its back. */
  get shows(): 1 | -1 {
    return this.shown < 0 ? -1 : 1;
  }

  /** From the solver's plane to the card's, for the body or a `piece` that came off it: (x, y) goes to (a x + b y + c,
   * d x + e y + f); null: they are the same. At its end the fall is mirrored; before, what is beside the trunk's line goes
   * over it. */
  way(piece: Loose | null = null): Affine | null {
    if (!this.down) return null;
    const k = this.shown;
    if (k === -1) return [-1, 0, 0, 0, 1, 0];
    const p = this.points;
    const { joint, end } = this.bone.torso;
    const o = p[joint];
    const long = Math.hypot(p[end].x - o.x, p[end].y - o.y) || 1;
    const [x, y] = [(p[end].x - o.x) / long, (p[end].y - o.y) / long];
    const [a, b, d, e] = [k * y * y - x * x, -x * y * (1 + k), x * y * (1 + k), y * y - k * x * x];
    const body: Affine = [a, b, -o.x - a * o.x - b * o.y, d, e, o.y - d * o.x - e * o.y];
    // over the floor's line, as the solver keeps it
    const low = Math.max(...this.all.map((q) => (this.flying.has(q) ? -Infinity : d * q.x + e * q.y + body[5])));
    body[5] -= Math.max(0, low - FLOOR);
    if (this.air) {
      // one from another level turns far in the air: off the solid cells too (they are mirrored, as the fall is)
      const xs = this.own.map((q) => a * q.x + b * q.y + body[2]);
      const [past, short] = [Math.max(...xs) - (this.solid[0] - GAP), this.solid[2] - GAP + Math.min(...xs)];
      body[2] -= past > 0 && short < 0 ? (past - short) / 2 : Math.max(0, past) + Math.min(0, short);
    }
    if (!piece) return body;
    // a piece turns over as the body does, but flies its own way
    const [cut, stump] = [p[piece.keys[0]], p[piece.stump]];
    const [far, under] = [cut.x - stump.x, cut.y - stump.y];
    return [a, b, body[2] - far - a * far - b * under, d, e, body[5] + under - d * far - e * under];
  }

  /** Where a place of the solver's plane is on the card, on the body or on a `piece`. */
  place(x: number, y: number, piece: Loose | null = null): [number, number] {
    const w = this.way(piece);
    return w ? [w[0] * x + w[1] * y + w[2], w[3] * x + w[4] * y + w[5]] : [x, y];
  }

  /** The piece that came off a point is on (null: it is the body's). */
  pieceOf(key: string): Loose | null {
    return this.flying.get(this.points[key]) ?? null;
  }

  /** How far a part is turned from the T-pose, in radians. */
  turn(name: string): number {
    const { joint, end } = this.bone[name];
    const [a, b] = [this.points[joint], this.points[end]];
    return Math.atan2(b.y - a.y, b.x - a.x) - this.restAngle[name];
  }

  /** How far a part is turned against the one it hangs from, in degrees, from -180 to 180. */
  bend(name: string): number {
    return within180((this.turn(name) - this.turn(this.bone[name].parent!)) / RAD);
  }

  /** The fall at `t` seconds from its start (never back), or at rest. */
  at(t: number): this {
    while (this.t < t && !this.still) this.step();
    return this;
  }

  /** How far each point may go: to the solid cells round theirs, no nearer than the figure reached before the blow. In a
   * standing one's plane the rows are its height: lean() sees to the north, the carry to the south. */
  private fence(): void {
    const [west, north, east, south] = this.solid.map((far) => far - GAP);
    const middle = FLOOR / 2;
    const held = <Q extends { x: number; y: number }>(q: Q): Held<Q> => ({
      q,
      west: Math.min(q.x, -west),
      east: Math.max(q.x, east),
      north: this.flat ? Math.min(q.y, middle - north) : -Infinity,
      south: this.flat ? Math.max(q.y, middle + south) : Infinity,
    });
    this.held = this.all.map(held);
    this.draped = this.nets.flatMap((n) => n.points).map(held);
  }

  /** The place nearest to a held point that the solid cells leave free. */
  private free<Q extends { x: number; y: number }>({ q, west, north, east, south }: Held<Q>): [number, number] {
    return [Math.min(east, Math.max(west, q.x)), Math.min(south, this.span[1], Math.max(north, this.span[0], q.y))];
  }

  /** The points kept off the solid cells, once: one stopped slides along them, not freely. */
  private hold(): void {
    for (const h of this.held) {
      const { q } = h;
      const [x, y] = this.free(h);
      const [dx, dy] = [x !== q.x, y !== q.y];
      q.x = dy && !dx ? x + (q.px - x) * RUB : x;
      q.y = dx && !dy ? y + (q.py - y) * RUB : y;
    }
  }

  /** The whole body carried on over the rows, as far as the solid cells let it. */
  private slide(drag: number): void {
    if (!this.speed) return;
    this.carry += this.speed * STEP;
    this.speed *= drag;
    const stopped = Math.min(this.lowest, Math.max(CELL / 2 - this.solid[1] - BACK, this.carry));
    if (stopped !== this.carry) [this.carry, this.speed] = [stopped, 0];
  }

  /** The most a solid cell to the south lets the body be carried that way. */
  private get lowest(): number {
    return this.solid[3] - FOOT - SOLE;
  }

  /** Tipped against a solid cell to the north, the body slides down it, its feet going out: held by its points instead,
   * the bones stretched. Only one with no way out to the south either is pressed together. */
  private lean(sin: number): void {
    const room = this.solid[1] + FOOT - SOLE;
    let need = -Infinity;
    for (const q of this.all) if (!this.flying.has(q)) need = Math.max(need, (FLOOR - q.y) * sin - room); // what came off stops there alone
    if (need > this.carry) [this.carry, this.speed] = [Math.max(this.carry, Math.min(this.lowest, need)), 0];
    this.span = [FLOOR - (room + this.carry) / sin, FLOOR + this.lowest + SOLE - this.carry];
  }

  private step(): void {
    if (!this.held.length) this.fence();
    if (this.aloft) return this.float();
    const lean = 20 + 70 * this.tip; // the card's, in degrees back from upright (cards.ts's LEAN)
    const up = Math.max(0, Math.cos(lean * RAD)); // the share of gravity along the card
    this.t += STEP;
    const past = this.flat ? this.since : this.since - TIP_AT - this.tipFor; // since the card landed
    const flat = past > 0;
    if (flat && !this.flat && !this.landed) this.land();
    const drag = this.flat ? Math.exp(-STEP * (5 + 16 * this.since)) : flat ? Math.exp(-STEP * (9 + 30 * past)) : Math.exp(-STEP * 0.8);
    for (const q of this.all) {
      const own = this.flat && this.flying.get(q); // off one lying it flies over the floor, then the floor stops it
      const slow = own ? Math.exp(-STEP * (this.since < own.air ? ALOFT : LANDED[0] + LANDED[1] * (this.since - own.air))) : drag;
      q.vy += GRAVITY * (q.light ? LIMB_GRAVITY : 1) * up * STEP;
      q.vx *= slow;
      q.vy *= slow;
      q.px = q.x;
      q.py = q.y;
      q.x += q.vx * STEP;
      q.y += q.vy * STEP;
    }
    this.slide(drag);
    for (let i = 0; i < ROUNDS; i++) this.round();
    if (!this.flat) this.lean(Math.sin(lean * RAD));
    for (const [q, x, y] of this.rested) [q.x, q.y, q.px, q.py] = [x, y, x, y];
    let [most, off] = [0, 0]; // the body's fastest point, and the pieces'
    for (const q of this.all) {
      q.vx = (q.x - q.px) / STEP;
      q.vy = (q.y - q.py) / STEP;
      const v = Math.hypot(q.vx, q.vy);
      if (this.flying.has(q)) off = Math.max(off, v);
      else most = Math.max(most, v);
    }
    if (!this.rested.length) most = Math.max(most, this.flap(STEP), Math.abs(this.speed));
    if (!flat) return;
    if (this.since + STEP > LONGEST || (most < SLOW && off < SLOW && this.loose.every(({ air }) => !this.flat || this.since > air))) this.still = true;
    // the body rests where it would with the pieces thrown any harder: they go on without it
    else if (most < SLOW && !this.rested.length) [this.rested, this.speed] = [this.all.filter((q) => !this.flying.has(q)).map((q) => [q, q.x, q.y]), 0];
  }

  /** The floor stops the card: the loose limbs spread a little from the body's middle. */
  private land(): void {
    this.landed = true;
    const [mx, my] = this.middle();
    for (const [k, speed] of LOOSE) {
      const q = this.points[k];
      if (this.flying.has(q) && this.flying.get(q)!.root !== HALF) continue; // half a body's arms and head still go on
      const [x, y] = [q.x - mx, q.y - my];
      const f = (speed * (0.4 + this.spread[k.startsWith("left") ? 0 : 1])) / (Math.hypot(x, y) || 1);
      q.vx += x * f;
      q.vy += y * f;
    }
  }

  /** The bones put back to their length, the joints within their limits, the points off what is solid and over the floor:
   * once. */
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
    for (const { name, joint, end, from } of this.limited) {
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
    this.hold();
    if (this.flat || this.aloft) return;
    for (const q of this.all)
      if (q.y > FLOOR - q.pad) {
        q.y = FLOOR - q.pad;
        q.x += (q.px - q.x) * q.grip;
      }
  }

  /** The knees put back within a skirt's hem. */
  private close(): void {
    if (this.worn.knees === Infinity) return;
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
    for (const [name, { joint }] of Object.entries(this.bone)) {
      const a = this.turn(name);
      const [q, r] = [this.points[joint], this.rest[joint]];
      out[name] = [Math.cos(a), Math.sin(a), q.x, q.y, r[0], r[1]];
    }
    return out;
  }

  /** The body's middle, without what it wears nor what came off it. */
  middle(): [number, number] {
    let [x, y, m] = [0, 0, 0];
    for (const k of MIDDLE) {
      const q = this.points[k];
      if (this.flying.has(q)) continue;
      x += q.x / q.w;
      y += q.y / q.w;
      m += 1 / q.w;
    }
    return [x / m, y / m];
  }
}

/** When the bodies fell (map-3d-ragdoll): one the client had drawn alive at the update before falls from then on; any
 * other (a reload, a pan, another level) lies at rest from the start. One downed, then killed, falls twice: a fall is
 * the same while its entry is. */
export class FallClock {
  private alive = new Set<string>();
  private starts = new Map<string, { of: string; at: number }>();

  /** How the map's fallen fell, by key, and its living, in view, at `now` (ms). */
  update(fallen: Iterable<[string, FallEntry]>, living: Iterable<string>, now: number): void {
    const starts = new Map<string, { of: string; at: number }>();
    for (const [key, entry] of fallen) {
      const [of, had] = [JSON.stringify(entry), this.starts.get(key)];
      starts.set(key, had?.of === of ? had : { of, at: this.alive.has(key) ? now : -Infinity });
    }
    this.starts = starts;
    this.alive = new Set(living);
  }

  /** Seconds since `key` started to fall (Infinity: at rest from the start). */
  since(key: string, now: number): number {
    return Math.max(0, now - (this.starts.get(key)?.at ?? -Infinity)) / 1000;
  }
}
