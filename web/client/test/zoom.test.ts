import { describe, expect, it } from "vitest";
import { placeOver, through, undo, type Layout, type Place } from "../src/zoom";

const CELL: [number, number] = [10, 20];

/** Where cell (`c`, `r`) of the map is drawn at `l`, px from the canvas's corner. */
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
    for (const [c, r] of [[8, 4], [12, 9]]) {
      const [x, y] = at(p, drawn(near, c, r));
      expect(x).toBeCloseTo(drawn(far, c, r)[0]);
      expect(y).toBeCloseTo(drawn(far, c, r)[1]);
    }
  });

  it("the old look goes along: undone, a place is the way back", () => {
    const p = placeOver(far, near, CELL);
    const back = through(p, undo(p));
    expect([back.k, back.x, back.y].map((v) => Math.round(v * 1e6) / 1e6 + 0)).toEqual([1, 0, 0]);
  });
});
