// Motions in the 3D view (map-3d-motion), with no GPU: the cards' places from a `play`'s frames (moves.ts) on the
// motion's time, a motion ended by a key, the shots' places, the embers, the callouts and the idle flat canvas. The
// scene itself on a GPU is what tests/test_web_map_3d.py checks.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { CellGrid, SOLID, TOP } from "../src/grid";
import type { LivingEntry } from "../src/lying";
import { Player } from "../src/player";
import type { Cell, Op, PlayFrame } from "../src/protocol";
import { calloutsOf, shadowCells } from "../src/map3d/cards";
import { EMBERS, embersAt, RISE } from "../src/map3d/embers";
import { PausableCanvas } from "../src/map3d/idle";
import { HOP, LUNGE, flashAt, lungeAt, motionOf, placeAt, shotPlace } from "../src/map3d/moves";

const A = "aida_grassi";
const B = "zoie_ross";
const live = (...cells: [string, number, number][]): LivingEntry[] => cells.map(([key, c, r]) => [c, r, key]);
const setLiving = (living: LivingEntry[]): Op => ({ op: "set", s: 0, id: "map", f: { living } });

/** A walk from (2, 2) to (5, 2): three frames of 120 ms, each setting `living` one cell east. */
function walk(): PlayFrame[] {
  return [3, 4, 5].map((x) => ({ ms: 120, cells: [], ops: [setLiving(live([A, x, 2], [B, 9, 6]))] }));
}
const BEFORE = live([A, 2, 2], [B, 9, 6]);

describe("cards in a motion", () => {
  it("A three-step walk: half way between (3, 2) and (4, 2), 0.14 up, 60 ms into the second frame", () => {
    const m = motionOf("map", walk(), BEFORE);
    expect(m.steps.get(A)?.map((s) => s.to)).toEqual([
      [3, 2],
      [4, 2],
      [5, 2],
    ]);
    const at = placeAt(m, A, [5, 2], 180);
    expect(at.x).toBeCloseTo(3.5);
    expect(at.z).toBeCloseTo(2);
    expect(at.y).toBeCloseTo(HOP);
    expect(placeAt(m, A, [5, 2], 120)).toEqual({ x: 3, z: 2, y: 0 }); // the second step's start: on (3, 2)
    expect(placeAt(m, A, [5, 2], 0)).toEqual({ x: 2, z: 2, y: 0 }); // the first frame's start: where she stood
    expect(placeAt(m, B, [9, 6], 180)).toEqual({ x: 9, z: 6, y: 0 }); // who doesn't move stays
    expect(placeAt(m, A, [5, 2], null)).toEqual({ x: 5, z: 2, y: 0 }); // no motion: the node's cell
  });

  it("Ended by a key: a key in the walk's first frame puts the card at (5, 2)", () => {
    let living = BEFORE;
    let pending: ((now: number) => void)[] = [];
    let now = 0;
    const frames = walk();
    const p = new Player(
      () => {},
      (fn) => pending.push(fn),
      () => {},
      (ops) => {
        for (const op of ops) if (op.op === "set" && op.f.living) living = op.f.living as LivingEntry[];
      },
      () => {},
      () => {},
      () => now,
    );
    const m = motionOf("map", frames, living);
    p.play(frames, []);
    const tick = (at: number) => {
      now = at;
      const due = pending;
      pending = [];
      for (const fn of due) fn(at);
    };
    tick(0);
    tick(16);
    expect(p.playing).toBe(true);
    const during = placeAt(m, A, [living[0][0], living[0][1]], p.motionTime(16));
    expect(during.x).toBeGreaterThan(2);
    expect(during.x).toBeLessThan(3);
    p.finish("key");
    expect(p.playing).toBe(false);
    const rest: [number, number] = [living[0][0], living[0][1]];
    expect(placeAt(m, A, rest, p.playing ? p.motionTime(20) : null)).toEqual({ x: 5, z: 2, y: 0 });
  });

  it("A push: three cells in one frame slide with no hop", () => {
    const frames: PlayFrame[] = [
      { ms: 100, cells: [] },
      { ms: 200, cells: [], ops: [setLiving(live([A, 4, 4], [B, 8, 4]))] },
    ];
    const m = motionOf("map", frames, live([A, 4, 4], [B, 5, 4]));
    const mid = placeAt(m, B, [8, 4], 200);
    expect(mid.x).toBeCloseTo(6.5);
    expect(mid.y).toBe(0);
  });

  it("A jab lands: the actor's card a quarter cell toward (5, 4) at the frame's middle, the struck card flashed", () => {
    const frames = [
      { ms: 100, cells: [], strike: [A, 5, 4], flash: [[5, 4, "#9b2226", 1]] },
      { ms: 60, cells: [] },
    ] as unknown as PlayFrame[];
    const m = motionOf("map", frames, live([A, 4, 4], [B, 5, 4]));
    const [dx, dz] = lungeAt(m, A, [4.5, 4.5], 50);
    expect(dx).toBeCloseTo(LUNGE);
    expect(dz).toBeCloseTo(0);
    expect(lungeAt(m, A, [4.5, 4.5], 0)).toEqual([0, 0]); // there and back: none at the frame's ends
    expect(lungeAt(m, A, [4.5, 4.5], 120)).toEqual([0, 0]);
    expect(lungeAt(m, B, [5.5, 4.5], 50)).toEqual([0, 0]);
    expect(flashAt(m, [[5, 4]], 50)).toEqual(["#9b2226", 1]);
    expect(flashAt(m, [[4, 4]], 50)).toBeNull();
    expect(flashAt(m, [[5, 4]], 120)).toBeNull(); // the next frame: no flash
  });
});

describe("effects in 3D", () => {
  it("A thrown knife: from above (2, 2) to above (8, 2), 0.7 over the floor, in 300 ms", () => {
    expect(shotPlace([2, 2], [8, 2], 300, 0, 0.7)).toEqual([2.5, 0.7, 2.5]);
    const half = shotPlace([2, 2], [8, 2], 300, 150, 0.7)!;
    expect(half[0]).toBeCloseTo(5.5);
    expect(half[1]).toBe(0.7);
    expect(shotPlace([2, 2], [8, 2], 300, 300, 0.7)).toEqual([8.5, 0.7, 2.5]);
    expect(shotPlace([2, 2], [8, 2], 300, 301, 0.7)).toBeNull();
  });

  it("A firebomb: embers rise from each cell as the front reaches it, none before, none once burnt", () => {
    const cells: [number, number][] = [
      [5, 5],
      [6, 5],
      [4, 5],
      [5, 6],
      [5, 4],
    ];
    const fire = { effect: { at: 0, kind: "fire", origin: [5, 5] as [number, number], cells, aim: null }, start: 1000 };
    expect(embersAt([fire], [], 999)).toHaveLength(0);
    const early = embersAt([fire], [], 1100);
    expect(early.length).toBeGreaterThan(0);
    expect(early.every(([x, , z]) => x >= 4 && x < 7 && z >= 4 && z < 7)).toBe(true);
    expect(early.every(([, y]) => y > 0 && y <= 0.1 + RISE)).toBe(true);
    const all = new Set(cells.map(([c, r]) => `${c},${r}`));
    const seen = new Set<string>();
    for (let t = 1000; t < 2000; t += 10) for (const [x, , z] of embersAt([fire], [], t)) seen.add(`${Math.floor(x)},${Math.floor(z)}`);
    expect([...all].every((c) => seen.has(c))).toBe(true);
    expect(embersAt([fire], [], 5000)).toHaveLength(0);
    expect(EMBERS).toBeGreaterThan(0);
    expect(embersAt([], [[3, 3]], 12345).length).toBeGreaterThan(0); // a standing flame keeps a few rising
  });
});

describe("callouts and the idle flat map", () => {
  it("A callout changes no light: a fighter under it still casts their shadow, and its other cells cast none", () => {
    const cell = (flags: number): Cell => ["x", "#ffffff", "#000000", flags];
    const living = [[1, 0, A], [3, 0, B]] as unknown as LivingEntry[];
    const shadows = (flags: number[]) => shadowCells([flags.map(cell)], living);
    const [bare, called] = [shadows([0, SOLID, 0, SOLID]), shadows([TOP, TOP, TOP, SOLID])];
    expect([...called].sort()).toEqual([...bare].sort());
  });

  it("A miss called out: the run of TOP cells is one tag, its text trimmed, in its colours", () => {
    const plain: Cell = [". ", "#444444", "#111111", 0];
    const top = (g: string): Cell => [g, "#ffffff", "#802020", TOP];
    const rows: Cell[][] = [
      [plain, plain, plain, plain],
      [plain, top(" m"), top("is"), top("s ")],
    ];
    expect(calloutsOf(rows, TOP)).toEqual([{ col: 1, row: 1, cells: 3, text: "miss", fg: "#ffffff", bg: "#802020" }]);
  });

  it("Back to flat after a turn: a paused canvas paints nothing, unpaused it paints again", () => {
    const canvas = Object.assign(createCanvas(40, 20), { style: {} }) as unknown as HTMLCanvasElement;
    const c = new PausableCanvas(canvas);
    c.setup({ cw: 8, lh: 16, ascent: 12, fontSize: 14, dpr: 1 } as never, 4, 1, [0, 0], "#000000");
    const grid = new CellGrid();
    grid.set([[["  ", "#ffffff", "#000000", 0]]]); // blank: no glyph to cache (no document here)
    c.paused = true;
    c.drawAll(grid);
    c.drawCells(grid, [[0, 0, "  ", "#ffffff", "#000000", 0]]);
    expect(c.draws).toBe(0);
    c.paused = false;
    c.drawAll(grid);
    expect(c.draws).toBe(1);
  });
});
