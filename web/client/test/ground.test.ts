/// <reference types="vite/client" />
// The ground marks as shapes (web-ground-layers): drawn on a real canvas (@napi-rs/canvas, Skia) and read back.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, describe, expect, it } from "vitest";
import { FLOOR, MapCanvas } from "../src/grid";
import { Ground, POOL_S, YOUNG_S, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
import type { Cell } from "../src/protocol";
import groundSource from "../src/ground.ts?raw";
import fogSource from "../src/fog.ts?raw";
import mapSource from "../src/kit/Map.svelte?raw";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const CELL = 20; // device pixels a cell, square
const COLS = 16;
const ROWS = 14;
const place = { w: CELL, h: CELL, ox: 0, oy: 0 };
const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };

const pool = (col = 10, row = 11, seed = 4242, fresh = 1): GroundMark => [col, row, "pool", seed, 0, 0, -1, -1, fresh];
const scorch = (col = 10, row = 11, seed = 99, fresh = 1): GroundMark => [col, row, "scorch", seed, 0, 0, col, row, fresh];
const EVERY: GroundMark[] = [
  [3, 3, "drip", 11, 1, 0, -1, -1, 1],
  [4, 3, "drip", 12, 1, 0, -1, -1, 1],
  [6, 6, "spray", 13, -1, 1, -1, -1, 1],
  [8, 4, "blood", 14, 0, 0, -1, -1, 1],
  pool(),
  [12, 4, "scorch", 15, 0, 0, 12, 4, 1],
  [13, 4, "scorch", 16, 0, 0, 12, 4, 1],
  [12, 5, "scorch", 17, 0, 0, 12, 4, 1],
  [2, 10, "singe", 18, 0, 0, -1, -1, 1],
];

/** The two images of `ground` at `now` (ms), the marks arriving at `born` (undefined: there at the first draw). */
function images(ground: GroundMark[], now: number, opts: { born?: number; raised?: [number, number][]; g?: Ground } = {}) {
  const g = opts.g ?? new Ground();
  if (!opts.g) {
    if (opts.born !== undefined) g.update([], STYLE, 0);
    g.update(ground, STYLE, opts.born ?? 0);
  }
  const under = make(COLS * CELL, ROWS * CELL);
  const over = make(COLS * CELL, ROWS * CELL);
  const lit = g.compose(under, over, place, opts.raised ?? [], rect, now, make);
  return { under, over, lit, g };
}

const same = (a: ArrayLike<number>, b: ArrayLike<number>) => a.length === b.length && Array.prototype.every.call(a, (v, i) => v === b[i]);

const data = (c: HTMLCanvasElement, x = 0, y = 0, w = c.width, h = c.height) =>
  c.getContext("2d")!.getImageData(x, y, w, h).data;

function inked(c: HTMLCanvasElement, box?: [number, number, number, number]): number {
  const d = box ? data(c, box[0], box[1], box[2] - box[0], box[3] - box[1]) : data(c);
  let n = 0;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
  return n;
}

/** The under-image laid on an opaque grey floor, as the map paints it: the centre pixel's brightness. */
function brightness(under: HTMLCanvasElement, col: number, row: number): number {
  const floor = make(under.width, under.height);
  const g = floor.getContext("2d")!;
  g.fillStyle = "#6a6a6a";
  g.fillRect(0, 0, floor.width, floor.height);
  g.drawImage(under as unknown as CanvasImageSource, 0, 0);
  const [r, gr, b] = data(floor, (col + 0.5) * CELL, (row + 0.5) * CELL, 1, 1);
  return r + gr + b;
}

describe("marks drawn as shapes", () => {
  it("The same shapes twice: the same ground at the same cell size composes the same images", () => {
    const a = images(EVERY, 50_000);
    const b = images(EVERY, 50_000);
    expect(inked(a.under)).toBeGreaterThan(0);
    expect(same(data(a.under), data(b.under))).toBe(true);
    expect(same(data(a.over), data(b.over))).toBe(true);
  });

  it("Hidden under the bar: a pool spilling toward a raised cell leaves that cell clear", () => {
    const open = images([pool()], 50_000);
    expect(inked(open.under, rect(10, 10))).toBeGreaterThan(0); // it does spill there
    const barred = images([pool()], 50_000, { raised: [[10, 10]] });
    expect(inked(barred.under, rect(10, 10))).toBe(0);
    expect(inked(barred.under, rect(10, 11))).toBeGreaterThan(0);
  });

  it("Newest on top: a scorch drawn after a pool darkens the cell's centre", () => {
    const alone = brightness(images([pool()], 50_000).under, 10, 11);
    const after = brightness(images([pool(), scorch()], 50_000).under, 10, 11);
    expect(after).toBeLessThan(alone);
    const before = brightness(images([scorch(), pool()], 50_000).under, 10, 11);
    expect(before).not.toBe(after); // list order, not one layer per kind
  });

  it("A cone's scorch is a wedge: no soot behind the Dragon or beside the cone, darker near the origin", () => {
    // the Dragon's 2 x 2 at columns 2-3, rows 5-6, its cone (size 5) aimed east from 3,5
    const origin: [number, number] = [3, 5];
    const cone: [number, number][] = [];
    for (let dx = 1; dx <= 5; dx++) for (let dy = -dx; dy <= dx; dy++) if (origin[1] + dy >= 0) cone.push([origin[0] + dx, origin[1] + dy]);
    const marks: GroundMark[] = cone.map(([c, r], i) => [c, r, "scorch", 1000 + i, 0, 0, origin[0], origin[1], 1]);
    const { under } = images(marks, 50_000);
    const inCone = new Set(cone.map(([c, r]) => `${c},${r}`));
    for (let c = 0; c < origin[0]; c++) for (let r = 0; r < ROWS; r++) expect(inked(under, rect(c, r))).toBe(0); // west of the origin
    for (let c = 0; c < COLS; c++)
      for (let r = 0; r < ROWS; r++) {
        const near = [-1, 0, 1].some((dx) => [-1, 0, 1].some((dy) => inCone.has(`${c + dx},${r + dy}`)));
        if (!near) expect(inked(under, rect(c, r))).toBe(0); // outside the cone (a quarter cell's feather aside)
      }
    expect(brightness(under, 4, 5)).toBeLessThan(brightness(under, 8, 5));
  });

  it("Opacity 0 draws nothing", () => {
    const g = new Ground();
    g.update(EVERY, { ...STYLE, opacity: 0 }, 0);
    expect(inked(images(EVERY, 50_000, { g }).under)).toBe(0);
  });
});

// a recording 2D context: what is drawn, in order
function recorder() {
  const log: string[] = [];
  const ctx = {
    fillStyle: "",
    globalAlpha: 1,
    globalCompositeOperation: "source-over",
    fillRect() {
      log.push("fill");
    },
    drawImage(img: { tag?: string }) {
      log.push(img.tag ?? "glyph");
    },
    // a glyph's bitmap
    scale() {},
    fillText() {},
    font: "",
    textBaseline: "",
  };
  return { log, ctx };
}

describe("the paint passes", () => {
  const real = (globalThis as { document?: unknown }).document;
  afterEach(() => {
    (globalThis as { document?: unknown }).document = real;
  });

  it("Floor dots under, labels over: a FLOOR glyph before the marks' slice, a label after it", () => {
    const { log, ctx } = recorder();
    (globalThis as { document?: unknown }).document = { createElement: () => ({ getContext: () => ctx, width: 0, height: 0 }) };
    const canvas = { getContext: () => ctx, style: {}, width: 0, height: 0 } as unknown as HTMLCanvasElement;
    const mc = new MapCanvas(canvas);
    mc.setup({ cw: 10, lh: 20, ascent: 15, dpr: 1, font: "Fira Code", fontSize: 16 }, 8, 4, [0, 0], "#000000");
    mc.ground = { under: { tag: "marks" } as unknown as CanvasImageSource, over: null };
    const floor: Cell = ["· ", "#3e444a", "#1d1d1d", FLOOR];
    const label: Cell = ["Ai", "#1d3a4f", "#56b4e9", 1];
    log.length = 0;
    mc.drawCell(0, 0, floor);
    expect(log).toEqual(["fill", "glyph", "marks"]);
    log.length = 0;
    mc.drawCell(1, 0, label);
    expect(log).toEqual(["fill", "marks", "glyph"]);
    mc.ground = null; // no ground: the background, then the glyph, as before
    log.length = 0;
    mc.drawCell(1, 0, label);
    expect(log).toEqual(["fill", "glyph"]);
  });
});

describe("new marks arrive animated", () => {
  it("A death in the browser: a pool added by a patch grows from its first paint until 2.4 s later", () => {
    const g = new Ground();
    g.update([], STYLE, 0);
    g.update([pool()], STYLE, 1000);
    const at = (s: number) => inked(images([], 1000 + s * 1000, { g }).under);
    const sizes = [0.1, 0.8, 1.6, POOL_S, POOL_S + 1].map(at);
    expect(sizes[0]).toBeGreaterThan(0);
    expect(sizes[0]).toBeLessThan(sizes[1]);
    expect(sizes[1]).toBeLessThan(sizes[2]);
    expect(sizes[2]).toBeLessThan(sizes[3]);
    expect(sizes[4]).toBe(sizes[3]); // full by then: only its colour still dries
    expect(g.young(1000 + (YOUNG_S - 1) * 1000)).toBe(true);
    expect(g.young(1000 + (YOUNG_S + 1) * 1000)).toBe(false);
  });

  it("A reload: a pool there at the first draw is full and dried from the first paint", () => {
    const reloaded = new Ground();
    reloaded.update([pool()], STYLE, 5000);
    expect(reloaded.young(5000)).toBe(false);
    const first = images([], 5000, { g: reloaded }).under;
    const long = images([pool()], 1000 + 60_000, { born: 1000 }).under; // arrived a minute ago
    expect(same(data(first), data(long))).toBe(true);
  });

  it("Panning: every mark's column shifted by one is no arrival", () => {
    const g = new Ground();
    g.update([pool(5, 5), scorch(8, 8)], STYLE, 0);
    g.update([pool(6, 5), scorch(9, 8)], STYLE, 1000);
    expect(g.young(1000)).toBe(false);
    expect(g.glows(1100)).toEqual([]);
  });

  it("Scrolled out and back: a pool that leaves the window and comes back is no arrival again", () => {
    const g = new Ground();
    g.update([], STYLE, 0);
    g.update([pool(5, 5, 7), scorch(8, 8, 9)], STYLE, 1000); // arrived, animated
    g.update([], STYLE, 20_000); // scrolled away
    g.update([pool(4, 5, 7), scorch(7, 8, 9)], STYLE, 30_000); // back, still fresh on the wire
    expect(g.young(30_000)).toBe(false);
    expect(g.glows(30_100)).toEqual([]);
  });

  it("Not fresh: a key the node never drew, made earlier off-screen, is there as it is", () => {
    const g = new Ground();
    g.update([], STYLE, 0);
    g.update([pool(5, 5, 7, 0), scorch(8, 8, 9, 0)], STYLE, 1000);
    expect(g.young(1000)).toBe(false);
    expect(g.glows(1100)).toEqual([]); // the scorch's glow doesn't light the fog either
  });

  it("Fresh: a fresh key the node never drew arrives animated, its glow lighting the fog", () => {
    const g = new Ground();
    g.update([pool(2, 2, 3, 0)], STYLE, 0);
    g.update([pool(2, 2, 3, 0), scorch(8, 8, 9, 1)], STYLE, 1000);
    expect(g.young(1000)).toBe(true);
    expect(g.glows(1100).length).toBe(1);
  });

  it("Reduced motion: with the browser asking for it, a new scorch's glow and sparks play", () => {
    const g = globalThis as { matchMedia?: unknown };
    const real = g.matchMedia;
    g.matchMedia = (q: string) => ({ matches: true, media: q });
    try {
      const ground = new Ground();
      ground.update([], STYLE, 0);
      ground.update([scorch()], STYLE, 1000);
      expect(ground.young(1000)).toBe(true);
      expect(ground.glows(1150).length).toBe(1);
      const lit = images([], 1150, { g: ground });
      expect(lit.lit).toBe(true);
      expect(inked(lit.over)).toBeGreaterThan(0);
      const later = images([], 1000 + 10_000, { g: ground }); // the glow and the sparks gone
      expect(inked(later.over)).toBe(0);
    } finally {
      g.matchMedia = real;
    }
    for (const source of [groundSource, fogSource, mapSource]) expect(source).not.toContain("matchMedia");
  });
});

describe("a sheet's own blood colour", () => {
  /** The summed red and green of a mark's under-image. */
  function hue(m: GroundMark): [number, number] {
    const d = data(images([m], 50_000).under);
    let [r, g] = [0, 0];
    for (let i = 0; i < d.length; i += 4) [r, g] = [r + d[i], g + d[i + 1]];
    return [r, g];
  }

  it("Their own colour: a pool with blood #0d5a0d draws green where the style's is red; a blank one is the style's", () => {
    const [r, g] = hue([...pool(), "#0d5a0d"]);
    expect(g).toBeGreaterThan(r);
    const [r0, g0] = hue(pool());
    expect(r0).toBeGreaterThan(g0);
    expect(hue([...pool(), ""])).toEqual([r0, g0]);
  });

  it("Black oil stays black: a pool with blood #0a0a0a has about as much red as green, and far less than the red's", () => {
    const [r, g] = hue([...pool(), "#0a0a0a"]);
    expect(r).toBeLessThan(g * 1.2);
    expect(r).toBeLessThan(hue(pool())[0] / 4);
  });
});
