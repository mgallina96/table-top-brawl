import { describe, expect, it } from "vitest";
import { BAR_ROWS, fightLayout, tracks, type Shown } from "../src/layout";

const SHOWN: Shown = { full: null, hidden: [] };
const without = (...hidden: Shown["hidden"]): Shown => ({ full: null, hidden });
const sized = (w: number, h: number, log = true) => fightLayout(w, h, { map: true, log });
/** A map pane's window in characters and lines: less the border and the padding (the off-screen line in it). */
const window = (w: number, h: number, log = true) => [w - sized(w, h, log).side - 4, sized(w, h, log).map - 2];

describe("the fight screen's sizes", () => {
  it('Scenario "The warehouse at 160×45"', () => {
    expect(sized(160, 45)).toMatchObject({ bar: 5, log: 9, main: 29, side: 51, map: 29, stacked: true });
    expect(160 - sized(160, 45).side).toBe(109);
  });

  it('Scenario "The arena at 200×55": the panels at their widest', () => {
    expect(sized(200, 55)).toMatchObject({ side: 56, map: 37, log: 11 });
    expect(200 - sized(200, 55).side).toBe(144);
  });

  it('Scenarios "The warehouse at 200×55" and "The warehouse at 120×35": the window', () => {
    expect([window(200, 55), window(120, 35)]).toEqual([[140, 35], [78, 19]]);
  });

  it('Scenario "90×30": the map hidden, the details beside the turn panel; then the map 54×17', () => {
    const t = tracks([90, 30], without("map"));
    expect(t.areas).toEqual([["bar", "bar"], ["turn", "details"], ["log", "log"]]);
    expect(sized(90, 30)).toMatchObject({ side: 36, map: 17 });
  });

  it('Scenario "The map on a short terminal": 39 x 9 cells, the off-screen line under them', () => {
    expect(window(120, 25)).toEqual([78, 10]);
  });

  it('Scenario "The log hidden and shown": 7 rows more without it', () => {
    expect(window(120, 35, false)[1] - window(120, 35)[1]).toBe(7);
    expect(tracks([120, 35], without("log")).areas).toEqual([["bar", "bar"], ["turn", "map"], ["details", "map"]]);
  });

  it.each([[200, 55, 11], [160, 45, 9], [120, 35, 7], [90, 30, 6], [300, 90, 14]])("the log at %i×%i has %i rows", (w, h, rows) => {
    expect(sized(w, h).log).toBe(rows);
  });

  it("the turn panel takes 3 parts of the height and the details 2, their border over it", () => {
    const turn = `calc((100% - ${BAR_ROWS + 9 + 2} * var(--line)) * 0.6)`;
    expect(tracks([160, 45], SHOWN).rows).toBe(`calc(${BAR_ROWS} * var(--line)) ${turn} minmax(0, 1fr) calc(9 * var(--line))`);
  });

  it('Scenario "The details hidden": the turn panel has their rows, or their columns', () => {
    const t = tracks([160, 45], without("details"));
    expect(t.areas).toEqual([["bar", "bar"], ["turn", "map"], ["log", "log"]]);
    expect(t.rows).toBe(`calc(${BAR_ROWS} * var(--line)) minmax(0, 1fr) calc(9 * var(--line))`);
    expect(tracks([90, 30], without("map", "details"))).toMatchObject({ columns: "minmax(0, 1fr)", areas: [["bar"], ["turn"], ["log"]] });
  });

  it("the fighters hidden: their rows go to the panes between", () => {
    expect(fightLayout(160, 45, { map: true, bar: false }).main - sized(160, 45).main).toBe(BAR_ROWS);
    expect(tracks([160, 45], without("bar")).areas).toEqual([["turn", "map"], ["details", "map"], ["log", "log"]]);
    expect(tracks([160, 45], without("bar", "details", "map", "log"))).toEqual({ columns: "minmax(0, 1fr)", rows: "minmax(0, 1fr)", areas: [["turn"]] });
  });

  it.each(["bar", "turn", "details", "log"] as const)("%s maximised: alone, whatever is hidden", (full) => {
    expect(tracks([160, 45], { full, hidden: ["map"] }, 5)).toEqual({ columns: "minmax(0, 1fr)", rows: "minmax(0, 1fr)", areas: [[full]] });
  });

  it("the big map over its log strip, and its line of new ones", () => {
    const big: Shown = { full: "map", hidden: [] };
    expect(tracks([160, 45], big, 5, true).areas).toEqual([["map"], ["strip"], ["note"]]);
    expect(tracks([160, 45], big, 0).areas).toEqual([["map"]]);
  });
});
