// What a falling body wears over its legs (fighter-garments): a skirt, a coat's panels, its lining. Each is a picture
// bent over a net of NET x NET patches: a point hangs from the torso at the garment's top and more and more from the
// thighs it follows further down, pulled to that place by a damped spring, softer toward the hem, so the hem lags, swings
// and settles a little askew. The top row is fixed to the body. Not a cloth simulation: nothing in it knows its neighbour.
// The numbers were tuned by eye with the user on the prototype (openspec: fighter-garments, prototype/).
//
// ragdoll.ts steps the nets with the fall, bodies.ts draws them. No clock, no Math.random, no three.js, as there; the
// chances come from a generator of the garments' own, so the body falls as it would without them.
import type { Placed, Pose } from "./ragdoll";

/** A garment as portraits.py has it: its place and rows as a piece's; the thighs it hangs on; drawn behind the legs; a
 * skirt, all round both of them. */
export interface Garment {
  x: number;
  y: number;
  rows: string[];
  follow: "left" | "right" | "both";
  behind?: boolean;
  closed?: boolean;
}

type Spot = [number, number];

export const NET = 6; // the net's patches a side
const STIFF = [2600, 400] as const; // the springs at the top and at the hem
const ROOM = 8; // a skirt reaches this far past the thighs on both sides, in the fall's units
const LEGS = 1.3; // from one thigh's side to the other's: this many times the hips' distance
const REACH = 1.07; // a skirt's hem this near the knee counts as at it
const HIPS = ["left_hip", "right_hip"] as const;
const THIGHS = ["left_upper_leg", "right_upper_leg"] as const;
const KNEES = ["left_knee", "right_knee"] as const;

/** A point of a net: where it is and how fast it goes; where it hangs in the T-pose. */
export interface NetPoint {
  x: number;
  y: number;
  vx: number;
  vy: number;
  rest: Spot;
  down: number; // how far down the garment: 0 at its top, 1 at the hem
  leg: number; // how much of it hangs from the thighs, the rest from the torso
  right: number; // ... of that, how much from the right one
  fold: Spot; // its own way off its place, once the body lies
  swing: number; // ... and its turn about the hip, in radians
}

/** Points a picture is bent over, `cols` patches across and `rows` down: the points by rows, `cols` + 1 a row. */
export interface Grid {
  points: { x: number; y: number }[];
  rows: number;
  cols: number;
}

/** A garment's net: NET x NET patches. */
export interface Net extends Grid {
  garment: Garment;
  points: NetPoint[];
}

const smooth = (t: number) => t * t * (3 - 2 * t);
const within = (t: number) => Math.min(1, Math.max(0, t));

/** The nets of a body's garments. */
export class Nets {
  readonly all: Net[];
  /** How far apart the knees may go: a skirt's hem's width (Infinity with none). */
  readonly knees: number;
  private hung = false; // the points are at their first places
  readonly long: number; // how far down the thighs a skirt reaches, 1 the knees

  /** `px`: the parts' pixels to one of the fall's units; `rest`: the T-pose's joints; `sway`: the way the body is
   * thrown, [x, y] signs; `chance`: numbers from 0 to 1, by the fall's seed. */
  constructor(garments: Garment[], px: number, rest: Record<string, Spot>, sway: Spot, chance: () => number) {
    const n = () => chance() * 2 - 1;
    const [l, r] = HIPS.map((k) => rest[k][0]);
    this.all = garments.map((garment) => {
      const [w, h] = [garment.rows[0].length, garment.rows.length];
      const both = garment.follow === "both";
      const free = garment.closed ? 0.45 : 1; // a skirt's folds are held by its other side
      const drift = [(n() * 7 + sway[0] * 2) * free, (n() * 7 + sway[1] * 2) * free];
      const flare = 0.05 + 0.22 * chance();
      const swing = both ? 0 : (garment.follow === "left" ? 1 : -1) * (chance() * 0.55 - 0.1);
      const hem = Array.from({ length: NET + 1 }, () => [n() * 1.6, n() * 2.4]);
      const points: NetPoint[] = [];
      for (let i = 0; i <= NET; i++)
        for (let j = 0; j <= NET; j++) {
          const down = i / NET;
          const x = (garment.x + (w * j) / NET) / px;
          const y = (garment.y + h * down) / px;
          const out = x - (l + r) / 2;
          const right = both ? smooth(within(out / ((r - l) * LEGS) + 0.5)) : garment.follow === "left" ? 0 : 1;
          points.push({
            x: 0, y: 0, vx: 0, vy: 0,
            rest: [x + (both ? out * flare * down * down : 0), y],
            down, right,
            leg: smooth(Math.min(1, down * 2)),
            fold: [(drift[0] + hem[j][0]) * down * down, (drift[1] + hem[j][1]) * down * down],
            swing: swing * down,
          });
        }
      return { garment, points, rows: NET, cols: NET };
    });
    const skirts = garments.filter((g) => g.closed);
    this.knees = skirts.length ? Math.max(...skirts.map((g) => g.rows[0].length)) / px : Infinity;
    const ends = Math.max(0, ...skirts.map((g) => (g.y + g.rows.length) / px));
    this.long = within(((ends - rest.left_hip[1]) / (rest.left_knee[1] - rest.left_hip[1])) * REACH);
  }

  /** The nets a step of `h` seconds on (0: the first places), `t` seconds into the fall, the body in `pose` with its
   * joints at `joints`; `ease`: how much of its own fold each garment has taken (0 to 1). */
  step(h: number, t: number, pose: Pose, joints: Record<string, { x: number; y: number }>, ease: number): void {
    const settle = 0.5 + 0.5 * Math.min(1, t / 1.1); // the springs swing at first, then only come to rest
    for (const { garment, points } of this.all) {
      const places = points.map((q) => hang(q, pose, ease));
      if (garment.closed) this.cover(places, pose, joints);
      points.forEach((q, i) => {
        const [x, y] = places[i];
        if (!this.hung || !q.down) {
          [q.x, q.y, q.vx, q.vy] = [x, y, 0, 0];
          return;
        }
        const k = STIFF[0] + (STIFF[1] - STIFF[0]) * q.down;
        const drag = 2 * Math.sqrt(k) * settle;
        q.vx += ((x - q.x) * k - q.vx * drag) * h;
        q.vy += ((y - q.y) * k - q.vy * drag) * h;
        q.x += q.vx * h;
        q.y += q.vy * h;
      });
    }
    this.hung = true;
  }

  /** A skirt's rows widened (in place) where they don't lie over both thighs: it keeps its width when the legs cross, and
   * no thigh comes out at its side, whatever its own fold does. */
  cover(places: Spot[], pose: Pose, joints: Record<string, { x: number; y: number }>): void {
    const [a, b] = THIGHS.map((k) => pose[k]);
    const [dx, dy] = [-a[1] - b[1], a[0] + b[0]]; // down the thighs, between the two
    const d = Math.hypot(dx, dy) || 1;
    const [ux, uy] = [dy / d, -dx / d]; // across them
    for (let i = 1; i <= NET; i++) {
      const row = places.slice(i * (NET + 1), (i + 1) * (NET + 1));
      const own = row.map(([x, y]) => x * ux + y * uy);
      const down = Math.min(1, (i / NET) * 1.02) * this.long;
      const legs = THIGHS.map((k, s) => {
        const [hx, hy] = [pose[k][2], pose[k][3]];
        const knee = joints[KNEES[s]];
        return (hx + (knee.x - hx) * down) * ux + (hy + (knee.y - hy) * down) * uy;
      });
      const from = Math.min(own[0], own[NET], Math.min(...legs) - ROOM);
      const to = Math.max(own[0], own[NET], Math.max(...legs) + ROOM);
      row.forEach((p, j) => {
        const by = from + ((to - from) * j) / NET - own[j];
        p[0] += ux * by;
        p[1] += uy * by;
      });
    }
  }
}

/** A T-pose's place moved with a part. */
function moved([c, s, x, y, rx, ry]: Placed, [a, b]: Spot): Spot {
  return [c * (a - rx) - s * (b - ry) + x, s * (a - rx) + c * (b - ry) + y];
}

/** Where a net's point hangs with the body in `pose`, `ease` of its own fold in it. */
export function hang(q: NetPoint, pose: Pose, ease: number): Spot {
  const top = moved(pose.torso, q.rest);
  const [c, s] = [Math.cos(q.swing * ease), Math.sin(q.swing * ease)];
  const [l, r] = THIGHS.map((k): Spot => {
    const thigh = pose[k];
    const at = moved(thigh, q.rest);
    const [x, y] = [at[0] - thigh[2], at[1] - thigh[3]];
    return [c * x - s * y + thigh[2], s * x + c * y + thigh[3]];
  });
  const at = (i: 0 | 1) => top[i] * (1 - q.leg) + q.leg * (l[i] * (1 - q.right) + r[i] * q.right) + ease * q.fold[i];
  return [at(0), at(1)];
}
