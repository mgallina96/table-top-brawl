// The levels of a map in the 3D view (map-3d-levels), with no GPU: the stack's heights, the holes, the slabs' edges,
// the walls up to a floor, the stairs, what is over a cell, the turn's clock and the moves between levels, on the
// fixture map two_level_loft.json. The scene on a GPU is what tests/test_web_map_3d.py checks.
import { describe, expect, it } from "vitest";
import {
  BELOW_LIGHT, SLAB, STAIR_CUT, STOREY, TURN_MS, Turn, cellSet, dimOf, floorQuads, heightOf, overhead, roofed, slabEdges,
  stairHeight, stairQuads, veilOf,
} from "../src/map3d/levels";
import { cardAt, motionOn, placeAt, shotPlace, type StairAt, comingOf, droppedAt } from "../src/map3d/moves";
import { AIR_S, type Drop, type FallEntry } from "../src/map3d/ragdoll";
import { buildSolids, CUT_HEIGHT, type Shape, type Solids, type V2 } from "../src/map3d/solids";
import type { LivingEntry } from "../src/lying";
import type { PlayFrame } from "../src/protocol";

const WALL: Shape = [1.15, 0, "stone", "#fff", "#000"];
const COUNTER: Shape = [0.45, 0, "plank", "#fff", "#000"];
const [COLS, ROWS] = [10, 6];
const GAP: V2[] = [1, 2, 3].flatMap((r) => [4, 5, 6, 7].map((c): V2 => [c, r]));

/** A level's solids: walls round it, `more` (cell to shape index). */
function level(open: V2[], up: V2[] = [], more: Record<string, number> = {}): Solids {
  const wall = (c: number, r: number) => c === 0 || r === 0 || c === COLS - 1 || r === ROWS - 1;
  const cells = Array.from({ length: ROWS }, (_, r) => Array.from({ length: COLS }, (_, c) => (wall(c, r) ? 1 : (more[`${c},${r}`] ?? 0))));
  return { at: [0, 0], shapes: [WALL, COUNTER], cells, open, up };
}
const BAR = level([], [[1, 4]], { "2,2": 2, "5,3": 1 }); // a counter under the mezzanine, a pillar under the gap
const MEZZANINE = level(GAP);
const roof = { cells: roofed(BAR, MEZZANINE), height: STOREY };

/** The tallest point of cell (c, r)'s sides. */
const tall = (quads: { sides: { p: number[][]; cell: V2 }[] }, c: number, r: number): number =>
  Math.max(...quads.sides.filter((q) => q.cell[0] === c && q.cell[1] === r).flatMap((q) => q.p.map((p) => p[1])));

describe("the stack", () => {
  it("The level shown at 0, the others a storey apart, the ones above gone", () => {
    expect([0, 1, 2].map((z) => heightOf(z, 1))).toEqual([-STOREY, 0, STOREY]);
    expect([0, 1, 2].map((z) => veilOf(z, 1))).toEqual([1, 1, 0]);
    expect([0, 1].map((z) => dimOf(z, 1))).toEqual([BELOW_LIGHT, 1]);
    expect(dimOf(0, 3)).toBeCloseTo(BELOW_LIGHT);
  });

  it("A hole in the floor: no part of it covers the open cells, an edge runs along the hole's four sides", () => {
    const open = cellSet(GAP);
    const quads = floorQuads([0, 0, COLS, ROWS], open);
    const covered = quads.flatMap(([c, r, w, h]) => Array.from({ length: w * h }, (_, i) => `${c + (i % w)},${r + Math.floor(i / w)}`));
    expect(covered.length).toBe(COLS * ROWS - GAP.length);
    expect(new Set(covered).size).toBe(covered.length);
    expect(covered.some((c) => open.has(c))).toBe(false);
    const edges = slabEdges([0, 0, COLS, ROWS], open);
    for (const q of edges) expect([Math.min(...q.p.map((p) => p[1])), Math.max(...q.p.map((p) => p[1]))]).toEqual([-SLAB, 0]);
    const on = (face: string, cells: V2[]) => cells.every(([c, r]) => edges.some((q) => q.face === face && q.cell[0] === c && q.cell[1] === r));
    expect(on("s", [4, 5, 6, 7].map((c) => [c, 0]))).toBe(true); // the hole's north side looks south, into it
    expect(on("n", [4, 5, 6, 7].map((c) => [c, 4]))).toBe(true);
    expect(on("e", [1, 2, 3].map((r) => [3, r]))).toBe(true);
    expect(on("w", [1, 2, 3].map((r) => [8, r]))).toBe(true);
    expect(edges.length).toBe(2 * (4 + 3) + 2 * (COLS + ROWS)); // and round the map
  });

  it("No hole: the floor is one quad", () => {
    expect(floorQuads([2, 1, 8, 5], new Set())).toEqual([[2, 1, 8, 5]]);
  });

  it("Walls up to the floor: the south wall a storey tall under the mezzanine, cut low with it cut away", () => {
    expect(tall(buildSolids(BAR, new Set(), true, roof), 4, ROWS - 1)).toBe(STOREY);
    expect(tall(buildSolids(BAR), 4, ROWS - 1)).toBe(CUT_HEIGHT);
    expect(roofed(BAR, null).size).toBe(0);
  });

  it("A counter under the mezzanine keeps its height, a pillar under the gap its own", () => {
    const quads = buildSolids(BAR, new Set(), true, roof);
    expect(tall(quads, 2, 2)).toBe(COUNTER[0]);
    expect(tall(quads, 5, 3)).toBe(tall(buildSolids(BAR), 5, 3));
  });

  it("A stair with its top cut away is 0.6 tall, one to a level drawn a storey, in four steps to the north", () => {
    for (const [drawn, height] of [[false, STAIR_CUT], [true, STOREY]] as const) {
      expect(stairHeight(drawn)).toBe(height);
      const { tops } = stairQuads([[1, 4]], height);
      expect(tops.map((q) => q.p[0][1])).toEqual([1, 2, 3, 4].map((i) => (height * i) / 4));
      expect(tops.map((q) => q.p[3][2])).toEqual([4.75, 4.5, 4.25, 4]); // each one's north edge
    }
  });

  it("What is over a cell: open air under the gap, a floor beside it, nothing on the level shown", () => {
    const open = (z: number) => (z === 1 ? cellSet(GAP) : undefined);
    expect(overhead(5, 3, 0, 1, open)).toBe("open");
    expect(overhead(2, 2, 0, 1, open)).toBe("floor");
    expect(overhead(2, 2, 1, 1, open)).toBe("open");
    expect(overhead(5, 3, 0, 2, open)).toBe("floor"); // a level between them with a floor there
  });

  it("The turn: 220 ms, a late frame counting for 50", () => {
    const turn = new Turn(0, 1);
    expect(turn.step(1000)).toBe(false);
    expect(turn.at).toBe(0);
    turn.step(1040);
    turn.step(9000); // a hitch
    expect(turn.at).toBeCloseTo((90 / TURN_MS) ** 2 * (3 - (2 * 90) / TURN_MS));
    for (let t = 9050; t <= 9100; t += 50) expect(turn.step(t)).toBe(false);
    expect(turn.step(9150)).toBe(true);
    expect(turn.at).toBe(1);
  });
});

describe("moves between levels", () => {
  const A = "aida_grassi";
  const living = (...cells: [number, number][]): LivingEntry[] => cells.map(([c, r]) => [c, r, A]);
  const crossing = (ms: number, from: [number, V2], to: [number, V2]) => {
    const ids = ["map@0", "map@1"];
    const ops = ids.map((id, z) => ({ op: "set" as const, s: 0, id, f: { living: z === to[0] ? living(to[1]) : [] } }));
    const frames: PlayFrame[] = [{ ms, cells: [], ops }];
    return motionOn(ids.map((id, z) => ({ id, z, living: z === from[0] ? living(from[1]) : [] })), frames);
  };
  /** A place's height with the mezzanine shown. */
  const high = (p: { level: number }) => heightOf(p.level, 1);

  it("Off the mezzanine: a fall speeds up, over its cell, with no hop", () => {
    const m = crossing(200, [1, [4, 2]], [0, [4, 2]]);
    const at = (t: number) => cardAt(m, A, [4, 2], 0, t);
    expect(high(at(0))).toBe(0);
    expect([at(100).x, at(100).z, at(100).y]).toEqual([4, 2, 0]);
    expect(high(at(100))).toBeLessThan(0);
    expect(high(at(100))).toBeGreaterThan(-0.8);
    expect(high(at(200))).toBeCloseTo(-STOREY);
  });

  describe("a body's own way down (map-3d-ragdoll)", () => {
    const every = (drop: Drop) => Array.from({ length: 101 }, (_, i) => droppedAt(drop, [4, 2], 0, (i / 100) * AIR_S * Math.sqrt(drop[2])));

    it('Scenario "Two levels": 0.57 s, never slower on the way than a moment before', () => {
      const all = every([0, 0, 2]);
      expect(AIR_S * Math.SQRT2).toBeCloseTo(0.57, 2);
      const steps = all.slice(1).map((p, i) => all[i].level - p.level);
      steps.slice(1).forEach((v, i) => expect(v).toBeGreaterThan(steps[i]));
      expect([all[0].level, all[100].level]).toEqual([2, expect.closeTo(0, 9)]);
      expect(all.every((p) => p.x === 4 && p.z === 2)).toBe(true);
    });

    it("Across to a cell beside the hole only during the last level", () => {
      const all = every([-1, 1, 3]);
      for (const p of all) {
        if (p.level >= 1) expect([p.x, p.z]).toEqual([3, 3]);
        else expect(p.x).toBeGreaterThan(3);
      }
      expect([all[100].x, all[100].z]).toEqual([expect.closeTo(4, 9), expect.closeTo(2, 9)]);
    });

    it("The turn's end tells of it from the start: only of those who end up lying, with a drop", () => {
      const levels = [0, 1].map((z) => ({ id: `map@${z}`, z, living: z ? living([4, 2]) : [] }));
      const m = crossing(200, [1, [4, 2]], [0, [4, 2]]);
      const entry: FallEntry = [1, "normal", 5, [1, 0], true, [3, 3, 3, 3], null, [0, 0, 1]];
      const rest = (falls: Record<string, FallEntry>) => [{ op: "set" as const, s: 0, id: "map@0", f: { falls, lying: [[4, 2, A, 1]] } }];
      const got = comingOf(m, rest({ [A]: entry }), levels).get(A)!;
      expect([got.entry, got.z, got.step.start, got.on]).toEqual([entry, 0, 0, false]);
      expect(comingOf(m, rest({ [A]: entry.slice(0, 6) as FallEntry }), levels).size).toBe(0);
      expect(comingOf(m, rest({}), levels).size).toBe(0);
    });
  });

  it("Up the stairs: evenly, half way at half time, with no hop", () => {
    const m = crossing(120, [0, [1, 4]], [1, [1, 4]]);
    const stair: StairAt = ([c, r, z]) => z === 0 && c === 1 && r === 4;
    const at = cardAt(m, A, [1, 4], 1, 60, stair);
    expect(at.way).toBeCloseTo(0.5);
    expect(at.level).toBeCloseTo(0.5);
    expect(at.y).toBe(0);
  });

  it("A strike and a flash stay on their level", () => {
    const frames: PlayFrame[] = [{ ms: 100, cells: [], levels: { "map@1": { cells: [], strike: [A, 3, 3], flash: [[3, 3, "#fff", 1]] } } }];
    const m = motionOn([{ id: "map@0", z: 0, living: [] }, { id: "map@1", z: 1, living: [] }], frames);
    expect(m.strikes.map((s) => s.z)).toEqual([1]);
    expect(m.flashes.map((f) => f.z)).toEqual([1]);
  });

  it("A shot to another level flies straight between the heights; one on its own stays level", () => {
    expect(shotPlace([2, 2], [6, 2], 100, 50, 0.7, -STOREY)).toEqual([4.5, 0.7 - STOREY / 2, 2.5]);
    expect(shotPlace([2, 2], [6, 2], 100, 50, 0.7)?.[1]).toBe(0.7);
    expect(placeAt(null, A, [2, 2], null)).toEqual({ x: 2, z: 2, y: 0 });
  });
});
