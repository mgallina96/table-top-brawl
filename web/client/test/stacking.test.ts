// Stacking marks (stacking-marks): blood ageing by rounds (mark-ageing), freshness from the node's `fresh_from`, two
// marks on one cell, the baked floor, and the client's copy of a `ground` op (web-mapview). The shapes' inks are
// read off a recording context (the colour a shape fills with); the images are drawn on a real canvas
// (@napi-rs/canvas) and read back.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { AGED, AGE_ROUNDS, DRY_FROM_S, DRY_S, Ground, SETTLE, YOUNG_S, ageOf, shapes, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
import * as GO from "../src/gore";
import { applyOps, setView, ui } from "../src/store.svelte";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const CELL = 20;
const COLS = 16;
const ROWS = 14;
const place = { w: CELL, h: CELL, ox: 0, oy: 0 };
const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const SETTLED_S = 60; // seconds: long past every arrival
const DRIED = "rgb(78,8,12)";

const mark = (col: number, row: number, kind: string, seed: number, round: number, gore: GO.GoreFields = {}): GroundMark => [col, row, kind, seed, 0, 0, -1, -1, round, "", gore];
const pool = (round: number, gore: GO.GoreFields = {}) => mark(5, 5, "pool", 4242, round, gore);

/** The colours a shape's under-part fills or strokes with at `age` seconds (a recording context keeps only those). */
function fills(shape: { under(g: CanvasRenderingContext2D, age: number): void }, age: number): string[] {
  const seen: string[] = [];
  const ctx = new Proxy({} as Record<string | symbol, unknown>, {
    get: (t, k) => (k in t ? t[k] : () => ctx), // a gradient's addColorStop() too
    set: (t, k, v) => {
      if ((k === "fillStyle" || k === "strokeStyle") && typeof v === "string") seen.push(v);
      t[k] = v;
      return true;
    },
  });
  shape.under(ctx as unknown as CanvasRenderingContext2D, age);
  return [...new Set(seen)];
}

/** The colour mark `m` is drawn in on a node of round `round` at `age` seconds after it arrived. */
function inkOf(m: GroundMark, round: number, age = SETTLED_S, scene: GO.GoreScene = GO.NO_GORE): string[] {
  const [s] = shapes([m], STYLE, scene, 1, round);
  return fills(s, age);
}

const mix = (a: number[], b: number[], k: number) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * k)).join(",")})`;

/** The two images of a Ground at `now`. */
function compose(g: Ground, now: number) {
  const under = make(COLS * CELL, ROWS * CELL);
  const over = make(COLS * CELL, ROWS * CELL);
  g.compose(under, over, place, [], rect, now, make);
  return { under, over };
}

const alphas = (c: HTMLCanvasElement) => {
  const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
  return Array.from({ length: d.length / 4 }, (_, i) => d[i * 4 + 3]);
};
const inked = (c: HTMLCanvasElement) => alphas(c).filter((a) => a > 0).length;

describe("blood ages by rounds (mark-ageing)", () => {
  it("Fresh this round: a settled pool of round 5 on a node of round 5 is drawn in rgb(78,8,12)", () => {
    expect(inkOf(pool(5), 5)).toEqual([DRIED]);
  });

  it("Halfway: a settled pool of round 5 on a node of round 11 is rgb(78,8,12) mixed halfway toward rgb(42,24,16)", () => {
    expect(inkOf(pool(5), 11)).toEqual([mix([78, 8, 12], AGED, 0.5)]);
    expect(mix([78, 8, 12], AGED, 0.5)).toBe("rgb(60,16,14)");
  });

  it("Old blood: on a node of round 30 a pool of round 5 is rgb(42,24,16), with the same shape as when it was fresh", () => {
    expect(inkOf(pool(5), 30)).toEqual(["rgb(42,24,16)"]);
    const drawn = (round: number) => {
      const g = new Ground();
      g.update([pool(5)], STYLE, 0, 1, round);
      return alphas(compose(g, 1000).under);
    };
    const [fresh, old] = [drawn(5), drawn(30)];
    expect(fresh.some((a) => a > 0)).toBe(true);
    expect(old).toEqual(fresh); // the same characters, the same opacity: only the colour changed
  });

  it("Oil doesn't age: a pool of round 5 carrying gore oil, on a node of round 30 with the flag on, is drawn as on round 5", () => {
    const on = GO.sceneOf(true, [], [], [], []);
    const oil = pool(5, { gore: "oil" });
    expect(inkOf(oil, 30, SETTLED_S, on)).toEqual(inkOf(oil, 5, SETTLED_S, on));
    expect(inkOf(oil, 30)).toEqual(inkOf(oil, 5)); // the flag off: nor then
    expect(ageOf(oil, 30)).toBe(0);
  });

  it("Not aged: a scorch, a singe, a charred and debris keep their look", () => {
    for (const kind of ["scorch", "singe", "charred", "debris"]) expect(ageOf(mark(5, 5, kind, 1, 5), 30)).toBe(0);
    const scorch = mark(5, 5, "scorch", 1, 5);
    expect(fills(shapes([scorch], STYLE, GO.NO_GORE, 1, 30)[0], SETTLED_S)).toEqual(fills(shapes([scorch], STYLE, GO.NO_GORE, 1, 5)[0], SETTLED_S));
  });

  it("Aged with the gore flag on too: a gore kind of blood darkens by its rounds", () => {
    const on = GO.sceneOf(true, [], [], [], []);
    const splat = mark(5, 5, "splat", 9, 5);
    expect(inkOf(splat, 17, SETTLED_S, on)).toEqual(["rgb(42,24,16)"]);
    expect(inkOf(pool(5), 11, SETTLED_S, on)).toEqual([mix([78, 8, 12], AGED, 0.5)]);
  });

  it("An older fight's mark: round 0 on a node of round 1 or more is all the way aged; on a node of round 0, not at all", () => {
    expect(ageOf(pool(0), 1)).toBe(1);
    expect(ageOf(pool(0), 0)).toBe(0);
    expect(ageOf(pool(3), 3 + AGE_ROUNDS + 4)).toBe(1);
  });

  it("A new round: a patch raising the node's round from 5 to 6 draws every settled blood mark one twelfth further", () => {
    const list = [pool(5), mark(9, 9, "blood", 77, 7)];
    const before = shapes(list, STYLE, GO.NO_GORE, 2, 5).map((s) => fills(s, SETTLED_S));
    const after = shapes(list, STYLE, GO.NO_GORE, 2, 6).map((s) => fills(s, SETTLED_S));
    expect(before).toEqual([[DRIED], [DRIED]]); // round 7 on a node of round 5: not aged (not yet made, as it were)
    expect(after[0]).toEqual([mix([78, 8, 12], AGED, 1 / AGE_ROUNDS)]);
    expect(after[1]).toEqual([DRIED]);
  });

  it("Arriving in an old fight: a fresh blood mark of round 20 on a node of round 20 dries over 7 s and is no darker", () => {
    const m = mark(5, 5, "blood", 31, 20);
    expect(inkOf(m, 20, 0)).toEqual(["rgb(150,14,22)"]);
    expect(inkOf(m, 20, DRY_FROM_S + DRY_S)).toEqual([DRIED]);
    expect(inkOf(m, 20, SETTLED_S)).toEqual([DRIED]);
  });
});

describe("fresh marks from fresh_from (web-mapview)", () => {
  it("Made earlier, off-screen: a mark before fresh_from the node never drew is there as it is, no glow", () => {
    const g = new Ground();
    g.update([], STYLE, 0, 0, 3);
    const scorch: GroundMark = [8, 8, "scorch", 9, 0, 0, 8, 8, 2];
    expect(g.update([pool(2), scorch], STYLE, 1000, 2, 3)).toBe(0);
    expect(g.young(1000)).toBe(false);
    expect(g.glows(1100)).toEqual([]);
    expect(g.update([pool(2), scorch, mark(3, 3, "pool", 5, 3)], STYLE, 2000, 2, 3)).toBe(1); // past it: arrives
    expect(g.young(2000)).toBe(true);
  });

  it("Two on one cell: a second blood on a cell arrives animated over the first, which stays drawn under it", () => {
    const first = mark(5, 5, "blood", 101, 2);
    const second = mark(5, 5, "blood", 202, 3);
    const g = new Ground();
    g.update([first], STYLE, 0, 1, 2);
    const alone = inked(compose(g, 1000).under);
    expect(g.update([first, second], STYLE, 2000, 1, 3)).toBe(1);
    expect(g.young(2000)).toBe(true);
    const early = compose(g, 2001).under; // the new one has barely begun: the old one is all there is
    expect(inked(early)).toBeGreaterThanOrEqual(alone);
    const both = inked(compose(g, 2000 + SETTLED_S * 1000).under);
    expect(both).toBeGreaterThan(alone); // the new shape over the old one, which is still drawn
  });
});

describe("the baked floor (stacking-marks)", () => {
  it("A new round rebuilds the floor once; a turn's new mark composes over it without a rebuild", () => {
    const old = [pool(1), mark(9, 3, "blood", 12, 1), mark(2, 10, "drip", 13, 2)];
    const g = new Ground();
    g.update(old, STYLE, 0, old.length, 2);
    compose(g, 1000);
    expect(g.floorBuilds).toBe(1);
    expect(g.floorHolds).toBe(3);
    compose(g, 1100);
    compose(g, 1200);
    expect(g.floorBuilds).toBe(1); // nothing changed: the floor laid again as it is
    const turn = [...old, mark(13, 11, "pool", 14, 2)]; // far from the others
    g.update(turn, STYLE, 2000, old.length, 2);
    for (const t of [2000, 2100, 2500, 4000]) compose(g, t);
    expect(g.floorBuilds).toBe(1); // the young pool drawn over the floor, no rebuild
    expect(g.floorHolds).toBe(3);
    const settled = 2000 + Math.max(YOUNG_S, ...SETTLE.blood) * 1000 + 1;
    compose(g, settled);
    expect(g.floorBuilds).toBe(1); // settled away from the others: added to the floor's end
    expect(g.floorHolds).toBe(4);
    g.update(turn, STYLE, settled, turn.length, 3); // a new round
    compose(g, settled + 10);
    compose(g, settled + 20);
    expect(g.floorBuilds).toBe(2); // baked again once, for the new round's shades
  });

  it("The floor draws what the marks drew before it: the same images, kept or baked again", () => {
    const list = [pool(1), mark(6, 5, "blood", 12, 1), mark(5, 6, "spray", 13, 1)];
    const a = new Ground();
    a.update(list, STYLE, 0, list.length, 4);
    const first = compose(a, 1000);
    const again = compose(a, 2000);
    expect(alphas(again.under)).toEqual(alphas(first.under));
    const b = new Ground();
    b.update(list, STYLE, 0, list.length, 4);
    expect(alphas(compose(b, 5000).under)).toEqual(alphas(first.under));
  });
});

describe("the client's copy of a ground op (web-mapview)", () => {
  it("The client's copy: a node holding 300 entries applies a ground op adding 2: 302, the old 300 first and unchanged", () => {
    const old = Array.from({ length: 300 }, (_, i) => mark(i % 16, Math.floor(i / 16) % 14, "drip", i, 1));
    setView([{ modal: 0, root: { k: "Screen", id: "root", c: [{ k: "Map", id: "map", ground: old }] } }], null, []);
    const add = [mark(3, 3, "spray", 1001, 2), mark(4, 3, "spray", 1002, 2)];
    applyOps([{ op: "ground", s: 0, id: "map", add }]);
    const ground = ui.screens[0].index.get("map")!.n.ground as GroundMark[];
    expect(ground).toHaveLength(302);
    expect(ground.slice(0, 300)).toEqual(old);
    expect(ground.slice(300)).toEqual(add);
  });
});
