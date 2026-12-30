import { describe, expect, it } from "vitest";
import { AHEAD_MS, FALL_MOST_MS, FallWait, REST_MS, around, focusAt, withLead } from "../src/follow";
import { MapView, type Rect, type ViewFields } from "../src/view";

describe("what the camera keeps in view", () => {
  it("is the box round the frame's and those soon after", () => {
    const focus: Rect[] = [[0, 0, 1, 1], [1, 0, 1, 1], [2, 0, 1, 1], [9, 3, 1, 1]];
    const ms = [50, 50, AHEAD_MS, 50];
    expect(focusAt(focus, ms, 0)).toEqual([0, 0, 3, 1]); // the last starts later than AHEAD_MS from now
    expect(focusAt(focus, ms, 100)).toEqual([2, 0, 8, 4]);
    expect(focusAt(focus, ms, 9999)).toEqual([9, 3, 1, 1]);
    expect(focusAt([], [], 0)).toBeNull();
    expect(around([null, [1, 1, 1, 1]])).toEqual([1, 1, 1, 1]);
  });

  it("comes after a beat that shifts the frames and the effects alike", () => {
    const [frames, effects] = withLead([{ ms: 50, cells: [] }], [{ kind: "burst", at: 20 } as never], 450);
    expect(frames.map((f) => f.ms)).toEqual([450, 50]);
    expect(effects[0].at).toBe(470);
  });
});

describe("the wait for a falling body", () => {
  it('Scenario "The turn waits for the body": until it is still, and REST_MS more', () => {
    let falls = true;
    const w = new FallWait(() => falls);
    expect(w.waits(1000)).toBe(true);
    falls = false;
    expect(w.waits(2000)).toBe(true);
    expect(w.waits(2000 + REST_MS - 1)).toBe(true);
    expect(w.waits(2000 + REST_MS)).toBe(false);
  });

  it("is none with no body falling, and ends in any case", () => {
    expect(new FallWait(() => false).waits(0)).toBe(false);
    const w = new FallWait(() => true);
    expect([w.waits(0), w.waits(FALL_MOST_MS - 1), w.waits(FALL_MOST_MS)]).toEqual([true, true, false]);
  });
});

/** A followed 3D view, 20 x 10 cells at 100%, of a 50 x 50 map, looking at (25, 25). */
function camera(zoom = 0): MapView & { now: (g: Partial<ViewFields>) => void } {
  const v = new MapView() as ReturnType<typeof camera>;
  let f: ViewFields = {
    levels: [{ z: 0, name: "", size: [50, 50], origin: [0, 0], ready: true }],
    shade: "all", home: null, actor: [25, 25], name: "Aida", jumps: [], cursor: null, look: [1, 25, 25, "turn"], opens: "", fixed: null, rulers: false, loose: true,
  };
  v.now = (g) => v.take((f = { ...f, ...g }));
  v.resize(40, 10);
  v.now({});
  for (let i = 0; i < zoom; i++) v.zoomStep(1);
  return v;
}
const holds = (v: MapView, [x, y, w, h]: Rect) => {
  const [c, r, cols, rows] = v.layout().look;
  return x >= c - 1e-6 && y >= r - 1e-6 && x + w <= c + cols + 1e-6 && y + h <= r + rows + 1e-6;
};

describe("the shot over the player's window", () => {
  it("leaves the camera alone when everyone is in view", () => {
    const v = camera();
    const was = v.layout();
    expect(v.frame([25, 25, 2, 1])).toBe(false);
    expect(v.layout()).toEqual(was);
  });

  it('Scenario "A far target": from farther, both in view, then back to the same window', () => {
    const v = camera(3);
    const was = v.layout();
    const both: Rect = [25, 25, 18, 1];
    expect(holds(v, both)).toBe(false);
    expect(v.frame(both)).toBe(true);
    expect(holds(v, both)).toBe(true);
    expect(v.layout().zoom).toBeLessThan(was.zoom);
    expect(v.frame(null)).toBe(true);
    expect(v.layout()).toEqual(was);
  });

  it('Scenario "A walk out of the window": the camera goes along at the player\'s zoom', () => {
    const v = camera(3);
    const { zoom } = v.layout();
    for (let x = 25; x < 45; x++) {
      v.frame([x, 25, 1, 1]);
      expect(holds(v, [x, 25, 1, 1])).toBe(true);
      expect(v.layout().zoom).toBe(zoom);
    }
  });

  it("holds both on the flat map too, on whole cells inside the map", () => {
    const v = camera(3);
    v.now({ loose: false });
    v.frame([30, 40, 15, 10]);
    const [x, y, cols, rows] = v.layout().win;
    expect([x, y].every(Number.isInteger)).toBe(true);
    expect([x <= 30, y <= 40, x + cols >= 45, y + rows >= 50, y + rows <= 50]).toEqual([true, true, true, true, true]);
  });

  it("is over with the next look, and not taken by a view that doesn't follow", () => {
    const v = camera(3);
    const { zoom } = v.layout();
    v.frame([25, 25, 18, 1]);
    v.now({ look: [2, 40, 40, "follow"], actor: [40, 40] });
    expect(v.layout().zoom).toBe(zoom);
    expect(v.layout().cam[0] + Math.floor(v.layout().cam[2] / 2)).toBe(40);
    v.act("pan(1,0)");
    expect(v.frame([10, 10, 18, 1])).toBe(false);
  });

  it("is the player's from where it is, once they pan", () => {
    const v = camera(3);
    const { zoom } = v.layout();
    v.frame([40, 25, 1, 1]);
    const [c, , cols] = v.layout().look;
    v.act("pan(1,0)");
    const [d, , now] = v.layout().look;
    expect(v.layout().zoom).toBe(zoom);
    expect(Math.abs(d + now / 2 - (c + cols / 2) - 1)).toBeLessThanOrEqual(1);
  });
});
