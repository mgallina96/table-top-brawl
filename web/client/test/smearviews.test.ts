// What the dragged bodies laid and wiped, in every view (map-3d-smears "The same blood in every view", web-map-3d "One pool of
// blood" and "Stains on the covers' tops in 3D"): the 3D floor's one stain, the flat map's characters, the low tops, the sides.
import { beforeAll, describe, expect, it } from "vitest";
import * as GO from "../src/gore";
import { Ground, type CellRect } from "../src/ground";
import { PooledFloor } from "../src/onepool";
import { buildSolids } from "../src/map3d/solids";
import { builtSides, smearStains, StainAtlas, type Stain } from "../src/map3d/stains";
import type { LevelSmears, Stage } from "../src/map3d/smears";
import { SmearLayer } from "../src/smearlayer";
import { COLS, COUNTER, grab, make, pool, PX, ROWS, run, slide, solids, stage, STYLE, world, type World } from "./smeared";

const rect: CellRect = (c, r) => [c * PX, r * PX, (c + 1) * PX, (r + 1) * PX];
const [W, H] = [COLS * PX, ROWS * PX];
const POOLS = [pool(3, 5, 0, 1), pool(4, 5, 0, 2), pool(4, 4, 0, 3)];

/** A map's ground of the 3D view's floor or of the flat map, and how it draws `smears`. */
function floor(pooled: boolean) {
  const g = new Ground();
  if (pooled) g.pooled = new PooledFloor();
  g.setGore(GO.sceneOf(true, [], [], [], []));
  const [under, over] = [make(W, H), make(W, H)];
  const draw = (s: Stage, smears: LevelSmears | null) => {
    g.update(s.ground, STYLE, 0, s.ground.length, s.round);
    g.smears = smears;
    g.compose(under, over, { w: PX, h: PX, ox: 0, oy: 0 }, [], rect, 60_000, make);
    return under.getContext("2d")!.getImageData(0, 0, W, H).data.slice();
  };
  return { g, draw };
}
const alphas = (d: Uint8ClampedArray, c: number, r: number) => Array.from({ length: PX * PX }, (_, i) => d[4 * ((r * PX + Math.floor(i / PX)) * W + c * PX + (i % PX)) + 3]);
const cells = (d: Uint8ClampedArray) => {
  const out = new Set<string>();
  for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) if (alphas(d, c, r).filter((a) => a).length > 4) out.add(`${c},${r}`);
  return out;
};

describe("a body pulled out of its pool", () => {
  let o: World;
  beforeAll(() => {
    o = world(stage({ ground: POOLS }), { own: 0 });
    grab(o);
    slide(o, 7, 3);
  });

  it('Scenario "A smear out of a pool": one stain, nowhere more opaque than the deep tone', () => {
    const { draw } = floor(true);
    const [before, after] = [draw(o.at, null), draw(o.at, o.level)];
    const DEEP = 245; // the deep tone's alpha (onepool.ts's TONES)
    expect(Math.max(...after.filter((_, i) => i % 4 === 3))).toBeLessThanOrEqual(DEEP);
    expect(cells(after).size).toBeGreaterThan(cells(before).size);
    // from the pool along the trail no column between is clean
    const row = (x: number) => Array.from({ length: H }, (_, y) => after[4 * (y * W + x) + 3]).some((a) => a);
    for (let x = 4 * PX; x < 8 * PX; x++) expect(row(x)).toBe(true);
  });

  it("the floor drawn in parts, as it is dragged, is one drawn from nothing", () => {
    const w = world(stage({ ground: POOLS }), { own: 0.6 });
    const bit = floor(true);
    bit.draw(w.at, w.level);
    grab(w);
    for (let i = 0; i < 6; i++) {
      slide(w, 1, 0.3);
      bit.draw(w.at, w.level);
    }
    expect(bit.draw(w.at, w.level)).toEqual(floor(true).draw(w.at, w.level));
    // and undone
    w.level.forget("a");
    expect(bit.draw(w.at, w.level)).toEqual(floor(true).draw(w.at, null));
  });

  it('Scenario "No jump": the flat map has the trail and the wiped pool on the same cells, and the 3D floor is as it was after', () => {
    const three = floor(true);
    const was = three.draw(o.at, o.level);
    const flat = floor(false).draw(o.at, o.level);
    const smeared = new Set(o.level.changed(0, "floor").filter(([c, r]) => (o.level.floor([c, r, c, r])?.much ?? []).filter((v) => v > 0.1).length > 12).map(([c, r]) => `${c},${r}`));
    expect(smeared.size).toBeGreaterThan(3);
    for (const at of smeared) {
      expect(cells(flat)).toContain(at);
      expect(cells(was)).toContain(at);
    }
    expect(three.draw(o.at, o.level)).toEqual(was);
  });

  it("the flat map's pool is thinner where it was wiped, and whole again when the death is undone", () => {
    const w = world(stage({ ground: POOLS }), { own: 0 });
    const { draw } = floor(false);
    const whole = draw(w.at, w.level);
    grab(w);
    for (let i = 0; i < 4; i++) slide(w, i % 2 ? -4 : 4, 0.7);
    const wiped = w.level.changed(0, "floor").filter(([c, r]) => w.level.left(c, r));
    expect(wiped.length).toBeGreaterThan(0);
    expect(draw(w.at, w.level)).not.toEqual(whole);
    // the marks alone, without what was laid: less of them
    const sum = (d: Uint8ClampedArray) => wiped.reduce((s, [c, r]) => s + alphas(d, c, r).reduce((a, b) => a + b, 0), 0);
    const [b] = w.level.bodies.values();
    const laid = [b.floor, b.pushed].map((m) => [m, new Map(m)] as const);
    for (const [m] of laid) m.clear();
    w.level.set({ ...w.at, ground: [...w.at.ground] });
    expect(sum(draw(w.at, w.level))).toBeLessThan(sum(whole));
    for (const [m, was] of laid) for (const [k, v] of was) m.set(k, v);
    w.level.forget("a");
    expect(draw(w.at, w.level)).toEqual(whole);
  });

  it("the trail is drawn with no mark on the map at all, a cell drawn again only when it changed", () => {
    const w = world(stage());
    const { g, draw } = floor(false);
    grab(w);
    slide(w, 4, 1);
    expect(cells(draw(w.at, w.level)).size).toBeGreaterThan(2);
    const { laid } = g as unknown as { laid: SmearLayer };
    const { drawn } = laid;
    draw(w.at, w.level);
    expect(laid.drawn).toBe(drawn);
  });
});

describe("a low top and a side", () => {
  const counter = [3, 4].flatMap((c) => [3, 4].map((r): [number, number, number, number] => [c, r, COUNTER, 0.06]));
  let o: World;
  beforeAll(() => {
    o = world(stage({ solids: solids(counter) }), { at: [2, 6] });
    grab(o);
    o.rag.lifting = true;
    run(o, 1);
    slide(o, 1, 1, -2.6);
    run(o, 0.6);
    o.rag.release();
    run(o, 1);
    grab(o);
    slide(o, 0, 1.5, 3);
  });

  it('Scenarios "On a counter" and "Smeared sandbags": the top\'s layer has the smear on its cells alone, in both views', () => {
    for (const pooled of [true, false]) {
      const { g, draw } = floor(pooled);
      const under = draw(o.at, o.level);
      expect(g.tops!.cells.size).toBeGreaterThan(0);
      for (const at of g.tops!.cells) expect(["3,3", "3,4", "4,3", "4,4"]).toContain(at);
      const d = (g.tops!.image as HTMLCanvasElement).getContext("2d")!.getImageData(0, 0, W, H).data;
      expect(cells(d).size).toBeGreaterThan(0);
      for (const at of cells(d)) expect(g.tops!.cells).toContain(at);
      expect([...cells(under)].filter((at) => g.tops!.cells.has(at))).toEqual([]); // not under its glyph
    }
  });

  it("the sides it touched carry one stain each, painted again when it grows", () => {
    const { sides, tall } = { sides: builtSides(buildSolids(o.at.solids).sides, o.at.solids.shapes), tall: 1.15 };
    const w = world(stage(), { at: [11, 7] });
    grab(w);
    w.rag.lifting = true;
    run(w, 1.2);
    slide(w, 2.6, 0.32);
    w.rag.release();
    run(w, 0.4);
    const walls = builtSides(buildSolids(w.at.solids).sides, w.at.solids.shapes);
    const placed = new Map<string, Stain[]>();
    smearStains(placed, walls, w.level, 0);
    expect(placed.size).toBeGreaterThan(0);
    for (const [key, list] of placed) {
      expect(key.endsWith(",w")).toBe(true);
      expect(list.map((s) => s.kind)).toEqual(["smear"]);
    }
    const atlas = new StainAtlas(make);
    const first = atlas.set(placed, tall, STYLE, 0).painted;
    expect(first).toBe(true);
    expect(atlas.set(new Map(placed), tall, STYLE, 100).painted).toBe(false);
    const grown = new Map([...placed].map(([k, l]) => [k, l.map((s) => ({ ...s, rev: s.rev! + 1 }))]));
    expect(atlas.set(grown, tall, STYLE, 200).painted).toBe(true);
    // a side the scene doesn't build carries none
    const none = new Map<string, Stain[]>();
    smearStains(none, new Map(), w.level, 0);
    expect([none.size, sides.size > 0]).toEqual([0, true]);
  });
});
