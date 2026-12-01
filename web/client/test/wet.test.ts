// The shallow wet floors' film (wet-surfaces): the puddle's field and its still film, drawn on a real canvas
// (@napi-rs/canvas) through Ground.compose().
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { Ground, type CellRect, type MakeCanvas } from "../src/ground";
import { ACROSS, DOWN } from "../src/icons";
import { FILM, WetSurface, type WetField } from "../src/wet";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const CELL = 20;
const [COLS, ROWS] = [26, 14];
const place = { w: CELL, h: CELL, ox: 0, oy: 0 };
const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };

// the Grocery Store's wet cells (its whole map shown, no rulers: the node's cells are the map's)
const OIL: [number, number][] = [
  [11, 5], [14, 5],
  ...[6, 7, 8, 9, 10, 11].flatMap((r) => [11, 12, 13, 14].map((c): [number, number] => [c, r])),
];
const GROCERY: WetField = {
  water: [[12, 3], [13, 3], [12, 5], [13, 5]],
  oil: OIL,
  fg: { water: "#5a8ab0", oil: "#c09040" },
  shift: [0, 0],
};

function composed(g: Ground, now: number) {
  const under = make(COLS * CELL, ROWS * CELL);
  const over = make(COLS * CELL, ROWS * CELL);
  g.compose(under, over, place, [], rect, now, make);
  return under;
}
const alphas = (c: HTMLCanvasElement, col: number, row: number) =>
  Array.from(c.getContext("2d")!.getImageData(col * CELL, row * CELL, CELL, CELL).data.filter((_, i) => i % 4 === 3));
const rgb = (ink: string) => [1, 3, 5].map((i) => parseInt(ink.slice(i, i + 2), 16));

describe("the still film (wet-surfaces)", () => {
  it("The floor shows through: the meltwater's cells hold the film's characters, composited at 0.32", () => {
    const g = new Ground();
    expect(g.setWet(GROCERY)).toBe(true);
    expect(g.filmed && g.empty).toBe(true); // no marks: the film alone
    const under = composed(g, 0);
    for (const [c, r] of GROCERY.water!) {
      const a = alphas(under, c, r);
      expect(Math.max(...a)).toBeGreaterThan(0); // the film's ink
      expect(Math.max(...a)).toBeLessThanOrEqual(Math.ceil(FILM * 255)); // at 0.32 at most: the floor's glyphs show
    }
    const film = g.wetSurface.film();
    const inCell = (c: number, r: number) => film.some((m) => g.wetSurface.box![0] + Math.floor(m.col / ACROSS) === c && g.wetSurface.box![1] + Math.floor(m.row / DOWN) === r);
    expect(GROCERY.water!.every(([c, r]) => inCell(c, r))).toBe(true);
  });

  it("One puddle, not squares: two adjacent wet cells are one film, its edge past some sides and short of others", () => {
    const s = new WetSurface({ water: [[5, 5], [6, 5]] });
    for (let y = 5.2; y <= 5.8; y += 0.1) expect(s.at(6, y).m).toBeGreaterThan(0); // across the shared side
    const d = 0.05; // a little outside and inside the two cells' outer sides
    const outside: number[] = [];
    const inside: number[] = [];
    for (let t = 0.05; t < 2; t += 0.05) {
      outside.push(s.at(5 + t, 5 - d).m, s.at(5 + t, 6 + d).m);
      inside.push(s.at(5 + t, 5 + d).m, s.at(5 + t, 6 - d).m);
    }
    for (let t = 0.05; t < 1; t += 0.05) {
      outside.push(s.at(5 - d, 5 + t).m, s.at(7 + d, 5 + t).m);
      inside.push(s.at(5 + d, 5 + t).m, s.at(7 - d, 5 + t).m);
    }
    expect(outside.some((m) => m > 0)).toBe(true); // past a side
    expect(inside.some((m) => m === 0)).toBe(true); // short of one
    const lone = new WetSurface({ water: [[5, 5]] });
    expect(lone.at(5.5, 5.5).m).toBe(1); // a lone cell: a drop round its middle
    expect(lone.at(5.02, 5.02).m).toBe(0); // its corners dry
  });

  it("The edge is the map's: the same puddle panned has the same edge", () => {
    const a = new WetSurface({ water: [[5, 5], [6, 5]], shift: [0, 0] });
    const b = new WetSurface({ water: [[8, 7], [9, 7]], shift: [3, 2] }); // the window moved: node = map + (3, 2)
    for (let y = 4.5; y < 6.5; y += 0.07) for (let x = 4.5; x < 7.5; x += 0.07) expect(b.at(x + 3, y + 2).m).toBeCloseTo(a.at(x, y).m, 5);
  });

  it("Still: the film is drawn once, and nothing repaints for it", () => {
    const g = new Ground();
    g.setWet(GROCERY);
    const first = composed(g, 0);
    const later = composed(g, 3000);
    expect(g.wetSurface.rasters).toBe(1);
    expect(g.young(0)).toBe(false);
    expect(g.young(3000)).toBe(false);
    expect(g.changed()).toEqual([]); // no box painted again
    const [a, b] = [first, later].map((c) => c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data);
    expect(a.every((v, i) => v === b[i])).toBe(true);
    expect(g.setWet(GROCERY)).toBe(false); // the same field: the same surface
    expect(g.wetSurface.rasters).toBe(1);
  });

  it("Oil looks different: amber banded with the thin-film colours; water inked from the puddle's fg", () => {
    const s = new WetSurface(GROCERY);
    const film = s.film();
    const kindOf = (m: (typeof film)[number]) => s.at(s.box![0] + (m.col + 0.5) / ACROSS, s.box![1] + (m.row + 0.5) / DOWN).kind;
    const water = film.filter((m) => kindOf(m) === "water");
    const oil = film.filter((m) => kindOf(m) === "oil");
    expect(water.length).toBeGreaterThan(0);
    expect(oil.length).toBeGreaterThan(water.length);
    const fg = rgb("#5a8ab0");
    // the freezer's meltwater (no oil near it), well inside the puddle
    const deep = water.filter((w) => s.at(s.box![0] + (w.col + 0.5) / ACROSS, s.box![1] + (w.row + 0.5) / DOWN).f > 0.8 && w.row < 3 * DOWN);
    expect(deep.length).toBeGreaterThan(0);
    for (const m of deep) {
      const [r, g, b] = rgb(m.ink);
      expect(b).toBeGreaterThan(r); // the puddle's blue, from 0.6 of it to all of it
      expect(Math.abs(r / b - fg[0] / fg[2])).toBeLessThan(0.08);
      expect(Math.abs(g / b - fg[1] / fg[2])).toBeLessThan(0.08);
    }
    const amber = oil.filter((m) => {
      const [r, g, b] = rgb(m.ink);
      return r > g && g > b;
    });
    expect(amber.length * 2).toBeGreaterThan(oil.length); // mostly amber
    const hues = new Set(oil.map((m) => m.ink));
    expect(hues.size).toBeGreaterThan(5); // banded, not one ink
    expect(oil.length - amber.length).toBeGreaterThan(0); // where a band's magenta, green or blue shows through
  });
});
