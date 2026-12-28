// The drags of `drags.json` (map-3d-drag): the user's own, which made earlier versions of the solver twitch, played with the
// approved numbers. In a file of its own: it takes as long as half of drag.test.ts, and files run side by side.
import { expect, it } from "vitest";
import { Rag, type V } from "../src/map3d/drag";
import { Fall } from "../src/map3d/ragdoll";
import { CELL, FLOOR, kick, room, speeds, STEP, WHO } from "./dragged";
import file from "./fixtures/drags.json";

const NONE: V = [0, 0, 0];

// What twitched: which way a knee faces, which way a part's picture looks, a
// garment's two sides. What is drawn is followed on the screen, picture by picture.
it('Scenario "The recorded drags": at most 3% of the pictures with a jump, nothing kicked back and forth', () => {
  const PLACES: Record<string, [[number, number], number]> = { Aida: [[4, 6], 1], "Marie-Claire": [[9.6, 4], -1] };
  const eye = ([x, y, z]: V): [number, number] => [x, z * 0.788 - y * 0.616]; // the camera's own look
  for (const [n, t] of file.tracks.entries()) {
    const p = WHO[t.index];
    const [[x, z], side] = PLACES[t.body];
    const fall = new Fall(p.parts, t.rows, [side, "normal", 11 + t.index * 7, [0, 0], true, [3, 3, 3, 3]]).at(Infinity);
    const b = new Rag(fall, [x * CELL, z * CELL + fall.carry - FLOOR], room());
    const key = t.keys[0][1] as unknown as { pts: number[][]; nets: number[][][]; grip: [string, number][] | null; own: object };
    b.pts.forEach((q, i) => ([q.x, q.y, q.z, q.vx, q.vy, q.vz, q.px, q.py, q.pz, q.on] = key.pts[i]));
    b.nets.forEach((net, i) => net.points.forEach((q, j) => ([q.x, q.y, q.z, q.vx, q.vy, q.vz] = key.nets[i][j])));
    b.grip = key.grip && key.grip.map(([k, w]) => [b.p[k], w]);
    const own = key.own as { hand: V; hv: V };
    Object.assign(b, own, { hand: [...own.hand], hv: [...own.hv] });
    let [g, l, pictures, jumps, kicks, still] = [0, 0, 0, 0, 0, 0];
    const before: Record<string, [number, number][]>[] = [];
    let [was, turn] = [speeds(b), b.pts.map((): V => [0, 0, 0])];
    for (let i = 0; i < t.steps; i++) {
      if (i === t.let) b.release();
      still++;
      if (t.goals[g] === i) [b.goal, g, still] = [[t.goals[g + 1], t.goals[g + 2]], g + 3, 0];
      if (t.lifts[l]?.[0] === i) [b.lifting, l, still] = [t.lifts[l][1] as boolean, l + 1, 0];
      b.step();
      if (i % 10 === 0) {
        const now = speeds(b);
        const change = now.map((v, k): V => [v[0] - was[k][0], v[1] - was[k][1], v[2] - was[k][2]]);
        // the hand long still: a point pushed one way, then at once the other
        if (still > 2 / STEP && b.grip) change.forEach((c, k) => (kicks += Number(Math.min(kick(c, NONE, 10 * STEP), kick(turn[k], NONE, 10 * STEP)) > 0.5 && c[0] * turn[k][0] + c[1] * turn[k][1] + c[2] * turn[k][2] < 0)));
        [was, turn] = [now, change];
      }
      if (i % 8) continue;
      const now: Record<string, [number, number][]> = {};
      for (const [k, f] of Object.entries(b.frames())) {
        if (k.endsWith(":true") || k === "torso") continue;
        const across: V = [f.len[1] * f.face[2] - f.len[2] * f.face[1], f.len[2] * f.face[0] - f.len[0] * f.face[2], f.len[0] * f.face[1] - f.len[1] * f.face[0]];
        const trunk = k === "chest" || k === "hips";
        const [wide, long] = [trunk ? 10 : k === "head" ? 7 : 5, trunk ? 18 : 14];
        now[k] = [[-1, 0], [1, 0], [-1, 1], [1, 1]].map(([a, c]) => eye([0, 1, 2].map((d) => f.o[d] + across[d] * a * wide + f.len[d] * c * long) as V));
      }
      b.nets.forEach((net, j) => (now[`cloth${j}`] = net.points.map((q) => eye([q.x, q.y, q.z]))));
      const [one, two] = before;
      if (two) {
        pictures++;
        jumps += Number(Object.entries(now).some(([k, qs]) => qs.some((q, j) => Math.hypot(q[0] - 2 * one[k][j][0] + two[k][j][0], q[1] - 2 * one[k][j][1] + two[k][j][1]) > 4)));
      }
      before.unshift(now);
      before.length = Math.min(2, before.length);
    }
    expect(jumps / pictures, `drag ${n}`).toBeLessThanOrEqual(0.03);
    expect(kicks, `drag ${n}`).toBe(0);
  }
}, 120_000);
