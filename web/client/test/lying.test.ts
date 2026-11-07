/// <reference types="vite/client" />
// The lying labels (web-lying-labels): the angles on the client's clock, and a label drawn on its side on a real
// canvas (@napi-rs/canvas, Skia), read back.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { LABEL, MapCanvas } from "../src/grid";
import { Lying, OVERSHOOT, TIP_S, tipShare, type LivingEntry, type LyingEntry } from "../src/lying";
import type { Cell } from "../src/protocol";
import mapSource from "../src/kit/Map.svelte?raw";

const COLS = 16;
const ROWS = 10;
const inView = (c: number, r: number) => c >= 0 && r >= 0 && c < COLS && r < ROWS;
const LEFT = -Math.PI / 2;
const B = "zoie_ross";
const standing: LivingEntry[] = [[4, 4, B]];
const down = (col = 4, row = 4, side = -1): LyingEntry[] => [[col, row, B, side]];
const angle = (g: Lying, now: number, cell = "4,4") => g.angles(now).get(cell) ?? 0;

describe("the angles", () => {
  it("Tipping over: upright at the arrival, part way 0.15 s later, at -90° from 0.3 s on (the overshoot settled)", () => {
    const g = new Lying();
    g.update([], standing, 0, inView); // the first draw: B standing
    expect(g.update(down(), standing, 1000, inView)).toBe(1);
    expect(angle(g, 1000)).toBe(0);
    const mid = angle(g, 1000 + (TIP_S / 2) * 1000);
    expect(mid).toBeLessThan(0);
    expect(mid).toBeGreaterThan(LEFT);
    const peak = Math.min(...[0.2, 0.22, 0.24, 0.26].map((s) => angle(g, 1000 + s * 1000)));
    expect(peak).toBeLessThan(LEFT); // it swings past, then settles back
    expect(peak).toBeGreaterThanOrEqual(LEFT * (1 + OVERSHOOT));
    expect(g.moving(1000 + TIP_S * 1000 - 1)).toBe(true);
    for (const s of [TIP_S, TIP_S + 0.1, 5]) expect(angle(g, 1000 + s * 1000)).toBe(LEFT);
    expect(g.moving(1000 + TIP_S * 1000)).toBe(false);
  });

  it("Turning: only the fighters still turning, with their label's cell (what the map repaints)", () => {
    const g = new Lying();
    g.update([], standing, 0, inView);
    g.update(down(), standing, 1000, inView);
    expect(g.turning(1000 + 100).map((t) => [t.col, t.row])).toEqual([[4, 4]]);
    expect(g.turning(1000 + TIP_S * 1000)).toEqual([]); // at rest: nothing to repaint
  });

  it("Getting up: from -90° back to upright over 0.3 s, then forgotten", () => {
    const g = new Lying();
    g.update(down(), standing, 0, inView);
    expect(angle(g, 1000)).toBe(LEFT);
    expect(g.update([], standing, 1000, inView)).toBe(1);
    expect(angle(g, 1000)).toBe(LEFT);
    const mid = angle(g, 1000 + (TIP_S / 2) * 1000);
    expect(mid).toBeGreaterThan(LEFT);
    expect(mid).toBeLessThan(0);
    expect(g.moving(1000 + (TIP_S / 2) * 1000)).toBe(true);
    expect(angle(g, 1000 + TIP_S * 1000)).toBe(0);
    expect(g.empty).toBe(true);
  });

  it("Already down: lying at the first draw, or coming back into the window lying, at -90° at once", () => {
    const first = new Lying();
    expect(first.update(down(), standing, 500, inView)).toBe(0);
    expect(angle(first, 500)).toBe(LEFT);
    expect(first.moving(500)).toBe(false);

    const panned = new Lying();
    panned.update(down(), standing, 0, inView);
    panned.update([], [[-6, 4, B]], 1000, inView); // panned away: off the window
    expect(panned.update(down(), standing, 2000, inView)).toBe(0); // and back
    expect(angle(panned, 2000)).toBe(LEFT);
    expect(panned.moving(2000)).toBe(false);

    const away = new Lying(); // standing off the window, down while away, the window back on them
    away.update([], [[20, 4, B]], 0, inView);
    expect(away.update(down(), standing, 1000, inView)).toBe(0);
    expect(angle(away, 1000)).toBe(LEFT);
  });

  it("A crawl: a lying key on another cell keeps its angle, with no new turn", () => {
    const g = new Lying();
    g.update(down(), standing, 0, inView);
    expect(g.update(down(3, 4), [[3, 4, B]], 1000, inView)).toBe(0);
    expect(angle(g, 1000, "3,4")).toBe(LEFT);
    expect(g.angles(1000).has("4,4")).toBe(false);
  });

  it("the curve: 0 at the start, past 1 then back, 1 at the end", () => {
    expect(tipShare(0)).toBe(0);
    expect(tipShare(0.5)).toBeGreaterThan(0);
    expect(tipShare(0.5)).toBeLessThan(1);
    expect(tipShare(0.75)).toBeCloseTo(1 + OVERSHOOT);
    expect(tipShare(1)).toBe(1);
  });

  it("the map repaints on every display frame while a label turns", () => {
    expect(mapSource).toContain("lying.moving(now)");
  });
});

describe("a label on its side, on a real canvas", () => {
  const real = (globalThis as { document?: unknown }).document;
  const make = (w: number, h: number) => {
    const c = createCanvas(w, h);
    (c as unknown as { style: object }).style = {}; // MapCanvas.setup() sizes the element's CSS box too
    return c as unknown as HTMLCanvasElement;
  };
  beforeEach(() => {
    (globalThis as { document?: unknown }).document = { createElement: () => make(1, 1) };
  });
  afterEach(() => {
    (globalThis as { document?: unknown }).document = real;
  });

  const label: Cell = ["Zo", "#e0e0e0", "#1d1d1d", 1 | LABEL];
  const SIZE = 24; // a cell: two characters of 12 by a line of 24 device pixels, square

  /** The cell's pixels drawn with `tilt` (radians; 0: upright). */
  function drawn(tilt: number): number[] {
    const c = make(SIZE, SIZE);
    const mc = new MapCanvas(c);
    mc.setup({ cw: SIZE / 2, lh: SIZE, ascent: 18, dpr: 1, font: "sans-serif", fontSize: 18 }, 2, 1, [0, 0], "#000000");
    if (tilt) mc.tilts = new Map([["0,0", tilt]]);
    mc.drawCell(0, 0, label);
    return Array.from(c.getContext("2d")!.getImageData(0, 0, SIZE, SIZE).data);
  }

  /** The upright drawing turned a quarter anticlockwise by hand (side -1): pixel (x, y) from (SIZE-1-y, x). */
  function turnedLeft(px: number[]): number[] {
    const out = new Array<number>(px.length);
    for (let y = 0; y < SIZE; y++)
      for (let x = 0; x < SIZE; x++)
        for (let k = 0; k < 4; k++) out[(y * SIZE + x) * 4 + k] = px[(x * SIZE + (SIZE - 1 - y)) * 4 + k];
    return out;
  }

  it("A label at -90° differs from its upright drawing and matches it turned a quarter", () => {
    const upright = drawn(0);
    const left = drawn(LEFT);
    expect(left).not.toEqual(upright);
    const want = turnedLeft(upright);
    let off = 0;
    for (let i = 0; i < want.length; i++) off = Math.max(off, Math.abs(want[i] - left[i]));
    expect(off).toBeLessThanOrEqual(8); // the font's anti-aliasing, resampled
  });

  it("Only a label turns: a callout's or a frame's other glyph on a lying fighter's cell stays upright", () => {
    const c = make(SIZE, SIZE);
    const mc = new MapCanvas(c);
    mc.setup({ cw: SIZE / 2, lh: SIZE, ascent: 18, dpr: 1, font: "sans-serif", fontSize: 18 }, 2, 1, [0, 0], "#000000");
    const callout: Cell = ["Zo", "#e0e0e0", "#1d1d1d", 1];
    mc.drawCell(0, 0, callout);
    const upright = Array.from(c.getContext("2d")!.getImageData(0, 0, SIZE, SIZE).data);
    mc.tilts = new Map([["0,0", LEFT]]);
    mc.drawCell(0, 0, callout);
    expect(Array.from(c.getContext("2d")!.getImageData(0, 0, SIZE, SIZE).data)).toEqual(upright);
  });

  it("A turned label fits its cell: on a cell twice as wide as tall it is scaled by half, not cut", () => {
    const [W, H] = [32, 16];
    const c = make(W, H);
    const mc = new MapCanvas(c);
    mc.setup({ cw: W / 2, lh: H, ascent: 12, dpr: 1, font: "sans-serif", fontSize: 14 }, 2, 1, [0, 0], "#000000");
    const wide: Cell = ["WW", "#ffffff", "#000000", 1 | LABEL];
    /** The rows and the columns the label's ink takes, drawn with `tilt`. */
    const extent = (tilt: number): [number, number] => {
      mc.tilts = new Map([["0,0", tilt]]);
      mc.drawCell(0, 0, wide);
      const d = c.getContext("2d")!.getImageData(0, 0, W, H).data;
      const [ys, xs] = [new Set<number>(), new Set<number>()];
      for (let i = 0; i < d.length; i += 4)
        if (d[i] > 128) {
          ys.add(Math.floor(i / 4 / W));
          xs.add((i / 4) % W);
        }
      return [ys.size, xs.size];
    };
    const [rows, cols] = extent(0);
    const [lyingRows, lyingCols] = extent(LEFT);
    expect(lyingRows).toBeLessThan(H); // not cut by the cell's top and bottom: it fits inside
    expect(lyingRows).toBeLessThanOrEqual(Math.ceil(cols / 2) + 1); // its old width, halved
    expect(lyingCols).toBeLessThanOrEqual(Math.ceil(rows / 2) + 1); // its old height, halved
  });

  it("The paths start under the active fighter's label and run over every other one, and over any other glyph", () => {
    const c = make(SIZE, SIZE);
    const mc = new MapCanvas(c);
    mc.setup({ cw: SIZE / 2, lh: SIZE, ascent: 18, dpr: 1, font: "sans-serif", fontSize: 18 }, 2, 1, [0, 0], "#000000");
    const paths = make(SIZE, SIZE);
    const pg = paths.getContext("2d")!;
    pg.fillStyle = "#ff0000";
    pg.fillRect(0, 0, SIZE, SIZE);
    mc.ground = { under: make(SIZE, SIZE), over: null, paths };
    const light = (cell: Cell, start: boolean) => {
      mc.pathStarts = new Set(start ? ["0,0"] : []);
      mc.drawCell(0, 0, cell);
      const d = c.getContext("2d")!.getImageData(0, 0, SIZE, SIZE).data;
      let n = 0;
      for (let i = 0; i < d.length; i += 4) if (d[i + 1] > 128) n++; // green: the label's ink, not the path's red
      return n;
    };
    expect(light(label, true)).toBeGreaterThan(0); // the mover, on the path's first cell
    expect(light(label, false)).toBe(0); // another fighter the path crosses
    expect(light(["Zo", "#e0e0e0", "#1d1d1d", 1], true)).toBe(0); // not a label: a callout on that cell
  });

  it("a label at rest after the turn is drawn as Lying.angles() says", () => {
    const g = new Lying();
    g.update([], [[0, 0, B]], 0, inView);
    g.update([[0, 0, B, -1]], [[0, 0, B]], 1000, inView);
    const c = make(SIZE, SIZE);
    const mc = new MapCanvas(c);
    mc.setup({ cw: SIZE / 2, lh: SIZE, ascent: 18, dpr: 1, font: "sans-serif", fontSize: 18 }, 2, 1, [0, 0], "#000000");
    mc.tilts = g.angles(1000);
    mc.drawCell(0, 0, label);
    expect(Array.from(c.getContext("2d")!.getImageData(0, 0, SIZE, SIZE).data)).toEqual(drawn(0)); // the arrival
    mc.tilts = g.angles(1000 + TIP_S * 1000);
    mc.drawCell(0, 0, label);
    expect(Array.from(c.getContext("2d")!.getImageData(0, 0, SIZE, SIZE).data)).toEqual(drawn(LEFT));
  });
});
