// The two sides of a dragged body (map-3d-drag, "The two sides of a body"): the bodies the feel was approved on, given a
// back, each with one side to the camera until it is turned over. That a body with no back moves as it did is in
// dragnoback.test.ts.
import { describe, expect, it, vi } from "vitest";
import { add, dot, Rag, Room, unit, type V } from "../src/map3d/drag";
import { Fall, type Parts } from "../src/map3d/ragdoll";
import { CELL, deep, FLOOR, FULL, rests, room, run, STEP, WHO } from "./dragged";

vi.setConfig({ testTimeout: 120_000 });

const TILT = (38 * Math.PI) / 180;
const EYE: V = [0, Math.cos(TILT), Math.sin(TILT)]; // to the camera
const HELD = ["head", "torso", "left_lower_arm", "right_lower_arm", "left_upper_arm", "right_upper_arm", "left_lower_leg", "right_lower_leg", "left_upper_leg", "right_upper_leg"];
const DEG = 180 / Math.PI;

/** Body `n` with a back, at rest on a cell's place of `where` (an open floor). */
function backed(n: number, [x, z]: [number, number] = [7.4, 6.2], where = new Room(CELL, 16, 12, new Float64Array(16 * 12)), seed = n): Rag {
  const p = WHO[n % WHO.length];
  const parts: Parts = { ...p.parts, back: { pieces: p.parts.pieces, garments: p.parts.garments } };
  const fall = new Fall(parts, p.height - p.raised, [n % 2 ? 1 : -1, "normal", seed, [0, 0], true, [3, 3, 3, 3]], null, false).at(Infinity);
  return new Rag(fall, [x * CELL, z * CELL + fall.carry - FLOOR], where);
}
/** Its part `name` taken, lifted or not: two thirds of the way to its end, the trunk by its chest, or so far
 * along to the pelvis (`at`). */
function take(b: Rag, name: string, lifting = true, at = 0.145): void {
  const { joint, end } = name === "torso" ? { joint: "neck", end: "pelvis" } : b.fall.bone[name];
  const [p, q] = [b.p[joint], b.p[end]];
  const t = name === "torso" ? at : 2 / 3;
  b.take(name, [p.x + (q.x - p.x) * t, p.y + (q.y - p.y) * t, p.z + (q.z - p.z) * t]);
  b.lifting = lifting;
}
/** How far the way the trunk's front looks is from the camera's, about its length: 0 front, 180 back. */
function angle(b: Rag): number {
  const { face, len } = b.frames().chest;
  const to = unit(add(EYE, len, -dot(EYE, len)));
  const across: V = [len[1] * to[2] - len[2] * to[1], len[2] * to[0] - len[0] * to[2], len[0] * to[1] - len[1] * to[0]];
  return Math.atan2(dot(face, across), dot(face, to)) * DEG;
}
/** The picture's width, a share of its whole. */
const wide = (b: Rag) => Math.abs(Math.cos(angle(b) / DEG));
const yaw = (b: Rag) => Math.atan2(b.p.right_shoulder.z - b.p.left_shoulder.z, b.p.right_shoulder.x - b.p.left_shoulder.x);
/** Whether it looks up, or down, at the side it shows. */
const settledOn = (b: Rag) => b.axesNow()[2][1] * b.shows;

describe("the two sides of a body (map-3d-drag)", () => {
  it('Scenario "Turned over in the air": its back within 0.6 s of f, its front within 0.6 s of the next', () => {
    for (const [i, part] of ["head", "left_lower_arm", "right_lower_leg", "torso"].entries()) {
      const b = backed(i);
      take(b, part);
      run(b, 2.5);
      expect(b.shows).toBe(1);
      for (const side of [-1, 1]) {
        let [changes, was, over] = [0, b.shows, -1];
        b.flip();
        run(b, 1, (t) => {
          if (b.shows !== was) [changes, was] = [changes + 1, b.shows];
          if (over < 0 && !b.over) over = t;
        });
        expect([b.shows, changes], part).toEqual([side, 1]);
        expect(over, part).toBeGreaterThan(0);
        expect(over, part).toBeLessThan(0.6);
      }
    }
  });

  it('Scenario "One turn": the angle only grows, front before edge on and back after, thin for less than 0.2 s', () => {
    for (const n of [0, 1, 2]) {
      const b = backed(n);
      take(b, "head");
      run(b, 2.5);
      const seen: [number, number][] = [];
      let thin = 0;
      let last = angle(b);
      let sum = last;
      b.flip();
      while (b.over && seen.length < 480) {
        b.step();
        const now = angle(b);
        sum += ((((now - last) % 360) + 540) % 360) - 180;
        last = now;
        seen.push([sum, b.shows]);
        thin += Number(wide(b) < 0.5) * STEP;
      }
      const way = Math.sign(seen[seen.length - 1][0] - seen[0][0]);
      expect(Math.min(...seen.slice(1).map(([a], i) => (a - seen[i][0]) * way))).toBeGreaterThan(-0.5);
      // the side changes where it is narrowest
      const at = Math.abs(seen[seen.findIndex(([, side]) => side < 0)][0]);
      expect(Math.abs(at - 90)).toBeLessThan(15);
      expect(thin).toBeLessThan(0.2);
    }
  });

  it('Scenario "Turned over on the floor": at rest face down, no point of it under the floor', () => {
    for (let n = 0; n < (FULL ? 24 : 6); n++)
      for (const part of ["left_lower_arm", "right_lower_arm"]) {
        const b = backed(n, [10.5, 5], room());
        take(b, part, false);
        run(b, 0.2);
        b.flip();
        expect(rests(b)).toBeLessThan(5);
        expect([b.shows, settledOn(b) > 0.3], `${n} ${part}`).toEqual([-1, true]);
        expect(Math.min(...b.pts.map((q) => q.y))).toBeGreaterThan(-0.01);
        expect(deep(b)).toBeLessThan(0.02);
      }
  });

  it('Scenario "A still hand": one side, never narrow, its shoulders hardly turning', () => {
    for (const [k, part] of HELD.entries())
      for (const jerk of [0, 2]) {
        const b = backed(k, [7.4 + (k % 3) * 0.3, 6.2], undefined, 5 + k * 3);
        take(b, part);
        b.goal = [b.goal[0] + (k % 2 ? jerk : -jerk) * CELL, b.goal[1]];
        run(b, 1.7);
        let [turned, was, least] = [0, yaw(b), 1];
        const side = b.shows;
        run(b, 3.3, () => {
          const now = yaw(b);
          turned += Math.atan2(Math.sin(now - was), Math.cos(now - was));
          was = now;
          least = Math.min(least, wide(b));
          expect(b.shows).toBe(side);
        });
        expect(Math.abs(turned) * DEG, `${part} ${jerk}`).toBeLessThan(45);
        expect(least, `${part} ${jerk}`).toBeGreaterThan(0.7);
      }
  });

  it('Scenario "Held across the middle": held across its waist or its balance point it doesn\'t go round like a needle', () => {
    for (const [k, at] of [0.4, 0.5, 0.58, 0.65, 0.75].entries())
      for (const jerk of [0, 2]) {
        const b = backed(k, [7.4, 6.2], undefined, 5 + k * 3);
        take(b, "torso", true, at);
        b.goal = [b.goal[0] + (k % 2 ? jerk : -jerk) * CELL, b.goal[1]];
        run(b, 2.5);
        const side = b.shows;
        let [turned, was, least] = [0, yaw(b), 1];
        run(b, 7.5, () => {
          const now = yaw(b);
          turned += Math.atan2(Math.sin(now - was), Math.cos(now - was));
          was = now;
          least = Math.min(least, wide(b));
          expect(b.shows).toBe(side);
        });
        expect(Math.abs(turned) * DEG, `${at} ${jerk}`).toBeLessThan(45);
        expect(least, `${at} ${jerk}`).toBeGreaterThan(0.7);
      }
  });

  it("Lowered with the mouse still it keeps its side, though the hand goes over the floor with the mouse's point", () => {
    for (const [k, part] of HELD.entries())
      for (const over of [false, true]) {
        const b = backed(k, undefined, undefined, 3 + k);
        take(b, part);
        const [[x, z], from] = [b.goal, b.hand[1]];
        const still = (s: number) => run(b, s, () => (b.goal = [x, z - (b.hand[1] - from) * Math.tan(TILT)]));
        still(2);
        if (over) b.flip();
        still(1.5);
        b.lifting = false;
        still(1.5);
        rests(b);
        expect(b.shows, `${part} ${over}`).toBe(over ? -1 : 1);
      }
  });

  it('Scenario "Shaken": three cells to and fro for 5 s, on its side', () => {
    for (const [k, part] of HELD.entries()) {
      if (!FULL && k % 2) continue;
      const b = backed(k);
      take(b, part);
      const [x, z] = b.goal;
      let t = 0;
      run(b, 5, () => {
        t += STEP;
        b.goal = [x + 1.5 * CELL * Math.sin(t * (2.6 + k * 0.5)), z];
        expect(b.shows).toBe(1);
      });
    }
  });

  it('Scenario "Rolled by a drag": whole turns alone, 1.2 s apart at least', () => {
    let rolled = 0;
    for (let n = 0; n < (FULL ? 12 : 4); n++) {
      const b = backed(n, [8, 6]);
      take(b, n % 2 ? "left_lower_arm" : "right_lower_arm", false);
      const [x, z] = b.goal;
      let [was, last, over, begun, t] = [b.shows, -9, false, -9, 0];
      run(b, 8, () => {
        t += STEP;
        b.goal = [x + 4 * CELL * Math.sin(t * 2.2), z + 2 * CELL * Math.sin(t * 1.1)];
        if (!!b.over && !over) {
          expect(t - begun).toBeGreaterThan(1.2);
          begun = t;
        }
        over = !!b.over;
        if (b.shows === was) return;
        expect(t - begun).toBeLessThan(0.7); // in a turn, or as it ends
        expect(t - last).toBeGreaterThan(1.2);
        [was, last, rolled] = [b.shows, t, rolled + 1];
      });
    }
    expect(rolled).toBeGreaterThan(0);
  });

  it("A piece with no trunk has one side, half a body two; and one with no back isn't turned", () => {
    const p = WHO[0];
    const parts: Parts = { ...p.parts, back: { pieces: p.parts.pieces } };
    const entry = [1, "normal", 3, [0, 0], true, [3, 3, 3, 3]] as const;
    const of = (off: string, given = parts) => {
      const fall = new Fall(given, p.height - p.raised, [...entry] as never, ["slashing", 1, [off]]).at(Infinity);
      return new Rag(fall, [7 * CELL, 6 * CELL], new Room(CELL, 16, 12, new Float64Array(16 * 12)), fall.loose[0]);
    };
    expect([of("half").backed, of("left_lower_arm").backed, of("half", p.parts).backed]).toEqual([true, false, false]);
    const arm = of("left_lower_arm");
    arm.flip();
    run(arm, 1);
    expect([arm.shows, arm.over]).toEqual([1, null]);
  });
});
