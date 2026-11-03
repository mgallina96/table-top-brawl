// The map's cell grid: a whole map taken, patches applied cell by cell; and the keys the client sends.
import { describe, expect, it } from "vitest";
import { CellGrid } from "../src/grid";
import type { Cell } from "../src/protocol";
import { keyName } from "../src/protocol";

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

describe("keys", () => {
  const key = (k: string, mods: Partial<{ ctrlKey: boolean; metaKey: boolean; altKey: boolean }> = {}) =>
    keyName({ key: k, ctrlKey: false, metaKey: false, altKey: false, ...mods });

  it("go by Textual's names", () => {
    expect(key("ArrowLeft")).toBe("left");
    expect(key("ArrowRight")).toBe("right");
    expect(key("Home")).toBe("home");
    expect(key("End")).toBe("end");
    expect(key("u")).toBe("u");
  });

  it("leave the browser's own alone", () => {
    expect(key("r", { ctrlKey: true })).toBeNull();
    expect(key("F5")).toBeNull();
    expect(key("Tab")).toBeNull();
  });
});
