// A motion played on the client: frames on the display's frames, each at least its ms, then the after-cells;
// finish() paints what was left at once. And the mouse's modifiers as a message carries them.
import { describe, expect, it } from "vitest";
import { modifiers } from "../src/input";
import { Player } from "../src/player";
import type { CellPatch, Op, PlayFrame } from "../src/protocol";

const cell = (x: number): CellPatch => [x, 0, "Ai", "#ffffff", "#000000", 0];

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

describe("the motion player", () => {
  const frames: PlayFrame[] = [
    { ms: 50, cells: [cell(1)] },
    { ms: 50, cells: [cell(2)] },
  ];

  it("paints a frame once its predecessor has shown for its ms, then the after-cells", () => {
    const d = display();
    const painted: CellPatch[][] = [];
    const p = new Player((c) => painted.push(c), d.schedule);
    p.play(frames, [cell(3)]);
    d.frame(0);
    expect(painted).toEqual([[cell(1)]]);
    d.frame(16);
    d.frame(33);
    expect(painted.length).toBe(1); // the first frame still shows
    d.frame(50);
    expect(painted).toEqual([[cell(1)], [cell(2)]]);
    d.frame(99);
    expect(painted.length).toBe(2);
    d.frame(100);
    expect(painted).toEqual([[cell(1)], [cell(2)], [cell(3)]]);
    expect(p.playing).toBe(false);
    expect(d.waiting).toBe(0);
  });

  it("keeps the server's pace on a slow display: a late display frame paints every frame already due, in order", () => {
    // a long shot: ten 30 ms frames, on a display that only manages a frame every 50 ms (a busy map)
    const d = display();
    const painted: CellPatch[][] = [];
    const p = new Player((c) => painted.push(c), d.schedule);
    const flight: PlayFrame[] = Array.from({ length: 10 }, (_, i) => ({ ms: 30, cells: [cell(i)] }));
    p.play(flight, [cell(99)]);
    for (const t of [0, 50, 100, 150]) d.frame(t);
    // due at 0, 30, 60, 90, 120 and 150: six frames by 150 ms, not one per display frame (four)
    expect(painted).toEqual(flight.slice(0, 6).map((f) => f.cells));
    for (const t of [200, 250, 300]) d.frame(t);
    expect(painted).toEqual([...flight.map((f) => f.cells), [cell(99)]]); // all ten by 300 ms, then the after-cells
    expect(p.playing).toBe(false);
  });

  it("drops what was left on finish(): the rest painted at once, in order, the after-cells last", () => {
    const d = display();
    const painted: CellPatch[][] = [];
    const p = new Player((c) => painted.push(c), d.schedule);
    p.play(frames, [cell(3)]);
    d.frame(0);
    p.finish();
    expect(painted).toEqual([[cell(1)], [cell(2)], [cell(3)]]);
    d.frame(16); // the display frame scheduled before does nothing now
    expect(painted.length).toBe(3);
  });

  it("counts finish() after the last frame as the motion's end (the server's patch came a little early)", () => {
    const d = display();
    const ends: number[] = [];
    const p = new Player(() => {}, d.schedule, (now) => ends.push(now));
    p.play(frames, []);
    d.frame(0);
    d.frame(60); // both frames painted, the last waiting out its ms
    expect(ends.length).toBe(2);
    p.finish();
    expect(ends.length).toBe(3);
    const cut = new Player(() => {}, d.schedule, (now) => ends.push(now));
    cut.play(frames, []);
    d.frame(100); // the first frame only: finished early, a cut, not an end
    cut.finish();
    expect(ends.length).toBe(4);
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
    p.finish();
    expect(log).toEqual(["cells 1", "cells 2", "set lit", "cells 3", "set plain", "cells -"]);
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

  function player(clock: { now: number }) {
    const d = display();
    const started: [unknown[], number][] = [];
    let dropped = 0;
    const p = new Player(
      () => {},
      d.schedule,
      () => {},
      () => {},
      (effects, start) => started.push([effects, start]),
      () => dropped++,
      () => clock.now,
    );
    return { d, p, started, dropped: () => dropped };
  }

  it("start from the first frame's paint", () => {
    const { d, p, started } = player({ now: 0 });
    p.play(frames, [], [fx]);
    expect(started).toEqual([]);
    d.frame(40);
    expect(started).toEqual([[[fx], 40]]);
    d.frame(100);
    expect(started.length).toBe(1);
  });

  it("are dropped when a key ends the motion, left to die down at its natural end", () => {
    const clock = { now: 0 };
    const cut = player(clock);
    cut.p.play(frames, [], [fx]);
    cut.d.frame(0);
    clock.now = 200;
    cut.p.finish();
    expect(cut.dropped()).toBe(1);
    const ends = player(clock);
    ends.p.play(frames, [], [fx]);
    ends.d.frame(1000);
    ends.d.frame(1050);
    clock.now = 1900; // the patch the motion's end brings, a little before this display's clock got there
    ends.p.finish();
    expect(ends.dropped()).toBe(0);
  });
});
