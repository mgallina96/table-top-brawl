// A fiery area's flames (web-fire-areas): drawn on a real canvas (@napi-rs/canvas, Skia) at chosen times, read back.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { cellHeat, FireLayer, FIRE_MS, FIRE_STEP_MS, GLOW_ALPHA, lasts, STANDING_STEP_MS, type FireEffect } from "../src/fire";
import { ACROSS, DOT_R, DOWN } from "../src/icons";
import type { CellRect, MakeCanvas } from "../src/ground";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const CELL = 20;
const COLS = 16;
const ROWS = 12;
const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
const DRAGON: [number, number][] = [
  [2, 5],
  [3, 5],
  [2, 6],
  [3, 6],
];

/** A cone of `size` aimed east from 3,5 (the Dragon's cell nearest the aim), less the cells `out` keeps out. */
function cone(size: number, out: (c: [number, number]) => boolean = () => false): FireEffect {
  const cells: [number, number][] = [];
  for (let dx = 1; dx <= size; dx++)
    for (let dy = -dx; dy <= dx; dy++) {
      const c: [number, number] = [3 + dx, 5 + dy];
      if (c[1] >= 0 && c[1] < ROWS && !out(c)) cells.push(c);
    }
  return { at: 0, kind: "fire", origin: [3, 5], cells, aim: [9, 5] };
}

/** A layer on its own canvas whose clock the test runs (draw() at the times it picks). */
function layer() {
  const canvas = make(COLS * CELL, ROWS * CELL);
  const f = new FireLayer(canvas, make, () => {});
  f.setPlace({ w: CELL, h: CELL, ox: 0, oy: 0 }, rect);
  return { canvas, f };
}

function count(c: HTMLCanvasElement, x0 = 0, y0 = 0, x1 = c.width, y1 = c.height): number {
  const d = c.getContext("2d")!.getImageData(x0, y0, x1 - x0, y1 - y0).data;
  let n = 0;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
  return n;
}

const lit = (c: HTMLCanvasElement, [col, row]: [number, number]) => count(c, ...rect(col, row));

describe("the flames of a fiery area", () => {
  it("The fire spreads from the mouth: a cell next to the origin burns before one five cells away", () => {
    const fx = cone(5);
    const { canvas, f } = layer();
    f.start([fx], 0);
    f.draw(100);
    expect(lit(canvas, [4, 5])).toBeGreaterThan(0);
    expect(lit(canvas, [8, 5])).toBe(0);
    expect(cellHeat(fx, [4, 5], 100)).toBeGreaterThan(0);
    expect(cellHeat(fx, [8, 5], 100)).toBe(0);
    f.draw(420);
    expect(lit(canvas, [8, 5])).toBeGreaterThan(0); // the front got there
    expect(lasts(fx)).toBeLessThanOrEqual(FIRE_MS);
  });

  it("Not behind the wall: no flame pixel behind the wall the cone stopped at, nor behind the Dragon", () => {
    // a wall at column 6, rows 4 to 6: the cone's cells behind it (the same rows, east of it) are not in the effect
    const behind = (c: [number, number]) => c[0] >= 6 && c[1] >= 4 && c[1] <= 6;
    const fx = cone(5, behind);
    const { canvas, f } = layer();
    f.start([fx], 0);
    const outside: [number, number][] = [];
    for (let c = 0; c < COLS; c++)
      for (let r = 0; r < ROWS; r++) if (!fx.cells.some(([x, y]) => x === c && y === r)) outside.push([c, r]);
    let seen = 0;
    for (const t of [40, 120, 250, 400, 600]) {
      f.draw(t);
      seen += count(canvas);
      for (const c of outside) expect(lit(canvas, c)).toBe(0);
      for (const c of DRAGON) expect(lit(canvas, c)).toBe(0);
    }
    expect(seen).toBeGreaterThan(0);
  });

  it("is clear once the effect has died down, and its clock stops", () => {
    const fx = cone(5);
    const { canvas, f } = layer();
    f.start([fx], 100);
    expect(f.draw(300)).toBe(true);
    expect(count(canvas)).toBeGreaterThan(0);
    expect(f.draw(100 + lasts(fx) + 1)).toBe(false);
    expect(count(canvas)).toBe(0);
    expect(f.active(100 + lasts(fx) + 1)).toBe(false);
  });

  it("starts at its `at`, and a drop clears it at once", () => {
    const fx = { ...cone(3), at: 200 };
    const { canvas, f } = layer();
    f.start([fx], 0);
    f.draw(150);
    expect(count(canvas)).toBe(0); // not yet
    f.draw(300);
    expect(count(canvas)).toBeGreaterThan(0);
    f.drop();
    expect(count(canvas)).toBe(0);
    expect(f.draw(320)).toBe(false);
  });

  it("is the same fire every time (seeded from the effect)", () => {
    const a = layer();
    const b = layer();
    a.f.start([cone(5)], 0);
    b.f.start([cone(5)], 0);
    a.f.draw(250);
    b.f.draw(250);
    const da = a.canvas.getContext("2d")!.getImageData(0, 0, a.canvas.width, a.canvas.height).data;
    const db = b.canvas.getContext("2d")!.getImageData(0, 0, b.canvas.width, b.canvas.height).data;
    expect(Array.prototype.every.call(da, (v: number, i: number) => v === db[i])).toBe(true);
  });

  it("draws a step at most every FIRE_STEP_MS: in between the canvas keeps the last one", () => {
    const { f, canvas } = layer();
    f.start([cone(5)], 0);
    const pixels = () => Array.from(canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data);
    f.draw(200);
    const first = pixels();
    const marks = f.mosaic;
    expect(f.draw(200 + FIRE_STEP_MS / 2)).toBe(true); // still burning, nothing drawn again
    expect(f.mosaic).toBe(marks);
    expect(pixels()).toEqual(first);
    f.draw(200 + FIRE_STEP_MS);
    expect(f.mosaic).not.toBe(marks); // the next step
  });

  it("lights the fog over the burning cells", () => {
    const { f } = layer();
    f.start([cone(5)], 0);
    expect(f.glows(100).length).toBeGreaterThan(0);
    expect(f.glows(100).every(([x]) => x > 3)).toBe(true);
    expect(f.glows(5000)).toEqual([]);
  });

  it("Flames in characters: a burning cell's flame over the soft glow lies in character boxes, the glow at 35% at most", () => {
    const BIG = 64;
    const canvas = make(COLS * BIG, ROWS * BIG);
    const f = new FireLayer(canvas, make, () => {});
    const big: CellRect = (c, r) => [c * BIG, r * BIG, (c + 1) * BIG, (r + 1) * BIG];
    f.setPlace({ w: BIG, h: BIG, ox: 0, oy: 0 }, big);
    f.start([cone(5)], 0);
    f.draw(140);
    const mo = f.mosaic!;
    const [col, row] = [4, 5];
    const [cw, lh] = [BIG / ACROSS, BIG / DOWN];
    // the cell's characters: the pixels their blocks and dots cover
    const covered = new Uint8Array(BIG * BIG);
    const mine = mo.marks.filter((m) => mo.c0 + Math.floor(m.col / ACROSS) === col && mo.r0 + Math.floor(m.row / DOWN) === row);
    expect(mine.length).toBeGreaterThan(0);
    for (const m of mine) {
      const [x0, y0] = [(m.col % ACROSS) * cw, (m.row % DOWN) * lh];
      for (let y = 0; y < lh; y++)
        for (let x = 0; x < cw; x++) {
          const q = (x < cw / 2 ? 0 : 1) + (y < lh / 2 ? 0 : 2);
          const dot = (x < cw / 2 ? 0 : 1) + 2 * Math.floor(y / (lh / 4));
          const [dx, dy] = [((dot % 2) + 0.5) * (cw / 2), (Math.floor(dot / 2) + 0.5) * (lh / 4)];
          const on = m.quads ? m.quads[q] : !!m.dots?.[dot] && Math.hypot(x + 0.5 - dx, y + 0.5 - dy) <= Math.min(cw / 2, lh / 4) * DOT_R + 1;
          if (on) covered[(y0 + y) * BIG + x0 + x] = 1;
        }
    }
    const d = canvas.getContext("2d")!.getImageData(col * BIG, row * BIG, BIG, BIG).data;
    let [top, glow] = [0, 0];
    for (let i = 0; i < BIG * BIG; i++) {
      const a = d[i * 4 + 3];
      top = Math.max(top, a);
      if (!covered[i]) glow = Math.max(glow, a);
    }
    expect(top).toBeGreaterThan(200);
    expect(glow).toBeGreaterThan(0); // the soft glow is there between the characters
    expect(glow).toBeLessThanOrEqual(GLOW_ALPHA * 255 + 2);
  });
});

describe("standing flames (standing-flames)", () => {
  const CELLS: [number, number][] = [[4, 5], [5, 5]];

  it("Flames over the burning cells: only those, and they don't die down", () => {
    const { canvas, f } = layer();
    f.setStanding(CELLS, 0);
    for (const t of [10, 5000, 60000]) {
      f.clear();
      expect(f.draw(t)).toBe(true);
      expect(lit(canvas, CELLS[0])).toBeGreaterThan(0);
      expect(lit(canvas, [8, 2])).toBe(0);
    }
    expect(f.active(60000)).toBe(false); // no motion waits for them
  });

  it("are drawn again only every STANDING_STEP_MS", () => {
    const { f } = layer();
    f.setStanding(CELLS, 0);
    f.draw(100);
    const first = f.mosaic;
    f.draw(100 + STANDING_STEP_MS - 1);
    expect(f.mosaic).toBe(first);
    f.draw(100 + STANDING_STEP_MS);
    expect(f.mosaic).not.toBe(first);
  });

  it("survive a motion cut short, and go when no cell burns", () => {
    const { canvas, f } = layer();
    f.setStanding(CELLS, 0);
    f.drop();
    expect(f.draw(1000)).toBe(true);
    expect(lit(canvas, CELLS[0])).toBeGreaterThan(0);
    f.setStanding([], 2000);
    expect(f.draw(2000)).toBe(false);
    expect(lit(canvas, CELLS[0])).toBe(0);
  });

  it("burn beside a fiery area", () => {
    const { canvas, f } = layer();
    f.setStanding([[1, 1]], 0);
    f.start([cone(1)], 0);
    expect(f.active(100)).toBe(true);
    f.draw(100);
    expect(lit(canvas, [1, 1])).toBeGreaterThan(0);
    expect(lit(canvas, [4, 5])).toBeGreaterThan(0);
  });
});

