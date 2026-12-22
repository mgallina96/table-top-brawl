// The fighters' bar's icon row: what fits a card, and the count of what doesn't.
import { expect, it } from "vitest";
import { fitIcons } from "../src/statusicons";

const row = (n: number, count = 1): [string, number][] => Array.from({ length: n }, () => ["prone", count]);

it("shows every icon that fits, with no count", () => {
  expect(fitIcons([], 100)).toEqual({ shown: [], more: 0 });
  expect(fitIcons(row(5), 100)).toEqual({ shown: row(5), more: 0 }); // 5 x 16 + 4 x 5
});

it("keeps room for the count of those left out", () => {
  expect(fitIcons(row(6), 100)).toEqual({ shown: row(4), more: 2 });
  expect(fitIcons(row(5, 2), 100)).toEqual({ shown: row(2, 2), more: 3 }); // "x2" beside an icon takes room too
  expect(fitIcons(row(15), 60)).toEqual({ shown: row(1), more: 14 });
});
