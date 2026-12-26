// The fall of a body in parts (map-3d-ragdoll): the solver alone, on the fixture's jointed figure. The falls' look was
// settled by eye on the prototype (openspec: map-3d-ragdoll, prototype/ragdoll.html).
import { beforeAll, describe, expect, it } from "vitest";
import { PERSON_CELLS, portraitSide, PORTRAIT_PX, type Portrait } from "../src/map3d/cards";
import { BONES, Fall, FallClock, FLOOR, jointsOf, LONGEST, type FallEntry, type Parts } from "../src/map3d/ragdoll";
import file from "../../../tests/fixtures/data/portraits/jointed.json";
import skirtedFile from "../../../tests/fixtures/data/portraits/skirted.json";
import { hang, NET, type Garment } from "../src/map3d/garments";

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

  it('Scenario "A pose past a limit": an elbow bent 150 degrees at the start stays bent, within a limit made wider', () => {
    for (const push of [null, [1, 0]] as const) {
      const f = new Fall({ ...PARTS, stand: { ...PARTS.stand, left_lower_arm: -150 } }, FIGURE.height, [1, "normal", 5, push as [number, number] | null]);
      expect(f.bend("left_lower_arm")).toBeCloseTo(-150, 6);
      expect(f.limits.left_lower_arm).toEqual([-155, 20]);
      expect(f.limits.right_lower_arm).toEqual(BONES.right_lower_arm.limit);
      expect(Math.abs(f.at(0.05).bend("left_lower_arm") + 150)).toBeLessThan(20);
    }
  });

  it('Scenario "Unchanged without garments": the end poses recorded before garments existed', () => {
    const before: [FallEntry, Record<string, [number, number]>][] = [
      [[1, "normal", 5, null], { top: [97.0854, 60.1517], left_wrist: [46.3845, 69.701], right_ankle: [13.0221, 94.8218] }],
      [[-1, "heavy", 11, null], { top: [-89.4153, 77.4853], left_wrist: [-73.3115, 92.5026], right_ankle: [-3.1773, 69.4053] }],
      [[-1, "normal", 5, [1, 0]], { top: [-31.7187, 39.7945], left_wrist: [-11.2403, 31.678], right_ankle: [54.9152, 72.9923] }],
      [[1, "light", 42, [0, 0]], { top: [45.7266, 46.9988], left_wrist: [13.7494, 16.9287], right_ankle: [-34.2401, 20.9548] }],
    ];
    for (const [entry, ends] of before) {
      const { points } = fall(...entry).at(3);
      for (const [k, [x, y]] of Object.entries(ends)) {
        expect(points[k].x).toBeCloseTo(x, 3);
        expect(points[k].y).toBeCloseTo(y, 3);
      }
    }
  });

  it("A figure of another height falls the same, measured by its own", () => {
    const joints = Object.fromEntries(Object.entries(PARTS.joints).map(([k, [x, y]]) => [k, [x / 2, y / 2] as [number, number]]));
    expect(jointsOf({ ...PARTS, joints }, 48)).toEqual(jointsOf(PARTS, 96));
  });
});

describe("garments in a fall (fighter-garments)", () => {
  const SKIRTED = (skirtedFile as unknown as Portrait).parts as Parts;
  const skirt = SKIRTED.garments![0];
  const worn = (garments: Garment[], entry: FallEntry) => new Fall({ ...SKIRTED, garments }, 96, entry);
  const spots = (f: Fall) => f.nets.map((n) => n.points.map((q) => [q.x, q.y]));
  const knees = (f: Fall) => Math.hypot(f.points.left_knee.x - f.points.right_knee.x, f.points.left_knee.y - f.points.right_knee.y);
  /** Standing and lying with every seed, the sides, the forces and the pushes in turn. */
  const FALLS = SEEDS.flatMap((seed, i): FallEntry[] => {
    const [side, force] = [i % 2 ? 1 : -1, ["light", "normal", "heavy"][i % 3]];
    return [[side, force, seed, null], [side, force, seed, PUSHES[1 + (i % (PUSHES.length - 1))]]];
  });
  /** The hem's middle, and where the torso and the thighs alone would carry it. */
  const hem = (f: Fall) => {
    const row = f.nets[0].points.slice(-NET - 1);
    const pose = f.pose();
    const mean = (all: [number, number][]) => [0, 1].map((i) => all.reduce((s, p) => s + p[i], 0) / all.length);
    return [mean(row.map((q) => [q.x, q.y])), mean(row.map((q) => hang(q, pose, 0)))];
  };

  it('Scenario "The same twice": the body and every point of the skirt; another seed, another', () => {
    for (const push of [null, [1, 0]] as const) {
      const entry: FallEntry = [1, "normal", 5, push as [number, number] | null];
      const small = worn([skirt], entry);
      for (let t = 0; t < 3; t += 0.016) small.at(t);
      const once = worn([skirt], entry).at(3);
      expect(small.pose()).toEqual(once.pose());
      expect(spots(small)).toEqual(spots(once));
      expect(spots(worn([skirt], [1, "normal", 6, entry[3]]).at(3))).not.toEqual(spots(once));
    }
  });

  it('Scenario "It lags": the hem trails the thighs on the way, and rests within 10 units of them', () => {
    for (const seed of SEEDS) {
      const f = worn([skirt], [1, "normal", seed, null]);
      let behind = 0;
      let was = hem(f)[1];
      for (let t = 0.05; t < 0.6; t += 0.05) {
        const [is, would] = hem(f.at(t));
        const [dx, dy] = [would[0] - was[0], would[1] - was[1]];
        behind = Math.max(behind, ((would[0] - is[0]) * dx + (would[1] - is[1]) * dy) / (Math.hypot(dx, dy) || 1));
        was = would;
      }
      expect(behind).toBeGreaterThan(2);
      const [is, would] = hem(f.at(3));
      expect(Math.hypot(is[0] - would[0], is[1] - would[1])).toBeLessThan(10);
    }
  });

  it('Scenario "The knees in a skirt": never wider than the hem by more than 5% at rest, and at rest in time', () => {
    const wide = skirt.rows[0].length / SKIRTED.scale;
    let [open, longest, free] = [0, 0, 0];
    for (const entry of FALLS) {
      const f = worn([skirt], entry).at(9);
      open = Math.max(open, knees(f));
      longest = Math.max(longest, f.t);
      free = Math.max(free, knees(worn([], entry).at(9)));
      // over both thighs: a skirt's hem reaches past the knees on both sides
      const [a, b] = [f.nets[0].points.at(-NET - 1)!, f.nets[0].points.at(-1)!];
      expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(knees(f) * 0.9);
    }
    expect(open).toBeLessThan(wide * 1.05);
    expect(free).toBeGreaterThan(wide * 1.05); // the hem is what holds them
    expect(longest).toBeLessThanOrEqual(LONGEST);
  });

  it('Scenario "An open coat": each panel with its own leg, the body as with nothing on', () => {
    const half = skirt.rows[0].length / 2;
    const panels: Garment[] = [
      { ...skirt, closed: false, follow: "left", rows: skirt.rows.map((r) => r.slice(0, half)) },
      { ...skirt, closed: false, follow: "right", x: skirt.x + half, rows: skirt.rows.map((r) => r.slice(half)) },
    ];
    for (const entry of FALLS) {
      const [f, bare] = [worn(panels, entry).at(9), worn([], entry).at(9)];
      if (f.t === bare.t) expect(f.pose()).toEqual(bare.pose());
      for (const [k, at] of Object.entries(bare.points)) expect(Math.hypot(f.points[k].x - at.x, f.points[k].y - at.y)).toBeLessThan(1);
      // a panel's hem is nearer to where its own thigh carries it than the other panel's is
      const end = f.nets.map(({ points }) => points.slice(-NET - 1)[NET / 2]);
      const pose = f.pose();
      end.forEach((q, i) => {
        const [x, y] = hang(q, pose, 1);
        expect(Math.hypot(q.x - x, q.y - y)).toBeLessThan(3);
        expect(q.right).toBe(i);
      });
    }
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
