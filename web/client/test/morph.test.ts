// The tactical transition's pure parts (map-3d-tactical-transition): the camera's poses, the end's corners against
// the flat map's cellRect(), the clock. The scene on a GPU is what the `web` tests check (tests/test_web_map_3d.py).
import { describe, expect, it } from "vitest";
import { FOV, M, MORPH_MS, TILT, TRANSITION_MS, Transition, ease, foldAt, poseAt, project, tacticalRect, type Layout } from "../src/map3d/morph";
import { STALL_MS } from "../src/player";

const RAD = Math.PI / 180;

/** The layout of "The corners line up": cam [10, 3, 24, 12], tactical [8, 2], 8.4 x 19 characters at zoom 1.25, a
 * ratio of 1.5, the flat canvas 6 pixels right of the 3D canvas's corner. */
function corners(): Layout {
  const zoom = 1.25;
  return { cam: [10, 3, 24, 12], tactical: [8, 2], cw: 8.4 * zoom, lh: 19 * zoom, dpr: 1.5, pr: 1.5, size: [1800, 900], corner: [6, 0] };
}

describe("the poses", () => {
  it("The corners line up: every corner of every cell of the window within half a device pixel of cellRect()'s", () => {
    const l = corners();
    const middle = { cx: l.cam[0] + l.cam[2] / 2, cz: l.cam[1] + l.cam[3] / 2, r: 57.3 };
    let worst = 0;
    // from the window's middle, and from a camera that looks past the map's edge (the flat window stops at it)
    for (const pose of [middle, { ...middle, cx: l.cam[0] + 0.5, cz: l.cam[1] - 2 }].map((start) => poseAt(1, start, l)))
      for (let r = l.cam[1]; r < l.cam[1] + l.cam[3]; r++)
      for (let c = l.cam[0]; c < l.cam[0] + l.cam[2]; c++) {
        const [x0, y0, x1, y1] = tacticalRect(l, c, r);
        const want: [number, number, number, number][] = [
          [c, r, x0, y0],
          [c + 1, r, x1, y0],
          [c, r + 1, x0, y1],
          [c + 1, r + 1, x1, y1],
        ];
        for (const [x, z, u, v] of want) {
          const [pu, pv] = project(pose, l.size, x, 0, z);
          worst = Math.max(worst, Math.abs(pu - u), Math.abs(pv - v));
        }
      }
    expect(worst).toBeLessThanOrEqual(0.5 + 1e-9); // a rounding tie lands exactly half a pixel off
  });

  it("The poses at the ends: the 3D view's fitted camera at 0, straight down eight times farther at 1", () => {
    const l: Layout = { cam: [0, 0, 30, 14], tactical: [4, 1], cw: 8.4, lh: 19, dpr: 1, pr: 1, size: [1200, 600], corner: [0, 0] };
    const start = { cx: 15, cz: 7, r: 80 };
    const at0 = poseAt(0, start, l);
    expect(at0.pitch).toBeCloseTo(TILT);
    expect(2 * Math.atan(300 / at0.fy) / RAD).toBeCloseTo(FOV);
    expect(at0.fx).toBeCloseTo(at0.fy);
    expect([at0.px, at0.py]).toEqual([600, 300]);
    // the eye where the 3D view puts it: r away from the look point, tilted TILT from straight down
    expect(at0.eye[1]).toBeCloseTo(80 * Math.cos(TILT * RAD));
    expect(at0.eye[2]).toBeCloseTo(7 + 80 * Math.sin(TILT * RAD));
    expect(project(at0, l.size, 15, 0, 7).map((v) => Math.round(v * 1000) / 1000)).toEqual([600, 300]);
    const at1 = poseAt(1, start, l);
    expect(at1.pitch).toBe(0);
    expect(at1.r).toBeCloseTo(8 * 80);
    // half way through the morph the camera is between the two
    const mid = poseAt(ease(M / 2), start, l);
    expect(mid.pitch).toBeGreaterThan(0);
    expect(mid.pitch).toBeLessThan(TILT);
  });

  it("the look point shows at the principal point all the way", () => {
    const l = corners();
    const start = { cx: 22, cz: 9, r: 40 };
    for (const e of [0, 0.25, 0.5, 0.75, 1]) {
      const pose = poseAt(e, start, l);
      const [u, v] = project(pose, l.size, 22, 0, 9);
      expect(u).toBeCloseTo(pose.px, 6);
      expect(v).toBeCloseTo(pose.py, 6);
    }
  });
});

describe("the clock", () => {
  it("A hitch: a display frame 300 ms after the one before moves the transition by 50 ms", () => {
    const t = new Transition("tactical");
    t.step(1000); // the clock starts
    t.step(1016);
    const before = t.p;
    t.step(1316);
    expect(t.p - before).toBeCloseTo(STALL_MS / TRANSITION_MS);
  });

  it("`3` mid-way: the progress kept, played back the other way, over as long", () => {
    const t = new Transition("tactical");
    let now = 0;
    t.step(now);
    for (let i = 0; i < 9; i++) t.step((now += 16.667)); // 150 ms in
    const at = t.p;
    expect(at).toBeCloseTo(150 / TRANSITION_MS, 3);
    t.reverse();
    expect(t.toward).toBe("3d");
    expect(t.p).toBe(at);
    let frames = 0;
    while (!t.done) {
      t.step((now += 16.667));
      frames++;
    }
    expect(frames).toBe(9);
    expect(t.p).toBe(0);
  });

  it("toward 3D: from 1 down, held at M while `hold`", () => {
    const t = new Transition("3d");
    expect(t.p).toBe(1);
    let now = 0;
    t.step(now);
    for (let i = 0; i < 20; i++) t.step((now += 16), true);
    expect(t.p).toBe(M);
    t.step((now += 16));
    expect(t.p).toBeLessThan(M);
    t.finish();
    expect(t.done).toBe(true);
    expect(t.hook()).toBe("3d,0.000");
  });

  it("the fold: the morph then the handoff", () => {
    expect(foldAt(0)).toEqual({ e: 0, lift: 1, fade: 1, outside: 0, opacity: 1 });
    const end = foldAt(M);
    expect([end.e, end.lift, end.fade, end.outside, end.opacity]).toEqual([1, 0, 0, 1, 1]);
    expect(foldAt(1).opacity).toBe(0);
    expect(foldAt(M + (1 - M) / 2).opacity).toBeCloseTo(0.5);
    expect(MORPH_MS / TRANSITION_MS).toBe(M);
  });
});
