/// <reference types="vite/client" />
// The side overlay (side-overlay): the sides and the controls drawn on their own canvas above every other, on a real
// canvas (@napi-rs/canvas, Skia), read back.
import { createCanvas, Path2D as SkiaPath2D } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { bloodStain } from "../src/bloodied";
import { ACTOR, CellGrid, FIGURE, FLOOR, LABEL, MapCanvas, SOLID } from "../src/grid";
import type { FigureEntry, IconShape } from "../src/icons";
import type { LivingEntry } from "../src/lying";
import type { Cell } from "../src/protocol";
import { CONTROL, SideOverlay, labelCell, type SideInputs, type SidePlace } from "../src/sideoverlay";
import mapSource from "../src/kit/Map.svelte?raw";

const CELL = 40; // device pixels a cell, square
const ASCENT = 30;
const [COLS, ROWS] = [6, 5];
const BLUE = "#56b4e9"; // the first side's colour
const FLOOR_BG = "#303030";
const BLOOD_FLOOR = "#5a0d0d"; // a cell under a pool: the ground's red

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

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const near = (px: number[], hex: string, slack = 6) => px[3] >= 250 && rgb(hex).every((v, i) => Math.abs(v - px[i]) <= slack);

/** The pixels of cell (`col`, `row`) of `c`, as [r, g, b, a] each. */
function cellPixels(c: HTMLCanvasElement, col: number, row: number, size = 1): number[][] {
  const d = c.getContext("2d")!.getImageData(col * CELL, row * CELL, size * CELL, size * CELL).data;
  const out: number[][] = [];
  for (let i = 0; i < d.length; i += 4) out.push([d[i], d[i + 1], d[i + 2], d[i + 3]]);
  return out;
}
const empty = (px: number[][]) => px.every((p) => p[3] === 0);
const dark = (p: number[]) => p[3] > 150 && p[0] < 70 && p[1] < 70 && p[2] < 70; // the keyline (a glow may tint it)

/** The map: `cells` ("col,row" to a cell) over floor cells, drawn on a MapCanvas (`stains`: its bloodied labels). */
function mapOf(cells: Record<string, Cell>, stains = new Map()): { canvas: HTMLCanvasElement; grid: CellGrid; mc: MapCanvas } {
  const canvas = make(COLS * CELL, ROWS * CELL);
  const mc = new MapCanvas(canvas);
  mc.setup({ cw: CELL / 2, lh: CELL, ascent: ASCENT, dpr: 1, font: "sans-serif", fontSize: 30 }, 2 * COLS, ROWS, [0, 0], "#000000");
  mc.stains = stains;
  const grid = new CellGrid();
  const rows: Cell[][] = [];
  for (let r = 0; r < ROWS; r++) {
    rows.push([]);
    for (let c = 0; c < COLS; c++) rows[r].push(cells[`${c},${r}`] ?? ["· ", "#606060", FLOOR_BG, FLOOR]);
  }
  grid.set(rows);
  mc.drawAll(grid);
  return { canvas, grid, mc };
}

/** The overlay drawn for `inp` over the map `mc`: its canvas. */
function overlayOf(mc: MapCanvas, inp: SideInputs): { canvas: HTMLCanvasElement; side: SideOverlay } {
  const canvas = make(COLS * CELL, ROWS * CELL);
  const side = new SideOverlay(canvas, make);
  const place: SidePlace = { at: mc.place(), rect: (c, r) => mc.cellRect(c, r), font: mc.glyphFont, ascent: mc.ascent, dpr: 1 };
  side.draw(inp, place);
  return { canvas, side };
}

const AI: LivingEntry = [2, 2, "aida", {}, "", BLUE, "Ai"];
const aidaCell = (flags = 0): Cell => ["Ai", "#7a2020", BLOOD_FLOOR, LABEL | SOLID | 1 | flags]; // her label as soiled

/** The cyclops's stand-in: a body square from 10 to 90 with an eye cut in it. */
const EYE: IconShape[] = [
  ["body", "rect", { x: 10, y: 10, width: 80, height: 80 }],
  ["cut", "circle", { cx: 50, cy: 50, r: 15 }],
];

function inputs(over: Partial<SideInputs>): SideInputs {
  return { on: true, living: [AI], figures: [], icons: {}, baselines: {}, grid: new CellGrid(), ...over };
}

describe("the sides", () => {
  it("Through the dirt: a label fully coated in blood on a blood pool gets its characters in its side colour with a keyline, over the stains", () => {
    const stains = new Map([["2,2", bloodStain(1)]]);
    const { canvas: map, grid, mc } = mapOf({ "2,2": aidaCell() }, stains);
    const { canvas, side } = overlayOf(mc, inputs({ grid, source: map }));
    expect(side.drawn.labels.get("aida")).toEqual([2, 2]);
    const px = cellPixels(canvas, 2, 2);
    expect(px.some((p) => near(p, BLUE))).toBe(true); // the characters, in the side's full colour
    expect(px.some(dark)).toBe(true); // the keyline round them
    // and the map under it is as soiled as before: the overlay is its own canvas
    expect(cellPixels(map, 2, 2).some((p) => near(p, BLUE))).toBe(false);
  });

  it("Through fog and shade: the label on the overlay is in its full side colour (the fog and the light are canvases under it)", () => {
    const { grid, mc } = mapOf({ "2,2": aidaCell() });
    const { canvas } = overlayOf(mc, inputs({ grid }));
    const px = cellPixels(canvas, 2, 2);
    expect(px.filter((p) => near(p, BLUE, 2)).length).toBeGreaterThan(20);
    expect(mapSource.indexOf('class="sides"')).toBeGreaterThan(mapSource.indexOf('class="light-glow"'));
    expect(mapSource.indexOf('class="sides"')).toBeGreaterThan(mapSource.indexOf('class="fog"'));
  });

  it("A figure: the cyclops's outline in its side colour, nothing in the cells around it", () => {
    const cells: Record<string, Cell> = {};
    for (let r = 1; r <= 3; r++) for (let c = 1; c <= 3; c++) cells[`${c},${r}`] = ["  ", BLUE, FLOOR_BG, FIGURE | SOLID];
    const { grid, mc } = mapOf(cells);
    const fig: FigureEntry = [1, 1, 3, "cyclops", "eye", BLUE];
    const living: LivingEntry[] = [[1, 1, "cyclops", {}, "", BLUE, "Cy"]];
    const { canvas, side } = overlayOf(mc, inputs({ grid, living, figures: [fig], icons: { eye: EYE } }));
    expect(side.drawn.figures.has("cyclops")).toBe(true);
    expect(side.drawn.labels.size).toBe(0); // a figure, not a label
    const foot = cellPixels(canvas, 1, 1, 3);
    expect(foot.some((p) => near(p, BLUE))).toBe(true); // the coloured edge
    expect(foot.some(dark)).toBe(true); // the keyline
    expect(foot.some((p) => p[3] > 0 && p[3] < 140)).toBe(true); // the faint fill
    for (const [c, r] of [[0, 0], [4, 1], [0, 3], [2, 4], [4, 4]]) expect(empty(cellPixels(canvas, c, r))).toBe(true);
  });

  it("The dead get none: a body (a figure or a label not in `living`) draws nothing", () => {
    const { grid, mc } = mapOf({ "4,3": ["Zo", "#9e9e9e", FLOOR_BG, LABEL], "1,1": ["  ", "#9e9e9e", FLOOR_BG, FIGURE] });
    const body: FigureEntry = [1, 1, 1, "dead", "eye", "#9e9e9e"];
    const { canvas, side } = overlayOf(mc, inputs({ grid, living: [], figures: [body], icons: { eye: EYE } }));
    expect(side.drawn.labels.size + side.drawn.figures.size).toBe(0);
    expect(empty(cellPixels(canvas, 4, 3))).toBe(true);
    expect(empty(cellPixels(canvas, 1, 1))).toBe(true);
  });

  it("Off: no label and no figure", () => {
    const { canvas: map, grid, mc } = mapOf({ "2,2": aidaCell() });
    const { canvas, side } = overlayOf(mc, inputs({ grid, on: false, source: map }));
    expect(side.drawn.labels.size).toBe(0);
    expect(empty(cellPixels(canvas, 0, 0, Math.max(COLS, ROWS)))).toBe(true);
  });

  it("A label follows its fighter through a motion's frame: the SOLID label cell with the same characters", () => {
    const { grid } = mapOf({ "3,2": aidaCell() }); // the frame moved her a cell east; `living` still says 2,2
    expect(labelCell(grid, AI)).toEqual([3, 2]);
  });
});

describe("the controls", () => {
  it("The actor in the fog: the overlay off leaves them to the world (nothing on top); on, their highlighted cell", () => {
    const actor: Cell = ["Ai", FLOOR_BG, BLUE, LABEL | SOLID | CONTROL | ACTOR | 1]; // reversed: the side's colour behind
    const other: Cell = ["Zo", "#e8743b", FLOOR_BG, LABEL | SOLID | 1];
    const { canvas: map, grid, mc } = mapOf({ "2,2": actor, "4,2": other });
    const zoie: LivingEntry = [4, 2, "zoie", {}, "", "#e8743b", "Zo"];
    const { canvas, side } = overlayOf(mc, inputs({ grid, on: false, living: [AI, zoie], source: map }));
    expect(side.drawn.controls).toEqual([]); // off: shaded and fogged with everyone (an AI's turn)
    expect(empty(cellPixels(canvas, 2, 2))).toBe(true);
    expect(empty(cellPixels(canvas, 4, 2))).toBe(true);
    // the overlay on: Zoie's label in her colour, the actor's cell still the map's (no label over it)
    const on = overlayOf(mc, inputs({ grid, living: [AI, zoie], source: map }));
    expect(on.side.drawn.labels.has("aida")).toBe(false);
    expect(on.side.drawn.labels.has("zoie")).toBe(true);
    expect(on.side.drawn.controls).toEqual([[2, 2]]);
    expect(cellPixels(on.canvas, 2, 2)).toEqual(cellPixels(map, 2, 2)); // the map's own drawing, whole
  });

  it("An aim through flames: the aim's cells are drawn on the overlay (the flames' canvas is under it)", () => {
    const aim: Cell = ["· ", "#606060", "#5a3a1a", FLOOR | CONTROL]; // the aim's tint on a bare floor cell
    const { canvas: map, grid, mc } = mapOf({ "3,1": aim, "4,1": aim });
    const { canvas, side } = overlayOf(mc, inputs({ grid, on: false, living: [], source: map }));
    expect(side.drawn.controls).toEqual([[3, 1], [4, 1]]);
    expect(cellPixels(canvas, 3, 1).every((p) => p[3] > 100)).toBe(true);
    expect(empty(cellPixels(canvas, 1, 1))).toBe(true);
    expect(mapSource.indexOf('class="sides"')).toBeGreaterThan(mapSource.indexOf('class="effects"'));
  });

  it("The paths' lines go on top whole, the overlay on or off", () => {
    const { grid, mc } = mapOf({});
    const paths = make(COLS * CELL, ROWS * CELL);
    const g = paths.getContext("2d")!;
    g.fillStyle = "#ffffff";
    g.fillRect(0, CELL * 2 + 18, COLS * CELL, 4);
    const { canvas } = overlayOf(mc, inputs({ grid, on: false, living: [], paths }));
    expect(cellPixels(canvas, 1, 2).some((p) => p[3] === 255)).toBe(true);
  });
});
