// The map's cell grid: a whole map taken, patches applied cell by cell.
import { describe, expect, it } from "vitest";
import { BLOCKS, CellGrid, GUIDE_BASELINE, LINES, MapCanvas, SHADES, dotSize, drawGuides, lineWidth, shadeLit } from "../src/grid";
import { baselineY, type FigureEntry } from "../src/icons";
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

describe("box-drawing lines as rectangles (walls, a joined counter)", () => {
  function drawn(cells: [number, number, string][]) {
    const fills: number[][] = [];
    const ctx = {
      fillStyle: "",
      globalAlpha: 1,
      fillRect(x: number, y: number, w: number, h: number) {
        if (this.fillStyle === "#ffffff") fills.push([x, y, x + w, y + h]);
      },
      drawImage() {
        throw new Error("a line is no font glyph");
      },
    };
    const mc = new MapCanvas({ getContext: () => ctx, style: {}, width: 0, height: 0 } as unknown as HTMLCanvasElement);
    mc.setup({ cw: 9.85, lh: 19.7, ascent: 15, dpr: 1.25, font: "Fira Code", fontSize: 16 }, 20, 4, [0, 0], "#000000", 2);
    for (const [x, y, g] of cells) mc.drawCell(x, y, [g, "#ffffff", "#000000", 0]);
    return fills;
  }
  it("every box character the tilesets use is drawn", () => {
    for (const c of "─━│┃┌┏┐┓└┗┘┛├┣┤┫┬┳┴┻┼╋═║╔╗╚╝╠╣╤╦╩╫╬") expect(LINES[c], c).toBeDefined();
  });
  it("a wall's ══ over two cells: two unbroken lines, at the same height in each", () => {
    const f = drawn([[1, 1, "══"], [2, 1, "══"]]);
    expect(f.length).toBe(8); // two lines a character, four characters
    const rows = [...new Set(f.map((r) => `${r[1]},${r[3]}`))];
    expect(rows.length).toBe(2); // two heights only: the lines carry on
    for (const row of rows) {
      const segs = f.filter((r) => `${r[1]},${r[3]}` === row).sort((a, b) => a[0] - b[0]);
      for (let i = 1; i < segs.length; i++) expect(segs[i][0]).toBe(segs[i - 1][2]); // each starts where the last ends
    }
  });
  it("a heavy ┏: twice the light width, its corner closed", () => {
    const light = lineWidth(9.85 * 1.25);
    const [h, v] = drawn([[1, 1, "┏ "]]);
    expect(h[3] - h[1]).toBe(2 * light);
    expect(v[2] - v[0]).toBe(2 * light);
    expect(h[0]).toBe(v[0]); // the horizontal starts at the vertical's outer edge
    expect(v[1]).toBe(h[1]); // the vertical starts at the horizontal's top
  });
});

describe("guides over a map (icon-preview)", () => {
  it('Scenario "The grid and a baseline": the cell edges and one baseline across a size-2 figure at its bottom row\'s', async () => {
    const { createCanvas } = await import("@napi-rs/canvas");
    const [W, H, ASCENT] = [20, 24, 18]; // a cell's device pixels and a line's baseline from its top
    const [cols, rows] = [4, 3];
    const canvas = createCanvas(cols * W, rows * H);
    const g = canvas.getContext("2d") as unknown as CanvasRenderingContext2D;
    const fig: FigureEntry = [1, 0, 2, "wyrm", "dragon", "#e03020"];
    drawGuides(g, { w: W, h: H, ox: 0, oy: 0 }, cols, rows, [fig], ASCENT);
    const at = (x: number, y: number) => Array.from(canvas.getContext("2d").getImageData(x, y, 1, 1).data);
    const lit = (x: number, y: number) => at(x, y)[3] > 0;
    const magenta = (x: number, y: number) => {
      const [r, gr, b, a] = at(x, y);
      return a === 255 && r === 255 && gr === 0 && b === 255;
    };
    // the grid: every cell edge (the last ones inside the canvas), nothing inside a cell
    for (const x of [0, W, 2 * W, 3 * W, cols * W - 1]) expect(lit(x, 5)).toBe(true);
    for (const y of [0, H, 2 * H, rows * H - 1]) expect(lit(5, y)).toBe(true);
    expect(lit(W / 2, H / 2)).toBe(false);
    // the baseline: the bottom row's (row 1), its ascent down, across the footprint's two cells only
    const y = H + ASCENT;
    expect(y).toBe(Math.round(baselineY({ w: W, h: H, ox: 0, oy: 0 }, fig, ASCENT)));
    for (const x of [W + 3, 2 * W + 5, 3 * W - 2]) expect(magenta(x, y)).toBe(true);
    expect(magenta(W - 3, y)).toBe(false);
    expect(magenta(3 * W + 3, y)).toBe(false);
    expect(magenta(W + 3, y - 1) || magenta(W + 3, y + 1)).toBe(false); // one device pixel
    expect(GUIDE_BASELINE).toBe("#ff00ff");
  });
});
