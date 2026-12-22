// The keyboard and the mouse as the client sends them: Textual's key names, typed text, cells, coalesced moves.
import { describe, expect, it } from "vitest";
import { DragPan, GUARDED, KEPT, PanSender, keyMessage } from "../src/input";

type Mods = Partial<{ ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean; code: string }>;
const press = (key: string, mods: Mods = {}) =>
  keyMessage({ key, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...mods });

describe("keys", () => {
  it("go by Textual's names", () => {
    expect(press("ArrowLeft")).toEqual({ type: "key", key: "left" });
    expect(press("Home")).toEqual({ type: "key", key: "home" });
    expect(press("Enter")).toEqual({ type: "key", key: "enter" });
    expect(press("Escape")).toEqual({ type: "key", key: "escape" });
    expect(press("Tab", { shiftKey: true })).toEqual({ type: "key", key: "shift+tab" });
    expect(press(" ")).toEqual({ type: "key", key: "space" });
  });

  it("send a printable character as typed text", () => {
    expect(press("n")).toEqual({ type: "text", text: "n" });
    expect(press("?", { shiftKey: true })).toEqual({ type: "text", text: "?" });
    expect(press("N", { shiftKey: true })).toEqual({ type: "text", text: "N" });
  });

  it("name the browser's guarded keys, so the client stops them and sends them on", () => {
    expect(press("F5")).toEqual({ type: "key", key: "f5" });
    expect(press("r", { ctrlKey: true, code: "KeyR" })).toEqual({ type: "key", key: "ctrl+r" });
    expect(press("s", { ctrlKey: true, code: "KeyS" })).toEqual({ type: "key", key: "ctrl+s" });
    expect(press("n", { altKey: true, code: "KeyN" })).toEqual({ type: "key", key: "alt+n" });
    expect(press("N", { ctrlKey: true, shiftKey: true, code: "KeyN" })).toEqual({ type: "key", key: "ctrl+shift+n" });
    for (const k of GUARDED) expect(KEPT).not.toContain(k);
  });

  it("leave the system's own and the bare modifiers alone", () => {
    expect(press("c", { metaKey: true })).toBeNull();
    expect(press("Shift", { shiftKey: true })).toBeNull();
    expect(press("Control", { ctrlKey: true })).toBeNull();
  });

  it('Scenario "Zoom keys": ctrl with plus or minus, whatever key the layout gives them, is the map\'s zoom', () => {
    expect(press("=", { ctrlKey: true, code: "Equal" })).toEqual({ type: "key", key: "ctrl+plus" });
    expect(press("+", { ctrlKey: true, shiftKey: true, code: "Equal" })).toEqual({ type: "key", key: "ctrl+plus" });
    expect(press("+", { ctrlKey: true, code: "BracketRight" })).toEqual({ type: "key", key: "ctrl+plus" }); // Italian
    expect(press("+", { ctrlKey: true, code: "NumpadAdd" })).toEqual({ type: "key", key: "ctrl+plus" });
    expect(press("-", { ctrlKey: true, code: "Minus" })).toEqual({ type: "key", key: "ctrl+minus" });
    expect(press("-", { ctrlKey: true, code: "Slash" })).toEqual({ type: "key", key: "ctrl+minus" }); // Italian
    expect(press("-", { ctrlKey: true, code: "NumpadSubtract" })).toEqual({ type: "key", key: "ctrl+minus" });
    expect(press("+")).toEqual({ type: "text", text: "+" }); // without ctrl: typed, the AI's pace
  });
});

describe("the middle-button drag over a map", () => {
  it('Scenario "Drag to pan": whole cells, the window the other way, what\'s left kept', () => {
    const sent: [number, number][] = [];
    const drag = new DragPan(() => [20, 16], (dx, dy) => sent.push([dx, dy]));
    drag.start(100, 100);
    drag.move(110, 105); // less than a cell: nothing
    drag.move(125, 100); // 25 px right: one cell, the window one column left
    drag.move(145, 68); // 20 more right, 32 up
    expect(sent).toEqual([[-1, 0], [-1, 2]]);
  });

  it('Scenario "The map follows the mouse": slid by the move less the frames\' cells, however late they are', () => {
    const sent: [number, number][] = [];
    const drag = new DragPan(() => [20, 16], (dx, dy) => sent.push([dx, dy]));
    drag.start(100, 100, [5, 5]);
    drag.move(100, 108); // half a row down: no pan yet, the map slid 8 px
    expect(drag.slide([5, 5])).toEqual([0, 8]);
    drag.move(100, 120); // 20 px: a row asked for (the window up one)
    expect(sent).toEqual([[0, -1]]);
    expect(drag.slide([5, 5])).toEqual([0, 20]); // its frame not in yet: all of it slid
    expect(drag.slide([5, 4])).toEqual([0, 4]); // in: the rest of a row
    drag.move(100, 200); // far ahead of the frames: under the mouse all the same
    expect(drag.slide([5, 4])).toEqual([0, 84]);
    expect(drag.slide(null)).toEqual([0, 0]);
  });

  it("within a reach: slides as far as the mouse, stops at the edge, comes back with it", () => {
    const sent: [number, number][] = [];
    const drag = new DragPan(() => [1, 1], (dx, dy) => sent.push([dx, dy]));
    drag.start(0, 0, [5, 5], [0, 11, 0, 11]);
    drag.move(-4.25, 0);
    expect(drag.slide([5, 5])).toEqual([-4.25, 0]); // no frame in yet
    expect(drag.slide([9, 5])).toEqual([-0.25, 0]);
    drag.move(-10, 0); // four cells past the edge: the window goes six
    expect(drag.slide([11, 5])).toEqual([0, 0]);
    drag.move(-7, 0); // back, still past it: nothing moves
    expect(sent).toEqual([[4, 0], [2, 0]]);
    drag.move(-5, 0);
    expect(sent.at(-1)).toEqual([-1, 0]);
  });

  it('Scenario "A slow server": a drag begun before the last one\'s frames are in goes on from where that one left it', () => {
    const drag = new DragPan(() => [20, 16], () => {});
    drag.start(0, 0, [5, 5], [0, 50, 0, 50]);
    drag.move(-80, 0);
    drag.end();
    expect(drag.slide([5, 5])).toEqual([-80, 0]); // released, no frame in: it stays where it was left
    drag.start(0, 0, [5, 5], [0, 50, 0, 50], true);
    expect(drag.slide([5, 5])).toEqual([-80, 0]);
    drag.move(-20, 0);
    expect(drag.slide([9, 5])).toEqual([-20, 0]); // the first drag's frame in
    expect(drag.slide([10, 5])).toEqual([0, 0]);
  });

  it('Scenario "The release settles on a cell": more than half a cell left is one more, less is none', () => {
    const sent: [number, number][] = [];
    const drag = new DragPan(() => [20, 16], (dx, dy) => sent.push([dx, dy]));
    drag.start(0, 0, [5, 5]);
    drag.move(-31, 7); // a column and a half left, under half a row down
    drag.end();
    expect(sent).toEqual([[1, 0], [1, 0]]);
    expect(drag.slide([7, 5])).toEqual([0, 0]); // both frames in: nothing slid
  });
});

describe("the pans of a drag", () => {
  it('Scenario "A fast drag never queues": one pan waits for its answer, the moves meanwhile go as one', () => {
    const sent: [number, number][] = [];
    let answer: (() => void) | null = null;
    const pans = new PanSender(
      (dx, dy, done) => {
        sent.push([dx, dy]);
        answer = done;
      },
    );
    pans.pan(0, 1); // sent at once
    pans.pan(0, 1);
    pans.pan(1, 2); // both wait for the first's answer
    expect(sent).toEqual([[0, 1]]);
    answer!();
    expect(sent).toEqual([[0, 1], [1, 3]]);
    answer!(); // nothing waiting: nothing sent
    expect(sent).toHaveLength(2);
    expect(pans.idle).toBe(true);
    pans.pan(0, -1); // none in flight: at once
    expect(sent).toEqual([[0, 1], [1, 3], [0, -1]]);
    expect(pans.idle).toBe(false);
  });
});
