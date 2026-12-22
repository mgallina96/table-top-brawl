// The fighters' bar's icon row: what a card shows, and the count of what it doesn't.
import { expect, it } from "vitest";
import { fitIcons } from "../src/statusicons";

const row = (n: number): [string, number][] => Array.from({ length: n }, (_, i) => [`icon${i}`, 1]);

it("shows up to three icons with no count", () => {
  expect(fitIcons([])).toEqual({ shown: [], more: 0 });
  expect(fitIcons(row(3))).toEqual({ shown: row(3), more: 0 });
});

it("counts those left out", () => {
  expect(fitIcons(row(4))).toEqual({ shown: row(3), more: 1 });
  expect(fitIcons(row(15))).toEqual({ shown: row(3), more: 12 });
});
