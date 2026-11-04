// The map's cell grid: a whole map taken, patches applied cell by cell.
import { describe, expect, it } from "vitest";
import { BLOCKS, CellGrid, MapCanvas, SHADES, dotSize, shadeLit } from "../src/grid";
import type { Cell } from "../src/protocol";

const floor: Cell = ["· ", "#3e444a", "#1d1d1d", 0];
const wall: Cell = ["══", "#a0645a", "#2b1d1a", 0];

describe("the cell grid", () => {
  it("takes a whole map and keeps its own copy", () => {
    const rows = [[floor, wall]];
    const grid = new CellGrid();
    grid.set(rows);
    rows[0][0] = wall;
    expect(grid.at(0, 0)).toEqual(floor);
    expect(grid.at(5, 5)).toBeUndefined();
  });

  it("applies a patch cell by cell and says which cells really changed", () => {
    const grid = new CellGrid();
    grid.set([
      [floor, floor],
      [floor, wall],
    ]);
    const changed = grid.apply([
      [1, 0, "Ai", "#1d3a4f", "#56b4e9", 1],
      [1, 1, ...wall], // the same as before: not a change
      [9, 9, ...wall], // outside the grid: ignored
    ]);
    expect(changed).toEqual([[1, 0, "Ai", "#1d3a4f", "#56b4e9", 1]]);
    expect(grid.at(1, 0)).toEqual(["Ai", "#1d3a4f", "#56b4e9", 1]);
    expect(grid.at(1, 1)).toEqual(wall);
  });
});

describe("block elements as rectangles (no seam between cells or rows)", () => {
  it("the table: halves, eighths, quadrants (the shades are dots, not rectangles)", () => {
    expect(BLOCKS["▄"]).toEqual([[0, 0.5, 1, 1, 1]]);
    expect(BLOCKS["▉"]).toEqual([[0, 0, 7 / 8, 1, 1]]);
    expect(BLOCKS["▏"]).toEqual([[0, 0, 1 / 8, 1, 1]]);
    expect(BLOCKS["░"]).toBeUndefined();
    expect(BLOCKS["▒"]).toBeUndefined();
    expect(BLOCKS["▓"]).toBeUndefined();
    expect(BLOCKS["▟"]!.length).toBe(3);
  });
  it("a sofa's ▄▄ fills the lower half of the cell edge to edge, to the line's bottom", () => {
    const fills: { style: string; rect: number[] }[] = [];
    const ctx = {
      fillStyle: "",
      globalAlpha: 1,
      fillRect(x: number, y: number, w: number, h: number) {
        fills.push({ style: this.fillStyle, rect: [x, y, x + w, y + h] });
      },
      drawImage() {
        throw new Error("a block is no font glyph");
      },
    };
    const canvas = { getContext: () => ctx, style: {}, width: 0, height: 0 } as unknown as HTMLCanvasElement;
    const mc = new MapCanvas(canvas);
    const m = { cw: 9.85, lh: 19.7, ascent: 15, dpr: 1.25, font: "Fira Code", fontSize: 16 };
    mc.setup(m, 10, 3, [0, 0], "#000000", 2);
    mc.drawCell(1, 1, ["▄▄", "#ffffff", "#000000", 0]);
    const ink = fills.filter((f) => f.style === "#ffffff").map((f) => f.rect);
    const [cellBg] = fills.filter((f) => f.style === "#000000").map((f) => f.rect);
    expect(ink.length).toBe(2);
    expect(ink[0][0]).toBe(cellBg[0]); // from the cell's left edge
    expect(ink[0][2]).toBe(ink[1][0]); // the two characters meet
    expect(ink[1][2]).toBe(cellBg[2]); // to its right edge
    expect(ink[0][3]).toBe(cellBg[3]); // down to the line's bottom
  });
});

describe("shades dotted as Windows Terminal dots them", () => {
  const lit = (level: number) =>
    [0, 1].map((y) => [0, 1, 2, 3].map((x) => (shadeLit(level, x, y) ? "#" : ".")).join(""));
  it("░ two dots in 4 x 2, the row below shifted by two (a diagonal), ▒ a checkerboard, ▓ the inverse of ░", () => {
    expect(lit(25)).toEqual(["#...", "..#."]);
    expect(lit(50)).toEqual(["#.#.", ".#.#"]);
    expect(lit(75)).toEqual([".###", "##.#"]);
    expect(Object.keys(SHADES)).toEqual(["░", "▒", "▓"]);
  });
  it("a dot is a device pixel at the usual sizes, more on a big cell", () => {
    expect(dotSize(9.85, 19.7)).toBe(1);
    expect(dotSize(24.6, 49.2)).toBe(2);
  });
});
