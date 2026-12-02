// A motion played on the client: frames on a motion timeline of the display's frames (steady-motion), then the
// after-cells; finish() paints what was left at once. Cells and resizes mid-motion (motion.ts). And the mouse's
// modifiers as a message carries them.
import { describe, expect, it } from "vitest";
import { CellGrid } from "../src/grid";
import { modifiers } from "../src/input";
import { MapMotion } from "../src/motion";
import { Player, STALL_MS, type CutReason } from "../src/player";
import { shotAt, type ShotEffect } from "../src/shots";
import type { FireEffect } from "../src/fire";
import type { Cell, CellPatch, Op, PlayFrame } from "../src/protocol";

const cell = (x: number): CellPatch => [x, 0, "Ai", "#ffffff", "#000000", 0];
const HZ60 = 1000 / 60;

/** A display whose frames the test runs by hand, at the times it gives. */
function display() {
  let pending: ((now: number) => void)[] = [];
  return {
    schedule: (fn: (now: number) => void) => {
      pending.push(fn);
    },
    frame(now: number) {
      const due = pending;
      pending = [];
      for (const fn of due) fn(now);
    },
    get waiting() {
      return pending.length;
    },
  };
}

/** A player on a scripted display, with what it painted (the frame's first cell's x, the display frame's index and
 *  time), its `played` reports, its cuts and dropped effects, and the effects it started. */
function rig(frames: PlayFrame[], effects: FireEffect[] = [], speed = 1) {
  const d = display();
  const s = {
    now: 0,
    index: -1,
    painted: [] as { x: number | null; index: number; now: number; clock: number }[],
    played: [] as number[], // display-frame indexes
    cuts: [] as { reason: CutReason; left: number }[],
    late: [] as number[],
    stalls: [] as number[],
    dropped: 0,
    started: [] as [FireEffect[], number][],
  };
  const p: Player = new Player(
    (c) => s.painted.push({ x: c.length ? c[0][0] : null, index: s.index, now: s.now, clock: p.clock(s.now) }),
    d.schedule,
    () => {},
    () => {},
    (fx, start) => s.started.push([fx, start]),
    () => s.dropped++,
    () => s.now,
    () => s.played.push(s.index),
    { late: (ms) => s.late.push(ms), stall: (g) => s.stalls.push(g), cut: (reason, left) => s.cuts.push({ reason, left }) },
  );
  p.play(frames, [], effects, speed);
  const at = (t: number) => {
    s.now = t;
    s.index++;
    d.frame(t);
  };
  /** Display frames at `times` until the motion ends (or the times run out). */
  const run = (times: number[]) => {
    for (const t of times) {
      if (!p.playing) break;
      at(t);
    }
  };
  return { d, p, s, at, run };
}

const steps = (n: number, ms: number): PlayFrame[] => Array.from({ length: n }, (_, i) => ({ ms, cells: [cell(i + 1)] }));
/** Display frame times `interval` apart from `from`, `n` of them, each moved by `jitter(i)`. */
const times = (n: number, interval: number, from = 0, jitter = (_i: number) => 0) =>
  Array.from({ length: n }, (_, i) => from + i * interval + jitter(i));
/** The painted frames only (the after-cells, empty here, left out). */
const framesOf = <P extends { x: number | null }>(s: { painted: P[] }): P[] => s.painted.filter((p) => p.x !== null);

describe("the motion timeline", () => {
  it("paints even steps on a jittered 60 Hz display (scenario: Even steps on a 60 Hz display)", () => {
    const { s, run } = rig(steps(8, 50));
    run(times(40, HZ60, 1000, (i) => (i % 2 ? 0.3 : -0.3)));
    const painted = framesOf(s);
    expect(painted.map((p) => p.x)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
    for (let k = 1; k < painted.length; k++) expect(painted[k].index - painted[k - 1].index).toBe(3);
    expect(s.played).toEqual([painted[7].index + 3]);
    expect(s.cuts).toEqual([]);
  });

  it("keeps each step whichever side of 60 Hz the display runs", () => {
    for (const interval of [16.6, 16.7]) {
      const { s, run } = rig(steps(8, 50));
      run(times(40, interval));
      const painted = framesOf(s);
      for (let k = 1; k < painted.length; k++) expect(painted[k].index - painted[k - 1].index).toBe(3);
    }
  });

  it("never drifts on a 144 Hz display (scenario: No drift on a 144 Hz display)", () => {
    const { s, run } = rig(steps(10, 50));
    run(times(100, 6.94));
    const painted = framesOf(s);
    expect(painted.length).toBe(10);
    const first = painted[0].now;
    painted.forEach((p, k) => expect(Math.abs(p.now - first - 50 * k)).toBeLessThanOrEqual(3.5));
    expect(painted[9].now - first).toBeLessThanOrEqual(453.5);
  });

  it("pauses on a hitch, never compresses (scenario: A hitch pauses the motion)", () => {
    const { s, at, run } = rig(steps(4, 50));
    for (const t of times(4, HZ60)) at(t); // the second frame painted on the fourth display frame (t = 50)
    expect(framesOf(s).map((p) => p.x)).toEqual([1, 2]);
    const hitch = 3 * HZ60 + 200;
    at(hitch);
    expect(framesOf(s).map((p) => [p.x, p.now])).toEqual([
      [1, 0],
      [2, 3 * HZ60],
      [3, hitch],
    ]); // the third only: the motion moved 50 ms, not 200
    expect(s.stalls).toEqual([200]);
    run(times(20, HZ60, hitch + HZ60));
    const painted = framesOf(s);
    expect(painted[3].index - painted[2].index).toBe(3);
    const perFrame = new Map<number, number>();
    for (const p of painted) perFrame.set(p.index, (perFrame.get(p.index) ?? 0) + 1);
    expect(Math.max(...perFrame.values())).toBe(1); // no display frame paints two
  });

  it("paints one short frame a display frame on a slow display (scenario: Short frames on a slow display)", () => {
    const { s, p, run } = rig(steps(10, 30));
    run(times(20, 50));
    const painted = framesOf(s);
    expect(painted.map((q) => q.x)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
    painted.forEach((q, k) => expect(q.index).toBe(k)); // each display frame one frame, in order
    painted.forEach((q, k) => expect(q.clock - painted[0].clock).toBeCloseTo(30 * k, 6));
    expect(p.playing).toBe(false);
    expect(s.played.length).toBe(1);
  });

  it("delays the rest after a late display frame (scenario: A late display frame delays the rest)", () => {
    const { s, at, run } = rig(steps(3, 50));
    at(0);
    at(120); // the second display frame, 120 ms after the first
    expect(framesOf(s).map((p) => [p.x, p.now])).toEqual([
      [1, 0],
      [2, 120],
    ]);
    run(times(10, HZ60, 120 + HZ60));
    const painted = framesOf(s);
    expect(painted[2].index - painted[1].index).toBe(3); // three display frames of 16.67 ms later
    expect(s.played).toEqual([painted[2].index + 3]);
  });

  it("reads one clock in a display frame, whichever callback runs first (scenario: One clock in a display frame)", () => {
    const d = display();
    const reads: number[] = [];
    let paintedAt: number | null = null;
    const p: Player = new Player(
      () => (paintedAt = p.clock(now)),
      d.schedule,
    );
    let now = 0;
    p.play(steps(4, 50), []);
    const layer = () => reads.push(p.clock(now));
    for (const t of times(12, HZ60, 0, (i) => (i % 2 ? 0.2 : -0.2))) {
      now = t;
      reads.length = 0;
      paintedAt = null;
      d.schedule(layer); // a layer whose callback runs before the player's this display frame
      const queued = d.waiting;
      d.frame(t);
      // the layers after the player's (re-scheduled by it during this display frame): read at the same `t`
      layer();
      expect(queued).toBeGreaterThan(1);
      expect(reads[0]).toBe(reads[1]);
      if (paintedAt !== null) expect(paintedAt).toBe(reads[0]);
    }
  });

  it("reports late frames on the record, and the frames on time within half a display frame", () => {
    const { s, at, run } = rig(steps(4, 50));
    run(times(6, HZ60));
    expect(s.late.every((ms) => Math.abs(ms) <= HZ60 / 2)).toBe(true);
    at(5 * HZ60 + 120);
    expect(s.late[s.late.length - 1]).toBeGreaterThan(HZ60 / 2);
  });
});

describe("the motion player", () => {
  const frames: PlayFrame[] = [
    { ms: 50, cells: [cell(1)] },
    { ms: 50, cells: [cell(2)] },
  ];

  it("paints the frames on the timeline, then the after-cells", () => {
    const d = display();
    const painted: CellPatch[][] = [];
    const p = new Player((c) => painted.push(c), d.schedule);
    p.play(frames, [cell(3)]);
    d.frame(0);
    expect(painted).toEqual([[cell(1)]]);
    d.frame(HZ60);
    d.frame(2 * HZ60);
    expect(painted.length).toBe(1); // the first frame still shows
    d.frame(3 * HZ60);
    expect(painted).toEqual([[cell(1)], [cell(2)]]);
    d.frame(5 * HZ60);
    expect(painted.length).toBe(2);
    d.frame(6 * HZ60);
    expect(painted).toEqual([[cell(1)], [cell(2)], [cell(3)]]);
    expect(p.playing).toBe(false);
    expect(d.waiting).toBe(0);
  });

  it("reports the motion played at its end, not when a key ends it", () => {
    const { s, p, at, run } = rig(frames);
    run(times(10, HZ60));
    expect(s.played.length).toBe(1);
    p.play(frames, []);
    at(1000);
    p.finish("key"); // a key: no report (the server ended the motion before answering it)
    at(1100);
    expect(s.played.length).toBe(1);
    p.play(frames, []);
    at(1200);
    p.finish("press");
    expect(s.played.length).toBe(1);
  });

  it("reports a motion a view ends (scenario: A view ends a motion and reports it)", () => {
    const { s, p, at } = rig(steps(4, 50));
    for (const t of times(4, HZ60)) at(t); // the second of four frames shows
    p.finish("view");
    expect(framesOf(s).map((q) => q.x)).toEqual([1, 2, 3, 4]); // the frames left painted at once
    expect(s.played.length).toBe(1);
    expect(s.cuts).toEqual([{ reason: "view", left: 150 }]);
  });

  it("reports a motion a new play replaces", () => {
    const { s, p, at } = rig(steps(4, 50));
    at(0);
    p.play(steps(2, 50), []);
    expect(s.played.length).toBe(1);
    expect(s.cuts[0].reason).toBe("stale");
  });

  it("keeps the last frame until the next patch (scenario: The last frame stays until the next patch)", () => {
    const d = display();
    const painted: CellPatch[][] = [];
    const p = new Player((c) => painted.push(c), d.schedule);
    p.play(frames, []); // a `play` has no after-cells
    for (const t of times(8, HZ60)) d.frame(t);
    expect(painted).toEqual([[cell(1)], [cell(2)], []]); // the last frame's cells stay: nothing painted over them
    expect(p.playing).toBe(false);
    p.finish("view"); // the patch the motion's end brings comes after: nothing left to paint, nothing recorded
    expect(painted.length).toBe(3);
  });

  it("paints what was left on finish(): the rest at once, in order, the after-cells last", () => {
    const d = display();
    const painted: CellPatch[][] = [];
    const p = new Player((c) => painted.push(c), d.schedule);
    p.play(frames, [cell(3)]);
    d.frame(0);
    p.finish("key");
    expect(painted).toEqual([[cell(1)], [cell(2)], [cell(3)]]);
    d.frame(16); // the display frame scheduled before does nothing now
    expect(painted.length).toBe(3);
  });

  it("puts a key's cut on record (scenario: A key's cut on record)", () => {
    const fx = { at: 0, kind: "fire", origin: [3, 5] as [number, number], cells: [[4, 5]] as [number, number][], aim: null };
    const { s, p, at } = rig(steps(8, 50), [fx]); // 400 ms of frames
    for (const t of times(7, HZ60)) at(t); // the motion time at 100 ms: 300 left
    p.finish("key");
    expect(framesOf(s).map((q) => q.x)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
    expect(s.dropped).toBe(1);
    expect(s.cuts).toEqual([{ reason: "key", left: 300 }]);
    expect(s.played).toEqual([]);
  });

  it("holds cells that arrive mid-motion for its end (scenario: Cells mid-motion wait for the end)", () => {
    const { s, p, at, run } = rig(steps(4, 50));
    for (const t of times(4, HZ60)) at(t); // the second of four frames shows
    p.defer([cell(9)]);
    expect(framesOf(s).map((q) => q.x)).toEqual([1, 2]);
    run(times(30, HZ60, 4 * HZ60));
    const painted = framesOf(s);
    expect(painted.map((q) => q.x)).toEqual([1, 2, 3, 4, 9]); // the op's cells after the fourth
    expect(painted[2].index - painted[1].index).toBe(3); // the third and fourth on their own display frames
    expect(painted[3].index - painted[2].index).toBe(3);
    expect(painted[4].index).toBe(painted[3].index + 3); // with the motion's end
    expect(s.cuts).toEqual([]);
    expect(s.played).toEqual([painted[3].index + 3]);
    p.defer([cell(10)]); // idle: painted at once
    expect(framesOf(s).map((q) => q.x).at(-1)).toBe(10);
  });

  it("applies a frame's ops in the same paint as its cells, and the rest on finish()", () => {
    const d = display();
    const log: string[] = [];
    const set = (text: string): Op => ({ op: "set", s: 0, id: "status", f: { text } });
    const p = new Player(
      (c) => log.push(`cells ${c.length ? c[0][0] : "-"}`),
      d.schedule,
      () => {},
      (ops) => log.push(...ops.map((o) => `set ${(o as unknown as { f: { text: string } }).f.text}`)),
    );
    p.play(
      [
        { ms: 50, cells: [cell(1)] },
        { ms: 50, cells: [cell(2)], ops: [set("lit")] },
        { ms: 50, cells: [cell(3)], ops: [set("plain")] },
      ],
      [],
    );
    d.frame(0);
    d.frame(50);
    expect(log).toEqual(["cells 1", "cells 2", "set lit"]); // with its frame, not before or after
    p.finish("key");
    expect(log).toEqual(["cells 1", "cells 2", "set lit", "cells 3", "set plain", "cells -"]);
  });
});

describe("a map's motion (motion.ts)", () => {
  const row = (glyph: string): Cell[][] => [[0, 1, 2, 3, 4].map(() => [glyph, "#ffffff", "#000000", 0] as Cell)];

  function mapRig() {
    const grid = new CellGrid();
    const d = display();
    const draws: string[] = [];
    let index = -1;
    const played: number[] = [];
    const cuts: CutReason[] = [];
    const p = new Player(
      (c) => grid.apply(c),
      d.schedule,
      () => {},
      () => {},
      () => {},
      () => {},
      () => 0,
      () => played.push(index),
      { cut: (reason) => cuts.push(reason) },
    );
    const m = new MapMotion(
      () => p,
      grid,
      () => draws.push(grid.rows[0].map((c) => c[0]).join("")),
      (c) => grid.apply(c),
    );
    const at = (t: number) => {
      index++;
      d.frame(t);
    };
    return { grid, p, m, draws, played, cuts, at };
  }

  const walk: PlayFrame[] = [1, 2, 3, 4].map((x) => ({ ms: 50, cells: [[x, 0, "W", "#ffffff", "#000000", 0]] }));

  it("draws the frame on show again on a resize and plays on (scenario: A resize mid-motion)", () => {
    const { p, m, draws, played, cuts, at } = mapRig();
    m.whole(row("."));
    p.play(walk, []);
    for (const t of times(4, HZ60)) at(t); // the second of four frames shows
    m.whole(row(".")); // the same cells, the box resized: the effect runs again
    expect(draws.at(-1)).toBe(".WW.."); // drawn again showing the second frame
    expect(p.playing).toBe(true);
    for (const t of times(30, HZ60, 4 * HZ60)) if (p.playing) at(t);
    expect(played.length).toBe(1);
    expect(cuts).toEqual([]);
  });

  it("holds a cells op and new whole cells of the same shape for the frames' end", () => {
    const { grid, p, m, played, cuts, at } = mapRig();
    m.whole(row("."));
    p.play(walk, []);
    for (const t of times(4, HZ60)) at(t);
    m.cells([[0, 0, "X", "#ffffff", "#000000", 0]]);
    m.whole(row(","));
    expect(grid.rows[0].map((c) => c[0]).join("")).toBe(".WW..");
    for (const t of times(30, HZ60, 4 * HZ60)) if (p.playing) at(t);
    expect(grid.rows[0].map((c) => c[0]).join("")).toBe(",,,,,"); // in order: the op's, then the whole cells
    expect(played.length).toBe(1);
    expect(cuts).toEqual([]);
  });

  it("ends the motion for whole cells of another shape (another map)", () => {
    const { grid, p, m, played, cuts, at } = mapRig();
    m.whole(row("."));
    p.play(walk, []);
    at(0);
    m.whole([[["#", "#ffffff", "#000000", 0]]]);
    expect(p.playing).toBe(false);
    expect(cuts).toEqual(["stale"]);
    expect(played.length).toBe(1);
    expect(grid.rows).toEqual([[["#", "#ffffff", "#000000", 0]]]);
  });
});

describe("the mouse's modifiers", () => {
  it("carry only what is held", () => {
    expect(modifiers({ shiftKey: true, ctrlKey: false, altKey: false })).toEqual({ shift: true });
    expect(modifiers({ shiftKey: false, ctrlKey: true, altKey: true })).toEqual({ ctrl: true, alt: true });
    expect(modifiers({ shiftKey: false, ctrlKey: false, altKey: false })).toEqual({});
  });
});

describe("a motion's effects", () => {
  const fx = { at: 0, kind: "fire", origin: [3, 5] as [number, number], cells: [[4, 5]] as [number, number][], aim: null };
  const frames: PlayFrame[] = [
    { ms: 50, cells: [cell(1)] },
    { ms: 900, cells: [cell(2)] },
  ];

  it("start from the first frame's paint", () => {
    const { s, p, at } = rig(frames, [fx]);
    expect(s.started).toEqual([]);
    at(40);
    expect(s.started).toEqual([[[fx], p.clock(40)]]);
    at(100);
    expect(s.started.length).toBe(1);
  });

  it("are dropped when a key ends the motion, left to die down near its natural end", () => {
    const cut = rig(frames, [fx]);
    cut.at(0);
    cut.at(200);
    cut.p.finish("key");
    expect(cut.s.dropped).toBe(1);
    const ends = rig(frames, [fx]);
    for (const t of times(55, HZ60, 1000)) ends.at(t); // the motion time near 900 of 950: within CUT_SLACK_MS
    ends.p.finish("key");
    expect(ends.s.dropped).toBe(0);
  });

  it("move on every display frame of a shot's flight (scenario: A shot moves on every display frame)", () => {
    const shot: ShotEffect = { at: 0, kind: "shot", from: [0, 0], to: [10, 0], ms: 150, glyph: "•", colour: "" };
    const { s, p, at } = rig([...steps(3, 50), { ms: 100, cells: [cell(9)] }], [shot as unknown as FireEffect]);
    const seen: (number[] | null)[] = [];
    let hitAt: number | null = null;
    for (const t of times(12, HZ60)) {
      at(t);
      const [[[e], t0]] = s.started as unknown as [[ShotEffect[], number]];
      seen.push(shotAt(e, p.clock(t) - (t0 + e.at)));
      if (hitAt === null && framesOf(s).at(-1)?.x === 9) hitAt = seen.length - 1;
    }
    const flight = seen.slice(0, hitAt!);
    for (let i = 1; i < flight.length; i++) expect(flight[i]![0]).toBeGreaterThan(flight[i - 1]![0]);
    expect(seen[hitAt!]).toEqual([10.5, 0.5]); // landed with the frame that shows the hit
  });

  it("keep to the frames: a shot whose frame is painted late lands as late (scenario: A shot keeps to the frames)", () => {
    const shot: ShotEffect = { at: 50, kind: "shot", from: [0, 0], to: [10, 0], ms: 50, glyph: "•", colour: "" };
    const { s, p, at } = rig(
      [
        { ms: 50, cells: [cell(1)] },
        { ms: 50, cells: [cell(2)] }, // the shot's frame
        { ms: 50, cells: [cell(3)] }, // the hit
      ],
      [shot as unknown as FireEffect],
    );
    at(0);
    const [[[e], t0]] = s.started as unknown as [[ShotEffect[], number]];
    const flying = (wall: number) => shotAt(e, p.clock(wall) - (t0 + e.at));
    at(120); // the shot's frame, on a display frame 120 ms after the one before
    expect(flying(120)).toEqual([0.5, 0.5]); // it leaves with its frame
    expect(flying(120 + 25)![0]).toBeCloseTo(5.5, 6); // halfway 25 ms after
    let landed: number | null = null;
    for (const t of times(10, HZ60, 120 + HZ60)) {
      at(t);
      if (landed === null && flying(t)?.[0] === 10.5) landed = t;
    }
    expect(landed! - (e.at + e.ms)).toBeCloseTo(120 - STALL_MS, 6); // 70 ms later than its at + ms on the wall clock
    expect(framesOf(s).find((q) => q.x === 3)!.now).toBeCloseTo(landed!, 6); // with the frame that shows the hit
  });

  it("run as fast as the motion speed: the effects' times and clock scaled", () => {
    const { s, p, at } = rig([{ ms: 25, cells: [cell(1)] }, { ms: 450, cells: [cell(2)] }], [{ ...fx, at: 25 }], 2);
    at(1000);
    const [[[e], t0]] = s.started as unknown as [[{ at: number }[], number]];
    expect(e.at).toBe(50); // 25 ms of the frames at speed 2: 50 ms of the flames' own
    expect(p.clock(1010) - t0).toBe(20);
    expect(p.motionTime(1010)).toBe(10);
  });

  it("run on at 1 from where the motion left them once it ends", () => {
    const { p, run } = rig(frames, [fx], 2);
    run(times(80, HZ60, 1000));
    expect(p.playing).toBe(false);
    const end = p.clock(5000);
    expect(p.clock(5100) - end).toBeCloseTo(100, 6);
  });
});
