// How a dragged body moves (map-3d-drag): the checks the feel was approved with, on its bodies and in its room (dragged.ts).
// The seeds are a few of the prototype's: all of them with DRAG_FULL=1.
import { describe, expect, it, vi } from "vitest";
import { FEEL, Rag, Room, type V } from "../src/map3d/drag";
import { Fall } from "../src/map3d/ragdoll";
import { body, CELL, COLS, deep, FLOOR, FULL, goal, grab, heights, kick, rests, ROWS, room, run, speeds, STEP, stretch, WHO } from "./dragged";

const PARTS = ["torso", "head", "left_lower_arm", "right_lower_leg", "left_upper_leg"];
const EIGHT = [...PARTS, "right_upper_arm", "left_lower_leg", "right_upper_leg"];
const some = (few: number, all: number) => Array.from({ length: FULL ? all : few }, (_, n) => n);
vi.setConfig({ testTimeout: 600_000 }); // a slower machine's, and DRAG_FULL's
/** The prototype's own chances. */
function chances(seed: number): () => number {
  return () => (seed = (seed * 16807) % 2147483647) / 2147483647;
}
const middle = (b: Rag): V => b.middle().map((v) => v / CELL) as V;

describe("the hand (map-3d-drag)", () => {
  it('Scenario "No overshoot": dragged 6 cells in a tenth of a second, there within 1.5 s and never past', () => {
    for (const lifted of [false, true])
      for (const [n, name] of ["left_lower_arm", "right_lower_leg", "torso"].entries())
        for (const m of some(1, 6)) {
          const b = body(n + 3 * m + m, [2.6, 7.3], room(true));
          grab(b, name);
          b.lifting = lifted;
          b.goal = [b.hand[0], b.hand[2]];
          run(b, 1.5);
          const [from, z] = [b.held()[0], b.goal[1]];
          const to = from + 6 * CELL;
          let [past, there] = [0, 9];
          run(b, 3, (t) => {
            b.goal = [from + Math.min(1, t / 0.1) * 6 * CELL, z];
            past = Math.max(past, (b.held()[0] - to) / CELL);
            if (there === 9 && b.held()[0] > to - 0.15 * CELL) there = t;
          });
          expect(past, `${name} ${lifted} ${m}`).toBeLessThanOrEqual(0.05);
          expect(there, `${name} ${lifted} ${m}`).toBeLessThanOrEqual(1.5);
        }
  });

  it('Scenario "Lifted and lowered": 2 cells up by its hand, no point on the floor, then down again', () => {
    const b = body(0, [4, 6.5], room(true));
    grab(b, "left_lower_arm");
    b.goal = [b.hand[0], b.hand[2]];
    b.lifting = true;
    run(b, 3);
    expect(b.held()[1] / CELL).toBeCloseTo(FEEL.carry, 1);
    expect(heights(b)[0]).toBeGreaterThan(0.1);
    b.lifting = false;
    run(b, 3);
    expect(b.held()[1] / CELL).toBeLessThan(0.15);
    expect(heights(b)[0]).toBeLessThan(0.02);
  });

  it('Scenario "Thrown": let go at 8 cells a second it goes on, and lands past where it was let go', () => {
    const b = body(0, [2.6, 7.3], room(true));
    grab(b, "torso");
    b.lifting = true;
    b.goal = [b.hand[0], b.hand[2]];
    run(b, 1.5);
    goal(b, 14, 7.3);
    let speed = 0;
    for (let t = 0; t < 2 && speed < 8; t += STEP) {
      const was = middle(b)[0];
      b.step();
      speed = (middle(b)[0] - was) / STEP;
    }
    expect(speed).toBeGreaterThanOrEqual(8);
    const from = b.held()[0] / CELL;
    b.release();
    const fastest = Math.max(...speeds(b).map((v) => Math.hypot(...v))) / CELL;
    expect(fastest).toBeLessThanOrEqual(FEEL.toss + 1e-6);
    expect(rests(b)).toBeLessThanOrEqual(4);
    expect(middle(b)[0]).toBeGreaterThan(from + 1);
  });
});

describe("how a dragged body moves (map-3d-drag)", () => {
  it("Taken, it lies as its fall left it: no point of it has moved", () => {
    const b = body(1, [10.5, 5]);
    const at = (r: Rag) => r.pts.map((q) => [q.x, q.y, q.z]);
    const was = at(b);
    grab(b, "right_lower_leg");
    expect(at(b)).toEqual(was);
    expect(b.held().map((v) => v / CELL)).toEqual(b.hand.map((v) => expect.closeTo(v / CELL, 6)));
  });

  it('Scenario "It swings": 45 degrees behind the hand, 30 past it, still after 4 s', () => {
    for (const name of ["head", "left_lower_arm", "right_lower_leg", "torso"])
      for (const n of some(1, 6)) {
        const b = body(n, [2.6, 7.3], room(true));
        grab(b, name);
        b.lifting = true;
        const [x, z] = (b.goal = [b.hand[0], b.hand[2]]);
        run(b, 2);
        const tilt = () => (Math.atan2(b.middle()[0] - b.hand[0], b.hand[1] - b.middle()[1]) * 180) / Math.PI;
        const still = tilt();
        let [behind, past, late] = [0, 0, 0];
        run(b, 6, (t) => {
          b.goal = [x + Math.min(1, t / 0.1) * 6 * CELL, z];
          const a = tilt() - still;
          [behind, past] = [Math.min(behind, a), Math.max(past, a)];
          if (t > 4) late = Math.max(late, Math.abs(a));
        });
        expect([behind, past, late], name).toEqual([expect.toSatisfy((a: number) => a <= -45), expect.toSatisfy((a: number) => a >= 30), expect.toSatisfy((a: number) => a <= 15)]);
      }
  });

  it('Scenario "Still in the hand": the mouse still, nothing twitches, whatever part holds it', () => {
    const r = chances(5);
    for (const [k, name] of EIGHT.entries())
      for (const m of some(1, 12)) {
        const b = body(k + 8 * m, [10.5, 5]);
        grab(b, name);
        b.lifting = true;
        for (let i = 0; i < 3; i++) {
          goal(b, 9.5 + 3 * r(), 4 + 3 * r());
          run(b, 0.4);
        }
        run(b, 8);
        // the sharpest change of a point's speed in 20 ms, in weights: a swing is smooth, a twitch isn't
        let [worst, was] = [0, speeds(b)];
        run(b, 1, () => {
          const now = speeds(b);
          now.forEach((v, i) => (worst = Math.max(worst, kick(v, was[i], 10 * STEP))));
          was = now;
        }, 10);
        expect(worst, `${name} ${m}`).toBeLessThanOrEqual(0.05);
      }
  });

  it('Scenario "Held together": bones in their lengths, every body at rest within 4 s and looking up', () => {
    const r = chances(5);
    const bones: number[] = [];
    for (const way of ["slide", "lift", "mixed"])
      for (const n of some(5, 30)) {
        const b = body(n, [10.5, 4.5]);
        let sunk = 0;
        grab(b, PARTS[n % 5]);
        for (let i = 0; i < 12; i++) {
          b.goal = [r() * COLS * CELL, r() * ROWS * CELL];
          b.lifting = way === "lift" || (way === "mixed" && r() < 0.5);
          run(b, 0.17 + r() * 0.83, () => {
            bones.push(stretch(b));
            sunk = Math.max(sunk, deep(b));
          }, 6);
        }
        expect(sunk, `${way} ${n}`).toBeLessThan(0.02);
        expect(rests(b), `${way} ${n}`).toBeLessThanOrEqual(4);
        expect(stretch(b), `${way} ${n}`).toBeLessThanOrEqual(0.01);
        expect(deep(b)).toBeLessThan(0.01);
        expect(b.axesNow()[2][1], `${way} ${n}`).toBeGreaterThan(0);
      }
    bones.sort((a, b) => a - b);
    expect(bones[Math.floor(bones.length * 0.99)]).toBeLessThanOrEqual(0.05);
  });

  it("A body that lost parts, and each piece by itself, hang still and come to rest", () => {
    for (const [n, off] of [["left_upper_leg", "head"], ["half"], ["right_lower_arm"], ["half", "left_upper_arm"]].entries()) {
      const p = WHO[n % 3];
      const fall = new Fall(p.parts, p.height - p.raised, [1, "normal", n, [0, 0], true, [3, 3, 3, 3]], ["slashing", 1.2, off]).at(Infinity);
      for (const piece of [null, ...fall.loose]) {
        const b = new Rag(fall, [10.5 * CELL, 5 * CELL + fall.carry - FLOOR], room(), piece);
        const whole = b.pts.length;
        b.take(b.limbs[0], b.middle());
        b.lifting = true;
        goal(b, 11, 4.6);
        run(b, 5);
        let [worst, was] = [0, speeds(b)];
        run(b, 0.5, () => {
          const now = speeds(b);
          now.forEach((v, i) => (worst = Math.max(worst, kick(v, was[i], 10 * STEP))));
          was = now;
        }, 10);
        expect(worst).toBeLessThanOrEqual(0.05);
        expect(rests(b)).toBeLessThanOrEqual(4);
        expect([b.pts.length, stretch(b) < 0.05, deep(b) < 0.02]).toEqual([whole, true, true]);
      }
    }
  });
});

describe("what stands in the way (map-3d-drag)", () => {
  it('Scenario "Swung against a wall": no point past the wall\'s side, though a wall is drawn cut low', () => {
    // the walls of a level's solids, 1.15 tall: a row of them at 7, cut or not for the view
    const cells = Array.from({ length: ROWS }, () => Array.from({ length: COLS }, (_, x) => Number(x === 7)));
    const walled = Room.of({ at: [0, 0], shapes: [[1.15, "wall", 1]], cells } as unknown as Parameters<typeof Room.of>[0], CELL);
    for (const [n, name] of PARTS.entries()) {
      const b = body(n, [4, 5], walled);
      grab(b, name);
      b.lifting = true;
      b.goal = [b.hand[0], b.hand[2]];
      run(b, 1);
      let far = 0;
      const look = () => (far = Math.max(far, ...b.pts.map((q) => q.x / CELL)));
      goal(b, 11, 5);
      run(b, 1, look);
      goal(b, 5, 5);
      run(b, 0.4, look);
      goal(b, 11, 5);
      run(b, 1, look);
      b.release();
      run(b, 2, look);
      expect(far, name).toBeGreaterThan(6.5);
      expect(far, name).toBeLessThanOrEqual(7);
    }
  });

  it('Scenario "Dropped over furniture": at rest within 4 s, inside nothing, on the counter\'s top over its middle', () => {
    const PLACES: [string, number, number][] = [["the counter", 4, 4], ["the counter's edge", 5, 4.5], ["the counter's south edge", 4, 5], ["the table", 12, 2.6], ["the table's end", 13, 2.5], ["the crate", 12.5, 5.5]];
    for (const [k, [where, x, z]] of PLACES.entries())
      for (const m of some(2, 15)) {
        const n = FULL ? m : 2 * k + m; // every part, over one place or another
        const b = body(n, [x > 8 ? 10.5 : 6, 7.3], room(true));
        grab(b, PARTS[n % 5]);
        b.lifting = true;
        goal(b, x > 8 ? 10.5 : 6, 6.6);
        run(b, 1);
        goal(b, x, z);
        let sunk = 0;
        run(b, 2.5, () => (sunk = Math.max(sunk, deep(b))), 8);
        expect(sunk, `${where} ${n}`).toBeLessThan(0.02);
        expect(rests(b), `${where} ${n}`).toBeLessThanOrEqual(4);
        expect(deep(b), `${where} ${n}`).toBeLessThan(0.01);
        if (where === "the counter") expect(b.pts.some((q) => q.y > 0.6 * CELL), `${where} ${n}`).toBe(true);
      }
  });

  it('Scenario "Over a hole": dragged at open air it stops at its edge; a stair and the map\'s edge the same', () => {
    const cells = Array.from({ length: ROWS }, () => Array(COLS).fill(0));
    const strip = (x: number) => Array.from({ length: ROWS }, (_, y): [number, number] => [x, y]);
    const holed = Room.of({ at: [0, 0], shapes: [], cells, open: strip(9), up: strip(2) } as unknown as Parameters<typeof Room.of>[0], CELL);
    for (const [to, least, most] of [[15, 3, 9], [-3, 3, 9]]) {
      const b = body(0, [6, 5], holed);
      grab(b, "torso");
      goal(b, to, 5);
      const xs = () => b.pts.map((q) => q.x / CELL);
      let [low, high] = [99, 0];
      run(b, 2, () => ([low, high] = [Math.min(low, ...xs()), Math.max(high, ...xs())]));
      expect([low >= least, high <= most]).toEqual([true, true]);
      expect(to > 6 ? Math.max(...xs()) : -Math.min(...xs())).toBeGreaterThan(to > 6 ? 8.7 : -3.3);
    }
  });

  it('Scenario "The table goes": the body on it moves again, and rests on the floor', () => {
    const b = body(0, [12, 2.6], room());
    for (const q of b.pts) [q.y, q.py] = [q.y + 0.5 * CELL, q.y + 0.5 * CELL];
    grab(b, "torso");
    rests(b);
    expect(heights(b)[1]).toBeGreaterThan(0.45);
    const bare = room();
    bare.tops.fill(0);
    b.within(bare);
    expect(b.awake).toBe(true);
    expect(rests(b)).toBeLessThanOrEqual(4);
    expect(heights(b)[0]).toBeLessThan(0.02);
    expect(heights(b)[1]).toBeLessThan(0.45);
    b.within(room()); // the same heights under it as before... but for a table over it now, which wakes it
    expect(b.awake).toBe(true);
  });
});
