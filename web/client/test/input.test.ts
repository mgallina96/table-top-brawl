// The keyboard and the mouse as the client sends them: Textual's key names, typed text, cells, coalesced moves.
import { describe, expect, it } from "vitest";
import { DragPan, GUARDED, KEPT, keyMessage, wheelMessage } from "../src/input";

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

  it('Scenario "The wheel never zooms": it pans; with ctrl or cmd (a pinch) it sends nothing', () => {
    expect(wheelMessage("map", wheel({}, 100), [4, 2])).toEqual({ type: "map", id: "map", action: "wheel", x: 4, y: 2, dy: 1 });
    expect(wheelMessage("map", wheel({ ctrlKey: true }), [4, 2])).toBeNull();
    expect(wheelMessage("zoom0", wheel({ metaKey: true }), [4, 2])).toBeNull();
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
});
