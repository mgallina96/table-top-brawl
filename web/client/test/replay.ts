// The recorded drags (fixtures/drags.json) played from their first picture on, to the bodies' rest: where every point is, each
// EVERY steps. fixtures/drags_noback.json is this of the solver as it was before backs came (real-backs).
import { Rag, type V } from "../src/map3d/drag";
import { Fall } from "../src/map3d/ragdoll";
import { CELL, FLOOR, room, WHO } from "./dragged";
import file from "./fixtures/drags.json";

const EVERY = 480;
const PLACES: Record<string, [[number, number], number]> = { Aida: [[4, 6], 1], "Marie-Claire": [[9.6, 4], -1] };

/** Of each drag, its pictures: every point's place and every cloth's, one after the other, in thousandths of a unit. */
export function replay(Solver: typeof Rag): number[][][] {
  return file.tracks.map((t) => {
    const p = WHO[t.index];
    const [[x, z], side] = PLACES[t.body];
    const fall = new Fall(p.parts, t.rows, [side, "normal", 11 + t.index * 7, [0, 0], true, [3, 3, 3, 3]]).at(Infinity);
    const b = new Solver(fall, [x * CELL, z * CELL + fall.carry - FLOOR], room());
    const key = t.keys[0][1] as unknown as { pts: number[][]; nets: number[][][]; grip: [string, number][] | null; own: object };
    b.pts.forEach((q, i) => ([q.x, q.y, q.z, q.vx, q.vy, q.vz, q.px, q.py, q.pz, q.on] = key.pts[i]));
    b.nets.forEach((net, i) => net.points.forEach((q, j) => ([q.x, q.y, q.z, q.vx, q.vy, q.vz] = key.nets[i][j])));
    b.grip = key.grip && key.grip.map(([k, w]) => [b.p[k], w]);
    const own = key.own as { hand: V; hv: V };
    Object.assign(b, own, { hand: [...own.hand], hv: [...own.hv] });
    const seen: number[][] = [];
    let [g, l] = [0, 0];
    for (let i = 0; i < t.steps + 4 * EVERY; i++) {
      if (i === Math.min(t.let ?? Infinity, t.steps)) b.release();
      if (t.goals[g] === i) [b.goal, g] = [[t.goals[g + 1], t.goals[g + 2]], g + 3];
      if (t.lifts[l]?.[0] === i) [b.lifting, l] = [t.lifts[l][1] as boolean, l + 1];
      b.step();
      if (i % EVERY === 0) seen.push([...b.pts, ...b.nets.flatMap((n) => n.points)].flatMap((q) => [q.x, q.y, q.z].map((v) => Math.round(v * 1000))));
    }
    return seen;
  });
}
