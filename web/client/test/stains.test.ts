// The 3D view's stained sides (map-3d-wall-stains): where the stains go (placeStains(), pure), the floor they leave as
// it was, and the stain canvas's slots (StainAtlas, on a real canvas: @napi-rs/canvas). The scene on a GPU is the
// `web` Playwright tests' (tests/test_web_map_3d.py).
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import * as GO from "../src/gore";
import { Ground, ageOf, rng, shapes, sprayCone, sprayDrops, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
import { buildSolids, type Shape, type Solids } from "../src/map3d/solids";
import { builtSides, placeStains, StainAtlas, stainInk, STAIN_PX, uAt, type Stain } from "../src/map3d/stains";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const WALL: Shape = [1.15, 0, "brick", "#9e9e9e", "#202326"];
const COUNTER: Shape = [0.45, 0.05, "plank", "#d09a5c", "#3b2814"];
const FLAT: Shape = [0, 0, "plain", "#9e9e9e", "#202326"];
const SETTLED_S = 60;
const COLS = 12;
const ROWS = 9;

type Cells = [number, number][];
const mark = (col: number, row: number, kind: string, seed: number, dir: [number, number] = [0, 0], gore: GO.GoreFields = {}, round = 1, blood = "", origin: [number, number] = [-1, -1]): GroundMark => [col, row, kind, seed, dir[0], dir[1], origin[0], origin[1], round, blood, gore];

/** A window COLS x ROWS at 0,0 with `shape` on `cells` (each raised too). */
function room(cells: Cells, shape: Shape = WALL): { solids: Solids; raised: Cells } {
  const rows = Array.from({ length: ROWS }, (_, r) => Array.from({ length: COLS }, (_, c) => (cells.some(([x, y]) => x === c && y === r) ? 1 : 0)));
  return { solids: { at: [0, 0], shapes: [shape], cells: rows }, raised: cells };
}

function place(ground: GroundMark[], cells: Cells, opts: { gore?: boolean; shape?: Shape; round?: number; freshFrom?: number; spills?: { acid: [number, number, number, number][] } } = {}) {
  const { solids, raised } = room(cells, opts.shape);
  const sides = builtSides(buildSolids(solids).sides, solids.shapes);
  const scene = GO.sceneOf(opts.gore ?? true, raised, [], [], []);
  return placeStains(ground, sides, scene, { style: STYLE, round: opts.round ?? 1, freshFrom: opts.freshFrom ?? ground.length, spills: opts.spills ?? null });
}

/** The drops of spray `m` a raised cell stops, as the floor draws them (gore on). */
function wallDrops(m: GroundMark, raised: Cells) {
  const scene = GO.sceneOf(true, raised, [], [], []);
  const cone = sprayCone(m, scene);
  return sprayDrops(rng(cone.seed), cone.c, cone.dir, cone.big, scene.raised).walls();
}

/** The colours a shape fills with at `age` (a recording context keeps only those). */
function fills(shape: { under(g: CanvasRenderingContext2D, age: number): void }, age: number): string[] {
  const seen: string[] = [];
  const ctx = new Proxy({} as Record<string | symbol, unknown>, {
    get: (t, k) => (k in t ? t[k] : () => ctx),
    set: (t, k, v) => {
      if ((k === "fillStyle" || k === "strokeStyle") && typeof v === "string") seen.push(v);
      t[k] = v;
      return true;
    },
  });
  shape.under(ctx as unknown as CanvasRenderingContext2D, age);
  return [...new Set(seen)];
}

const SPRAY = mark(4, 3, "spray", 4242, [1, 0]);
const HEAVY = mark(4, 3, "spray", 4242, [1, 0], { over: 0.5 }); // an overkill's bigger cone: big drops reach the wall
const WEST = "5,3,w";
const of = (placed: Map<string, Stain[]>, kind: string) => [...placed.values()].flat().filter((s) => s.kind === kind);

describe("stained sides", () => {
  it("The same on every load: the same sides, stains, places and sizes", () => {
    const a = place([SPRAY], [[5, 3]]);
    expect(a.get(WEST)?.length).toBeGreaterThan(0);
    expect(place([SPRAY], [[5, 3]])).toEqual(a);
  });

  it("A side that isn't built: 5,3 blocks but is flat in 3D: no side holds a stain", () => {
    const { solids } = room([[5, 3]], FLAT);
    const sides = builtSides(buildSolids(solids).sides, solids.shapes);
    const placed = placeStains([SPRAY], sides, GO.sceneOf(true, [[5, 3]], [], [], []), { style: STYLE, round: 1, freshFrom: 1 });
    expect(wallDrops(SPRAY, [[5, 3]]).length).toBeGreaterThan(0); // the floor still stops the drops there
    expect(placed.size).toBe(0);
  });

  it("The flat map stays as it was: the spray and the scorch drawn the same with a scuff, nothing for the scuff", () => {
    const CELL = 20;
    const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
    const draw = (ground: GroundMark[], on: boolean) => {
      const g = new Ground();
      g.setGore(GO.sceneOf(on, [[5, 3]], [], [], []));
      g.update(ground, STYLE, 0);
      const [under, over] = [make(COLS * CELL, ROWS * CELL), make(COLS * CELL, ROWS * CELL)];
      g.compose(under, over, { w: CELL, h: CELL, ox: 0, oy: 0 }, [[5, 3]], rect, SETTLED_S * 1000, make);
      return Array.from(under.getContext("2d")!.getImageData(0, 0, under.width, under.height).data);
    };
    const scorch = mark(4, 4, "scorch", 99);
    const scuff = mark(4, 2, "scuff", 7, [1, 0]);
    for (const on of [true, false]) {
      expect(draw([SPRAY, scorch, scuff], on)).toEqual(draw([SPRAY, scorch], on));
      expect(draw([scuff], on).some((v) => v !== 0)).toBe(false);
      expect(shapes([scuff], STYLE, GO.sceneOf(on, [[5, 3]], [], [], []))).toHaveLength(0);
    }
  });
});

describe("blood on the walls", () => {
  it("Blood against the wall: a splash for each drop the floor stops at x = 5, at its place, 0.08 to 1.1 up", () => {
    const drops = wallDrops(SPRAY, [[5, 3]]).filter((d) => d.cell[0] === 5 && d.cell[1] === 3 && d.face === "w");
    const splashes = place([SPRAY], [[5, 3]]).get(WEST)!;
    expect(splashes.map((s) => s.kind)).toEqual(drops.map(() => "splash"));
    expect(splashes.map((s) => s.u)).toEqual(drops.map((d) => uAt("w", [5, 3], d.x, d.y)));
    for (const s of splashes) expect(s.y).toBeGreaterThanOrEqual(0.08), expect(s.y).toBeLessThanOrEqual(1.1);
    for (const [s, d] of splashes.map((s, i) => [s, drops[i]] as const)) expect(s.w).toBeCloseTo(d.r * 1.1, 9), expect(s.h).toBeCloseTo(d.r * 1.5, 9);
  });

  it("Higher close up: a splash's centre is 0.75 - 0.35 d, give or take 0.08 (d 0.5: 0.495 to 0.655)", () => {
    const drops = wallDrops(HEAVY, [[5, 3]]);
    const splashes = place([HEAVY], [[5, 3]]).get(WEST)!;
    expect(splashes.length).toBe(drops.length);
    splashes.forEach((s, i) => {
      const at = 0.75 - 0.35 * drops[i].d;
      expect(s.y).toBeGreaterThanOrEqual(Math.max(0.08, at - 0.08) - 1e-9);
      expect(s.y).toBeLessThanOrEqual(Math.min(1.1, at + 0.08) + 1e-9);
    });
    const half = 0.75 - 0.35 * 0.5;
    expect([half - 0.08, half + 0.08].map((v) => +v.toFixed(3))).toEqual([0.495, 0.655]);
  });

  it("Gore off: no side holds a stain", () => {
    expect(place([SPRAY, HEAVY, mark(4, 3, "lumps", 5, [1, 0], { over: 1.2 })], [[5, 3]], { gore: false }).size).toBe(0);
  });

  it("Running down a wall: a big drop's drip on a wall 1.15 tall, 0.15 to 0.5 below and 0.02 up at least; none on a counter", () => {
    const drops = wallDrops(HEAVY, [[5, 3]]);
    const big = place([HEAVY], [[5, 3]]).get(WEST)!.filter((_, i) => drops[i].r >= 0.08);
    expect(big.length).toBeGreaterThan(0);
    for (const s of big) {
      expect(s.drip).toBeDefined();
      expect(s.drip!).toBeGreaterThanOrEqual(0.02);
      expect(s.y - s.drip!).toBeLessThanOrEqual(0.5 + 1e-9);
      if (s.drip! > 0.02) expect(s.y - s.drip!).toBeGreaterThanOrEqual(0.15 - 1e-9);
    }
    const low = place([HEAVY], [[5, 3]], { shape: COUNTER }).get(WEST)!;
    expect(low.length).toBeGreaterThan(0);
    expect(low.every((s) => s.drip === undefined && s.y <= 0.4 + 1e-9)).toBe(true);
  });

  it("Green blood: the splashes in the ink the floor draws the spray in, at the same age", () => {
    const green = mark(4, 3, "spray", 4242, [1, 0], {}, 1, "#0d5a0d");
    const scene = GO.sceneOf(true, [[5, 3]], [], [], []);
    const floor = fills(shapes([green], STYLE, scene, 1, 1)[0], SETTLED_S);
    const splashes = place([green], [[5, 3]]).get(WEST)!;
    for (const s of splashes) expect(floor).toContain(stainInk(STYLE, s.blood!, SETTLED_S));
    expect(stainInk(STYLE, splashes[0].blood!, SETTLED_S)).not.toBe(stainInk(STYLE, place([SPRAY], [[5, 3]]).get(WEST)![0].blood!, SETTLED_S));
  });

  it("A skeleton's spray: pale chips, no drip", () => {
    const bone = mark(4, 3, "spray", 4242, [1, 0], { gore: "bone", over: 0.5 });
    const splashes = place([bone], [[5, 3]]).get(WEST)!;
    expect(splashes.length).toBeGreaterThan(0);
    expect(splashes.every((s) => s.blood!.mat === "bone" && s.drip === undefined)).toBe(true);
    const floor = fills(shapes([bone], STYLE, GO.sceneOf(true, [[5, 3]], [], [], []), 1, 1)[0], SETTLED_S);
    expect(floor).toContain(stainInk(STYLE, splashes[0].blood!, SETTLED_S));
  });

  it("Old blood: a round 1 spray on a node of round 6 aged as the floor ages it", () => {
    const placed = place([SPRAY], [[5, 3]], { round: 6 }).get(WEST)!;
    expect(placed[0].blood!.aged).toBe(ageOf(SPRAY, 6));
    const floor = fills(shapes([SPRAY], STYLE, GO.sceneOf(true, [[5, 3]], [], [], []), 1, 6)[0], SETTLED_S);
    expect(floor).toContain(stainInk(STYLE, placed[0].blood!, SETTLED_S));
    expect(stainInk(STYLE, placed[0].blood!, SETTLED_S)).not.toBe(stainInk(STYLE, place([SPRAY], [[5, 3]]).get(WEST)![0].blood!, SETTLED_S));
  });

  it("Lumps against the wall: each lump landing in 5,3 a splat on its west side, 0.3 to 0.7 up; no other lump", () => {
    const m = mark(4, 3, "lumps", 77, [1, 0], { over: 1.2 });
    const { lumps } = GO.lumpPlan(rng(77), [4.5, 3.5], [1, 0], 1.2);
    const inside = lumps.filter((l) => Math.floor(l.x) === 5 && Math.floor(l.y) === 3);
    expect(inside.length).toBeGreaterThan(0);
    const placed = place([m], [[5, 3]]);
    const got = of(placed, "lump");
    expect(got).toHaveLength(inside.length);
    expect(placed.get(WEST)).toEqual(got);
    for (const s of got) expect(s.y).toBeGreaterThanOrEqual(0.3), expect(s.y).toBeLessThanOrEqual(0.7);
  });

  it("A fresh splash shows when its drop lands, a settled one at once", () => {
    const placed = place([SPRAY], [[5, 3]], { freshFrom: 0 });
    expect(placed.get(WEST)!.every((s) => s.fresh)).toBe(true);
    expect(place([SPRAY], [[5, 3]]).get(WEST)!.every((s) => !s.fresh)).toBe(true);
  });
});

describe("char, etch and scuffs", () => {
  const FIREBOMB: GroundMark[] = [];
  for (let r = 2; r <= 4; r++) for (let c = 3; c <= 5; c++) FIREBOMB.push(mark(c, r, "scorch", 100 + r * 10 + c, [0, 0], {}, 1, "", [4, 3]));
  const WALLS: Cells = [
    [3, 1],
    [4, 1],
    [5, 1],
  ];

  for (const gore of [true, false])
    it(gore ? "A firebomb by the wall: the three south sides sooted up to 0.5" : "Gore off still chars", () => {
      const placed = place(FIREBOMB, WALLS, { gore });
      expect([...placed.keys()].sort()).toEqual(["3,1,s", "4,1,s", "5,1,s"]);
      for (const list of placed.values()) expect(list.map((s) => [s.kind, s.y])).toEqual([["char", 0.5]]);
    });

  it("Etched: 7,5's west side pitted up to 0.25", () => {
    expect(place([mark(6, 5, "etch", 3)], [[7, 5]]).get("7,5,w")!.map((s) => [s.kind, s.y])).toEqual([["etch", 0.25]]);
  });

  it("A live puddle: the acid film at 0.3, none once the spill is gone", () => {
    const placed = place([], [[7, 5]], { spills: { acid: [[6, 5, 1, 3]] } });
    const [film] = placed.get("7,5,w")!;
    expect(film.kind).toBe("acid");
    expect(film.y).toBe(0.12);
    expect(film.alpha).toBeCloseTo(0.3, 9);
    expect(place([], [[7, 5]], { spills: { acid: [] } }).size).toBe(0);
  });

  for (const gore of [true, false])
    it(`Shoved into the wall (gore ${gore ? "on" : "off"}): 7,2's west side holds a scrape 0.35 to 0.75 up`, () => {
      const [s, ...rest] = place([mark(6, 2, "scuff", 9, [1, 0])], [[7, 2]], { gore }).get("7,2,w")!;
      expect(rest).toEqual([]);
      expect(s.kind).toBe("scuff");
      expect(s.y).toBeGreaterThanOrEqual(0.35);
      expect(s.y).toBeLessThanOrEqual(0.75);
      expect(s.w * 2).toBeGreaterThanOrEqual(0.35);
      expect(s.w * 2).toBeLessThanOrEqual(0.55);
    });

  it("Shoved into a corner: dir 1,1, 7,2 floor, 6,3 a wall: 6,3's north side", () => {
    expect([...place([mark(6, 2, "scuff", 9, [1, 1])], [[6, 3]]).keys()]).toEqual(["6,3,n"]);
    expect([...place([mark(6, 2, "scuff", 9, [1, 1])], [[7, 2], [6, 3]]).keys()]).toEqual(["7,2,w"]); // x first
  });

  it("In the marks' order on a side, the newest last; the live acid over them", () => {
    const list = place([mark(6, 5, "etch", 3), mark(6, 5, "scorch", 4), mark(6, 5, "scuff", 5, [1, 0])], [[7, 5]], { spills: { acid: [[6, 5, 2, 3]] } }).get("7,5,w")!;
    expect(list.map((s) => s.kind)).toEqual(["etch", "char", "scuff", "acid"]);
  });
});

describe("the stain canvas", () => {
  const placedOf = () => place([SPRAY, mark(6, 2, "scuff", 9, [1, 0])], [[5, 3], [7, 2]]);

  it("A quiet map paints nothing again; a new stain paints its slot only", () => {
    const atlas = new StainAtlas(make);
    const first = atlas.set(placedOf(), 1.15, STYLE, 0);
    expect(first.painted && first.moved).toBe(true);
    expect([atlas.sides, atlas.slots]).toEqual([2, 2]);
    expect(atlas.young(1000)).toBe(false);
    expect(atlas.set(placedOf(), 1.15, STYLE, 1000)).toEqual({ painted: false, moved: false, resized: false });
    const more = place([SPRAY, mark(6, 2, "scuff", 9, [1, 0]), mark(6, 5, "etch", 3)], [[5, 3], [7, 2], [7, 5]]);
    expect(atlas.set(more, 1.15, STYLE, 2000)).toEqual({ painted: true, moved: true, resized: false });
  });

  it("A fresh stain keeps its slot painted while it lands, runs and dries, then rests", () => {
    const atlas = new StainAtlas(make);
    atlas.set(place([SPRAY], [[5, 3]], { freshFrom: 0 }), 1.15, STYLE, 0);
    expect(atlas.young(1000)).toBe(true);
    expect(atlas.paint(STYLE, 1000)).toBe(true);
    expect(atlas.young(9000)).toBe(false);
  });

  it("A side's point on the canvas: its slot, y up from the foot, inked where a splash is", () => {
    const atlas = new StainAtlas(make);
    const placed = placedOf();
    atlas.set(placed, 1.15, STYLE, 0);
    const s = placed.get(WEST)![0];
    const [u, v] = atlas.suv(WEST, s.u, s.y)!;
    const c = atlas.canvas;
    const [x, y] = [Math.floor(u * c.width), Math.floor((1 - v) * c.height)];
    expect(c.getContext("2d")!.getImageData(x, y, 1, 1).data[3]).toBeGreaterThan(0);
    expect(atlas.suv("9,9,s", 0.5, 0.5)).toBeNull();
    expect(c.width).toBe(2048);
    expect(c.height).toBe(Math.ceil(STAIN_PX * 1.15) + 4); // one shelf of slots, their gutters
  });

  it("In the floor's characters: a stained side's blocks and dots lie on its grid of 8 x 4 characters from the foot", () => {
    const atlas = new StainAtlas(make);
    atlas.set(placedOf(), 1.15, STYLE, 0);
    const tall = Math.ceil(STAIN_PX * 1.15);
    const d = atlas.canvas.getContext("2d")!.getImageData(2, 2, STAIN_PX, tall).data; // the first slot
    const px = (x: number, y: number) => Array.from(d.slice((y * STAIN_PX + x) * 4, (y * STAIN_PX + x) * 4 + 4)).join(",");
    const inks = new Set<string>();
    let whole = 0;
    // a quadrant of a character (4 x 8 px) is one flat colour (a block, or nothing) or holds braille dots
    for (let y = tall - 8; y >= 0; y -= 8)
      for (let x = 0; x < STAIN_PX; x += 4) {
        const seen = new Set<string>();
        for (let j = 0; j < 8; j++) for (let k = 0; k < 4; k++) seen.add(px(x + k, y + j));
        if (seen.size === 1 && !seen.has("0,0,0,0")) {
          whole++;
          inks.add([...seen][0]);
        } else if (seen.size > 1) expect(Number(px(x, y).split(",")[3])).toBeLessThan(32); // dots: a quadrant's corner is bare
      }
    expect(whole).toBeGreaterThanOrEqual(4);
    expect(inks.size).toBeGreaterThan(1); // shades, not one flat fill
  });
});
