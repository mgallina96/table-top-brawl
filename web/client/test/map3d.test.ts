// The 3D view's pure parts (web-map-3d): the standing cells' quads, the cards, the picking's cells. The scene on a
// GPU is what the `web` Playwright tests check (tests/test_web_map_3d.py); here, plain arrays and a real canvas
// (@napi-rs/canvas) for the cards' ink.
import { createCanvas, Path2D as SkiaPath2D } from "@napi-rs/canvas";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { MakeCanvas } from "../src/icons";
import type { Cell } from "../src/protocol";
import { BODY_COLOUR, bodyRows, BORDER_PX, borderCanvas, cardCanvas, cardSide, chestLabel, cardsOf, CHEST_W, inkAt, inkBox, looksOf, PERSON_CELLS, PLATE, PORTRAIT_PX, type Card, type Portrait } from "../src/map3d/cards";
import { type Cover, stainKey } from "../src/bloodied";
import type { FigureEntry, IconShape } from "../src/icons";

import type { LivingEntry, LyingEntry } from "../src/lying";
import { atlasU, faceAtlas, FACE_PX } from "../src/map3d/faces";
import { floorCell } from "../src/map3d/pick";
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

  it("Two fighters and a dragon: three cards, the dragon's 3 cells wide, the others 1.45 tall, each labelled", () => {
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
    // each label on its chest: the plate on every picture
    for (const c of cards) expect(count(cardCanvas(c, { dragon: DRAGON }, make), PLATE)).toBeGreaterThan(50);
  });

  it('Scenario "A ghoul": a one-cell humanoid drawn as an icon is as tall as a person', () => {
    const living: LivingEntry[] = [[0, 0, "g", undefined, "", "#5ab0e0", "G1"], [2, 0, "b", undefined, "", "#5ab0e0", "B1"]];
    const figures: FigureEntry[] = [[0, 0, 1, "g", "ghoul", "#5ab0e0"], [2, 0, 1, "b", "blobling", "#5ab0e0"]];
    const [ghoul, blob] = cardsOf(living, [], figures, [], false, false, ["g"]);
    expect([ghoul.h, blob.h]).toEqual([PERSON_CELLS, 1]);
  });

  it("A body: lies flat on its cell, no tag, its label and colour from the cells, printed on its chest", () => {
    const [body] = cardsOf([], [[1, 0, "z", -1]], [], cells);
    expect(body).toMatchObject({ key: "z", cell: [1, 0], lying: true, tag: false, label: "Lu", colour: "#e06c75", side: -1, actor: false });
    expect(count(cardCanvas(body, {}, make), PLATE)).toBeGreaterThan(50);
  });

  it("A card's ink: the person shape has ink at its middle, none in its corners", () => {
    const [card] = cardsOf([[0, 0, "a", undefined, "", "#5ab0e0", "Ai"]], [], [], cells);
    const picture = cardCanvas(card, {}, make);
    expect(inkAt(picture, 0.5, 0.6)).toBe(true);
    expect(inkAt(picture, 0.02, 0.98)).toBe(false);
    expect(inkAt(picture, 1.5, 0.5)).toBe(false);
  });
});

/** Whether `data`'s pixel at `i` is `rgb` (opaque, within one step). */
function isInk(data: Uint8ClampedArray, i: number, rgb: number[]): boolean {
  return data[i + 3] > 250 && rgb.every((v, k) => Math.abs(data[i + k] - v) <= 1);
}

const rgbOf = (hex: string): number[] => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const pixels = (c: HTMLCanvasElement): Uint8ClampedArray => c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;

/** How many of `canvas`'s pixels are `hex` (opaque), or within `box` [x, y, w, h] only. */
function count(canvas: HTMLCanvasElement, hex: string, box?: [number, number, number, number]): number {
  const [x0, y0, w, h] = box ?? [0, 0, canvas.width, canvas.height];
  const data = canvas.getContext("2d")!.getImageData(x0, y0, w, h).data;
  const want = rgbOf(hex);
  let n = 0;
  for (let i = 0; i < data.length; i += 4) if (isInk(data, i, want)) n++;
  return n;
}

/** The widest run of `hex` pixels in any row of `canvas`. */
function widest(canvas: HTMLCanvasElement, hex: string): number {
  const { width: w, height: h } = canvas;
  const data = pixels(canvas);
  const want = rgbOf(hex);
  let best = 0;
  for (let y = 0; y < h; y++) {
    let run = 0;
    for (let x = 0; x < w; x++) {
      run = isInk(data, (y * w + x) * 4, want) ? run + 1 : 0;
      best = Math.max(best, run);
    }
  }
  return best;
}

const same = (a: HTMLCanvasElement, b: HTMLCanvasElement): boolean => Buffer.from(pixels(a)).equals(Buffer.from(pixels(b)));

const DRAGON: IconShape[] = [["body", "circle", { cx: 50, cy: 50, r: 46 }]];
/** The pixels a stain changed, `clean`'s picture against `soiled`'s: where, and their new colours. */
function changed(clean: HTMLCanvasElement, soiled: HTMLCanvasElement): { x: number; y: number; was: number[]; now: number[] }[] {
  const [a, b] = [pixels(clean), pixels(soiled)];
  const out = [];
  for (let i = 0; i < a.length; i += 4) {
    if (a[i + 3] !== b[i + 3]) throw new Error("a stain changed the picture's shape");
    const [was, now] = [a, b].map((d) => [d[i], d[i + 1], d[i + 2]]);
    if (was.some((v, k) => v !== now[k])) out.push({ x: (i / 4) % clean.width, y: Math.floor(i / 4 / clean.width), was, now });
  }
  return out;
}
const isRed = ([r, g, b]: number[]) => r > 50 && r > 2.5 * g && r > 2 * b;
const ACTOR = 4096;

describe("cards soiled and labelled (map-3d-cards)", () => {
  const realPath = (globalThis as { Path2D?: unknown }).Path2D;
  beforeAll(() => {
    (globalThis as { Path2D?: unknown }).Path2D = SkiaPath2D;
  });
  afterAll(() => {
    (globalThis as { Path2D?: unknown }).Path2D = realPath;
  });
  /** A 10 x 10 grid of empty cells, `actor` (a [col, row]) flagged ACTOR. */
  const grid = (actor?: [number, number]): Cell[][] =>
    Array.from({ length: 10 }, (_, r) => Array.from({ length: 10 }, (_, c): Cell => ["  ", "#000", "#000", actor && actor[0] === c && actor[1] === r ? ACTOR : 0]));
  const fighter = (soil: Record<string, number> | undefined, material = "", key = "a", at: [number, number] = [2, 2], label = "Ai", colour = "#5ab0e0"): LivingEntry =>
    [at[0], at[1], key, soil, material, colour, label] as unknown as LivingEntry;
  const one = (living: LivingEntry[], gore = true): Card => cardsOf(living, [], [], grid(), gore)[0];

  it("A bloodied card: the blood's reds over the ink, the corners outside it empty, its stain named", () => {
    const card = one([fighter({ blood: 0.5 })]);
    expect(card.stain && stainKey(card.stain)).toMatch(/^blood8\|/);
    const p = cardCanvas(card, {}, make);
    const found = changed(cardCanvas({ ...card, stain: null }, {}, make), p);
    expect(found.filter(({ now }) => isRed(now)).length / found.length).toBeGreaterThan(0.7); // the rest: a red still blue at a patch's edge
    const corners = [
      [0, 0],
      [p.width - 1, 0],
      [0, p.height - 1],
      [p.width - 1, p.height - 1],
    ];
    for (const [x, y] of corners) expect(p.getContext("2d")!.getImageData(x, y, 1, 1).data[3]).toBe(0);
  });

  it("Oil, not blood: the blotches in the oil's colour, no red", () => {
    const card = one([fighter({ blood: 0.3 }, "oil:#1a4fd0", "a", [2, 2], "Ai", "#e0c040")]);
    const found = changed(cardCanvas({ ...card, stain: null }, {}, make), cardCanvas(card, {}, make));
    expect(found.filter(({ now: [r, , b] }) => b > 2 * r).length / found.length).toBeGreaterThan(0.7);
    expect(found.filter(({ now }) => isRed(now))).toEqual([]);
  });

  it("Char: the burnt coat's char over the ink", () => {
    const card = one([fighter({ burnt: 0.5 })]);
    const found = changed(cardCanvas({ ...card, stain: null }, {}, make), cardCanvas(card, {}, make));
    expect(found.filter(({ now }) => Math.max(...now) < 80).length / found.length).toBeGreaterThan(0.5);
  });

  it("Gore off: the clean card's picture, no stain", () => {
    const soiled = one([fighter({ blood: 0.5 })], false);
    expect(soiled.stain).toBeNull();
    expect(same(cardCanvas(soiled, {}, make), cardCanvas(one([fighter(undefined)], false), {}, make))).toBe(true);
  });

  it("A body keeps its soil: a blood coat of level 4 of 8, lying flat", () => {
    const cells = grid();
    cells[2][2] = ["Zo", "#e06c75", "#000", 0];
    const lying = [[2, 2, "z", 1, { blood: 0.25 }, ""]] as unknown as LyingEntry[];
    const [body] = cardsOf([], lying, [], cells, true);
    expect(body.lying).toBe(true);
    expect(body.stain?.coats).toEqual([{ soil: "blood", level: 4 }]);
  });

  it("Soiled while acting: the actor's card keeps its stain, as once another acts", () => {
    const living = [fighter({ blood: 0.5 }), fighter(undefined, "", "b", [5, 5], "Zo", "#e06c75")];
    const acting = cardsOf(living, [], [], grid([2, 2]), true);
    expect([acting[0].actor, acting[0].stain?.coats, acting[1].actor]).toEqual([true, [{ soil: "blood", level: 8 }], false]);
    const next = cardsOf(living, [], [], grid([5, 5]), true);
    expect([next[0].actor, next[0].stain?.coats, next[1].actor]).toEqual([false, [{ soil: "blood", level: 8 }], true]);
  });

  it("A figure acting: any cell of its footprint flagged ACTOR marks it", () => {
    const [dragon] = cardsOf([fighter(undefined, "", "d", [6, 6], "Dr", "#c678dd")], [], [[6, 6, 3, "d", "dragon", "#c678dd"]], grid([8, 7]), true);
    expect(dragon.actor).toBe(true);
  });

  it("The same blotches: a card built twice from the same node is the same, pixel for pixel", () => {
    const node = [fighter({ blood: 0.4, poison: 0.2 })];
    expect(same(cardCanvas(one(node), {}, make), cardCanvas(one(node), {}, make))).toBe(true);
  });

  it("Printed: the plate and the label's letters in the side's colour on the chest, none on the legs", () => {
    const card = one([fighter(undefined)], false);
    const p = cardCanvas(card, {}, make);
    const plate = Math.round(CHEST_W * (p.width / card.w));
    const chest: [number, number, number, number] = [Math.round(p.width / 2 - plate / 2), Math.round(p.height * 0.25), plate, Math.round(p.height * 0.3)];
    expect(count(p, PLATE, chest)).toBeGreaterThan(100);
    expect(count(p, "#5ab0e0", chest)).toBeGreaterThan(5);
    expect(count(p, PLATE, [0, Math.round(p.height * 0.75), p.width, Math.round(p.height * 0.25)])).toBe(0);
  });

  it("A dragon's label: the plate 0.5 of a cell wide, as a person's", () => {
    const living = [fighter(undefined, "", "d", [6, 6], "Dr", "#c678dd"), fighter(undefined)];
    const [dragon, person] = cardsOf(living, [], [[6, 6, 3, "d", "dragon", "#c678dd"]], grid(), false);
    const [pd, pp] = [cardCanvas(dragon, { dragon: DRAGON }, make), cardCanvas(person, {}, make)];
    expect(widest(pd, PLATE) / (pd.width / dragon.w)).toBeCloseTo(CHEST_W, 1);
    expect(widest(pp, PLATE) / (pp.width / person.w)).toBeCloseTo(CHEST_W, 1);
  });

  it('Scenario "The label stays readable": the plate and its letters are the clean card\'s, stains round it', () => {
    const card = one([fighter({ blood: 0.5, acid: 0.5 })]);
    const clean = cardCanvas({ ...card, stain: null }, {}, make);
    const [x, y, w, h] = chestLabel(clean.getContext("2d")!, clean.width, clean.height, card)!;
    const found = changed(clean, cardCanvas(card, {}, make));
    expect(found.length).toBeGreaterThan(500);
    expect(found.filter((p) => p.x >= x && p.x < x + w && p.y >= y && p.y < y + h)).toEqual([]);
  });
});

describe("bodies on one cell", () => {
  it('Scenario "Stepped on": a covered body has a card of its own, with its own label, beside who stands there', () => {
    const cells = Array.from({ length: 5 }, () => Array.from({ length: 5 }, (): Cell => ["Dr", "#00f", "#000", 0]));
    const cards = cardsOf([[2, 2, "dr"]], [[2, 2, "ar", 1, { blood: 0.5 }, "", "Ar"]], [], cells, true);
    expect(cards.map((c) => [c.key, c.label, c.lying, c.cell])).toEqual([["dr", "Dr", false, [2, 2]], ["ar", "Ar", true, [2, 2]]]);
    expect(cards[1].colour).toBe(BODY_COLOUR);
    expect(cards[1].stain).not.toBeNull();
  });
});

describe("portraits (fighter-portraits)", () => {
  const realPath = (globalThis as { Path2D?: unknown }).Path2D;
  beforeAll(() => {
    (globalThis as { Path2D?: unknown }).Path2D = SkiaPath2D;
  });
  afterAll(() => {
    (globalThis as { Path2D?: unknown }).Path2D = realPath;
  });
  const [BLUE, INK, WHITE] = ["#5ab0e0", "#c02020", "#f0f0f0"];
  /** 32 x 96: its left half red, its right half white, an empty row at the top. */
  const HALVES: Portrait = { width: 32, height: 96, palette: [INK, WHITE], rows: [".".repeat(32), ...Array(95).fill("0".repeat(16) + "1".repeat(16))] };
  const portraits = { halves: HALVES };
  const fighter = (key: string, soil?: Record<string, number>): LivingEntry => [2, 2, key, soil, "", BLUE, "Ha"] as unknown as LivingEntry;
  const cardOf = (figures: FigureEntry[] = [], upright: string[] = [], soil?: Record<string, number>): Card =>
    cardsOf([fighter("h", soil)], [], figures, [], !!soil, false, upright, { h: "halves" })[0];
  const colours = (c: HTMLCanvasElement): Set<string> => {
    const data = pixels(c);
    const out = new Set<string>();
    for (let i = 0; i < data.length; i += 4) out.add(data[i + 3] ? `#${[0, 1, 2].map((k) => data[i + k].toString(16).padStart(2, "0")).join("")}` : "");
    return out;
  };

  it('Scenario "An arm over the head": the body is as tall as another\'s, the arm above it', () => {
    const arm = Array(12).fill("0".repeat(4) + ".".repeat(28));
    const raised: Portrait = { ...HALVES, height: 108, raised: 12, rows: [...arm, ...HALVES.rows] };
    expect([bodyRows(raised), cardSide(raised)]).toEqual([bodyRows(HALVES), cardSide(HALVES)]); // a pixel of either is as large on the card
    const [p, was] = [raised, HALVES].map((q) => cardCanvas(cardOf(), {}, make, { halves: q }));
    expect(p.height - was.height).toBe(12 * PORTRAIT_PX);
    const box = (c: HTMLCanvasElement) => inkBox(c.getContext("2d")!, c.width, c.height)!;
    expect(box(p)[3] - box(p)[1] - (box(was)[3] - box(was)[1])).toBe(13 * PORTRAIT_PX); // the arm and the empty row at the head's top
  });

  it('Scenario "A fighter with a portrait": 1.45 tall, its two colours unblended over a black rim, no label', () => {
    const card = cardOf();
    expect([card.w, card.h, card.portrait]).toEqual([PERSON_CELLS, PERSON_CELLS, "halves"]);
    const p = cardCanvas(card, {}, make, portraits);
    expect([p.width, p.height]).toEqual([200, 200]);
    expect(colours(p)).toEqual(new Set(["", "#000000", INK, WHITE]));
    // its last row over the rim's 4 px, centred: 64 px of ink, 32 of each, the rim either side
    const row = Array.from(p.getContext("2d")!.getImageData(0, 195, 200, 1).data);
    expect(row.flatMap((v, i) => (i % 4 === 3 && v ? [(i - 3) / 4] : []))).toEqual(Array.from({ length: 72 }, (_, i) => 64 + i));
    expect(count(p, INK, [0, 195, 200, 1])).toBe(32);
    expect(count(p, WHITE, [0, 195, 200, 1])).toBe(32);
    expect(count(p, "#000000", [0, 196, 200, 4])).toBe(72 * 4);
    // no label on it: neither the side's blue nor the plate
    expect(count(p, BLUE) + count(p, PLATE)).toBe(0);
  });

  it('Scenario "A portrait and an icon": the card is the portrait, a one-cell humanoid\'s as tall as a person, a big one the footprint', () => {
    const card = cardOf([[2, 2, 1, "h", "dragon", BLUE]], ["h"]);
    expect([card.h, card.icon, card.portrait]).toEqual([PERSON_CELLS, "dragon", "halves"]);
    expect(same(cardCanvas(card, { dragon: DRAGON }, make, portraits), cardCanvas(cardOf(), {}, make, portraits))).toBe(true);
    expect(cardOf([[2, 2, 3, "h", "dragon", BLUE]]).h).toBe(3);
  });

  it('Scenario "A body with a portrait": the card that lies is still their portrait', () => {
    const [body] = cardsOf([], [[2, 2, "h", 1]], [], [], false, false, [], { h: "halves" });
    expect([body.lying, body.portrait]).toEqual([true, "halves"]);
    expect(count(cardCanvas(body, {}, make, portraits), INK)).toBeGreaterThan(1000);
  });

  it("Soiled as any card: the blood's reds over the portrait's ink, none outside it", () => {
    const found = stainsOf({ blood: 0.5 });
    expect(found.length).toBeGreaterThan(1000);
    expect(found.every(({ x, now }) => x >= 68 && x < 132 && isRed(now))).toBe(true);
  });

  /** What soil changes of the picture of the portrait `p`, for the fighter `key`. */
  const stainsOf = (soil: Record<string, number>, p: Portrait = HALVES, key = "h", cover?: Cover) => {
    const card = { ...cardOf([], [], soil), key };
    return changed(...([null, { ...card.stain!, cover }].map((stain) => cardCanvas({ ...card, stain }, {}, make, { halves: p })) as [HTMLCanvasElement, HTMLCanvasElement]));
  };
  const KEYS = Array.from({ length: 12 }, (_, i) => `fighter ${i}`);
  const INKED = 32 * 95 * PORTRAIT_PX ** 2;

  it('Scenario "On the mosaic": a stain takes whole pixels of the portrait, never the rim', () => {
    for (const look of ["blood", "burnt", "acid", "poison"]) {
      const at = new Map(stainsOf({ [look]: 0.5 }).map(({ x, y, was, now }) => [`${x},${y}`, { x, y, was, now }]));
      for (const { x, y, was, now } of at.values()) {
        expect(was).not.toEqual([0, 0, 0]);
        const [x0, y0] = [x - (x % PORTRAIT_PX), y - (y % PORTRAIT_PX)];
        for (const [u, v] of [[0, 0], [1, 0], [0, 1], [1, 1]]) expect(at.get(`${x0 + u},${y0 + v}`)?.now).toEqual(now);
      }
    }
  });

  it('Scenario "Never the whole of them": 35% of the ink at a look\'s fullest, 49% with all four', () => {
    expect(stainsOf({ blood: 0.5 }).length / INKED).toBeCloseTo(0.35, 2);
    expect(stainsOf({ blood: 0.9 }).length / INKED).toBeCloseTo(0.35, 2);
    const all = stainsOf({ blood: 0.5, burnt: 0.5, acid: 0.5, poison: 0.5 }).length / INKED;
    expect(all).toBeGreaterThan(0.35);
    expect(all).toBeLessThanOrEqual(0.491);
  });

  it('Scenario "More of the same": every pixel a little blood stains, more of it stains too', () => {
    const [little, much] = [0.15, 0.4].map((blood) => new Set(stainsOf({ blood }).map(({ x, y }) => `${x},${y}`)));
    expect(little.size).toBeGreaterThan(300);
    expect(much.size).toBeGreaterThan(little.size);
    expect([...little].filter((k) => !much.has(k))).toEqual([]);
  });

  it('Scenario "What is under shows": the stain on a light cloth is lighter than on a dark one', () => {
    const lit = (c: number[]) => 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2];
    const grey: Portrait = { ...HALVES, palette: ["#303030", "#e0e0e0"] };
    const found = stainsOf({ blood: 0.5 }, grey);
    const mean = (dark: boolean) => {
      const some = found.filter(({ was }) => was[0] < 100 === dark).map(({ now }) => lit(now));
      return some.reduce((a, b) => a + b, 0) / some.length;
    };
    expect(mean(false)).toBeGreaterThan(1.4 * mean(true));
  });

  it('Scenario "Set in settings.json": the cover follows its number, down to none, and a face spared by 0 is stained as the rest', () => {
    for (const most of [0.1, 0.6]) expect(stainsOf({ blood: 0.5 }, HALVES, "h", [most, 0.6]).length / INKED).toBeCloseTo(most, 2);
    expect(stainsOf({ blood: 0.5 }, HALVES, "h", [0, 0.6])).toEqual([]);
    expect(stainsOf({ blood: 0.5, burnt: 0.5 }, HALVES, "h", [1, 0]).length / INKED).toBeLessThanOrEqual(1);
    const wide: Portrait = { ...HALVES, width: 64, rows: [".".repeat(64), ...Array(95).fill("1".repeat(64))] };
    const inFace = ({ x, y }: { x: number; y: number }) => Math.abs(x - 100) < 4 * PORTRAIT_PX && y >= 4 + 3 * PORTRAIT_PX && y < 4 + 12 * PORTRAIT_PX;
    const face = (spared: number) => KEYS.flatMap((key) => stainsOf({ blood: 0.5 }, wide, key, [0.35, spared])).filter(inFace).length;
    expect(face(0.6)).toBeLessThan(0.6 * face(0));
    const [card, other] = [[0.35, 0.6], [0.2, 0.6]].map((cover) => cardsOf([[2, 2, "a", { blood: 0.5 }]], [], [], [], true, false, [], {}, {}, {}, cover as unknown as Cover)[0]);
    expect(card.stain!.cover).toEqual([0.35, 0.6]);
    expect(looksOf(card)).not.toEqual(looksOf(other)); // the picture is made again when a number changes
  });

  it('Scenario "The face": stained far less than the body, and no straight edge across the shoulders', () => {
    // a plain block: its head is the ellipse a figure with no joints has, the shoulders the rows beside and under it
    const wide: Portrait = { ...HALVES, width: 64, rows: [".".repeat(64), ...Array(95).fill("1".repeat(64))] };
    let [face, beside] = [0, 0];
    const rows = Array(40).fill(0); // the stains by row, over the columns far from the head
    for (const key of KEYS)
      for (const { x, y } of stainsOf({ blood: 0.5 }, wide, key)) {
        const [u, v] = [(x - 100) / PORTRAIT_PX, (y - 4) / PORTRAIT_PX]; // from the head's middle column, from the top
        if (v >= 3 && v < 12 && Math.abs(u) < 4) face++;
        if (v >= 3 && v < 12 && Math.abs(u) > 20 && Math.abs(u) < 28) beside++;
        if (v < 40 && Math.abs(u) > 16) rows[Math.floor(v)]++;
      }
    expect(face).toBeLessThan(0.6 * beside);
    const [over, under] = [rows.slice(8, 15), rows.slice(16, 23)].map((r) => r.reduce((a, b) => a + b, 0));
    expect(over / under).toBeGreaterThan(0.5); // held back above the head's end, it would be a fraction
  });

  it("The side overlay's border: the shape grown past the rim by BORDER_PX, one ink, a margin round the picture", () => {
    const [p, b] = [cardCanvas(cardOf(), {}, make, portraits), borderCanvas(HALVES, make)];
    expect([b.width, b.height]).toEqual([p.width + 2 * BORDER_PX, p.height + 2 * BORDER_PX]);
    expect(colours(b)).toEqual(new Set(["", "#ffffff"]));
    // through the middle: the picture's 72 px of ink and the border on both sides of it
    expect(count(b, "#ffffff", [0, 100, b.width, 1])).toBe(72 + 2 * BORDER_PX);
  });

  it("A portrait's body isn't made again when its cell's colour or label changes (the cursor over it); one drawn from them is", () => {
    const body = (colour: string, label: string, portraits: Record<string, string>) => {
      const cells = [[[label, colour, "#000000", 0] as Cell]];
      return cardsOf([], [[0, 0, "h", 1]] as unknown as LyingEntry[], [], cells, false, false, [], portraits)[0];
    };
    const [was, now] = [{ h: "halves" }, {}].map((p) => [body("#717273", "He", p), body("#727c83", "Zo", p)]);
    expect(was[0].colour).not.toBe(was[1].colour);
    expect(looksOf(was[0])).toEqual(looksOf(was[1]));
    expect(looksOf(now[0])).not.toEqual(looksOf(now[1]));
  });

  it("A name the node has no portrait for: drawn as without one", () => {
    const [plain] = cardsOf([fighter("h")], [], [], []);
    expect(same(cardCanvas(cardOf(), {}, make), cardCanvas(plain, {}, make))).toBe(true);
    expect(JSON.stringify(looksOf(cardOf()))).not.toBe(JSON.stringify(looksOf(plain)));
  });
});

describe("the mouse", () => {
  it("The floor's cell under a point, none outside the window", () => {
    const win: [number, number, number, number] = [1, 1, 10, 6];
    expect(floorCell(2.5, 3.2, win)).toEqual([2, 3]);
    expect(floorCell(0.5, 3.2, win)).toBeNull();
    expect(floorCell(11.01, 3, win)).toBeNull();
  });
});
