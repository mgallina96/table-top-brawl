/// <reference types="vite/client" />
// The ground marks as shapes (web-ground-layers): drawn on a real canvas (@napi-rs/canvas, Skia) and read back.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, describe, expect, it } from "vitest";
import { ACTOR, FLOOR, MapCanvas, SOLID, TOP } from "../src/grid";
import { Ground, POOL_S, SETTLE, YOUNG_FRAME_MS, YOUNG_S, rng, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
import * as GS from "../src/ground";
import * as GO from "../src/gore";
import { STEPS, bloodStain, coatLevel, labelStains, stainGlyph } from "../src/bloodied";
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

// the 9th element is the mark's round (stacking-marks); whether it is fresh is update()'s `freshFrom` (0: all may be)
const pool = (col = 10, row = 11, seed = 4242, round = 1): GroundMark => [col, row, "pool", seed, 0, 0, -1, -1, round];
const scorch = (col = 10, row = 11, seed = 99, round = 1): GroundMark => [col, row, "scorch", seed, 0, 0, col, row, round];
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
    strokeText() {
      log.push("keyline");
    },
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

  it("A fighter over the floor's marks: a SOLID cell's marks, then their light, then its label: never a cleared cell", () => {
    const { log, ctx } = recorder();
    (globalThis as { document?: unknown }).document = { createElement: () => ({ getContext: () => ctx, width: 0, height: 0 }) };
    const canvas = { getContext: () => ctx, style: {}, width: 0, height: 0 } as unknown as HTMLCanvasElement;
    const mc = new MapCanvas(canvas);
    mc.setup({ cw: 10, lh: 20, ascent: 15, dpr: 1, font: "Fira Code", fontSize: 16 }, 8, 4, [0, 0], "#000000");
    mc.ground = { under: { tag: "marks" } as unknown as CanvasImageSource, over: { tag: "light" } as unknown as CanvasImageSource };
    const fighter: Cell = ["Ai", "#1d3a4f", "#56b4e9", 1 | SOLID];
    const body: Cell = ["x ", "#9e9e9e", "#1d1d1d", 0];
    log.length = 0;
    mc.drawCell(1, 0, fighter);
    expect(log).toEqual(["fill", "marks", "light", "glyph"]);
    log.length = 0;
    mc.drawCell(2, 0, body); // a body, an object: on the floor, the light over them as before
    expect(log).toEqual(["fill", "marks", "glyph", "light"]);
  });

  it("The actor over the floor: an ACTOR cell's highlight painted again after the marks and their light, its glyph clean", () => {
    const { log, ctx } = recorder();
    (globalThis as { document?: unknown }).document = { createElement: () => ({ getContext: () => ctx, width: 0, height: 0 }) };
    const canvas = { getContext: () => ctx, style: {}, width: 0, height: 0 } as unknown as HTMLCanvasElement;
    const mc = new MapCanvas(canvas);
    mc.setup({ cw: 10, lh: 20, ascent: 15, dpr: 1, font: "Fira Code", fontSize: 16 }, 8, 4, [0, 0], "#000000");
    mc.ground = { under: { tag: "marks" } as unknown as CanvasImageSource, over: { tag: "light" } as unknown as CanvasImageSource };
    const actor: Cell = ["Ai", "#1d1d1d", "#56b4e9", 1 | SOLID | ACTOR]; // reversed: the side's colour behind
    log.length = 0;
    mc.stains.set("1,0", { coats: [{ soil: "blood", level: 8 }], look: { mat: "blood" } }); // soiled: drawn clean while acting
    mc.drawCell(1, 0, actor);
    expect(log).toEqual(["fill", "marks", "light", "fill", "glyph"]);
    expect([...(mc as unknown as { glyphs: Map<string, unknown> }).glyphs.keys()].some((k) => k.includes("stain"))).toBe(false);
    const other: Cell = ["Zo", "#e8743b", "#1d1d1d", 1 | SOLID]; // anyone else: no second fill
    log.length = 0;
    mc.drawCell(2, 0, other);
    expect(log).toEqual(["fill", "marks", "light", "glyph"]);
  });

  it("A callout over a figure: a TOP cell's background and glyph painted after the figures, the light and the paths", () => {
    const { log, ctx } = recorder();
    (globalThis as { document?: unknown }).document = { createElement: () => ({ getContext: () => ctx, width: 0, height: 0 }) };
    const canvas = { getContext: () => ctx, style: {}, width: 0, height: 0 } as unknown as HTMLCanvasElement;
    const mc = new MapCanvas(canvas);
    mc.setup({ cw: 10, lh: 20, ascent: 15, dpr: 1, font: "Fira Code", fontSize: 16 }, 8, 4, [0, 0], "#000000");
    const img = (tag: string) => ({ tag }) as unknown as HTMLCanvasElement;
    mc.ground = { under: img("marks"), over: img("light"), paths: img("paths"), figures: { image: img("figures"), cells: new Map() } };
    const callout: Cell = ["hi", "#ff6b6b", "#202020", 1 | TOP];
    log.length = 0;
    mc.drawCell(1, 0, callout);
    expect(log).toEqual(["fill", "marks", "figures", "light", "paths", "fill", "glyph"]);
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
    g.update([pool(5, 5, 7, 0), scorch(8, 8, 9, 0)], STYLE, 1000, 2); // fresh_from past them both
    expect(g.young(1000)).toBe(false);
    expect(g.glows(1100)).toEqual([]); // the scorch's glow doesn't light the fog either
  });

  it("Fresh: a fresh key the node never drew arrives animated, its glow lighting the fog", () => {
    const g = new Ground();
    g.update([pool(2, 2, 3, 0)], STYLE, 0);
    g.update([pool(2, 2, 3, 0), scorch(8, 8, 9, 1)], STYLE, 1000, 1); // fresh_from: the scorch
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

describe("marks drawn as characters", () => {
  const BIG = 64; // device pixels a cell: a character 8 x 16, a quadrant 4 x 8
  const at = (cell: number) => ({ w: cell, h: cell, ox: 0, oy: 0 });
  const rectAt = (cell: number): CellRect => (c, r) => [c * cell, r * cell, (c + 1) * cell, (r + 1) * cell];

  /** The under-image of `ground` (there at the first draw) at `cell` pixels a cell. */
  function drawn(ground: GroundMark[], cell = BIG): HTMLCanvasElement {
    const g = new Ground();
    g.update(ground, STYLE, 0);
    const under = make(COLS * cell, ROWS * cell);
    g.compose(under, make(COLS * cell, ROWS * cell), at(cell), [], rectAt(cell), 50_000, make);
    return under;
  }

  type Kind = "empty" | "block" | "full" | "braille" | "other";

  /** What character (`k`, `l`) of cell `col`, `row` is: nothing, a block (each quadrant one colour; full: all four
   * inked alike), braille (every inked pixel on one of its 2 x 4 dots), or something else. */
  function kind(c: HTMLCanvasElement, cell: number, col: number, row: number, k: number, l: number): Kind {
    const [cw, lh] = [cell / 8, cell / 4];
    const [x0, y0] = [col * cell + k * cw, row * cell + l * lh];
    const d = data(c, x0, y0, cw, lh);
    const px = (x: number, y: number) => Array.from(d.slice((y * cw + x) * 4, (y * cw + x) * 4 + 4)).join(",");
    let ink = 0;
    const quads = [0, 1, 2, 3].map((q) => {
      const seen = new Set<string>();
      for (let y = 0; y < lh / 2; y++)
        for (let x = 0; x < cw / 2; x++) {
          const v = px(((q % 2) * cw) / 2 + x, ((q >> 1) * lh) / 2 + y);
          seen.add(v);
          if (!v.endsWith(",0")) ink++;
        }
      return [...seen];
    });
    if (!ink) return "empty";
    if (quads.every((s) => s.length === 1)) return quads.every((s) => s[0] === quads[0][0]) ? "full" : "block";
    const r = Math.min(cw / 2, lh / 4) * 0.36 + 1;
    for (let y = 0; y < lh; y++)
      for (let x = 0; x < cw; x++) {
        if (px(x, y).endsWith(",0")) continue;
        const near = [0, 1, 2, 3, 4, 5, 6, 7].some((n) => Math.hypot(x + 0.5 - ((n % 2) + 0.5) * (cw / 2), y + 0.5 - ((n >> 1) + 0.5) * (lh / 4)) <= r);
        if (!near) return "other";
      }
    return "braille";
  }

  const kinds = (c: HTMLCanvasElement, cell: number, col: number, row: number) =>
    Array.from({ length: 32 }, (_, i) => kind(c, cell, col, row, i % 8, Math.floor(i / 8)));

  it("A pool in characters: each character of its cell is blocks or braille, at least one a full block", () => {
    const under = drawn([pool(3, 3)]);
    const ks = kinds(under, BIG, 3, 3);
    expect(ks).not.toContain("other");
    expect(ks).toContain("full");
  });

  it("A faint edge in braille: the cone's feather west of its first cells is braille, near the origin blocks", () => {
    const origin: [number, number] = [3, 5];
    const cone: [number, number][] = [];
    for (let dx = 1; dx <= 5; dx++) for (let dy = -dx; dy <= dx; dy++) if (origin[1] + dy >= 0) cone.push([origin[0] + dx, origin[1] + dy]);
    const under = drawn(cone.map(([c, r], i) => [c, r, "scorch", 1000 + i, 0, 0, origin[0], origin[1], 1]));
    // the feather: the origin's column, its characters three quarters across (a quarter cell west of the cone)
    const edge = [4, 5, 6].flatMap((row) => [0, 1, 2, 3].map((l) => kind(under, BIG, 3, row, 6, l)));
    expect(edge).toContain("braille");
    expect(edge.every((k) => k === "braille" || k === "empty")).toBe(true);
    expect(kinds(under, BIG, 4, 5).filter((k) => k === "full").length).toBeGreaterThan(16);
  });

  it("The same characters at every zoom: zoom 1 and zoom 2 put the same characters on, in the same places", () => {
    const on = (cell: number) => {
      const under = drawn(EVERY, cell);
      const out: boolean[] = [];
      for (const [c, r] of [[3, 3], [6, 6], [10, 11], [12, 4], [2, 10]])
        for (let l = 0; l < 4; l++) for (let k = 0; k < 8; k++) out.push(kind(under, cell, c, r, k, l) !== "empty");
      return out;
    };
    const [one, two] = [on(32), on(64)];
    expect(one.some(Boolean)).toBe(true);
    expect(one).toEqual(two);
  });

  it("A settled run is cached: drawn again it is the same image without reading a raster again", () => {
    let reads = 0;
    const counting: MakeCanvas = (w, h) => {
      const c = make(w, h);
      const ctx = c.getContext("2d")!;
      const read = ctx.getImageData.bind(ctx);
      ctx.getImageData = (...a: Parameters<typeof read>) => (reads++, read(...a));
      return c;
    };
    const g = new Ground();
    g.update(EVERY, STYLE, 0);
    const draw = (now: number) => {
      const under = make(COLS * CELL, ROWS * CELL);
      g.compose(under, make(COLS * CELL, ROWS * CELL), place, [], rect, now, counting);
      return data(under);
    };
    const first = draw(50_000);
    expect(reads).toBeGreaterThan(0);
    reads = 0;
    expect(same(draw(60_000), first)).toBe(true);
    expect(reads).toBe(0);
    const young = new Ground(); // a run arriving now is rastered on every frame
    young.update([], STYLE, 0);
    young.update([pool()], STYLE, 1000);
    for (const now of [1100, 1200]) {
      reads = 0;
      young.compose(make(COLS * CELL, ROWS * CELL), make(COLS * CELL, ROWS * CELL), place, [], rect, now, counting);
      expect(reads).toBeGreaterThan(0);
    }
  });

  it("A breath's stain settles before its sparks: past SETTLE, only the over-image is rastered", () => {
    let reads = 0;
    const counting: MakeCanvas = (w, h) => {
      const c = make(w, h);
      const ctx = c.getContext("2d")!;
      const read = ctx.getImageData.bind(ctx);
      ctx.getImageData = (...a: Parameters<typeof read>) => (reads++, read(...a));
      return c;
    };
    const g = new Ground();
    g.update([], STYLE, 0);
    g.update([scorch(6, 6), scorch(7, 6, 98)].map((m) => [...m.slice(0, 6), 5, 6, 1] as GroundMark), STYLE, 1000);
    const draw = (now: number) => g.compose(make(COLS * CELL, ROWS * CELL), make(COLS * CELL, ROWS * CELL), place, [], rect, now, counting);
    reads = 0;
    draw(1000 + 100); // spreading: the stain and the glow
    expect(reads).toBe(2);
    draw(1000 + SETTLE.soot[0] * 1000 + 1); // the stain settled (rastered once more, at full detail, then cached)
    reads = 0;
    draw(1000 + SETTLE.soot[0] * 1000 + 1 + YOUNG_FRAME_MS);
    expect(reads).toBe(1); // only the sparks and the glow
    expect(g.changed().length).toBeGreaterThan(0); // the cells to repaint: the young sparks' box
  });

  it("A fresh drop among settled marks: only the drop is rastered, at most every YOUNG_FRAME_MS, and a pan keeps the rest", () => {
    let reads = 0;
    const counting: MakeCanvas = (w, h) => {
      const c = make(w, h);
      const ctx = c.getContext("2d")!;
      const read = ctx.getImageData.bind(ctx);
      ctx.getImageData = (...a: Parameters<typeof read>) => (reads++, read(...a));
      return c;
    };
    const old: GroundMark[] = [pool(5, 5, 1, 0), pool(7, 6, 2, 0), pool(9, 5, 3, 0), pool(6, 8, 4, 0)];
    const drop: GroundMark = [6, 6, "drip", 77, 1, 0, -1, -1, 1];
    const g = new Ground();
    g.update(old, STYLE, 0);
    const draw = (now: number) => g.compose(make(COLS * CELL, ROWS * CELL), make(COLS * CELL, ROWS * CELL), place, [], rect, now, counting);
    draw(1000);
    g.update([...old, drop], STYLE, 2000); // the drop lands in the middle of the settled pools
    reads = 0;
    draw(2000);
    const youngReads = reads; // the drop's own cluster: its under-image (and its over-image, if it has one)
    expect(youngReads).toBeGreaterThan(0);
    expect(youngReads).toBeLessThanOrEqual(2);
    reads = 0;
    draw(2000 + YOUNG_FRAME_MS / 2); // within a step: nothing rastered
    expect(reads).toBe(0);
    draw(2000 + YOUNG_FRAME_MS);
    expect(reads).toBe(youngReads);
    const panned = (m: GroundMark): GroundMark => [m[0] + 1, ...m.slice(1)] as GroundMark;
    const later = 2000 + YOUNG_S * 1000 + 1; // everything settled, then the window pans one cell
    draw(later);
    g.update([...old, drop].map(panned), STYLE, later);
    reads = 0;
    draw(later + 1);
    expect(reads).toBe(0);
  });
});

// ------------------------------------------------------------------------------------------- marks on liquids

describe("marks meet liquids (liquid-surfaces)", () => {
  type Wet = { water?: [number, number][]; lava?: [number, number][] };
  const lake = (c0: number, r0: number, c1: number, r1: number): [number, number][] => {
    const out: [number, number][] = [];
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) out.push([c, r]);
    return out;
  };
  const cellBox = (c: number, r: number): [number, number, number, number] => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];

  /** A Ground over the `liquid` cells whose `list` arrives at `born`, or is there at the first draw (born undefined). */
  function arrived(list: GroundMark[], liquid: Wet, born?: number): Ground {
    const g = new Ground();
    g.setLiquid(liquid);
    if (born !== undefined) g.update([], STYLE, 0);
    g.update(list, STYLE, born ?? 0);
    return g;
  }
  function at(g: Ground, now: number) {
    return images([], now, { g });
  }
  const steps = (g: Ground, from: number, to: number, step = 80) => {
    let last = at(g, from);
    for (let t = from + step; t <= to; t += step) last = at(g, t);
    return last;
  };
  const red = (ink: string) => parseInt(ink.slice(1, 3), 16) > parseInt(ink.slice(3, 5), 16) && parseInt(ink.slice(1, 3), 16) > parseInt(ink.slice(5, 7), 16);

  it("Not on the river: a pool spilling over a water cell leaves it clear once it has arrived", () => {
    const dry = images([pool(5, 3)], 50_000);
    expect(inked(dry.under, cellBox(6, 3))).toBeGreaterThan(0); // it does spill there
    const g = arrived([pool(5, 3)], { water: [[6, 3]] }); // there at the first draw: no treatment
    const { under } = at(g, 50_000);
    expect(inked(under, cellBox(6, 3))).toBe(0);
    expect(inked(under, cellBox(5, 3))).toBeGreaterThan(0);
    const fresh = arrived([pool(5, 3)], { water: [[6, 3]] }, 1000);
    expect(inked(steps(fresh, 1000, 9000, 200).under, cellBox(6, 3))).toBe(0); // the cloud gone, nothing settled
  });

  it("No sparks on the lava: a burst next to a lava cell leaves its over-image clear there", () => {
    const burst: GroundMark = [4, 7, "scorch", 21, 0, 0, 4, 7, 1];
    const wide: GroundMark[] = [burst, [5, 7, "scorch", 22, 0, 0, 4, 7, 1]];
    const dry = arrived(wide, {}, 1000);
    expect(inked(at(dry, 1150).over, cellBox(5, 7))).toBeGreaterThan(0); // an area's glow lights its cells
    expect(inked(at(arrived(wide, { lava: [[5, 7]] }, 1000), 1150).over, cellBox(5, 7))).toBe(0); // cut on the lava
    const g = arrived([burst], { lava: [[5, 7]] }, 1000);
    const { over, lit } = at(g, 1400);
    expect(lit).toBe(true);
    expect(inked(over, cellBox(5, 7))).toBe(0);
    expect(inked(over, cellBox(4, 7))).toBeGreaterThan(0);
  });

  it("Shown later, still clean: a pool on water at the first draw: no mark, no treatment", () => {
    const g = arrived([pool(5, 3)], { water: lake(3, 1, 7, 5) });
    const { under } = at(g, 5000);
    expect(inked(under, cellBox(5, 3))).toBe(0);
    expect(g.treatments).toHaveLength(0);
  });

  it("Blood in the river: red characters, then braille spreading wider, then nothing", () => {
    const g = arrived([pool(5, 3, 1234)], { water: lake(2, 0, 8, 6) }, 1000);
    expect(g.treatments.map((t) => [t.fx, t.kind])).toEqual([["cloud", "water"]]);
    let m = at(g, 1500);
    expect(inked(m.under, cellBox(5, 3))).toBeGreaterThan(0);
    const early = g.treatments[0].marks;
    expect(early.length).toBeGreaterThan(0);
    expect(early.every((c) => red(c.ink))).toBe(true);
    const spread = (cs: typeof early) => Math.max(...cs.map((c) => c.col)) - Math.min(...cs.map((c) => c.col));
    m = at(g, 3500);
    const later = g.treatments[0].marks;
    expect(later.every((c) => c.dots !== undefined)).toBe(true); // braille
    expect(spread(later)).toBeGreaterThan(spread(early)); // it covers more of the water
    at(g, 8100);
    expect(g.treatments).toHaveLength(0);
    expect(inked(at(g, 8200).under, cellBox(5, 3))).toBe(0);
  });

  it("Oil in the river: a pool with blood #1a4fd0 clouds blue, from its first characters to its braille", () => {
    const g = arrived([[...pool(5, 3, 1234), "#1a4fd0"]], { water: lake(2, 0, 8, 6) }, 1000);
    const blue = (ink: string) => parseInt(ink.slice(5, 7), 16) > parseInt(ink.slice(1, 3), 16) && parseInt(ink.slice(5, 7), 16) > parseInt(ink.slice(3, 5), 16);
    for (const t of [1500, 3500, 4500]) {
      at(g, t);
      const { marks } = g.treatments[0];
      expect(marks.length).toBeGreaterThan(0);
      expect(marks.every((c) => blue(c.ink))).toBe(true);
    }
  });

  it("A spray from the bank: the drops on the floor stay a mark, those on the water become a cloud that stays on it", () => {
    const spray: GroundMark = [4, 3, "spray", 77, 1, 0, -1, -1, 1];
    const water = lake(5, 1, 8, 5);
    const g = arrived([spray], { water }, 1000);
    const [cloud] = g.treatments;
    expect(cloud.fx).toBe("cloud");
    const box = cloud.box;
    const wet = new Set(water.map((c) => c.join(",")));
    for (let t = 1500; t < 8000; t += 700) {
      at(g, t);
      for (const c of g.treatments[0]?.marks ?? []) {
        const cell = [box[0] + Math.floor(c.col / 8), box[1] + Math.floor(c.row / 4)];
        expect(wet.has(cell.join(","))).toBe(true);
      }
    }
    expect(inked(at(g, 50_000).under, cellBox(4, 3))).toBeGreaterThan(0); // the floor's part stays
  });

  it("Fire over the water: the floor keeps the scorch, the water gets steam that is gone in two seconds, and no soot", () => {
    const origin: [number, number] = [4, 3];
    const fire: GroundMark[] = [
      [4, 3, "scorch", 1, 0, 0, ...origin, 1],
      [5, 3, "scorch", 2, 0, 0, ...origin, 1],
      [6, 3, "scorch", 3, 0, 0, ...origin, 1],
      [7, 3, "scorch", 4, 0, 0, ...origin, 1],
    ];
    const g = arrived(fire, { water: lake(6, 1, 8, 5) }, 1000);
    expect(g.treatments.map((t) => [t.fx, t.kind])).toEqual([["steam", "water"]]);
    at(g, 1600);
    const steam = g.treatments[0].marks;
    expect(steam.length).toBeGreaterThan(0);
    expect(steam.every((c) => parseInt(c.ink.slice(5, 7), 16) > 200)).toBe(true); // pale, not soot
    const end = at(g, 3100); // two seconds later
    expect(g.treatments).toHaveLength(0);
    expect(inked(end.under, cellBox(6, 3))).toBe(0); // no soot on the water
    expect(inked(end.under, cellBox(4, 3))).toBeGreaterThan(0); // the floor keeps it
    expect(g.young(30_000)).toBe(false); // and it settles
  });

  it("Blood on the lava: white-hot at first, dark by a second, gone after 1.6 s, with steam", () => {
    const drip: GroundMark = [6, 3, "drip", 5, 1, 0, -1, -1, 1];
    const g = arrived([drip], { lava: lake(4, 1, 8, 5) }, 1000);
    expect(g.treatments.map((t) => t.fx).sort()).toEqual(["sizzle", "steam"]);
    const sizzle = () => g.treatments.find((t) => t.fx === "sizzle")!;
    at(g, 1040);
    const hot = sizzle().marks;
    expect(hot.length).toBeGreaterThan(0);
    expect(hot.every((c) => parseInt(c.ink.slice(1, 3), 16) > 200)).toBe(true); // near #ffd27a
    at(g, 2000);
    const dark = sizzle().marks;
    expect(dark.length).toBeGreaterThan(0);
    expect(dark.every((c) => parseInt(c.ink.slice(1, 3), 16) < 80)).toBe(true);
    const steamAt = g.treatments.find((t) => t.fx === "steam");
    expect(steamAt).toBeDefined();
    at(g, 2650);
    expect(g.treatments.find((t) => t.fx === "sizzle")).toBeUndefined();
  });

  it("A bottle on the lava: a scorch without an origin: no treatment and no soot there", () => {
    const bottle: GroundMark = [6, 3, "scorch", 8, 0, 0, -1, -1, 1];
    const g = arrived([bottle], { lava: lake(5, 2, 7, 4) }, 1000);
    expect(g.treatments).toHaveLength(0);
    expect(inked(at(g, 1500).under, cellBox(6, 3))).toBe(0);
  });

  it("Not fresh, not dissolved: a pool added on a water cell with fresh 0 gets no treatment", () => {
    const g = new Ground();
    g.setLiquid({ water: lake(3, 1, 7, 5) });
    g.update([], STYLE, 0);
    g.update([pool(5, 3, 4242, 0)], STYLE, 1000, 1); // fresh_from past it
    expect(g.treatments).toHaveLength(0);
    expect(inked(at(g, 1500).under, cellBox(5, 3))).toBe(0);
  });

  it("The reads are spread: at most four treatments are read back a step", () => {
    const list: GroundMark[] = [...Array(8).keys()].map((i) => pool(3 + (i % 4), 2 + (i >> 2), 1000 + i));
    const g = arrived(list, { water: lake(0, 0, 15, 13) }, 1000);
    at(g, 1000);
    expect(g.treatments.filter((t) => t.marks.length > 0).length).toBeLessThanOrEqual(4);
    at(g, 1080);
    expect(g.treatments.filter((t) => t.marks.length > 0).length).toBeGreaterThan(4);
  });
});

// ------------------------------------------------------------------------------------------------ gore effects

describe("gore effects (gore-effects)", () => {
  const scene = (on = true, more: { raised?: [number, number][]; flames?: [number, number][]; cold?: [number, number][]; water?: [number, number][] } = {}) =>
    GO.sceneOf(on, more.raised ?? [], more.flames ?? [], more.cold ?? [], more.water ?? []);
  const mark = (col: number, row: number, kind: string, seed: number, dir: [number, number] = [0, 0], gore: GO.GoreFields = {}, fresh = 0): GroundMark =>
    [col, row, kind, seed, dir[0], dir[1], -1, -1, fresh, "", gore];
  /** The under-image of `ground` with the gore scene `s`, settled (drawn long after it landed). */
  function goreImage(ground: GroundMark[], s: GO.GoreScene, raised: [number, number][] = []) {
    const g = new Ground();
    g.setGore(s);
    g.update(ground, STYLE, 0);
    const under = make(COLS * CELL, ROWS * CELL);
    const over = make(COLS * CELL, ROWS * CELL);
    g.compose(under, over, place, raised, rect, 100_000, make);
    return { under, g };
  }
  // a pixel's colour, read back from the premultiplied canvas, is noise below SEEN alpha: a bone chip's edge at
  // alpha 6 reads (212, 170, 170), red by rounding alone
  const SEEN = 32;
  const reddish = (c: HTMLCanvasElement) => {
    const d = data(c);
    let n = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] >= SEEN && d[i] > d[i + 1] + 40 && d[i] > d[i + 2] + 40) n++;
    return n;
  };

  it("Off draws today: a slash spray is today's cone and the lumps draw nothing", () => {
    const slash = mark(6, 6, "spray", 13, [1, 0], { cut: "slash", over: 0.3 });
    const plain = mark(6, 6, "spray", 13, [1, 0]);
    expect(same(data(goreImage([slash], scene(false)).under), data(goreImage([plain], scene(false)).under))).toBe(true);
    expect(same(data(goreImage([plain], scene(false)).under), data(images([plain.slice(0, 9) as GroundMark], 100_000).under))).toBe(true);
    expect(inked(goreImage([mark(6, 6, "lumps", 5, [1, 0], { over: 0.6 })], scene(false)).under)).toBe(0);
    expect(GS.shapes([mark(6, 6, "lumps", 5, [1, 0], { over: 0.6 })], STYLE)).toHaveLength(0);
  });

  it("At the threshold: over 0.25 and u = 0 throw 3 lumps; far past zero: over 1.2 and u = -1 throw 7", () => {
    expect(GO.lumpCount(0.25, 0)).toBe(3);
    expect(GO.lumpCount(1.2, -1)).toBe(7);
    for (const seed of [1, 2, 3, 99]) {
      const plan = GO.lumpPlan(rng(seed), [5.5, 5.5], [1, 0], 0.6);
      expect(plan.lumps).toHaveLength(GO.lumpCount(0.6, plan.u));
      for (const l of plan.lumps) {
        const d = Math.hypot(l.x - 5.5, l.y - 5.5);
        expect(d).toBeGreaterThanOrEqual(GO.LUMP_NEAR - 1e-9);
        expect(d).toBeLessThanOrEqual(GO.LUMP_FAR + 1e-9);
        expect(l.x).toBeGreaterThan(5.5); // thrown away from the blow, along dir
      }
    }
    expect(new Set(Array.from({ length: 40 }, (_, s) => GO.lumpPlan(rng(s), [0, 0], [1, 0], 0.6).lumps.map((l) => l.style)).flat())).toEqual(new Set(["clot", "splat"]));
  });

  it("The same every time: the same lumps mark is drawn alike twice, and the lumps draw something", () => {
    const lumps = mark(6, 6, "lumps", 77, [1, 0], { over: 0.8 });
    const a = goreImage([lumps], scene());
    const b = goreImage([lumps], scene());
    expect(inked(a.under)).toBeGreaterThan(0);
    expect(same(data(a.under), data(b.under))).toBe(true);
  });

  it("A slash: the settled cast-off lies within 1.1 cells of the target, in two curved runs", () => {
    for (const seed of [3, 4, 5, 6]) {
      const plan = GO.castoffPlan(rng(seed), [5.5, 5.5], [1, 0]);
      expect(plan.swooshes).toHaveLength(2);
      for (const run of plan.swooshes) {
        for (const d of run) expect(Math.hypot(d.x - 5.5, d.y - 5.5)).toBeLessThanOrEqual(1.1);
        expect(Math.abs(run[run.length - 1].h - run[0].h)).toBeGreaterThan(0.3); // it bends
      }
      for (const [x, y] of plan.splats) expect(Math.hypot(x - 5.5, y - 5.5)).toBeLessThanOrEqual(1.1);
    }
    // on the wire the spray lies behind the target: the target is the cell before it
    expect(GO.targetOf([6.5, 5.5], [1, 0], new Set())).toEqual([5.5, 5.5]);
    expect(GO.targetOf([6.5, 5.5], [1, 0], new Set(["7,5"]))).toEqual([6.5, 5.5]);
  });

  it("A stab: every settled drop lies 0.3 to 0.8 cells ahead of the target, in a band of 0.4 cell", () => {
    for (const seed of [3, 4, 5, 6]) {
      const plan = GO.stabPlan(rng(seed), [5.5, 5.5], [1, 0]);
      expect(plan.spurts).toHaveLength(3);
      expect(plan.spurts.map((s) => s[0].t)).toEqual([0, GO.SPURT_GAP_S, 2 * GO.SPURT_GAP_S]);
      const ys = plan.spurts.flat().map((d) => d.y);
      for (const d of plan.spurts.flat()) {
        expect(d.x - 5.5).toBeGreaterThanOrEqual(0.3);
        expect(d.x - 5.5).toBeLessThanOrEqual(0.8);
      }
      expect(Math.max(...ys) - Math.min(...ys)).toBeLessThanOrEqual(0.4);
    }
  });

  it("A heavy blow: a blow of a quarter of max HP draws today's cast-off; a harder one more, longer, fatter", () => {
    expect(GO.heavyScale(undefined)).toBe(1);
    expect(GO.heavyScale(0.25)).toBe(1);
    expect(GO.heavyScale(GO.HEAVY_FULL)).toBe(GO.HEAVY_MAX);
    expect(GO.heavyScale(4)).toBe(GO.HEAVY_MAX);
    for (const seed of [3, 4, 5, 6]) {
      expect(GO.castoffPlan(rng(seed), [5.5, 5.5], [1, 0], 1)).toEqual(GO.castoffPlan(rng(seed), [5.5, 5.5], [1, 0]));
      const light = GO.castoffPlan(rng(seed), [5.5, 5.5], [1, 0]);
      const heavy = GO.castoffPlan(rng(seed), [5.5, 5.5], [1, 0], GO.HEAVY_MAX);
      expect(heavy.swooshes).toHaveLength(6);
      expect(heavy.splats.length).toBeGreaterThanOrEqual(light.splats.length + 6);
      const count = (p: typeof light) => p.swooshes.flat().length;
      const far = (p: typeof light) => Math.max(...p.swooshes.flat().map((d) => Math.hypot(d.x - 5.5, d.y - 5.5)));
      const size = (p: typeof light) => Math.max(...p.swooshes.flat().map((d) => d.r));
      expect(count(heavy)).toBeGreaterThan(2 * count(light));
      expect(far(heavy)).toBeGreaterThan(far(light));
      expect(size(heavy)).toBeGreaterThan(size(light));
      const stab = GO.stabPlan(rng(seed), [5.5, 5.5], [1, 0], GO.HEAVY_MAX);
      expect(GO.stabPlan(rng(seed), [5.5, 5.5], [1, 0], 1)).toEqual(GO.stabPlan(rng(seed), [5.5, 5.5], [1, 0]));
      expect(stab.spurts.flat().length).toBeGreaterThan(GO.stabPlan(rng(seed), [5.5, 5.5], [1, 0]).spurts.flat().length);
    }
  });

  it("Lumps show beside the pool: a kill's lumps add at least half again the pool's ink, drawn as characters", () => {
    for (const seed of [11, 12, 13, 14]) {
      const pool = mark(6, 6, "pool", seed);
      const alone = inked(goreImage([pool], scene()).under);
      const both = inked(goreImage([pool, mark(6, 6, "lumps", seed + 100, [-1, -1], { over: 0.59 })], scene()).under);
      expect(both).toBeGreaterThanOrEqual(1.5 * alone);
    }
  });

  it("A cut shows: a light slash, and a stab, ink at least as much as a plain spray once drawn as characters", () => {
    for (const seed of [51, 52, 53, 54]) {
      const plain = inked(goreImage([mark(6, 6, "spray", seed, [1, 0])], scene()).under);
      for (const cut of ["slash", "stab"]) {
        const drawn = inked(goreImage([mark(6, 6, "spray", seed, [1, 0], { cut, share: 0.25 })], scene()).under);
        expect(drawn).toBeGreaterThanOrEqual(plain);
      }
    }
  });

  it("A heavy blow drawn: a slash for its whole max HP, and one past the death line, ink more than a light one", () => {
    const at = (gore: GO.GoreFields) => inked(goreImage([mark(6, 6, "spray", 51, [1, 0], { cut: "slash", ...gore })], scene()).under);
    const light = at({ share: 0.25 });
    const heavy = at({ share: 1.5 });
    const overkill = at({ share: 1.5, over: 0.8 });
    expect(heavy).toBeGreaterThan(2 * light);
    expect(overkill).toBeGreaterThan(heavy);
  });

  it("Blood against the wall: drops stop along the raised cell's edge with gore on, none near it with gore off", () => {
    const raised = new Set(["7,5"]);
    const edge = 7; // the shared edge's x
    const c: [number, number] = [6.5, 5.5]; // the spray on the target's own cell, pointing at the raised cell
    const on = GS.sprayDrops(rng(21), c, [1, 0], 1, raised).at(1);
    const off = GS.sprayDrops(rng(21), c, [1, 0]).at(1);
    expect(on.filter(([x]) => edge - x < 0.05 && x < edge).length).toBeGreaterThan(3);
    // off: the drops that reach the raised cell are cut away with it, none is left lying along its edge
    expect(off.filter(([x]) => x < edge && edge - x < 0.05)).toHaveLength(0);
    expect(off.some(([x]) => x >= edge)).toBe(true); // they flew into it
    expect(on.filter(([, y]) => y >= 5 && y < 6).every(([x]) => x < edge)).toBe(true); // none in the raised cell
  });

  it("A charred body: the cell draws the char and not the pool", () => {
    const pool = mark(5, 5, "pool", 41);
    const char = mark(5, 5, "charred", 42);
    const made = GS.shapes([pool, char], STYLE, scene());
    expect(made.map((s) => s.keys[0].split(":")[0])).toEqual(["charred"]);
    expect(GS.shapes([pool, char], STYLE, scene(false)).map((s) => s.keys[0].split(":")[0])).toEqual(["pool"]);
  });

  it("A smudge on a clean floor draws nothing; over a pool it pushes it out", () => {
    expect(GS.shapes([mark(5, 5, "smudge", 9, [1, 0])], STYLE, scene())).toHaveLength(0);
    const over = GS.shapes([mark(5, 5, "pool", 41), mark(5, 5, "smudge", 9, [1, 0])], STYLE, scene());
    expect(over.map((s) => s.keys[0].split(":")[0])).toEqual(["pool", "smudge"]);
  });

  it("By the fire: a spray one cell from a burning tile is fully dried and blackened 1.4 s after it lands", () => {
    const ink = GS.goreInks(STYLE, undefined, "", GO.envOf(scene(true, { flames: [[3, 3]] }), 4, 4));
    expect(ink.rate).toBe(GO.HEAT_RATE);
    expect(ink.blood(1.4)).toBe(`rgb(${GO.CHAR.join(",")})`);
  });

  it("On the ice: a spray on a cold cell is still within a tenth of its fresh colour 7.5 s after it lands", () => {
    const env = GO.envOf(scene(true, { cold: [[4, 4]] }), 4, 4);
    expect(env).toBe("cold");
    const ink = GS.goreInks(STYLE, undefined, "", env);
    const [fresh, now] = [ink.blood(0), ink.blood(7.5)].map((s) => s.match(/\d+/g)!.map(Number));
    const dried = [78, 8, 12];
    expect(Math.abs(now[0] - fresh[0])).toBeLessThanOrEqual(0.1 * Math.abs(fresh[0] - dried[0]));
    expect(GO.envOf(scene(false, { cold: [[4, 4]] }), 4, 4)).toBe(""); // off: as today
  });

  it("A body by the water: a pool beside water feeds clouds into it, after 10 s and still after 30 s", () => {
    const g = new Ground();
    g.setGore(scene(true, { water: [[6, 2]] }));
    g.update([mark(5, 2, "pool", 41)], STYLE, 0);
    expect(g.poolSources).toHaveLength(1);
    const s = g.poolSources[0];
    for (const t of [10_000, 30_000]) {
      const clouds = GO.cloudsAt(s, t);
      expect(clouds.length).toBeGreaterThan(0);
      expect(clouds.length).toBeLessThanOrEqual(GO.CLOUDS_MAX);
    }
    const under = make(COLS * CELL, ROWS * CELL);
    g.compose(under, make(COLS * CELL, ROWS * CELL), place, [], rect, 10_000, make);
    expect(g.clouds.some(([, marks]) => marks.length > 0)).toBe(true);
    expect(g.young(10_000)).toBe(true); // the map keeps moving while it feeds
  });

  it("Two cells away: a pool on 3,4 with the nearest water on 6,4 feeds none; off: none either", () => {
    const g = new Ground();
    g.setGore(scene(true, { water: [[6, 4]] }));
    g.update([mark(3, 4, "pool", 41)], STYLE, 0);
    expect(g.poolSources).toHaveLength(0);
    const off = new Ground();
    off.setGore(scene(false, { water: [[6, 2]] }));
    off.update([mark(5, 2, "pool", 41)], STYLE, 0);
    expect(off.poolSources).toHaveLength(0);
  });

  it("A skeleton's death: a bone pool is a heap of chips in no blood colour; off, today's red pool", () => {
    const bone = mark(5, 5, "pool", 41, [0, 0], { gore: "bone" });
    const on = goreImage([bone], scene()).under;
    expect(inked(on)).toBeGreaterThan(0);
    expect(reddish(on)).toBe(0);
    const off = goreImage([bone], scene(false)).under;
    expect(reddish(off)).toBeGreaterThan(0);
    expect(same(data(off), data(goreImage([mark(5, 5, "pool", 41)], scene(false)).under))).toBe(true);
  });

  it("Ichor is green, oil takes the sheet's colour, ash is grey", () => {
    const green = GS.goreInks(STYLE, undefined, "ichor", "").blood(0);
    expect(green).toBe("rgb(79,138,34)");
    const oil = GS.goreInks(STYLE, "#1a4fd0", "oil", "").blood(0).match(/\d+/g)!.map(Number);
    expect(oil[2]).toBeGreaterThan(oil[0]); // the sheet's blue
    const ash = GS.goreInks(STYLE, undefined, "ash", "").blood(0);
    expect(ash).toBe("rgb(96,92,88)");
  });

  it("Every gore kind draws something with the flag on (fresh and settled), and nothing with it off", () => {
    const list: GroundMark[] = [
      mark(2, 2, "smear", 1, [1, 0]),
      mark(4, 2, "track", 2, [1, 0], { left: 3 }),
      mark(6, 2, "pool", 3),
      mark(6, 2, "splash", 4, [1, 0]),
      mark(8, 2, "splat", 5),
      mark(10, 2, "debris", 6, [0, 0], { tone: "#3c6e48" }),
      mark(2, 6, "pool", 7),
      mark(2, 6, "charred", 8),
      mark(6, 6, "lumps", 9, [-1, 0], { over: 0.5, gore: "oil" }),
      mark(10, 6, "spray", 10, [1, 0], { cut: "stab" }),
      mark(12, 10, "spray", 11, [0, 1], { cut: "slash" }),
    ];
    for (const m of list) expect(inked(goreImage([m], scene()).under)).toBeGreaterThan(0);
    for (const m of list.filter((x) => GO.GORE_KINDS.has(x[2]))) expect(inked(goreImage([m], scene(false)).under)).toBe(0);
    const fresh = list.map((m) => [...m.slice(0, 8), 1, ...m.slice(9)] as GroundMark);
    const g = new Ground();
    g.setGore(scene());
    g.update([], STYLE, 0);
    g.update(fresh, STYLE, 1000);
    for (const t of [1050, 1200, 1500]) expect(inked(images([], t, { g }).under)).toBeGreaterThan(0);
  });
});

describe("raised overkill caps (overkill-unbound)", () => {
  const SEEDS = [1, 7, 42, 1234, 987654];
  const scene = (overkill: boolean, on = true) => GO.sceneOf(on, [[9, 5]], [], [], [], overkill);
  const mark = (kind: string, seed: number, gore: GO.GoreFields, dir: [number, number] = [1, 0]): GroundMark => [6, 6, kind, seed, dir[0], dir[1], -1, -1, 0, "", gore];
  type Dot = [number, number, number, number, number, string];
  /** Everything the shape of `m` draws under `s`, `age` s in: each disc and oval, its colour; and its box's reach. */
  function drawn(m: GroundMark, s: GO.GoreScene, age = 100): { dots: Dot[]; reach: number } {
    const dots: Dot[] = [];
    const g = {
      fillStyle: "",
      globalAlpha: 1,
      beginPath() {},
      fill() {},
      arc(x: number, y: number, r: number) {
        dots.push([x, y, r, r, 0, g.fillStyle]);
      },
      ellipse(x: number, y: number, rx: number, ry: number, rot: number) {
        dots.push([x, y, rx, ry, rot, g.fillStyle]);
      },
      fillRect(x: number, y: number, w: number, h: number) {
        dots.push([x + w / 2, y + h / 2, w / 2, h / 2, 0, g.fillStyle]);
      },
    };
    const made = GS.shapes([m], STYLE, s);
    for (const shape of made) shape.under(g as unknown as CanvasRenderingContext2D, age);
    return { dots, reach: made[0]?.reach ?? GS.REACH };
  }

  it("Under the caps nothing changes: sprays of over 0.64 and share 1.5, lumps of over 1, alike drop for drop", () => {
    const at = { over: 0.64, share: 1.5 };
    const under = [at, { over: 0.3, share: 0.8 }, { ...at, cut: "slash" }, { ...at, cut: "stab" }];
    for (const seed of SEEDS) {
      const marks = [...under.map((f) => mark("spray", seed, f)), ...[0.25, 0.6, 1].map((over) => mark("lumps", seed, { over })), mark("pool", seed, {})];
      for (const m of marks)
        for (const age of [0.1, 100]) {
          const [on, off] = [drawn(m, scene(true), age), drawn(m, scene(false), age)];
          expect(off.dots.length).toBeGreaterThan(0);
          expect(on).toEqual(off);
        }
    }
  });

  it("Each factor passes its own cap: a spray past it by `over` alone or by `share` alone grows", () => {
    for (const f of [{ over: 1.2, share: 0.5 }, { share: 2.5 }]) {
      const [on, off] = [drawn(mark("spray", 7, f), scene(true)), drawn(mark("spray", 7, f), scene(false))];
      expect(on.dots.length).toBeGreaterThan(off.dots.length);
    }
  });

  it("Past the caps it grows: over 1.6 and share 2.75 draw 390 drops for 135, lumps of over 5 at least 33 for 10", () => {
    const f = { over: 1.6, share: 2.75 };
    const MAIN = 6; // the main splash's discs, drawn with the cone's drops
    for (const seed of SEEDS) {
      expect(drawn(mark("spray", seed, f), scene(true)).dots).toHaveLength(MAIN + 390);
      expect(drawn(mark("spray", seed, f), scene(false)).dots).toHaveLength(MAIN + 135);
      const plan = (caps: GO.Caps) => GO.lumpPlan(rng(seed), [6.5, 6.5], [1, 0], 5, caps).lumps;
      expect(plan(GO.RAISED).length).toBeGreaterThanOrEqual(33);
      expect(plan(GO.CAPS).length).toBeLessThanOrEqual(10);
      const far = (ls: GO.Lump[]) => Math.max(...ls.map((l) => Math.hypot(l.x - 6.5, l.y - 6.5)));
      expect(far(plan(GO.RAISED))).toBeGreaterThan(GO.LUMP_FAR);
      expect(drawn(mark("lumps", seed, { over: 5 }), scene(true)).dots.length).toBeGreaterThan(2 * drawn(mark("lumps", seed, { over: 5 }), scene(false)).dots.length);
    }
  });

  it("The caps hold: over 50 and share 4 draw what over 1.6 and share 2.75 do; lumps of over 50 are at most 36", () => {
    for (const seed of SEEDS) {
      expect(drawn(mark("spray", seed, { over: 50, share: 4 }), scene(true))).toEqual(drawn(mark("spray", seed, { over: 1.6, share: 2.75 }), scene(true)));
      expect(GO.lumpPlan(rng(seed), [6.5, 6.5], [1, 0], 50, GO.RAISED).lumps.length).toBeLessThanOrEqual(36);
    }
    expect(GO.lumpCount(50, 1, GO.RAISED)).toBe(36);
  });

  it("Nothing cut at the box: every drop and lump of a mark at or under its raised caps lies inside it", () => {
    for (const dir of [[1, 0], [1, 1], [0, 0]] as [number, number][])
      for (const over of [1, 1.2, 1.4, 1.6, 2, 3, 5])
        for (const seed of SEEDS)
          for (const m of [mark("spray", seed, { over, share: 2.75 }, dir), mark("spray", seed, { over, share: 2.75, cut: "slash" }, dir), mark("lumps", seed, { over }, dir)]) {
            const { dots, reach } = drawn(m, scene(true));
            let past = 0; // how far the worst one sticks out
            for (const [x, y, rx, ry, rot] of dots) {
              const [hw, hh] = [Math.hypot(rx * Math.cos(rot), ry * Math.sin(rot)), Math.hypot(rx * Math.sin(rot), ry * Math.cos(rot))];
              past = Math.max(past, 6 - reach - (x - hw), 6 - reach - (y - hh), x + hw - 7 - reach, y + hh - 7 - reach);
            }
            expect(past).toBe(0);
          }
    // the farthest a drop can fly, whatever the seed: its way out and its streak, from the struck one's centre
    for (let big = GO.CONE_FLAT; big <= 15; big += 0.01) {
      const far = 2.1 * GO.coneReach(big);
      expect(far + (0.11 * (1 - 2.1 / 2.4) + 0.02) * (1 + 0.8 * far) - 0.62).toBeLessThanOrEqual(GS.sprayReach(big) + 0.5);
    }
  });

  it("Gore off: the overkill flag alone draws nothing more", () => {
    const list = [mark("spray", 7, { over: 1.6, share: 2.75 }), mark("lumps", 8, { over: 5 })];
    for (const m of list) expect(drawn(m, scene(true, false))).toEqual(drawn(m, scene(false, false)));
    expect(GO.capsOf(scene(true, false))).toBe(GO.CAPS);
  });

  it("Toggled: a map already drawn, sent again with only the flag changed, draws its marks past the caps anew", () => {
    const list = [mark("spray", 7, { over: 1.6, share: 2.75 }), mark("lumps", 8, { over: 5 })];
    const g = new Ground();
    const draw = (overkill: boolean) => {
      g.setGore(scene(overkill));
      g.update(list, STYLE, 0);
      const under = make(COLS * CELL, ROWS * CELL);
      g.compose(under, make(COLS * CELL, ROWS * CELL), place, [], rect, 100_000, make);
      return inked(under);
    };
    const off = draw(false);
    const on = draw(true);
    expect(g.dirty()).toBeNull(); // the whole map again
    expect(on).toBeGreaterThan(off);
    expect(draw(false)).toBe(off);
  });
});

describe("soiled labels (gore-effects, fighter-soil)", () => {
  it("a look's coat: none below 0.05, more the higher its share, full at 0.5", () => {
    expect(coatLevel(0.04)).toBe(0);
    expect(coatLevel(undefined)).toBe(0);
    expect(coatLevel(0.05)).toBeGreaterThan(0);
    expect(coatLevel(0.45)).toBeGreaterThan(coatLevel(0.1));
    expect(coatLevel(0.5)).toBe(STEPS);
    expect(coatLevel(0.9)).toBe(STEPS);
  });

  it("the dead keep their soil; a living one lying down keeps theirs; the clean are left alone", () => {
    const stains = labelStains(
      [[2, 3, "aida", { blood: 0.45 }], [8, 1, "bo", {}], [6, 6, "cy", { burnt: 0.3 }]],
      [[10, 4, "dead", 1, { blood: 0.6 }], [6, 6, "cy", -1, { burnt: 0.3 }], [1, 1, "clean", 1, {}]],
    );
    expect(stains.get("10,4")?.coats).toEqual([{ soil: "blood", level: STEPS }]);
    expect(stains.get("2,3")?.coats).toEqual([{ soil: "blood", level: coatLevel(0.45) }]);
    expect(stains.get("6,6")?.coats).toEqual([{ soil: "burnt", level: coatLevel(0.3) }]); // knocked down, not dead
    expect(stains.has("8,1")).toBe(false);
    expect(stains.has("1,1")).toBe(false);
  });

  it("The stain lies only over the label's glyphs, the same every time", () => {
    const draw = (level: number) => {
      const c = make(40, 24);
      const g = c.getContext("2d")!;
      g.fillStyle = "#e9bf5a";
      g.fillRect(0, 0, 20, 24); // the glyphs' stand-in: the left half
      stainGlyph(g, 40, 24, "AG", bloodStain(level));
      return data(c);
    };
    const d = draw(coatLevel(0.4));
    let stained = 0;
    for (let y = 0; y < 24; y++)
      for (let x = 0; x < 40; x++) {
        const i = (y * 40 + x) * 4;
        if (x >= 20) expect(d[i + 3]).toBe(0); // nothing where there is no glyph
        else if (d[i + 1] < 100) stained++;
      }
    expect(stained).toBeGreaterThan(0);
    expect(same(d, draw(coatLevel(0.4)))).toBe(true);
    expect(same(draw(0), (() => {
      const c = make(40, 24);
      const g = c.getContext("2d")!;
      g.fillStyle = "#e9bf5a";
      g.fillRect(0, 0, 20, 24);
      return data(c);
    })())).toBe(true);
  });
});

// ------------------------------------------------------------------------------------------- marks on a wet floor

describe("stains on a wet surface (wet-surfaces)", () => {
  const block = (c0: number, r0: number, c1: number, r1: number): [number, number][] => {
    const out: [number, number][] = [];
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) out.push([c, r]);
    return out;
  };
  const MELT = { water: block(5, 4, 9, 8), fg: { water: "#5a8ab0" } }; // a puddle of meltwater, 5 x 5
  const OIL = { oil: block(4, 4, 8, 8), fg: { oil: "#c09040" } };
  const cellBox = (c: number, r: number): [number, number, number, number] => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
  const cellData = (c: HTMLCanvasElement, col: number, row: number) => data(c, col * CELL, row * CELL, CELL, CELL);
  const spray = (col: number, row: number, seed = 77): GroundMark => [col, row, "spray", seed, 1, 0, -1, -1, 1];

  /** A Ground over the `wet` field whose `list` arrives at `born`, or is there at the first draw (born undefined). */
  function wetGround(list: GroundMark[], wet: object, born?: number): Ground {
    const g = new Ground();
    g.setWet(wet);
    if (born !== undefined) g.update([], STYLE, 0);
    g.update(list, STYLE, born ?? 0);
    return g;
  }
  const at = (g: Ground, now: number) => images([], now, { g });
  /** Composed every step from `from` to `to` (the map's clock while a mark is young). */
  const steps = (g: Ground, from: number, to: number, step = YOUNG_FRAME_MS) => {
    let last = at(g, from);
    for (let t = from + step; t <= to; t += step) last = at(g, t);
    return last;
  };
  const rgb = (ink: string) => [1, 3, 5].map((i) => parseInt(ink.slice(i, i + 2), 16));
  const onFilm = (g: Ground, box: number[], m: { col: number; row: number }) => {
    const [x, y] = [box[0] + (m.col + 0.5) / 8, box[1] + (m.row + 0.5) / 4];
    return [-0.07, 0, 0.07].some((dx) => [-0.13, 0, 0.13].some((dy) => g.wetSurface.at(x + dx, y + dy).m > 0));
  };

  it("Blood blooms in the meltwater: three seconds on it covers more of the puddle, diluted, on the film only, and stays", () => {
    const g = wetGround([pool(7, 6, 4242)], MELT, 1000);
    at(g, 1001);
    const [landing] = g.wetTreatments;
    expect(landing.kind).toBe("water");
    expect(g.treatments).toHaveLength(0); // none of the deep water's (a cloud)
    expect(g.poolSources).toHaveLength(0);
    const before = landing.marks.length;
    expect(before).toBeGreaterThan(0);
    steps(g, 1001, 4000);
    const bloomed = g.wetTreatments[0].marks;
    expect(bloomed.length).toBeGreaterThan(before); // it spread
    const diluted = rgb(GS.DILUTE.dark.water.blood);
    const fresh = rgb("#960e16"); // the fresh blood's ink
    const far = (a: number[], b: number[]) => a.reduce((s, v, i) => s + Math.abs(v - b[i]), 0);
    for (const m of bloomed) {
      expect(far(rgb(m.ink), diluted)).toBeLessThan(far(rgb(m.ink), fresh)); // toward the diluted blood
      expect(onFilm(g, g.wetTreatments[0].box, m)).toBe(true); // kept inside the puddle
    }
    const later = at(g, 14_000);
    expect(g.wetTreatments[0].marks).toEqual(bloomed); // still there, settled
    expect(g.young(14_000)).toBe(false);
    expect(inked(later.under, cellBox(7, 6))).toBeGreaterThan(0);
  });

  it("Blood beads on the oil: a second on its part on the oil is fewer, separate drops; off it, as on any floor", () => {
    const g = wetGround([spray(8, 6, 31)], OIL, 1000);
    at(g, 1001);
    const [landing] = g.wetTreatments;
    expect(landing.kind).toBe("oil");
    const before = landing.marks.length;
    expect(before).toBeGreaterThan(0);
    steps(g, 1001, 2000);
    const beaded = g.wetTreatments[0].marks;
    expect(beaded.length).toBeGreaterThan(0);
    expect(beaded.length).toBeLessThan(before); // pulled into drops
    // its part on the dry floor (the spray flies east, past the oil's edge) is drawn as on any floor
    const both = at(g, 20_000).under;
    const plain = images([spray(8, 6, 31)], 20_000, { born: 1000 }).under;
    const [b, p] = [data(both), data(plain)];
    const s = g.wetSurface;
    let compared = 0;
    for (let y = 4 * CELL; y < 9 * CELL; y++)
      for (let x = 8 * CELL; x < 11 * CELL; x++) {
        const [cx, cy] = [(x + 0.5) / CELL, (y + 0.5) / CELL];
        if ([-0.2, 0, 0.2].some((dx) => [-0.3, 0, 0.3].some((dy) => s.at(cx + dx, cy + dy).m > 0))) continue; // by the oil
        const i = (y * COLS * CELL + x) * 4;
        expect(Math.abs(b[i + 3] - p[i + 3])).toBeLessThanOrEqual(2); // an antialiased film edge at most
        if (p[i + 3] > 2) expect([b[i], b[i + 1], b[i + 2]]).toEqual([p[i], p[i + 1], p[i + 2]]);
        if (p[i + 3]) compared++;
      }
    expect(compared).toBeGreaterThan(0); // some of the spray lies off the oil
  });

  it("The same after a reload: a stain that bloomed is drawn settled at once, the same characters", () => {
    const live = wetGround([pool(7, 6, 4242)], MELT, 1000);
    steps(live, 1001, 4100);
    at(live, 20_000);
    const lived = live.wetTreatments.map((t) => t.marks);
    const reloaded = wetGround([pool(7, 6, 4242)], MELT); // there at the first draw
    at(reloaded, 5);
    expect(reloaded.young(5)).toBe(false); // at once
    expect(reloaded.wetTreatments.map((t) => t.marks)).toEqual(lived);
    expect(same(data(at(live, 30_000).under), data(at(reloaded, 30_000).under))).toBe(true);
  });

  it("Cut along the edge: a pool straddling the puddle's edge is cut along the film, not the cell's side", () => {
    const puddle = { water: [[8, 6]] as [number, number][], fg: { water: "#5a8ab0" } };
    const g = wetGround([pool(7, 6, 99)], puddle); // the pool's lobes reach east onto the puddle
    const plain = images([pool(7, 6, 99)], 50_000).under;
    const cut = at(g, 50_000).under;
    expect(inked(cut, cellBox(7, 6))).toBeGreaterThan(0); // its part off the film: the pool's own characters
    expect(same(cellData(cut, 6, 6), cellData(plain, 6, 6))).toBe(true); // away from the film: untouched
    expect(g.wetTreatments.map((t) => t.kind)).toEqual(["water"]); // its part on the film treated
    const mask = g.wetSurface.maskOf([7, 5, 9, 7], make)!; // 3 x 3 cells, the puddle in the middle
    const m = mask.getContext("2d")!.getImageData(0, 0, mask.width, mask.height).data;
    const alpha = (x: number, y: number) => m[(y * mask.width + x) * 4 + 3];
    const inside = Array.from({ length: 32 }, (_, y) => alpha(33, 32 + y)); // just inside the wet cell's west side
    expect(inside.some((a) => a < 255)).toBe(true); // not a square cut along the side
    expect(Math.max(...Array.from({ length: 96 }, (_, y) => alpha(2, y)))).toBe(0); // a cell away: never cut
    expect(alpha(48, 48)).toBe(255); // the drop's middle: all on the film
  });
});

describe("a shape's reach", () => {
  it("An overkill's cone, whole: every drop lies inside its box (its cell grown by sprayReach()), past REACH", () => {
    expect(GS.sprayReach(1)).toBe(GS.REACH);
    for (const big of [1, 1.5, 2.6, 2.6 * 1.5]) {
      const n = GS.sprayReach(big);
      for (const dir of [[1, 0], [1, 1], [0, -1], [0, 0]] as [number, number][])
        for (let seed = 0; seed < 60; seed++) {
          const { at } = GS.sprayDrops(rng(seed), [5.5, 5.5], dir, big);
          for (const [x, y, rx] of at(1)) {
            // the box spans cells 5 - n to 5 + n: x from 5 - n to 6 + n
            expect(x - rx).toBeGreaterThanOrEqual(5 - n);
            expect(x + rx).toBeLessThanOrEqual(6 + n);
            expect(y - rx).toBeGreaterThanOrEqual(5 - n);
            expect(y + rx).toBeLessThanOrEqual(6 + n);
          }
        }
    }
    expect(GS.sprayReach(2.6)).toBeGreaterThan(GS.REACH);
  });

  it("A cluster's box: a shape's own reach when it has one, REACH otherwise", () => {
    const grid: GS.Box = [0, 0, 40, 40];
    expect(GS.clusters([{ cells: [[10, 10]] }], grid)[0][0]).toEqual([8, 8, 12, 12]);
    expect(GS.clusters([{ cells: [[10, 10]], reach: 4 }], grid)[0][0]).toEqual([6, 6, 14, 14]);
  });
});

describe("etches (acid-splash)", () => {
  const etch = (seed = 77, round = 2): GroundMark => [5, 5, "etch", seed, 0, 0, -1, -1, round];

  /** The under-image's pixels of cell (5, 5) laid on a floor of `colour`: [r, g, b] each. */
  function onFloor(under: HTMLCanvasElement, colour: string): number[][] {
    const floor = make(under.width, under.height);
    const g = floor.getContext("2d")!;
    g.fillStyle = colour;
    g.fillRect(0, 0, floor.width, floor.height);
    g.drawImage(under as unknown as CanvasImageSource, 0, 0);
    const d = data(floor, 5 * CELL, 5 * CELL, CELL, CELL);
    const out: number[][] = [];
    for (let i = 0; i < d.length; i += 4) out.push([d[i], d[i + 1], d[i + 2]]);
    return out;
  }

  it("An etch: its cell holds pale pocks with dark rims, the same on every load of that entry", () => {
    const a = images([etch()], 50_000);
    const b = images([etch()], 50_000);
    expect(inked(a.under, rect(5, 5))).toBeGreaterThan(0);
    expect(same(data(a.under), data(b.under))).toBe(true);
    const lum = (p: number[]) => p[0] + p[1] + p[2];
    const dark = onFloor(a.under, "#1a1a1a"); // the dark tileset's floor: the pocks show pale ...
    expect(dark.some((p) => lum(p) > 3 * 0x1a + 120 && p[0] > p[2] + 10)).toBe(true); // ... and yellowish
    const light = onFloor(a.under, "#d0d0d0"); // a light floor: the rims show dark
    expect(light.some((p) => lum(p) < 3 * 0xd0 - 120)).toBe(true);
    const other = images([etch(78)], 50_000);
    expect(same(data(a.under), data(other.under))).toBe(false); // its shape from the seed
  });

  it("Ages as scorch does: an old etch draws as a new one", () => {
    const young = images([etch(77, 9)], 50_000);
    const g = new Ground();
    g.update([etch(77, 1)], STYLE, 0, 0, 30);
    const under = make(COLS * CELL, ROWS * CELL);
    g.compose(under, make(COLS * CELL, ROWS * CELL), place, [], rect, 50_000, make);
    expect(same(data(young.under), data(under))).toBe(true);
  });
});

// ------------------------------------------------------------------------------------------------ map-3d-vfx

describe("the floor of the 3D view (map-3d-vfx: Ground.airborne)", () => {
  const ink = () => "rgb(150,14,22)";
  /** `draw` at `age` on a fresh canvas of COLS x ROWS cells (cell units), its pixels. */
  const drawnAt = (draw: (g: CanvasRenderingContext2D, age: number) => void, age: number) => {
    const c = make(COLS * CELL, ROWS * CELL);
    const g = c.getContext("2d")!;
    g.setTransform(CELL, 0, 0, CELL, 0, 0);
    draw(g, age);
    return data(c);
  };
  // the splash's, the splat's and the debris's drawings before their plans were pulled out (the same r() calls)
  const TAU = Math.PI * 2;
  const ease = (t: number) => 1 - Math.pow(1 - t, 3);
  const clamp01 = (t: number) => Math.max(0, Math.min(1, t));
  const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
  function oldSplash(r: () => number, c: [number, number]) {
    const o = GO.poolCentre(c);
    const drops = Array.from({ length: 6 + Math.floor(r() * 3) }, () => {
      const a = r() * TAU;
      return [a, 0.58 + r() * 0.22, 0.035 + r() * 0.03];
    });
    return (g: CanvasRenderingContext2D, age: number) => {
      const p = ease(clamp01(age / 0.2));
      g.fillStyle = ink();
      for (const [a, d, rr] of drops) GO.circ(g, o[0] + Math.cos(a) * d * (0.4 + 0.6 * p), o[1] + Math.sin(a) * d * 0.7 * (0.4 + 0.6 * p), rr);
    };
  }
  function oldSplat(r: () => number, c: [number, number]) {
    const o: [number, number] = [c[0], c[1] + 0.05];
    const spikes = Array.from({ length: 10 }, (_, i) => [(i / 10) * TAU + (r() - 0.5) * 0.4, 0.35 + r() * 0.45]);
    return (g: CanvasRenderingContext2D, age: number) => {
      const k = ease(clamp01(age / 0.12));
      g.fillStyle = ink();
      GO.circ(g, o[0], o[1], 0.22 * k);
      for (const [a, l] of spikes) {
        const len = l * k;
        GO.oval(g, o[0] + (Math.cos(a) * len) / 2, o[1] + (Math.sin(a) * len) / 2, len / 2, 0.045, a);
        GO.circ(g, o[0] + Math.cos(a) * (len + 0.07), o[1] + Math.sin(a) * (len + 0.07), 0.035 * k);
      }
    };
  }
  function oldDebris(r: () => number, c: [number, number]) {
    const [light, dark] = [[96, 110, 100], [70, 82, 74]];
    const bits = Array.from({ length: 12 + Math.floor(r() * 6) }, () => {
      const a = r() * TAU;
      const d = Math.sqrt(r()) * 0.48;
      return [c[0] + Math.cos(a) * d, c[1] + Math.sin(a) * d * 0.8, (1 + Math.floor(r() * 4)) / 16, (1 + Math.floor(r() * 3)) / 16, r() < 0.5 ? 1 : 0];
    });
    return (g: CanvasRenderingContext2D, age: number) => {
      const p = ease(clamp01(age / 0.25));
      for (const [x, y, w, h, d] of bits) {
        g.fillStyle = `rgb(${(d ? dark : light).join(",")})`;
        g.fillRect(lerp(c[0], x, p), lerp(c[1], y, p), w, h);
      }
    };
  }

  it("The plans pulled out: a fresh splash, splat and debris draw the same pixels as before at 0.05 s, 0.1 s and settled", () => {
    const c: [number, number] = [6.5, 6.5];
    for (const seed of [3, 77, 4242]) {
      const pairs: [(g: CanvasRenderingContext2D, a: number) => void, (g: CanvasRenderingContext2D, a: number) => void][] = [
        [GO.splash(rng(seed), c, ink), oldSplash(rng(seed), c)],
        [GO.splat(rng(seed), c, ink), oldSplat(rng(seed), c)],
        [GO.debris(rng(seed), c), oldDebris(rng(seed), c)],
      ];
      for (const [now, before] of pairs) for (const age of [0.05, 0.1, 2]) expect(same(drawnAt(now, age), drawnAt(before, age))).toBe(true);
    }
  });

  it("A stab's spurts: airborne, the floor shows no spurt's drop before it lands, then each; settled at 1 s as the flat floor", () => {
    const target: [number, number] = [5.5, 5.5];
    const airborne = GO.fountain(rng(9), target, [1, 0], ink, 1, true);
    const flat = GO.fountain(rng(9), target, [1, 0], ink, 1, false);
    const { splat } = GO.stabPlan(rng(9), target, [1, 0]);
    const splatOnly = (g: CanvasRenderingContext2D, age: number) => {
      g.fillStyle = ink();
      for (const [x, y, rr] of splat) GO.circ(g, x, y, rr * ease(clamp01(age / 0.1)));
    };
    for (const age of [0.05, 0.15, 0.29]) {
      expect(same(drawnAt(airborne, age), drawnAt(splatOnly, age))).toBe(true); // the splat alone: every spurt in the air
      expect(same(drawnAt(flat, age), drawnAt(splatOnly, age))).toBe(false); // the flat map draws them flying
    }
    expect(inkedOf(drawnAt(airborne, 0.31))).toBeGreaterThan(inkedOf(drawnAt(splatOnly, 0.31))); // the first spurt landed
    const spray: GroundMark = [5, 5, "spray", 9, 1, 0, -1, -1, 1, "", { cut: "stab" }];
    const floors = [true, false].map((air) => {
      const g = new Ground();
      g.airborne = air;
      g.setGore(GO.sceneOf(true, [], [], [], []));
      g.update([], STYLE, 0);
      g.update([spray], STYLE, 0);
      return images([spray], 1000, { g }).under;
    });
    expect(same(data(floors[0]), data(floors[1]))).toBe(true);
  });

  it("An old mark: airborne, a spray before fresh_from is drawn whole at once, as the flat floor draws it", () => {
    const old: GroundMark = [5, 5, "spray", 13, 1, 0, -1, -1, 1];
    const fresh: GroundMark = [9, 9, "pool", 14, 0, 0, -1, -1, 1];
    const floors = [true, false].map((air) => {
      const g = new Ground();
      g.airborne = air;
      g.setGore(GO.sceneOf(true, [], [], [], []));
      g.update([], STYLE, 0);
      g.update([old, fresh], STYLE, 0, 1); // only the pool is fresh
      return images([old, fresh], 50, { g }).under;
    });
    expect(same(data(floors[0]), data(floors[1]))).toBe(true);
  });
});

/** How many pixels of `d` (RGBA) have any alpha. */
function inkedOf(d: ArrayLike<number>): number {
  let n = 0;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
  return n;
}
