// The spine of a body in parts (map-3d-ragdoll), and the pose its own small movements bend it into (twitch.ts): a layer over
// the fall. The solver (ragdoll.ts) has the trunk as one stiff piece and stays so, as every fall's end was approved; here
// three nodes between the pelvis and the shoulders bend it, each shoulder turns about the chest's middle, and every other
// joint takes its own bend. What hangs over the legs goes as far as the thighs take the places it hangs from.
//
// The torso's picture is drawn over a net of points as a garment's is (bodies.ts), one piece on finer rows, so it curves and
// never splits, and its stains and rips stay on their places. The numbers were tuned by eye with the user on the prototype
// (openspec: twitching-bodies, prototype/). No clock, no chance, no three.js.
import { hang, type Net, type NetPoint } from "./garments";
import { BONES, HALF, type Fall, waistOf, type Loose, type Pose } from "./ragdoll";

/** How far joints are turned from the pose the fall has, in degrees: the parts', the spine's nodes' and the shoulders'. */
export type Bends = Record<string, number>;
type Spot = [number, number];

export const SPINE = ["waist", "back", "chest"]; // from the bottom
const NODES = [0.35, 0.52, 0.68]; // where: shares of the way from the pelvis to the neck, over a skirt's top, under the shoulders
const SOFT = 0.1; // each bends over this much on both sides of it
const COUNTER = 0.35; // the hips and the legs turn the other way by this share: the body bends about its middle
const FINE = 40; // steps along the spine
const [YOKE, OVER] = [0.5, 0.8]; // a shoulder takes the chest beside it along: from here up, whole from here (shares of the spine)
const RAD = Math.PI / 180;

/** A turn and a shift: (x, y) goes to (c x - s y + dx, s x + c y + dy). */
type Way = [c: number, s: number, dx: number, dy: number];
const NOWHERE: Way = [1, 0, 0, 0];
const after = ([a, b, x, y]: Way, [c, s, dx, dy]: Way): Way => [a * c - b * s, b * c + a * s, a * dx - b * dy + x, b * dx + a * dy + y];
const back = ([c, s, x, y]: Way): Way => [c, -s, -(c * x + s * y), s * x - c * y];
const go = ([c, s, dx, dy]: Way, x: number, y: number): Spot => [c * x - s * y + dx, s * x + c * y + dy];
const about = (a: number, x: number, y: number): Way => {
  const [c, s] = [Math.cos(a), Math.sin(a)];
  return [c, s, x - c * x + s * y, y - s * x - c * y];
};
const smooth = (v: number): number => {
  const u = Math.min(1, Math.max(0, v));
  return u * u * (3 - 2 * u);
};

/** How a body's part was off its place when a kill took it off: turned so far and shifted. It keeps that as it flies. */
export type Cast = Record<string, Way>;

/** A body as it is drawn: the fall's pose with its joints bent. */
export interface Bent {
  pose: Pose;
  points: Record<string, { x: number; y: number }>;
  /** What hangs over the legs, as it hangs then (worked out when asked for). */
  readonly nets: Net[];
  /** Where a place of the torso in the T-pose is; null: the torso is straight, `pose` has it. */
  torso: ((x: number, y: number) => Spot) | null;
  /** The place on the spine at this share of the way from the pelvis to the neck. */
  along: (share: number) => Spot;
  /** Where the turns took each part, from its place in the fall. */
  ways: Record<string, Way>;
}

/** The parts, each after the one it hangs from, a cut body's upper half before what is on it. */
const ORDER = ["torso", HALF, ...Object.keys(BONES).filter((n) => n !== "torso")];

/** The pose of `fall` as it is now, its joints turned by `bends` more; what came off it only as `cast` has it. */
export function bent(fall: Fall, bends: Bends, cast: Cast = {}): Bent {
  const pose = fall.pose();
  const [px, py] = fall.rest.pelvis;
  const long = py - fall.rest.neck[1];
  const loose = new Map(fall.loose.map((l): [string, Loose] => [l.root, l]));
  const halved = loose.has(HALF);
  const bend = (name: string) => (bends[name] ?? 0) * RAD;
  // the spine in the T-pose: its middle line, and how far it is turned, by the way up
  const turn = (s: number) => SPINE.reduce((sum, name, i) => sum + bend(name) * smooth((s - NODES[i] + SOFT) / (2 * SOFT)), 0);
  const line: Spot[] = [[px, py]];
  for (let i = 0; i < FINE; i++) {
    const a = turn((i + 0.5) / FINE);
    line.push([line[i][0] + (Math.sin(a) * long) / FINE, line[i][1] - (Math.cos(a) * long) / FINE]);
  }
  const all = turn(1);
  // the shoulders turn about the middle of the chest at their height, and the torso's picture goes with them
  const collar = (side: string, share = 1): Way => about(bend(`${side}_shoulder`) * share, px, fall.rest[`${side}_shoulder`][1]);
  const shrugged = (x: number, y: number): Spot => {
    const side = x < px ? "left" : "right";
    const out = Math.abs(x - px) / Math.abs(fall.rest[`${side}_shoulder`][0] - px);
    return go(collar(side, smooth(out) * smooth(((py - y) / long - YOKE) / (OVER - YOKE))), x, y);
  };
  const curved = (x: number, y: number): Spot => {
    const s = (py - y) / long;
    if (s <= 0) return [x, y];
    const i = Math.min(FINE - 1, Math.floor(s * FINE));
    const u = s * FINE - i; // past the neck: straight on
    const a = turn(s);
    const [p, q] = [line[i], line[i + 1]];
    return [p[0] + (q[0] - p[0]) * u + Math.cos(a) * (x - px), p[1] + (q[1] - p[1]) * u + Math.sin(a) * (x - px)];
  };
  /** From the T-pose to where a trunk (a half of one) lies. */
  const lying = ([c, s, x, y, rx, ry]: Pose[string]): Way => [c, s, x - (c * rx - s * ry), y - (s * rx + c * ry)];
  const trunk = lying(pose.torso);
  const [nx, ny] = line[FINE];
  const [uc, us] = [Math.cos(all), Math.sin(all)];
  const upper: Way = [uc, us, nx - (uc * px - us * (py - long)), ny - (us * px + uc * (py - long))];
  const middle = go(trunk, ...curved(px, py - NODES[1] * long));
  const whole = about(-COUNTER * all, ...middle);
  const above = after(whole, after(trunk, after(upper, back(trunk))));
  const shoulder = (side: string): Way => {
    const on = halved ? lying(pose[HALF]) : trunk;
    return after(halved ? ways[HALF] : above, after(on, after(collar(side), back(on))));
  };

  // the thighs: under a skirt the knees stay within its hem, so both give way together
  const thigh = (side: string, share: number): Way => {
    const [, , x, y] = pose[`${side}_upper_leg`];
    return about(bend(`${side}_upper_leg`) * share, x, y);
  };
  const kneeAt = (side: string, share: number): Spot => {
    const { x, y } = fall.points[`${side}_knee`];
    return go(thigh(side, share), x, y);
  };
  const apart = (share: number) => {
    const [a, b] = [kneeAt("left", share), kneeAt("right", share)];
    return Math.hypot(a[0] - b[0], a[1] - b[1]);
  };
  let share = 1;
  if (fall.worn.knees < Infinity) {
    const hem = Math.max(fall.worn.knees, apart(0));
    if (apart(1) > hem) {
      let [low, high] = [0, 1];
      for (let i = 0; i < 12; i++) {
        share = (low + high) / 2;
        if (apart(share) > hem) high = share;
        else low = share;
      }
      share = low;
    }
  }

  const ways: Record<string, Way> = halved ? {} : { [HALF]: above };
  const out: Pose = {};
  const points: Bent["points"] = { ...fall.points };
  const put = (k: string, way: Way) => {
    const [x, y] = go(way, fall.points[k].x, fall.points[k].y);
    points[k] = { x, y };
  };
  const from = (name: string): Way => {
    const parent = fall.bone[name].parent!;
    if (parent !== "torso" && parent !== HALF) return ways[parent];
    if (name.endsWith("leg")) return whole;
    return name.endsWith("arm") ? shoulder(name.split("_")[0]) : parent === HALF ? ways[HALF] : above;
  };
  for (const k of ["pelvis", "left_hip", "right_hip"]) put(k, whole);
  if (halved) put("waist:down", whole);
  else for (const side of ["left", "right"]) put(`${side}_shoulder`, shoulder(side));
  if (!halved) put("neck", above);
  for (const name of ORDER) {
    if (!pose[name]) continue;
    const [pc, ps, x, y, jx, jy] = pose[name];
    const { joint, end } = fall.bone[name];
    if (loose.has(name)) {
      const [c, s, dx, dy] = cast[name] ?? NOWHERE;
      ways[name] = [c, s, x - c * x + s * y + dx, y - s * x - c * y + dy];
      put(joint, ways[name]);
      if (name === HALF) for (const side of ["left", "right"]) put(`${side}_shoulder`, shoulder(side));
    } else ways[name] = name === "torso" ? whole : after(from(name), about(bend(name) * (name.endsWith("upper_leg") ? share : 1), x, y));
    if (name !== "torso") put(end, ways[name]);
    const [c, s] = after(ways[name], [pc, ps, 0, 0]);
    out[name] = [c, s, ...go(ways[name], x, y), jx, jy];
  }

  // a garment goes where the thighs take it: as far as the place it hangs from has moved, a skirt still over both legs
  const hung = (n: Net, much: number): Spot[] => {
    const p = { ...pose };
    for (const side of ["left", "right"]) {
      const [c, s, x, y, jx, jy] = pose[`${side}_upper_leg`];
      const [tc, ts] = after(thigh(side, much), [c, s, 0, 0]);
      p[`${side}_upper_leg`] = [tc, ts, x, y, jx, jy];
    }
    const places = n.points.map((q) => hang(q, p, 1));
    const knee = (side: string) => {
      const [x, y] = kneeAt(side, much);
      return { x, y };
    };
    if (n.garment.closed) fall.worn.cover(places, p, { left_knee: knee("left"), right_knee: knee("right") });
    return places;
  };
  const idle = !bends.left_upper_leg && !bends.right_upper_leg;
  const draped = (n: Net): Net => {
    const [was, now] = idle ? [null, null] : [hung(n, 0), hung(n, share)];
    return {
      ...n,
      points: n.points.map((q, i): NetPoint => {
        const [x, y] = go(whole, q.x + (now ? now[i][0] - was![i][0] : 0), q.y + (now ? now[i][1] - was![i][1] : 0));
        return { ...q, x, y };
      }),
    };
  };
  let nets: Net[] | null = null;
  const lies = after(whole, trunk);
  const straight = halved || ![...SPINE, "left_shoulder", "right_shoulder"].some((name) => bends[name]);
  return {
    pose: out,
    points,
    get nets() {
      return (nets ??= fall.nets.map(draped));
    },
    torso: straight ? null : (x, y) => go(lies, ...curved(...shrugged(x, y))),
    along: (s) => go(lies, ...curved(px, py - s * long)),
    ways,
  };
}

/** The pose of `fall` as the solver has it. */
export function unbent(fall: Fall): Pick<Bent, "pose" | "points" | "nets" | "torso"> {
  return { pose: fall.pose(), points: fall.points, nets: fall.nets, torso: null };
}

/** How each part `fall` has loose was off its place as it was cut: `whole`, the same body before that, bent by `bends`. */
export function castOf(fall: Fall, whole: Fall, bends: Bends): Cast {
  const { ways } = bent(whole, bends);
  const { pelvis, neck } = whole.points;
  const waist = (fall.rest.pelvis[1] - waistOf(fall.rest)[1]) / (fall.rest.pelvis[1] - fall.rest.neck[1]);
  return Object.fromEntries(
    fall.loose.map(({ root }): [string, Way] => {
      const { x, y } = root === HALF ? { x: pelvis.x + waist * (neck.x - pelvis.x), y: pelvis.y + waist * (neck.y - pelvis.y) } : whole.points[BONES[root].joint];
      const [to, down] = go(ways[root], x, y);
      return [root, [ways[root][0], ways[root][1], to - x, down - y]];
    }),
  );
}
