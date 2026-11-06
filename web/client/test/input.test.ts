// The keyboard and the mouse as the client sends them: Textual's key names, typed text, cells, coalesced moves.
import { describe, expect, it } from "vitest";
import { GUARDED, KEPT, MoveCoalescer, cellAt, keyMessage, wheelMessage } from "../src/input";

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
});

describe("the mouse", () => {
  it("lands on the cell under it", () => {
    expect(cellAt(0, 0, 9.6, 19.2)).toEqual([0, 0]);
    expect(cellAt(9.6 * 12 + 4, 19.2 * 3 + 18, 9.6, 19.2)).toEqual([12, 3]);
    expect(cellAt(-3, -1, 9.6, 19.2)).toEqual([0, 0]);
  });

  it("moves at most once a frame, and only to another cell", () => {
    const sent: [number, number][] = [];
    const frames: (() => void)[] = [];
    const moves = new MoveCoalescer(
      (c) => sent.push(c),
      (fn) => frames.push(fn),
    );
    moves.move([1, 1]);
    moves.move([2, 1]);
    moves.move([3, 1]);
    expect(frames).toHaveLength(1);
    frames.shift()!();
    expect(sent).toEqual([[3, 1]]);
    moves.move([3, 1]);
    frames.shift()!();
    expect(sent).toEqual([[3, 1]]);
  });
});

describe("the wheel over a map", () => {
  const wheel = (mods: Partial<{ ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }> = {}, deltaY = -100) => ({
    deltaX: 0,
    deltaY,
    shiftKey: false,
    ctrlKey: false,
    altKey: false,
    metaKey: false,
    ...mods,
  });

  it("zooms with ctrl, pans without", () => {
    expect(wheelMessage("map", wheel({ ctrlKey: true }), [4, 2], false)).toEqual({ type: "map", id: "map", action: "zoom", x: 4, y: 2, dy: -1 });
    expect(wheelMessage("map", wheel({}, 100), [4, 2], false)).toEqual({ type: "map", id: "map", action: "wheel", x: 4, y: 2, dy: 1 });
  });

  it('Scenario "The wheel on a fixed map": the zoom modifier sends nothing (its zoom is the presenter\'s)', () => {
    expect(wheelMessage("zoom0", wheel({ ctrlKey: true }), [4, 2], true)).toBeNull();
    expect(wheelMessage("zoom0", wheel({ metaKey: true }), [4, 2], true)).toBeNull();
    expect(wheelMessage("zoom0", wheel({}, 100), [4, 2], true)?.action).toBe("wheel"); // a pan is still a pan
  });
});
