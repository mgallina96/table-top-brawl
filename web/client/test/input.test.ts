// The keyboard and the mouse as the client sends them: Textual's key names, typed text, cells, coalesced moves.
import { describe, expect, it } from "vitest";
import { GUARDED, KEPT, keyMessage, keyName } from "../src/input";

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

describe("the fight screen's ctrl keys (keyboard)", () => {
  const ctrl = (key: string, code: string, mods: Mods = {}) => (press(key, { ctrlKey: true, code, ...mods }) as { key: string }).key;

  it("the levels by the character, the fit from the digits and the numpad", () => {
    expect([ctrl(",", "Comma"), ctrl(".", "Period"), ctrl(".", "NumpadDecimal")]).toEqual(["ctrl+comma", "ctrl+full_stop", "ctrl+full_stop"]);
    expect([ctrl("0", "Digit0"), ctrl("0", "Numpad0"), ctrl("Home", "Home"), ctrl("i", "KeyI"), ctrl("k", "KeyK"), ctrl("ArrowUp", "ArrowUp")]).toEqual(["ctrl+0", "ctrl+0", "ctrl+home", "ctrl+i", "ctrl+k", "ctrl+up"]);
  });

  it("each is stopped in the browser and sent, none is one it keeps", () => {
    for (const k of ["ctrl+k", "ctrl+i", "ctrl+0", "ctrl+plus", "ctrl+minus", "ctrl+comma", "ctrl+full_stop", "ctrl+home", "ctrl+left", "ctrl+right", "ctrl+up", "ctrl+down"]) {
      expect(GUARDED).toContain(k);
      expect(KEPT).not.toContain(k);
    }
  });
});

it("a typed character is the key a map's view keys name", () => {
  expect(["[", "]", "<", ">", "?", ".", "H", "0"].map((text) => keyName({ type: "text", text }))).toEqual([
    "left_square_bracket",
    "right_square_bracket",
    "less_than_sign",
    "greater_than_sign",
    "question_mark",
    "full_stop",
    "H",
    "0",
  ]);
  expect(keyName({ type: "key", key: "shift+right" })).toBe("shift+right");
});
