// What a map change touches (dirty.ts): the boxes of cells painted again instead of the whole map.
import { describe, expect, it } from "vitest";
import { boxCells, changedBoxes, figureBox, pathBox } from "../src/dirty";
import { Ground, REACH, type GroundMark } from "../src/ground";

const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const pool = (col: number, row: number, seed: number): GroundMark => [col, row, "pool", seed, 0, 0, -1, -1, 0];

describe("the cells a map change touches", () => {
  it("a path's cells grown by one, a figure's footprint grown by one", () => {
    expect(pathBox({ kind: "move", cells: [[2, 3], [3, 3], [4, 5]] })).toEqual([1, 2, 5, 6]);
    expect(pathBox({ kind: "move", cells: [] })).toBeNull();
    expect(figureBox([4, 2, 3, "dragon", "dragon", "#fff"])).toEqual([3, 1, 7, 5]);
  });

  it("only what differs: a path gone and one come, not the one that stayed", () => {
    const stays = { kind: "then", cells: [[8, 8], [9, 8]] as [number, number][] };
    const gone = { kind: "move", cells: [[1, 1], [2, 1]] as [number, number][] };
    const come = { kind: "move", cells: [[5, 5], [6, 5]] as [number, number][] };
    expect(changedBoxes([stays, gone], [stays, come], pathBox)).toEqual([pathBox(gone), pathBox(come)]);
  });

  it("each cell once, inside the map", () => {
    expect(boxCells([[-1, -1, 0, 0], [0, 0, 1, 0]], 3, 3)).toEqual([[0, 0], [1, 0]]);
  });

  it("the marks: a new one's box (its cells grown by REACH); a first list, a new style or a pan: everything", () => {
    const g = new Ground();
    const old = [pool(3, 3, 1), pool(9, 9, 2), pool(12, 4, 3)];
    g.update(old, STYLE, 0);
    expect(g.dirty()).toBeNull(); // the first list
    g.update([...old, pool(6, 6, 4)], STYLE, 100);
    expect(g.dirty()).toEqual([[6 - REACH, 6 - REACH, 6 + REACH, 6 + REACH]]);
    g.update([...old, pool(6, 6, 4)].map((m) => [m[0] + 1, ...m.slice(1)] as GroundMark), STYLE, 200);
    expect(g.dirty()).toBeNull(); // panned: every mark moved
    g.update([...old], { ...STYLE, opacity: 0.5 }, 300);
    expect(g.dirty()).toBeNull(); // a new look
  });
});
