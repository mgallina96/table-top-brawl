// The bodies, the room and the measures of the dragged bodies' tests (map-3d-drag): the ones the feel was approved on, the
// parts of three portraits and the user's own recorded drags (fixtures/, copied: a test never reads `data/`).
import { CELL, FLOOR, Fall, type FallEntry, type LostEntry, type Parts } from "../src/map3d/ragdoll";
import { FEEL, PAD, Rag, Room, STEP, type V } from "../src/map3d/drag";
import bodies from "./fixtures/drag_bodies.json";

export const WHO = Object.values(bodies) as unknown as { height: number; raised: number; parts: Parts }[];
/** Every seed of the prototype's checks with DRAG_FULL=1 (minutes), a few of each part without. */
export const FULL = (globalThis as { process?: { env: Record<string, string> } }).process?.env.DRAG_FULL === "1";

// # a wall 1.15 tall, C a counter 0.62, T a table 0.5, K a crate 0.3, P a pillar 1.3, . the floor
const MAP = ["################", "#......#.......#", "#......#...TT..#", "#..CC..........#", "#..CC..#.......#", "#......#....K..#", "#..............#", "#...K....P.....#", "#..............#", "################"];
const TOPS: Record<string, number> = { "#": Infinity, C: 0.62, T: 0.5, K: 0.3, P: Infinity, ".": 0 };
export const [COLS, ROWS] = [16, 10];
/** The room of the prototype; `lane`: with nothing standing along its row 7. */
export function room(lane = false): Room {
  const rows = MAP.map((r, y) => (lane && y === 7 ? "#..............#" : r));
  return new Room(CELL, COLS, ROWS, Float64Array.from(rows.flatMap((r) => [...r].map((c) => TOPS[c] * CELL))), 0, 0);
}

/** Body `n`, at rest where its card stood on a cell's place. */
export function body(n: number, [x, z]: [number, number], where = room(), lost: LostEntry | null = null): Rag {
  const p = WHO[n % WHO.length];
  const entry: FallEntry = [n % 2 ? 1 : -1, "normal", n, [0, 0], true, [3, 3, 3, 3]];
  const fall = new Fall(p.parts, p.height - p.raised, entry, lost).at(Infinity);
  return new Rag(fall, [x * CELL, (z + 0.3) * CELL + fall.carry - FLOOR], where);
}
/** Its part `name` taken, two thirds of the way down. */
export function grab(b: Rag, name: string): void {
  const { joint, end } = b.fall.bone[name];
  const [p, q] = [b.p[joint], b.p[end]];
  b.take(name, [(p.x + 2 * q.x) / 3, (p.y + 2 * q.y) / 3, (p.z + 2 * q.z) / 3]);
}
/** `s` seconds stepped, `each` (of every `every` steps) with the time so far. */
export function run(b: Rag, s: number, each: (t: number) => void = () => {}, every = 1): void {
  for (let i = 0; i < s / STEP; i++) {
    b.step();
    if (i % every === 0) each(i * STEP);
  }
}
/** Let go and stepped until it rests: how long that took (10 s: it never did). */
export function rests(b: Rag): number {
  b.release();
  let t = 0;
  for (; b.awake && t < 10; t += STEP) b.step();
  return t;
}
export const goal = (b: Rag, x: number, z: number): void => void (b.goal = [x * CELL, z * CELL]);
/** How far its bones are from their lengths, the worst, as a share. */
export const stretch = (b: Rag): number => Math.max(...b.links.map(([a, c, l]) => Math.abs(Math.hypot(a.x - c.x, a.y - c.y, a.z - c.z) / l - 1)));
/** How deep any place of it is in what stands or under the floor, in cells. */
export function deep(b: Rag): number {
  let most = 0;
  for (const s of b.samples) {
    const at = (k: "x" | "y" | "z") => s.a[k] + (s.b ? (s.b[k] - s.a[k]) * s.t : 0);
    const [x, y, z] = [at("x"), at("y"), at("z")];
    const [c, r] = [Math.floor(x / CELL), Math.floor(z / CELL)];
    const top = b.room.top(c, r);
    if (top && y < top - 0.01) most = Math.max(most, Math.min(x - c * CELL, (c + 1) * CELL - x, z - r * CELL, (r + 1) * CELL - z, top - y));
    most = Math.max(most, -y);
  }
  return most / CELL;
}
/** The heights of its points over the floor, in cells: the least and the most. */
export function heights(b: Rag): [number, number] {
  const ys = b.pts.map((q) => (q.y - PAD) / CELL);
  return [Math.min(...ys), Math.max(...ys)];
}
export const speeds = (b: Rag): V[] => b.pts.map((q) => [q.vx, q.vy, q.vz]);
/** How hard a point was pushed from one speed to another in `s` seconds, in weights. (The solver's own helpers are left
 * alone here: arrays of another make handed to them slow its steps three times.) */
export const kick = (a: V, b: V, s: number): number => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) / s / FEEL.gravity;
export { CELL, FLOOR, STEP };
