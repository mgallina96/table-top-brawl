// The 3D view's pure parts (web-map-3d): the standing cells' quads, the cards, the picking's cells. The scene on a
// GPU is what the `web` Playwright tests check (tests/test_web_map_3d.py); here, plain arrays and a real canvas
// (@napi-rs/canvas) for the cards' ink.
import { createCanvas, Path2D as SkiaPath2D } from "@napi-rs/canvas";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { MakeCanvas } from "../src/icons";
import type { Cell } from "../src/protocol";
import { cardCanvas, cardsOf, inkAt, PERSON_CELLS } from "../src/map3d/cards";
import { atlasU, faceAtlas, FACE_PX } from "../src/map3d/faces";
import { floorCell, textPlace } from "../src/map3d/pick";
import { buildSolids, CUT_HEIGHT, drawnHeight, LIT_OUT, type Shape, type Solids } from "../src/map3d/solids";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const TABLE: Shape = [0.4, 0.1, "plank", "#d09a5c", "#3b2814"];
const WALL: Shape = [1.15, 0, "stone", "#9e9e9e", "#202326"];
const LAMP: Shape = [1.15, 0, "plain", "#ffd36b", "#202326"];

/** A window of `rows` (one string a row: "." flat, a digit k for shapes[k - 1]) at `at`. */
function solids(shapes: Shape[], rows: string[], at: [number, number] = [0, 0]): Solids {
  return { at, shapes, cells: rows.map((r) => [...r].map((ch) => (ch === "." ? 0 : Number(ch)))) };
}

describe("standing cells", () => {
  it("A row of tables: one top over the three, inset at its ends and long edges only, no side between them", () => {
    const { tops, sides } = buildSolids(solids([TABLE], [".....", ".111.", "....."]));
    expect(tops).toHaveLength(1);
    const xs = tops[0].p.map((p) => p[0]);
    const zs = tops[0].p.map((p) => p[2]);
    expect(Math.min(...xs)).toBeCloseTo(1.1);
    expect(Math.max(...xs)).toBeCloseTo(3.9);
    expect(Math.min(...zs)).toBeCloseTo(1.1);
    expect(Math.max(...zs)).toBeCloseTo(1.9);
    expect(tops[0].p.every((p) => p[1] === 0.4)).toBe(true);
    // the sides: three south, three north, one at each end; none on x = 2 or x = 3 (between two tables)
    expect(sides).toHaveLength(8);
    const across = (q: { p: number[][] }) => q.p[0][0] === q.p[1][0]; // an east or west side
    expect(sides.filter(across).map((q) => q.p[0][0])).toEqual([1.1, 3.9].map((x) => expect.closeTo(x)));
  });

  it("A lamp in a wall: no side between the lamp and the walls", () => {
    const s = solids([WALL, LAMP], ["121", "..."]);
    const { sides } = buildSolids(s);
    const across = sides.filter((q) => q.p[0][0] === q.p[1][0]); // the east and west sides
    expect(across.map((q) => q.p[0][0]).sort()).toEqual([0, 3]); // the wall's two ends only
    expect(sides.filter((q) => q.cell[0] === 1).every((q) => q.p[0][0] !== q.p[1][0])).toBe(true);
  });

  it("The arena's south wall: 0.28 tall, its north wall 1.15", () => {
    const rows = ["1111", "1..1", "1..1", "1111"];
    const s = solids([WALL], rows);
    for (let c = 0; c < 4; c++) expect(drawnHeight(s, c, 0)).toBe(1.15);
    for (let c = 1; c < 3; c++) expect(drawnHeight(s, c, 3)).toBe(CUT_HEIGHT);
    expect(drawnHeight(s, 0, 3)).toBe(1.15); // a corner: the wall north of it as tall
    const { tops } = buildSolids(s);
    const south = tops.filter((q) => q.cell[1] === 3 && q.cell[0] === 1);
    expect(south[0].p[0][1]).toBe(CUT_HEIGHT);
  });

  it("A lamp's light on a wall: the south side is lit as the floor before it, the north side as the floor behind", () => {
    const { sides } = buildSolids(solids([WALL], ["...", ".1.", "...", "...", "..."], [0, 0]));
    const south = sides.find((q) => q.shade[2] === 0.95)!;
    const north = sides.find((q) => q.shade[2] === 0.5)!;
    expect(south.lit.every(([, z]) => z === 2 + LIT_OUT)).toBe(true); // in the cell south of the wall (row 2)
    expect(north.lit.every(([, z]) => z === 1 - LIT_OUT)).toBe(true); // in the cell north of it (row 0)
  });

  it("A glowing cell is drawn at least OWN lit, the others not", () => {
    const { tops } = buildSolids(solids([WALL, LAMP], ["121"]), new Set(["1,0"]));
    expect(tops.map((q) => q.own > 0)).toEqual([false, true, false]);
  });

  it("The faces' atlas: one pattern a shape, side by side", () => {
    const atlas = faceAtlas([WALL, TABLE], make);
    expect([atlas.width, atlas.height]).toEqual([FACE_PX * 2, FACE_PX]);
    expect(atlasU(1, 2, 0)).toBeCloseTo(0.5, 1);
    expect(atlasU(1, 2, 1)).toBeLessThanOrEqual(1);
  });
});

describe("cards", () => {
  const realPath = (globalThis as { Path2D?: unknown }).Path2D;
  beforeAll(() => {
    (globalThis as { Path2D?: unknown }).Path2D = SkiaPath2D; // the shapes' paths, as a browser makes them
  });
  afterAll(() => {
    (globalThis as { Path2D?: unknown }).Path2D = realPath;
  });
  const cells: Cell[][] = [[["  ", "#000", "#000", 0], ["Lu", "#e06c75", "#000", 0]]];

  it("Two fighters and a dragon: three cards, the dragon's 3 cells wide, the others 1.45 tall, each tagged", () => {
    const living: [number, number, string?, undefined?, string?, string?, string?][] = [
      [2, 2, "a", undefined, "", "#5ab0e0", "Ai"],
      [4, 2, "b", undefined, "", "#e06c75", "Zo"],
      [6, 6, "d", undefined, "", "#c678dd", "Dr"],
    ];
    const cards = cardsOf(living, [], [[6, 6, 3, "d", "dragon", "#c678dd"]], cells);
    expect(cards).toHaveLength(3);
    const dragon = cards.find((c) => c.key === "d")!;
    expect([dragon.w, dragon.size, dragon.icon]).toEqual([3, 3, "dragon"]);
    for (const c of cards.filter((c) => c.key !== "d")) expect([c.h, c.icon]).toEqual([PERSON_CELLS, null]);
    expect(cards.map((c) => [c.tag, c.label])).toEqual([
      [true, "Ai"],
      [true, "Zo"],
      [true, "Dr"],
    ]);
  });

  it("A body: lies flat on its cell, no tag, its label and colour from the cells", () => {
    const [body] = cardsOf([], [[1, 0, "z", -1]], [], cells);
    expect(body).toMatchObject({ key: "z", cell: [1, 0], lying: true, tag: false, label: "Lu", colour: "#e06c75", side: -1 });
  });

  it("A card's ink: the person shape has ink at its middle, none in its corners", () => {
    const [card] = cardsOf([[0, 0, "a", undefined, "", "#5ab0e0", "Ai"]], [], [], cells);
    const picture = cardCanvas(card, {}, make);
    expect(inkAt(picture, 0.5, 0.6)).toBe(true);
    expect(inkAt(picture, 0.02, 0.98)).toBe(false);
    expect(inkAt(picture, 1.5, 0.5)).toBe(false);
  });
});

describe("the mouse", () => {
  it("A click on a cell: offset (4, 1), window corner (10, 0) in the node's cells (2, 2): column 8, row 3", () => {
    // the node's cells start at the window's corner, so the map's cell (12, 2) is the node's (2, 2)
    const node: [number, number] = [12 - 10, 2 - 0];
    expect(textPlace(node, [4, 1], 2)).toEqual([8, 3]);
  });

  it("The floor's cell under a point, none outside the window", () => {
    const win: [number, number, number, number] = [1, 1, 10, 6];
    expect(floorCell(2.5, 3.2, win)).toEqual([2, 3]);
    expect(floorCell(0.5, 3.2, win)).toBeNull();
    expect(floorCell(11.01, 3, win)).toBeNull();
  });
});
