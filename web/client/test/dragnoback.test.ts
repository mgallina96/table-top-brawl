// A body whose portrait has no back (map-3d-drag, "How a dragged body moves"): moved as it was before backs came. In a file of
// its own, as drag_recorded.test.ts is.
import { expect, it } from "vitest";
import { Rag } from "../src/map3d/drag";
import was from "./fixtures/drags_noback.json";
import { replay } from "./replay";

it('Scenario "With no back": every point of the recorded drags where it was, step by step', () => {
  const now = replay(Rag);
  expect(now.length).toBe(was.length);
  now.forEach((pictures, n) => pictures.forEach((places, k) => expect(places, `drag ${n}, picture ${k}`).toEqual(was[n][k])));
}, 120_000);
