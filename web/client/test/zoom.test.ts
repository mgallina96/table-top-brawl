import { describe, expect, it } from "vitest";
import { corner, placeOver, through, undo, type Layout, type Place } from "../src/zoom";

const CELL: [number, number] = [10, 20];

/** Where cell (`c`, `r`) of the map is drawn at `l`, px from the pane's corner. */
const drawn = (l: Layout, c: number, r: number): [number, number] => [
  (l.offset[0] + (c - l.win[0]) * l.cw) * CELL[0] * l.zoom,
  (l.offset[1] + r - l.win[1]) * CELL[1] * l.zoom,
];
const at = (p: Place, [x, y]: [number, number]) => [p.x + p.k * x, p.y + p.k * y];

describe("a zoom step on the flat map", () => {
  const near: Layout = { zoom: 2, win: [8, 4], offset: [1, 0], cw: 2 };
  const far: Layout = { zoom: 1.5, win: [5, 3], offset: [0, 2], cw: 2 };

  it('Scenario "A smooth zoom": the new map starts with every cell where it was', () => {
    const p = placeOver(far, near, CELL);
    const [ox, oy] = corner(near, CELL); // the canvas starts there
    for (const [c, r] of [[8, 4], [12, 9]]) {
      const [px, py] = drawn(near, c, r);
      const [x, y] = [ox + at(p, [px - ox, py - oy])[0], oy + at(p, [px - ox, py - oy])[1]];
      expect(x).toBeCloseTo(drawn(far, c, r)[0]);
      expect(y).toBeCloseTo(drawn(far, c, r)[1]);
    }
  });

  it("a step begun before the last one ended starts where that one had got to", () => {
    const mid: Place = { k: 0.8, x: 12, y: -5 };
    const p = placeOver(far, near, CELL, mid);
    const [a, b] = [corner(far, CELL), corner(near, CELL)];
    const [px, py] = drawn(near, 12, 9);
    const [qx, qy] = drawn(far, 12, 9);
    expect(b[0] + at(p, [px - b[0], py - b[1]])[0]).toBeCloseTo(a[0] + at(mid, [qx - a[0], qy - a[1]])[0]);
    expect(b[1] + at(p, [px - b[0], py - b[1]])[1]).toBeCloseTo(a[1] + at(mid, [qx - a[0], qy - a[1]])[1]);
  });

  it("the old look goes along: undone, a place is the way back", () => {
    const p = placeOver(far, near, CELL);
    const back = through(p, undo(p));
    expect([back.k, back.x, back.y].map((v) => Math.round(v * 1e6) / 1e6 + 0)).toEqual([1, 0, 0]);
  });
});
