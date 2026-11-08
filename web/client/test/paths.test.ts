/// <reference types="vite/client" />
// The move previews as lines (web-path-lines): drawn on a real canvas (@napi-rs/canvas, Skia) and read back.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { MapCanvas } from "../src/grid";
import { DOT_R, arrows, RING_R, drawPaths, type PathColours, type PathEntry } from "../src/paths";
import type { Cell } from "../src/protocol";
import mapSource from "../src/kit/Map.svelte?raw";

const CELL = 40; // device pixels a cell: two characters of 20 by a line of 40, square
const COLS = 10;
const ROWS = 8;
const place = { w: CELL, h: CELL, ox: 0, oy: 0 };
const COLOURS: PathColours = { move: "#d0dce8", then: "#9fd8a8", line: "#e0b050" };
const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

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

/** The pixel at (x, y) of `c`: [r, g, b, a]. */
const pixel = (c: HTMLCanvasElement, x: number, y: number) => Array.from(c.getContext("2d")!.getImageData(Math.round(x), Math.round(y), 1, 1).data);
/** Cell (col, row)'s centre, in device pixels. */
const centre = (col: number, row: number): [number, number] => [(col + 0.5) * CELL, (row + 0.5) * CELL];
/** `px`'s colour is `hex`'s (to the anti-aliasing), opaque. */
function near(px: number[], hex: string): boolean {
  return px[3] === 255 && rgb(hex).every((v, i) => Math.abs(v - px[i]) <= 3);
}

describe("the paths, on a real canvas", () => {
  it("Drawn over a fighter: the path's colour over the fighter's cell, a dot on each step, a ring round the last, nothing beyond", () => {
    const path: PathEntry = { kind: "move", cells: [[2, 3], [3, 3], [4, 3], [5, 4]] };
    const lines = make(COLS * CELL, ROWS * CELL);
    expect(drawPaths(lines, place, [path], COLOURS)).toBe(true);
    // the map: a floor of grey cells, the fighter's label on the path's second cell, the paths' image over them
    const c = make(COLS * CELL, ROWS * CELL);
    const mc = new MapCanvas(c);
    mc.setup({ cw: CELL / 2, lh: CELL, ascent: 30, dpr: 1, font: "sans-serif", fontSize: 30 }, 2 * COLS, ROWS, [0, 0], "#000000");
    mc.ground = { under: make(COLS * CELL, ROWS * CELL), over: null, paths: lines };
    const floor: Cell = ["  ", "#808080", "#303030", 0];
    for (let r = 0; r < ROWS; r++) for (let col = 0; col < COLS; col++) mc.drawCell(col, r, col === 3 && r === 3 ? ["Zo", "#ffffff", "#1d1d1d", 1] : floor);
    expect(near(pixel(c, ...centre(3, 3)), COLOURS.move)).toBe(true); // over the label
    // a dot on each step: wider than the line (its half-width 0.05 of a cell), across it
    for (const [col, row] of [[3, 3], [4, 3]]) {
      const [x, y] = centre(col, row);
      expect(near(pixel(lines, x, y + 0.08 * CELL), COLOURS.move)).toBe(true);
      expect(pixel(lines, x, y + (DOT_R + 0.12) * CELL)[3]).toBe(0);
    }
    // the ring round the last cell's centre, hollow
    const [x, y] = centre(5, 4);
    for (const [dx, dy] of [[0, -1], [0, 1], [-1, 0], [1, 0]]) expect(near(pixel(lines, x + dx * RING_R * CELL, y + dy * RING_R * CELL), COLOURS.move)).toBe(true);
    expect(pixel(lines, x + 0.12 * CELL, y - 0.08 * CELL)[3]).toBe(0); // between the ring and the centre, off the step in
    // nothing outside the path's cells and their edges (a diagonal step's outline crosses the corner)
    const edge = 0.2 * CELL;
    const inside = (px: number, py: number) =>
      path.cells.some(([col, row]) => px >= col * CELL - edge && px < (col + 1) * CELL + edge && py >= row * CELL - edge && py < (row + 1) * CELL + edge);
    const d = lines.getContext("2d")!.getImageData(0, 0, lines.width, lines.height).data;
    let stray = 0;
    for (let py = 0; py < lines.height; py++) for (let px = 0; px < lines.width; px++) if (d[(py * lines.width + px) * 4 + 3] && !inside(px, py)) stray++;
    expect(stray).toBe(0);
  });

  it("Paths drawn in order: where a line and a move cross, the cell's centre is the move's colour", () => {
    const move: PathEntry = { kind: "move", cells: [[4, 1], [4, 2], [4, 3], [4, 4]] };
    const line: PathEntry = { kind: "line", cells: [[1, 3], [7, 3]] };
    for (const paths of [[move, line], [line, move]]) {
      const lines = make(COLS * CELL, ROWS * CELL);
      drawPaths(lines, place, paths, COLOURS);
      expect(near(pixel(lines, ...centre(4, 3)), COLOURS.move)).toBe(true);
      expect(near(pixel(lines, ...centre(2, 3)), COLOURS.line)).toBe(true); // a line: no dots, the colour along it
      expect(near(pixel(lines, centre(2, 3)[0], centre(2, 3)[1] + 0.08 * CELL), COLOURS.line)).toBe(false);
    }
  });

  it("nothing drawn without colours or paths, and the map repaints when the paths change", () => {
    const lines = make(COLS * CELL, ROWS * CELL);
    expect(drawPaths(lines, place, [], COLOURS)).toBe(false);
    expect(drawPaths(lines, place, [{ kind: "move", cells: [[1, 1], [2, 1]] }], undefined)).toBe(false);
    expect(mapSource).toContain("drawPaths(lines!, canvas!.place(), pathList, pathColours)");
    expect(mapSource).toContain("invalidate(changedBoxes(wasPaths, now, pathBox))"); // the old and new paths' cells
  });
});

describe("arrows along the paths", () => {
  const row = (n: number): [number, number][] => Array.from({ length: n + 1 }, (_, i) => [i * 10 + 5, 5]);

  it("A long move: a chevron in the middle of every third step from the second, pointing the way it goes", () => {
    const got = arrows(row(7), true, 10);
    expect(got.map(([x]) => x)).toEqual([20, 50]); // steps 1 and 4 (of 0..6), at their middles
    expect(got.every(([, , dx, dy]) => dx === 1 && dy === 0)).toBe(true);
  });

  it("A short move gets one, never on a dot; a line one per three cells", () => {
    expect(arrows(row(1), true, 10).map(([x]) => x)).toEqual([10]);
    expect(arrows(row(2), true, 10).map(([x]) => x)).toEqual([20]);
    expect(arrows([[5, 5], [95, 5]], false, 10).map(([x]) => x)).toEqual([20, 50, 80]);
    expect(arrows([[5, 5], [15, 5]], false, 10)).toHaveLength(1);
    const left = arrows([[95, 5], [5, 5]], false, 10);
    expect(left[0][2]).toBe(-1); // a line drawn the other way points the other way
  });
});
