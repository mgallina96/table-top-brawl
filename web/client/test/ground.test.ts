/// <reference types="vite/client" />
// The ground marks as shapes (web-ground-layers): drawn on a real canvas (@napi-rs/canvas, Skia) and read back.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, describe, expect, it } from "vitest";
import { FLOOR, MapCanvas, SOLID, TOP } from "../src/grid";
import { Ground, POOL_S, SETTLE, YOUNG_FRAME_MS, YOUNG_S, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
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

  it("A fighter over the floor's marks: a SOLID cell's background painted again after the marks, then its label, no light", () => {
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
    expect(log).toEqual(["fill", "marks", "fill", "glyph"]);
    log.length = 0;
    mc.drawCell(2, 0, body); // a body, an object: on the floor, the light over them as before
    expect(log).toEqual(["fill", "marks", "glyph", "light"]);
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
    g.update([pool(5, 3, 4242, 0)], STYLE, 1000);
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
