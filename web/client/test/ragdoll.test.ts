// The fall of a body in parts (map-3d-ragdoll): the solver alone, on the fixture's jointed figure. The falls' look was
// settled by eye on the prototype (openspec: map-3d-ragdoll, prototype/ragdoll.html).
import { beforeAll, describe, expect, it } from "vitest";
import { PERSON_CELLS, portraitSide, PORTRAIT_PX, type Portrait } from "../src/map3d/cards";
import { BONES, Fall, FallClock, FLOOR, jointsOf, LONGEST, type FallEntry, type Parts } from "../src/map3d/ragdoll";
import file from "../../../tests/fixtures/data/portraits/jointed.json";

const FIGURE = file as unknown as Portrait;
const PARTS = FIGURE.parts as Parts;
const CELL = portraitSide(FIGURE) / PORTRAIT_PX / PERSON_CELLS; // a cell, in the fall's units (the figure is FLOOR tall)
const SEEDS = Array.from({ length: 20 }, (_, i) => i * 104729 + 7);
const PUSHES: ([number, number] | null)[] = [null, [1, 0], [-1, 0], [0, 1], [-1, -1], [0, 0]];
const fall = (...entry: FallEntry) => new Fall(PARTS, FIGURE.height, entry);

/** Every side and force with every seed, standing and lying: a push of PUSHES each, taken in turn. */
function* entries(): Generator<FallEntry> {
  const lying = PUSHES.slice(1);
  for (const side of [1, -1])
    for (const force of ["light", "normal", "heavy"])
      for (const [i, seed] of SEEDS.entries()) {
        yield [side, force, seed, null];
        yield [side, force, seed, lying[i % lying.length]];
      }
}

describe("the fall (map-3d-ragdoll)", () => {
  it('Scenario "The same twice": in steps of 16 ms and in one of 3 s, the same pose; another seed, another', () => {
    for (const push of [null, [1, 0]] as const) {
      const entry: FallEntry = [1, "normal", 5, push as [number, number] | null];
      const small = fall(...entry);
      for (let t = 0; t < 3; t += 0.016) small.at(t);
      expect(small.pose()).toEqual(fall(...entry).at(3).pose());
      expect(fall(1, "normal", 6, entry[3]).at(3).pose()).not.toEqual(small.pose());
    }
  });

  describe("every fall to its end", () => {
    // each worked out once, for the two scenarios: 240 of them
    let [stretch, bent, under, longest, wrong] = [0, 0, 0, 0, 0];
    beforeAll(() => {
      for (const entry of entries()) {
        const [side, , , push] = entry;
        const f = fall(...entry);
        const [head, [x, y]] = [f.points.top.x, f.middle()];
        while (!f.still && f.t < LONGEST + 1) {
          f.at(f.t + 0.1);
          for (const [a, b, length] of f.bones) {
            const [p, q] = [f.points[a], f.points[b]];
            stretch = Math.max(stretch, Math.abs(Math.hypot(p.x - q.x, p.y - q.y) / length - 1));
          }
          if (!push) for (const k in f.points) under = Math.max(under, f.points[k].y - FLOOR);
        }
        for (const [name, { limit }] of Object.entries(BONES)) if (limit) bent = Math.max(bent, limit[0] - f.bend(name), f.bend(name) - limit[1]);
        longest = Math.max(longest, f.t);
        const [dx, dy] = [f.middle()[0] - x, f.middle()[1] - y];
        if (!push) wrong += (f.points.top.x - head) * side > 0 ? 0 : 1;
        else if (push[0] || push[1]) wrong += dx * push[0] + dy * push[1] > 0 && Math.hypot(dx, dy) < CELL / 2 ? 0 : 1;
      }
    });

    it('Scenario "Held together": bones, limits, the floor and the time', () => {
      expect(stretch).toBeLessThan(0.05);
      expect(bent).toBeLessThan(10);
      expect(under).toBeLessThan(1e-6);
      expect(longest).toBeLessThanOrEqual(LONGEST);
    });

    it('Scenario "Away from the blow": the head on the fall\'s side; the body along the push, at most half a cell', () => {
      expect(wrong).toBe(0);
    });
  });

  it('Scenario "Limp with no blow": another pose, its middle where it was', () => {
    for (const side of [1, -1])
      for (const seed of SEEDS) {
        const f = fall(side, "normal", seed, [0, 0]);
        const [start, [x, y]] = [f.pose(), f.middle()];
        f.at(3);
        expect(f.pose()).not.toEqual(start);
        expect(Math.hypot(f.middle()[0] - x, f.middle()[1] - y)).toBeLessThan(CELL / 10);
      }
  });

  it("From standing the card tips from its lean to flat; from lying it is flat, the figure a quarter turned", () => {
    const [up, down] = [fall(1, "normal", 5, null), fall(1, "normal", 5, [1, 0])];
    expect([up.tip, down.tip]).toEqual([0, 1]);
    expect(up.points.top.y).toBeLessThan(up.points.left_ankle.y - 80);
    expect(down.points.top.x).toBeGreaterThan(down.points.left_ankle.x + 80);
    expect(fall(-1, "normal", 5, [1, 0]).points.top.x).toBeLessThan(-40);
    expect(up.at(0.4).tip).toBeGreaterThan(0);
    expect(up.at(1).tip).toBe(1);
  });

  it("A figure of another height falls the same, measured by its own", () => {
    const joints = Object.fromEntries(Object.entries(PARTS.joints).map(([k, [x, y]]) => [k, [x / 2, y / 2] as [number, number]]));
    expect(jointsOf({ ...PARTS, joints }, 48)).toEqual(jointsOf(PARTS, 96));
  });
});

describe("when a body falls (map-3d-ragdoll)", () => {
  it("Falls from the update it is first in when it was alive before it, and is at rest from the start when not", () => {
    const clock = new FallClock();
    clock.update([], ["a"], 1000);
    clock.update(["a", "b"], [], 2000);
    expect(clock.since("a", 2500)).toBe(0.5);
    expect(clock.since("b", 2500)).toBe(Infinity);
    clock.update(["a", "b"], [], 3000);
    expect(clock.since("a", 3500)).toBe(1.5); // the same fall
    clock.update([], ["a", "b"], 4000); // undone
    clock.update(["a"], ["b"], 5000);
    expect(clock.since("a", 5250)).toBe(0.25);
  });
});
