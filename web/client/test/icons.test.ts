/// <reference types="vite/client" />
// The fighters drawn as their icon (creature-icons): figures drawn on a real canvas (@napi-rs/canvas, Skia) and
// read back, and a figure turned on the lying labels' clock.
import { createCanvas, Path2D as SkiaPath2D } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { MapCanvas } from "../src/grid";
import { BOX, drawFigures, figureBox, startCells, type FigureEntry, type IconShape } from "../src/icons";
import { Lying, TIP_S, type LivingEntry, type LyingEntry } from "../src/lying";
import type { Cell } from "../src/protocol";
import mapSource from "../src/kit/Map.svelte?raw";

const CELL = 40; // device pixels a cell: square
const COLS = 6;
const ROWS = 5;
const place = { w: CELL, h: CELL, ox: 0, oy: 0 };
const FLOOR = "#303030";
const CUT = "#101010";
const COLOUR = "#e0605a";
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

const pixel = (c: HTMLCanvasElement, x: number, y: number) => Array.from(c.getContext("2d")!.getImageData(Math.round(x), Math.round(y), 1, 1).data);
function near(px: number[], hex: string, slack = 3): boolean {
  return px[3] === 255 && rgb(hex).every((v, i) => Math.abs(v - px[i]) <= slack);
}

/** The map: floor cells, the figures' image over them in the label pass. */
function map(figures: HTMLCanvasElement): HTMLCanvasElement {
  const c = make(COLS * CELL, ROWS * CELL);
  const mc = new MapCanvas(c);
  mc.setup({ cw: CELL / 2, lh: CELL, ascent: 30, dpr: 1, font: "sans-serif", fontSize: 30 }, 2 * COLS, ROWS, [0, 0], "#000000");
  mc.ground = { under: make(COLS * CELL, ROWS * CELL), over: null, figures };
  const floor: Cell = ["  ", "#808080", FLOOR, 0];
  for (let r = 0; r < ROWS; r++) for (let col = 0; col < COLS; col++) mc.drawCell(col, r, floor);
  return c;
}

// the fixture icon: a body square with a cut circle in its middle
const SQUARE: IconShape[] = [
  ["body", "rect", { x: 10, y: 10, width: 80, height: 80 }],
  ["cut", "circle", { cx: 50, cy: 50, r: 10 }],
];

describe("figures on a real canvas", () => {
  it("Drawn on the canvas: the cut is the floor's dark, the square the figure's colour, its edge darkened by the rim, outside the 94% box the floor", () => {
    const fig: FigureEntry = [1, 1, 3, "wyrm", "square", COLOUR];
    const img = make(COLS * CELL, ROWS * CELL);
    expect(drawFigures(img, place, [fig], { square: SQUARE }, new Map(), CUT, make)).toBe(true);
    const c = map(img);
    const [x0, y0] = [CELL, CELL]; // the footprint's top-left
    const size = 3 * CELL;
    const u = (size * BOX) / 100; // a view box unit
    const edge = (size - size * BOX) / 2; // the 94% box's margin
    const centre = [x0 + size / 2, y0 + size / 2];
    expect(near(pixel(c, centre[0], centre[1]), CUT)).toBe(true);
    expect(near(pixel(c, x0 + edge + 20 * u, y0 + edge + 20 * u), COLOUR)).toBe(true);
    // just outside the square's left edge: the rim, black at 60% over the floor
    const rim = pixel(c, x0 + edge + 10 * u - 2, centre[1]);
    expect(rim[0]).toBeLessThan(rgb(FLOOR)[0] - 10);
    expect(near(pixel(c, x0 + edge / 2, centre[1]), FLOOR)).toBe(true);
    expect(near(pixel(c, x0 + size - edge / 2, y0 + edge / 2), FLOOR)).toBe(true);
  });

  it("The rim is one layer: two overlapping body shapes don't darken it twice", () => {
    const two: IconShape[] = [
      ["body", "rect", { x: 10, y: 10, width: 50, height: 80 }],
      ["body", "rect", { x: 40, y: 10, width: 50, height: 80 }],
    ];
    const img = make(COLS * CELL, ROWS * CELL);
    drawFigures(img, place, [[1, 1, 3, "wyrm", "two", COLOUR]], { two }, new Map(), CUT, make);
    const c = map(img);
    const u = (3 * CELL * BOX) / 100;
    const top = CELL + (3 * CELL * (1 - BOX)) / 2 + 10 * u - 2; // just above the shapes
    const left = CELL + (3 * CELL * (1 - BOX)) / 2;
    expect(pixel(c, left + 20 * u, top)).toEqual(pixel(c, left + 50 * u, top)); // one shape there, both there
  });

  it("A figure lies down: its key into `lying` with side -1, 0.3 s later turned -90° about its footprint's centre, fitted inside it", () => {
    const g = new Lying();
    const standing: LivingEntry[] = [[1, 1, "wyrm"]];
    const down: LyingEntry[] = [[1, 1, "wyrm", -1]];
    const inView = () => true;
    g.update([], standing, 0, inView);
    expect(g.update(down, standing, 1000, inView)).toBe(1);
    expect(g.keyAngles(1000).get("wyrm") ?? 0).toBe(0);
    const turn = g.keyAngles(1000 + TIP_S * 1000).get("wyrm");
    expect(turn).toBe(-Math.PI / 2);
    // a bar along the top of the view box: turned anticlockwise it runs down the left side
    const bar: IconShape[] = [["body", "rect", { x: 0, y: 0, width: 100, height: 20 }]];
    const img = make(COLS * CELL, ROWS * CELL);
    const fig: FigureEntry = [1, 1, 3, "wyrm", "bar", COLOUR];
    drawFigures(img, place, [fig], { bar }, new Map([["wyrm", turn!]]), CUT, make);
    const c = map(img);
    const [mid, size] = [CELL + 1.5 * CELL, 3 * CELL];
    const u = (size * BOX) / 100;
    expect(near(pixel(c, mid - 40 * u, mid), COLOUR)).toBe(true); // on its left
    expect(near(pixel(c, mid, mid - 45 * u), FLOOR)).toBe(true); // nothing along the top
    // fitted: a footprint wider than tall turned on its side stays inside it
    const wide = { w: 60, h: 30, ox: 0, oy: 0 };
    const box = figureBox(wide, fig, -Math.PI / 2);
    expect(100 * box.scale).toBeLessThanOrEqual(3 * 30); // its turned width fits the footprint's height
  });

  it("The mover's footprint: a path starting in it puts all its cells under the paths", () => {
    const cells = startCells([[1, 1, 2, "wyrm", "bar", COLOUR], [5, 5, 1, "b", "bar", COLOUR]], new Set(["2,2"]));
    expect([...cells].sort()).toEqual(["1,1", "1,2", "2,1", "2,2"]);
  });

  it("Map.svelte draws the figures with the lying angles by key, and keeps the figures' keys out of the labels' tilts", () => {
    expect(mapSource).toContain("drawFigures(");
    expect(mapSource).toContain("lying.keyAngles(now)");
    expect(mapSource).toContain("lying.angles(now, new Set(figureList.map");
  });
});
