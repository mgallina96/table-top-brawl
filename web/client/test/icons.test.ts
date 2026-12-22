/// <reference types="vite/client" />
// The fighters drawn as their icon (creature-icons, glyph-icons): figures drawn as a mosaic of characters on a real
// canvas (@napi-rs/canvas, Skia) through MapCanvas's cells and read back, and a figure turned on the lying labels'
// clock.
import { createCanvas, Path2D as SkiaPath2D } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { FIGURE, MapCanvas } from "../src/grid";
import { drawFigures, figureCentre, markOf, raster, startCells, type FigureEntry, type IconShape } from "../src/icons";
import { Lying, TIP_S, type LivingEntry, type LyingEntry } from "../src/lying";
import type { Cell } from "../src/protocol";
import mapSource from "../src/kit/Map.svelte?raw";
import { STEPS, bloodStain, stainShape } from "../src/bloodied";

const CELL = 40; // device pixels a cell: square, so a mosaic character is 5 x 10
const ASCENT = 30; // the baseline, from a line's top
const COLS = 6;
const ROWS = 5;
const place = { w: CELL, h: CELL, ox: 0, oy: 0 };
const FLOOR = "#303030";
const RED = "#e03020";
const INK = () => RED; // a FIGURE cell's ink: its fg as sent (not adjusted to its bg: one ink across the floor's checks)
const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

const real = (globalThis as { document?: unknown }).document;
const realPath = (globalThis as { Path2D?: unknown }).Path2D;
const make = (w: number, h: number) => {
  const c = createCanvas(w, h);
  (c as unknown as { style: object }).style = {};
  return c as unknown as HTMLCanvasElement;
};
beforeEach(() => {
  (globalThis as { document?: unknown }).document = { createElement: () => make(1, 1) };
  (globalThis as { Path2D?: unknown }).Path2D = SkiaPath2D;
});
afterEach(() => {
  (globalThis as { document?: unknown }).document = real;
  (globalThis as { Path2D?: unknown }).Path2D = realPath;
});

/** The pixel whose box starts at (`x`, `y`). */
const pixel = (c: HTMLCanvasElement, x: number, y: number) => Array.from(c.getContext("2d")!.getImageData(Math.floor(x), Math.floor(y), 1, 1).data);
function near(px: number[], hex: string, slack = 3): boolean {
  return px[3] === 255 && rgb(hex).every((v, i) => Math.abs(v - px[i]) <= slack);
}

// the fixture icon: a body square from 10 to 90 with a cut circle of radius 15 in its middle, its baseline at 90
const square = (dots = false): IconShape[] => [
  ["body", "rect", { x: 10, y: 10, width: 80, height: 80 }, dots],
  ["cut", "circle", { cx: 50, cy: 50, r: 15 }],
];
const BASELINES = { sq: 90 }; // `bar` names none: 100

/** The map: floor cells, the figure's footprint (1,1 to 3,3) FIGURE cells in red with `flags`, the figure drawn. */
function map(fig: FigureEntry, shapes: IconShape[], tilts = new Map<string, number>(), flags = 0): HTMLCanvasElement {
  const img = make(COLS * CELL, ROWS * CELL);
  const ink = (c: number, r: number) => (c >= 1 && c <= 3 && r >= 1 && r <= 3 ? RED : null);
  const layer = drawFigures(img, { at: place, ascent: ASCENT, baselines: BASELINES }, [fig], { [fig[4]]: shapes }, tilts, ink, make);
  expect(layer).not.toBeNull();
  const c = make(COLS * CELL, ROWS * CELL);
  const mc = new MapCanvas(c);
  mc.setup({ cw: CELL / 2, lh: CELL, ascent: ASCENT, dpr: 1, font: "sans-serif", fontSize: 30 }, 2 * COLS, ROWS, [0, 0], "#000000");
  mc.ground = { under: make(COLS * CELL, ROWS * CELL), over: null, figures: layer };
  for (let r = 0; r < ROWS; r++)
    for (let col = 0; col < COLS; col++) {
      const inside = col >= 1 && col <= 3 && r >= 1 && r <= 3;
      const cell: Cell = inside ? ["  ", RED, FLOOR, FIGURE | flags] : ["  ", "#808080", FLOOR, 0];
      mc.drawCell(col, r, cell);
    }
  return c;
}

const [X0, Y0] = [CELL, CELL]; // the footprint's top-left
const BASE = Y0 + 2 * CELL + ASCENT; // the bottom row's baseline: 110 px into the footprint
const SHIFT = 2; // the view box's shift down: the square's 90 (108 px) onto the baseline (110 px)

describe("figures as a mosaic", () => {
  it("Drawn as a mosaic: a character inside the square is a full red block, the cut's centre the background, the square standing on the bottom row's baseline, nothing in the descender band", () => {
    const c = map([1, 1, 3, "wyrm", "sq", "#00ff00"], square());
    expect(near(pixel(c, X0 + 25, Y0 + 25), INK())).toBe(true); // the cell's ink, not the figure's colour
    expect(near(pixel(c, X0 + 28, Y0 + 28), INK())).toBe(true); // one solid block across
    expect(near(pixel(c, X0 + 60, Y0 + 60 + SHIFT), FLOOR)).toBe(true); // the cut circle's centre
    // the square's bottom edge lands on the baseline, within a mosaic line (10 px)
    expect(near(pixel(c, X0 + 60, BASE - 3), INK())).toBe(true);
    expect(near(pixel(c, X0 + 60, BASE + 5), FLOOR)).toBe(true); // below the baseline: the cell's background
  });

  it("A part below the baseline: a shape reaching below its baseline hangs into the bottom row's descender band", () => {
    const tail: IconShape[] = [["body", "rect", { x: 10, y: 10, width: 80, height: 88 }]]; // to 98, its baseline 90
    const c = map([1, 1, 3, "wyrm", "sq", RED], tail);
    expect(near(pixel(c, X0 + 60, BASE + 5), INK())).toBe(true); // in the descender band
    expect(near(pixel(c, X0 + 60, Y0 + 3 * CELL + 1), FLOOR)).toBe(true); // clipped: never past the footprint
  });

  it("A shape in dots: a braille dot's centre is the ink, midway between two dots no ink (the rim's dark on the background)", () => {
    const c = map([1, 1, 3, "wyrm", "sq", RED], square(true));
    // the character at column 5, line 2 (x 25-30, y 20-30): dots at x 26.25 and 28.75, y 21.25 and 23.75
    expect(near(pixel(c, X0 + 26, Y0 + 21), INK())).toBe(true);
    const between = pixel(c, X0 + 27, Y0 + 21);
    expect(near(between, INK(), 40)).toBe(false);
    expect(between[0]).toBeLessThanOrEqual(rgb(FLOOR)[0]);
    // the same character drawn as a full block when the square isn't in dots
    expect(markOf(raster(square(), 24, 12, 0, make), 5, 2)?.quads).toEqual([true, true, true, true]);
    expect(markOf(raster(square(true), 24, 12, 0, make), 5, 2)?.dots?.every(Boolean)).toBe(true);
  });

  it("Underlined on the bottom row: the underline at a glyph's underline position across the bottom row, not on the rows above", () => {
    const c = map([1, 1, 3, "wyrm", "sq", RED], square(), new Map(), 4); // UNDERLINE
    for (const x of [X0 + 4, X0 + CELL + 4, X0 + 3 * CELL - 4]) expect(near(pixel(c, x, BASE + 1), INK())).toBe(true);
    for (const row of [0, 1]) expect(near(pixel(c, X0 + 4, Y0 + row * CELL + ASCENT + 1), FLOOR)).toBe(true);
    expect(near(pixel(c, X0 + 4, BASE + 3), FLOOR)).toBe(true); // one pixel thick
  });

  it("A figure lies down: its key into `lying` with side -1, 0.3 s later the standing image turned -90° about its footprint's centre, the same size", () => {
    const g = new Lying();
    const standing: LivingEntry[] = [[1, 1, "wyrm"]];
    const down: LyingEntry[] = [[1, 1, "wyrm", -1]];
    const inView = () => true;
    g.update([], standing, 0, inView);
    expect(g.update(down, standing, 1000, inView)).toBe(1);
    expect(g.keyAngles(1000).get("wyrm") ?? 0).toBe(0);
    const turn = g.keyAngles(1000 + TIP_S * 1000).get("wyrm");
    expect(turn).toBe(-Math.PI / 2);
    // a bar along the top of the view box, its baseline 100 (shifted up a line, to stand on the baseline): turned
    // anticlockwise it runs down the left side, the standing image's size
    const bar: IconShape[] = [["body", "rect", { x: 0, y: 0, width: 100, height: 20 }]];
    const fig: FigureEntry = [1, 1, 3, "wyrm", "bar", "#00ff00"];
    const c = map(fig, bar, new Map([["wyrm", turn!]]));
    const mid = Y0 + 1.5 * CELL;
    expect(near(pixel(c, X0 + 5, mid), RED)).toBe(true); // on its left, in the top-left cell's ink
    expect(near(pixel(c, X0 + 20, mid), FLOOR)).toBe(true); // 14 px wide: the bar's 24 less the 10 shifted out
    expect(near(pixel(c, X0 + 5, Y0 + 5), RED)).toBe(true); // the full 120 px long: not refitted
    expect(near(pixel(c, X0 + 5, Y0 + 3 * CELL - 5), RED)).toBe(true);
    expect(near(pixel(c, X0 + 60, Y0 + 10), FLOOR)).toBe(true); // nothing along the top
    expect(figureCentre(place, fig)).toEqual({ cx: X0 + 1.5 * CELL, cy: Y0 + 1.5 * CELL });
  });

  it("The mover's footprint: a path starting in it puts all its cells under the paths", () => {
    const cells = startCells([[1, 1, 2, "wyrm", "bar", RED], [5, 5, 1, "b", "bar", RED]], new Set(["2,2"]));
    expect([...cells].sort()).toEqual(["1,1", "1,2", "2,1", "2,2"]);
  });

  it("Map.svelte draws the figures with the lying angles by key, the cells' ink and the baselines, and keeps the figures' keys out of the labels' tilts", () => {
    expect(mapSource).toContain("drawFigures(");
    expect(mapSource).toContain("lying.keyAngles(now)");
    expect(mapSource).toContain("lying.angles(now, new Set(figureList.map");
    expect(mapSource).toContain("lv.baselines");
  });
});

describe("a bloodied figure (gore-effects)", () => {
  /** The map of `map()` with the figure stained (or not) through drawFigures()'s `stains`: its pixels. */
  function drawn(stain: boolean, tilt = 0, acting = false): number[] {
    const fig: FigureEntry = [1, 1, 3, "wyrm", "sq", "#00ff00"];
    const img = make(COLS * CELL, ROWS * CELL);
    const ink = (c: number, r: number) => (c >= 1 && c <= 3 && r >= 1 && r <= 3 ? RED : null);
    const stains = stain ? new Map([["wyrm", (mask: HTMLCanvasElement) => stainShape(mask, "wyrm", bloodStain(STEPS), make)]]) : undefined;
    const tilts = new Map(tilt ? [["wyrm", tilt]] : []);
    const actorAt = acting ? (c: number, r: number) => c === 1 && r === 1 : undefined; // its top-left cell flagged ACTOR
    const layer = drawFigures(img, { at: place, ascent: ASCENT, baselines: BASELINES }, [fig], { sq: square() }, tilts, ink, make, stains, actorAt);
    const c = make(COLS * CELL, ROWS * CELL);
    const mc = new MapCanvas(c);
    mc.setup({ cw: CELL / 2, lh: CELL, ascent: ASCENT, dpr: 1, font: "sans-serif", fontSize: 30 }, 2 * COLS, ROWS, [0, 0], "#000000");
    mc.ground = { under: make(COLS * CELL, ROWS * CELL), over: null, figures: layer };
    for (let r = 0; r < ROWS; r++)
      for (let col = 0; col < COLS; col++) {
        const inside = col >= 1 && col <= 3 && r >= 1 && r <= 3;
        mc.drawCell(col, r, inside ? ["  ", RED, FLOOR, FIGURE] : ["  ", "#808080", FLOOR, 0]);
      }
    return Array.from(c.getContext("2d")!.getImageData(0, 0, COLS * CELL, ROWS * CELL).data);
  }

  it("An icon bleeds too: stained over its shape, the cells around it as they were", () => {
    for (const tilt of [0, Math.PI / 2]) {
      const [plain, bled] = [drawn(false, tilt), drawn(true, tilt)];
      let inside = 0;
      for (let y = 0; y < ROWS * CELL; y++)
        for (let x = 0; x < COLS * CELL; x++) {
          const i = (y * COLS * CELL + x) * 4;
          const differs = [0, 1, 2].some((k) => plain[i + k] !== bled[i + k]);
          const foot = x >= CELL && x < 4 * CELL && y >= CELL && y < 4 * CELL;
          if (!foot) expect(differs).toBe(false);
          else if (differs) inside++;
        }
      expect(inside).toBeGreaterThan(0);
    }
  });

  it("The actor is drawn clean: a soiled figure acting shows no stain", () => {
    expect(drawn(true, 0, true)).toEqual(drawn(false));
  });
});