// The fall of a body in parts (map-3d-ragdoll): the solver alone, on the fixture's jointed figure. The falls' look was
// settled by eye on the prototype (openspec: map-3d-ragdoll, prototype/ragdoll.html).
import { beforeAll, describe, expect, it } from "vitest";
import { PERSON_CELLS, type Portrait } from "../src/map3d/cards";
import { AIR_S, airOf, BONES, CELL, faceDown, Fall, FallClock, FLOOR, FOOT, jointsOf, LONGEST, type FallEntry, type Parts } from "../src/map3d/ragdoll";
import file from "../../../tests/fixtures/data/portraits/jointed.json";
import backedFile from "../../../tests/fixtures/data/portraits/backed.json";
import skirtedFile from "../../../tests/fixtures/data/portraits/skirted.json";
import { hang, NET, type Garment } from "../src/map3d/garments";

const FIGURE = file as unknown as Portrait;
const PARTS = FIGURE.parts as Parts;
const SEEDS = Array.from({ length: 20 }, (_, i) => i * 104729 + 7);
type Way = [number, number];
type Room = FallEntry[5];
const PUSHES: Way[] = [[1, 0], [-1, 0], [0, 1], [-1, -1], [0, 0]];
const WAYS: Way[] = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]];
const ALL: Room = [3, 3, 3, 3];
/** An entry with all the room: killed lying by that push, or (null) standing, by a blow straight to the side. */
const how = (side: number, force: string, seed: number, push: Way | null): FallEntry => [side, force, seed, push ?? [side, 0], !push, ALL];
const fall = (...entry: FallEntry) => new Fall(PARTS, FIGURE.height, entry);

/** Where a fall's points are on the map, in cells from their cell's middle: [east, south]. */
function onMap(f: Fall, points: { x: number; y: number }[]): Way[] {
  const sin = Math.sin((20 + 70 * f.tip) * (Math.PI / 180));
  return points.map(({ x, y }) => [x / CELL, (f.flat ? y - FLOOR / 2 : FOOT + f.carry - (FLOOR - y) * sin) / CELL]);
}
const middleOf = (f: Fall): Way => onMap(f, [{ x: f.middle()[0], y: f.middle()[1] }])[0];
const stretchOf = (f: Fall) => Math.max(...f.bones.map(([a, b, l]) => Math.abs(Math.hypot(f.points[a].x - f.points[b].x, f.points[a].y - f.points[b].y) / l - 1)));

/** Every side and force with every seed, standing (the push to that side, straight or aslant) and lying (a push of PUSHES
 * each, taken in turn). */
function* entries(): Generator<FallEntry> {
  for (const side of [1, -1])
    for (const force of ["light", "normal", "heavy"])
      for (const [i, seed] of SEEDS.entries()) {
        yield [side, force, seed, [side, (i % 3) - 1], true, ALL];
        yield [side, force, seed, PUSHES[i % PUSHES.length], false, ALL];
      }
}

describe("the fall (map-3d-ragdoll)", () => {
  it('Scenario "The same twice": in steps of 16 ms and in one of 3 s, the same pose; another seed, another', () => {
    for (const push of [null, [1, 0]] as const) {
      const entry = how(1, "normal", 5, push as Way | null);
      const small = fall(...entry);
      for (let t = 0; t < 3; t += 0.016) small.at(t);
      expect(small.pose()).toEqual(fall(...entry).at(3).pose());
      expect(fall(...how(1, "normal", 6, push as Way | null)).at(3).pose()).not.toEqual(small.pose());
    }
  });

  describe("every fall to its end", () => {
    // each worked out once, for the two scenarios: 240 of them
    let [stretch, bent, under, longest, wrong] = [0, 0, 0, 0, 0];
    beforeAll(() => {
      for (const entry of entries()) {
        const [side, , , push, stood] = entry;
        const f = fall(...entry);
        const [head, [x, y]] = [f.points.top.x, f.middle()];
        while (!f.still && f.t < LONGEST + 1) {
          f.at(f.t + 0.1);
          stretch = Math.max(stretch, stretchOf(f));
          if (stood) for (const k in f.points) under = Math.max(under, f.points[k].y - FLOOR);
        }
        for (const [name, { limit }] of Object.entries(BONES)) if (limit) bent = Math.max(bent, limit[0] - f.bend(name), f.bend(name) - limit[1]);
        longest = Math.max(longest, f.t);
        const [dx, dy] = [f.middle()[0] - x, f.middle()[1] - y];
        if (stood) wrong += (f.points.top.x - head) * side > 0 ? 0 : 1;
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

  it("A cell is a card's PERSON_CELLS-th", () => {
    expect(CELL).toBeCloseTo(FLOOR / PERSON_CELLS, 9);
  });

  it('Scenario "Along the push": a heavy blow from standing sends the middle about a cell east, or over half of one north or south', () => {
    const median = (push: Way, k: 0 | 1) => SEEDS.map((seed, i) => middleOf(fall(push[0] || (i % 2 ? 1 : -1), "heavy", seed, push, true, ALL).at(3))[k]).sort((a, b) => a - b)[SEEDS.length / 2];
    const east = median([1, 0], 0);
    expect(east).toBeGreaterThan(0.8);
    expect(east).toBeLessThan(1.2);
    expect(median([0, -1], 1)).toBeLessThan(-0.5);
    expect(median([0, 1], 1)).toBeGreaterThan(0.5);
  });

  it("A push straight up or down the map still sends the head to the side; none carries nothing", () => {
    for (const [i, seed] of SEEDS.entries()) {
      const side = i % 2 ? 1 : -1;
      const f = fall(side, "heavy", seed, [0, 1], true, ALL);
      const head = f.points.top.x;
      expect((f.at(3).points.top.x - head) * side).toBeGreaterThan(0);
      expect(fall(side, "heavy", seed, [0, 0], true, ALL).at(3).carry).toBe(0);
    }
  });

  describe('Scenario "Against a wall": along each of the eight ways, a solid cell 0 and 1 cells away on the sides thrown to', () => {
    const SKIRTED = (skirtedFile as unknown as Portrait).parts as Parts;
    /** The room with `free` cells on the sides of `ways`, all of it on the others. */
    const beside = (free: number, [x, y]: Way): Room => [x < 0 ? free : 3, y < 0 ? free : 3, x > 0 ? free : 3, y > 0 ? free : 3];
    /** How far the points reach past the room, or past where they did at the start, in cells. */
    const reach = (f: Fall) => {
      const all = onMap(f, [...Object.values(f.points), ...f.nets.flatMap((n) => n.points)]);
      return [Math.max(...all.map(([x]) => -x)), Math.max(...all.map(([, y]) => -y)), Math.max(...all.map(([x]) => x)), Math.max(...all.map(([, y]) => y))];
    };
    const worst = (parts: Parts, seeds: number[], stood: boolean, rooms: (way: Way) => Room[]) => {
      let [past, stretch, late] = [0, 0, 0];
      for (const [i, seed] of seeds.entries())
        for (const way of WAYS)
          for (const room of rooms(way)) {
            const f = new Fall(parts, 96, [way[0] || (i % 2 ? 1 : -1), "heavy", seed, way, stood, room]);
            const had = reach(f);
            f.at(3);
            past = Math.max(past, ...reach(f).map((v, k) => v - Math.max(room[k] + 0.5, had[k])));
            stretch = Math.max(stretch, stretchOf(f));
            late = Math.max(late, f.still ? f.t : Infinity);
          }
      return { past, stretch, late };
    };

    it.each([["standing", true], ["lying", false]] as const)("from %s, twenty seeds each", (_, stood) => {
      const { past, stretch, late } = worst(PARTS, SEEDS, stood, (way) => [beside(0, way), beside(1, way)]);
      expect(past).toBeLessThan(0.05);
      expect(stretch).toBeLessThan(0.05);
      expect(late).toBeLessThanOrEqual(LONGEST);
    }, 30000);

    it.each([["standing", true], ["lying", false]] as const)("in a skirt, and in a corridor, from %s", (_, stood) => {
      const { past, stretch, late } = worst(SKIRTED, SEEDS.slice(0, 5), stood, (way) => [beside(0, way), [3, 0, 3, 0], [0, 3, 0, 3]]);
      expect(past).toBeLessThan(0.05);
      expect(stretch).toBeLessThan(0.05);
      expect(late).toBeLessThanOrEqual(LONGEST);
    }, 30000);

    it("Boxed in on every side it is pressed together, but never through, and rests", () => {
      const { past, late } = worst(PARTS, SEEDS.slice(0, 5), true, () => [[0, 0, 0, 0]]);
      expect(past).toBeLessThan(0.05);
      expect(late).toBeLessThanOrEqual(LONGEST);
    });

    it("One killed lying falls the same with solid cells further than it reaches", () => {
      for (const seed of SEEDS.slice(0, 5)) expect(fall(1, "heavy", seed, [1, 1], false, [2, 2, 2, 2]).at(3).pose()).toEqual(fall(1, "heavy", seed, [1, 1], false, ALL).at(3).pose());
    });
  });

  it('Scenario "Limp with no blow": another pose, its middle where it was', () => {
    for (const side of [1, -1])
      for (const seed of SEEDS) {
        const f = fall(...how(side, "normal", seed, [0, 0]));
        const [start, [x, y]] = [f.pose(), f.middle()];
        f.at(3);
        expect(f.pose()).not.toEqual(start);
        expect(Math.hypot(f.middle()[0] - x, f.middle()[1] - y)).toBeLessThan(CELL / 10);
      }
  });

  it("From standing the card tips from its lean to flat; from lying it is flat, the figure a quarter turned", () => {
    const [up, down] = [fall(...how(1, "normal", 5, null)), fall(...how(1, "normal", 5, [1, 0]))];
    expect([up.tip, down.tip]).toEqual([0, 1]);
    expect(up.points.top.y).toBeLessThan(up.points.left_ankle.y - 80);
    expect(down.points.top.x).toBeGreaterThan(down.points.left_ankle.x + 80);
    expect(fall(...how(-1, "normal", 5, [1, 0])).points.top.x).toBeLessThan(-40);
    expect(up.at(0.4).tip).toBeGreaterThan(0);
    expect(up.at(1).tip).toBe(1);
  });

  it('Scenario "Killed as they lay thrown": from the first fall\'s end, held together and off the walls; with no blow it hardly moves', () => {
    for (const [i, seed] of SEEDS.entries())
      for (const parts of [i % 5 ? PARTS : ((skirtedFile as unknown as Portrait).parts as Parts)])
        for (const room of [i % 4 ? ALL : ([0, 0, 0, 0] as Room)]) {
          const push = WAYS[i % WAYS.length];
          const first: FallEntry = [push[0] || 1, "heavy", seed, push, true, room];
          const was = new Fall(parts, FIGURE.height, first).at(Infinity);
          const lay = was.middle();
          const south = FOOT + was.carry - FLOOR / 2;
          const start = new Fall(parts, FIGURE.height, [1, "heavy", seed, push, false, room, first]);
          for (const [k, q] of Object.entries(was.points)) expect([start.points[k].x, start.points[k].y]).toEqual([q.x, q.y + south]);
          const f = start.at(Infinity);
          expect(f.t).toBeLessThanOrEqual(LONGEST);
          if (room === ALL) expect(stretchOf(f)).toBeLessThan(0.05);
          const none = new Fall(parts, FIGURE.height, [1, "light", seed, [0, 0], false, room, first]).at(Infinity).middle();
          expect(Math.hypot(none[0] - lay[0], none[1] - lay[1] - south) / CELL).toBeLessThan(0.1);
        }
  });

  it('Scenario "A pose past a limit": an elbow bent 150 degrees at the start stays bent, within a limit made wider', () => {
    for (const push of [null, [1, 0]] as const) {
      const f = new Fall({ ...PARTS, stand: { ...PARTS.stand, left_lower_arm: -150 } }, FIGURE.height, how(1, "normal", 5, push as Way | null));
      expect(f.bend("left_lower_arm")).toBeCloseTo(-150, 6);
      expect(f.limits.left_lower_arm).toEqual([-155, 20]);
      expect(f.limits.right_lower_arm).toEqual(BONES.right_lower_arm.limit);
      expect(Math.abs(f.at(0.05).bend("left_lower_arm") + 150)).toBeLessThan(20);
    }
  });

  it('Scenario "Unchanged without garments": the end poses recorded before garments existed', () => {
    const before: [Parameters<typeof how>, Record<string, [number, number]>][] = [
      [[1, "normal", 5, null], { top: [97.0854, 60.1517], left_wrist: [46.3845, 69.701], right_ankle: [13.0221, 94.8218] }],
      [[-1, "heavy", 11, null], { top: [-89.4153, 77.4853], left_wrist: [-73.3115, 92.5026], right_ankle: [-3.1773, 69.4053] }],
      [[-1, "normal", 5, [1, 0]], { top: [-31.7187, 39.7945], left_wrist: [-11.2403, 31.678], right_ankle: [54.9152, 72.9923] }],
      [[1, "light", 42, [0, 0]], { top: [45.7266, 46.9988], left_wrist: [13.7494, 16.9287], right_ankle: [-34.2401, 20.9548] }],
    ];
    for (const [entry, ends] of before) {
      const { points } = fall(...how(...entry)).at(3);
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
    return [how(side, force, seed, null), how(side, force, seed, PUSHES[i % PUSHES.length])];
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
      const entry = how(1, "normal", 5, push as Way | null);
      const small = worn([skirt], entry);
      for (let t = 0; t < 3; t += 0.016) small.at(t);
      const once = worn([skirt], entry).at(3);
      expect(small.pose()).toEqual(once.pose());
      expect(spots(small)).toEqual(spots(once));
      expect(spots(worn([skirt], how(1, "normal", 6, push as Way | null)).at(3))).not.toEqual(spots(once));
    }
  });

  it('Scenario "It lags": the hem trails the thighs on the way, and rests within 10 units of them', () => {
    for (const seed of SEEDS) {
      const f = worn([skirt], how(1, "normal", seed, null));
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
    const [one, two]: FallEntry[] = [[1, "heavy", 7, [1, 0], true, [3, 3, 3, 3]], [1, "light", 7, [1, 0], false, [3, 3, 3, 3]]];
    clock.update([["a", one], ["b", one]], [], 2000);
    expect(clock.since("a", 2500)).toBe(0.5);
    expect(clock.since("b", 2500)).toBe(Infinity);
    clock.update([["a", one], ["b", one]], [], 3000);
    expect(clock.since("a", 3500)).toBe(1.5); // the same fall
    clock.update([], ["a", "b"], 4000); // undone
    clock.update([["a", one]], ["a", "b"], 5000); // downed: still alive
    expect(clock.since("a", 5250)).toBe(0.25);
    clock.update([["a", one]], ["a", "b"], 6000);
    expect(clock.since("a", 6250)).toBe(1.25);
    clock.update([["a", two]], ["b"], 7000); // ... then killed: another fall
    expect(clock.since("a", 7250)).toBe(0.25);
  });
});

describe("a fall between levels (map-3d-ragdoll)", () => {
  const BACKED = (backedFile as unknown as Portrait).parts as Parts;
  const dropped = (side: number, seed: number, stood: boolean, levels: number, room: Room = ALL): FallEntry => [side, "normal", seed, [side, 0], stood, room, null, [0, 0, levels]];

  it("In the air AIR_S for one level, that times the root of the levels for more", () => {
    expect(AIR_S).toBe(0.4);
    expect([1, 2, 4].map((levels) => airOf(dropped(1, 1, true, levels)))).toEqual([0.4, 0.4 * Math.SQRT2, 0.8]);
    expect(airOf(how(1, "normal", 1, null))).toBe(0);
  });

  describe('Scenario "Held together in a drop"', () => {
    const faces = new Set<boolean>();
    for (const levels of [1, 2, 4])
      for (const stood of [true, false])
        it(`${levels} level(s), from ${stood ? "standing" : "lying"}`, () => {
          let [stretch, under, late, past] = [0, 0, 0, 0];
          for (const side of [1, -1])
            for (const [i, seed] of SEEDS.entries()) {
              const room: Room = i % 2 ? ALL : [side < 0 ? 0 : 3, 3, side > 0 ? 0 : 3, 3]; // every other lands by a counter
              const entry = dropped(side, seed, stood, levels, room);
              const down = faceDown(BACKED, entry);
              faces.add(down);
              const f = new Fall(BACKED, FIGURE.height, entry, null, down);
              const reach = () => Math.max(...Object.values(f.points).map(({ x, y }) => (f.place(x, y)[0] / CELL) * side)); // as it is drawn
              const edge = reach(); // where it was already
              while (!f.still && f.t < f.air + LONGEST + 1) {
                f.at(f.t + 0.05);
                stretch = Math.max(stretch, stretchOf(f));
                if (stood) for (const k in f.points) under = Math.max(under, f.points[k].y - FLOOR);
                if (!(i % 2)) past = Math.max(past, reach() - Math.max(0.5, edge));
              }
              late = Math.max(late, f.t - f.air);
            }
          expect(stretch).toBeLessThan(0.05);
          expect(under).toBeLessThan(1e-6);
          expect(past).toBeLessThan(1 / 20);
          expect(late).toBeLessThanOrEqual(LONGEST + 1e-9);
        });
    it("face up and face down", () => expect(faces.size).toBe(2));
  });

  it('Scenario "The same in any steps": 16 ms at a time or 4 s at once', () => {
    for (const stood of [true, false])
      for (const levels of [1, 4]) {
        const entry = dropped(1, 5, stood, levels);
        const small = fall(...entry);
        for (let t = 0; t < 4; t += 0.016) small.at(t);
        expect(small.pose()).toEqual(fall(...entry).at(4).pose());
        expect(small.still).toBe(true);
        expect(small.pose()).not.toEqual(fall(...(entry.slice(0, 6) as FallEntry)).at(4).pose());
      }
  });

  it("In the air it turns to its side, loose, at the card's lean; it tips over only once it landed", () => {
    for (const side of [1, -1])
      for (const seed of SEEDS) {
        const f = fall(...dropped(side, seed, true, 2));
        const start = f.points.top.x - f.points.pelvis.x;
        const before = JSON.stringify(f.pose());
        f.at(f.air * 0.95);
        expect(f.tip).toBe(0);
        expect(f.carry).toBe(0);
        expect((f.points.top.x - f.points.pelvis.x - start) * side).toBeGreaterThan(5);
        expect(JSON.stringify(f.pose())).not.toBe(before);
        expect(f.still).toBe(false);
      }
  });

  it("A figure whose stance isn't straight starts in it, face up or face down, with a drop or not, and never jumps", () => {
    const posed = { ...BACKED, stand: { ...BACKED.stand, torso: 8, left_upper_leg: 14 } } as Parts;
    const where = (f: Fall) => Object.values(f.points).map(({ x, y }) => f.place(x, y));
    for (const seed of SEEDS)
      for (const side of [1, -1]) {
        for (const entry of [dropped(side, seed, true, 1), dropped(side, seed, true, 1).slice(0, 6) as FallEntry]) {
          const [up, down] = [false, true].map((d) => new Fall(posed, FIGURE.height, entry, null, d));
          let was = where(down);
          where(up).forEach(([x, y], i) => expect(Math.hypot(x - was[i][0], y - was[i][1])).toBeLessThan(1e-6));
          while (down.t < down.air + 0.2) {
            const now = where(down.at(down.t + 1 / 240));
            now.forEach(([x, y], i) => expect(Math.hypot(x - was[i][0], y - was[i][1])).toBeLessThan(FLOOR / 6)); // what any fall does, turning over
            was = now;
          }
        }
      }
  });

  it('Scenario "Pushed over while limp": from the pose and on the side they lay in, over an edge on another cell', () => {
    for (const seed of SEEDS) {
      const first: FallEntry = [1, "normal", seed, [1, 0], true, ALL];
      const entry: FallEntry = [1, "light", seed + 1000, [1, 0], false, ALL, first, [0, 0, 1]];
      expect(faceDown(BACKED, entry)).toBe(faceDown(BACKED, first));
      const was = new Fall(BACKED, FIGURE.height, first).at(Infinity);
      const f = new Fall(BACKED, FIGURE.height, entry);
      const south = FOOT + was.carry - FLOOR / 2;
      for (const [k, q] of Object.entries(was.points)) expect([f.points[k].x, f.points[k].y]).toEqual([q.x, q.y + south]);
      expect(f.at(Infinity).t - f.air).toBeLessThanOrEqual(LONGEST + 1e-9);
      expect(stretchOf(f)).toBeLessThan(0.05);
    }
  });

  it("One from lying tips up on the way, flat at the edge and as they land", () => {
    const f = fall(...dropped(1, 5, false, 1));
    expect(f.pitch).toBe(0);
    expect(f.at(f.air / 2).pitch).toBeGreaterThan(45);
    expect(f.at(f.air).pitch).toBe(0);
    expect(fall(...dropped(1, 5, true, 1)).at(0.2).pitch).toBe(0);
  });

  it("One who fell lying and was killed there lies with the same side of them up", () => {
    for (const seed of SEEDS) {
      const first = dropped(1, seed, false, 1);
      expect(faceDown(BACKED, [1, "heavy", seed, [1, 0], false, ALL, first])).toBe(faceDown(BACKED, first));
      const stood = dropped(1, seed, true, 1);
      expect(faceDown(BACKED, [1, "heavy", seed, [1, 0], false, ALL, stood])).toBe(faceDown(BACKED, stood));
    }
  });

  it('Scenario "Killed by a blow near the edge": no part past the edge, one cell to the east, by more than a twentieth of a cell', () => {
    for (const seed of SEEDS) {
      const f = fall(1, "heavy", seed, [1, 0], true, [3, 3, 1, 3]);
      while (!f.still) {
        f.at(f.t + 0.05);
        expect(Math.max(...onMap(f, Object.values(f.points)).map(([x]) => x))).toBeLessThan(1.5 + 1 / 20);
      }
    }
  });
});
