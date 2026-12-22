import { describe, expect, it } from "vitest";
import type { Role, Size } from "../src/layout";
import { act, escape, focused, opening, press, shownOf, sidesOn, visible, type Move, type Page, type PanesNode, type ScreenState, type Settings } from "../src/screen";

const KEYS = { a: "focus_pane('actions')", F: "focus_pane('side')", D: "focus_pane('detailbox')", N: "focus_pane('log|strip')", m: "map", M: "expand", S: "side_overlay", "3": "view_3d" };
const PANES = {
  k: "Panes",
  id: "fight",
  roles: { side: "bar", turn: "turn", detailbox: "details", mappane: "map", strippane: "strip", stripnote: "note", logpane: "log" },
  switches: KEYS,
  acts: ["x", "d"],
  home: ["side", "detailbox", "log", "targets", "strip"],
  names: { actions: "action", map: "map", side: "fighters", detailbox: "details", log: "log" },
  beside: 0,
  strip: 5,
  fight: "f",
  back: 0,
} as unknown as PanesNode;
const HOLDER: Record<string, Role> = { actions: "turn", targets: "turn", side: "bar", detailbox: "details", map: "map", strip: "strip", log: "log" };
const DEFAULTS: Settings = { map_3d: false, hide_log: false };

/** A fight open on a screen of `size`: `press("m", ...)` as App.svelte does them. */
class Fight {
  state: ScreenState;
  focus: string | null = "actions";
  notices: string[] = [];
  settings: unknown[] = [];
  looks: (string | undefined)[] = [];
  constructor(public size: Size = [160, 45], settings: Partial<Settings> = {}, public panes = PANES) {
    this.state = opening({ ...DEFAULTS, ...settings }, panes);
  }
  get page(): Page {
    return { panes: this.panes, size: this.size, focus: this.focus, holds: (id) => HOLDER[id] ?? null };
  }
  done(move: Move | null): void {
    if (!move) return;
    this.state = move.state;
    this.focus = move.focus ?? this.focus;
    if (move.notice) this.notices.push(move.notice[0]);
    if (move.setting) this.settings.push(move.setting);
    this.looks.push(move.look);
  }
  press(...keys: string[]): this {
    for (const k of keys) this.done(k === "esc" ? escape(this.state, this.page) : k === "x" ? act(this.state, this.page) : press(this.state, KEYS[k as keyof typeof KEYS], this.page));
    return this;
  }
  get shown(): string[] {
    return Object.entries(shownOf(this.state, this.size)).flat().filter((_, i) => i % 2);
  }
}

describe("m: the map", () => {
  it('Scenario "The tall map": focused, over the panels, hidden, back beside them', () => {
    const f = new Fight([120, 35]);
    const seen = ["m", "m", "m", "m"].map((k) => [...f.press(k).shown, f.focus]);
    expect(seen).toEqual([["shown", "shown", "map"], ["wide", "shown", "map"], ["hidden", "shown", "actions"], ["shown", "shown", "map"]]);
  });

  it("starts hidden on a small window, and shows anyway", () => {
    expect(new Fight([90, 30]).shown[0]).toBe("hidden");
    expect(new Fight([120, 25]).shown[0]).toBe("hidden");
    const f = new Fight([90, 30]).press("m");
    expect([f.shown[0], f.focus]).toEqual(["shown", "map"]);
  });

  it("follows the window's size until a key says", () => {
    const f = new Fight([200, 55]);
    f.size = [90, 30];
    expect(f.shown[0]).toBe("hidden");
    f.size = [200, 55];
    expect(f.shown[0]).toBe("shown");
  });

  it("from the big map: hidden", () => {
    const f = new Fight().press("M", "m");
    expect([...f.shown, f.focus]).toEqual(["hidden", "shown", "actions"]);
  });
});

describe("M: the big map", () => {
  it('Scenario "Back to the fixed size": in and out, the map as it was', () => {
    const f = new Fight().press("m", "m", "M");
    expect([f.shown[0], f.focus]).toEqual(["big", "map"]);
    expect([f.press("M").shown[0], f.focus]).toEqual(["wide", "map"]);
    expect(f.looks.slice(-2)).toEqual(["turn", "show"]);
  });

  it("out of it with the map hidden: the actions focused", () => {
    const f = new Fight([90, 30]).press("M", "M");
    expect([f.shown[0], f.focus]).toEqual(["hidden", "actions"]);
  });

  it("an action's key gives the panes back", () => {
    const f = new Fight().press("M", "x");
    expect([f.shown[0], f.focus]).toEqual(["shown", "map"]);
    expect(new Fight([90, 30]).press("M", "x").focus).toBe("actions");
  });
});

describe("N: the log", () => {
  it('Scenario "Hidden and shown": three times, then once more', () => {
    const f = new Fight([120, 35]).press("N", "N", "N");
    expect([f.shown[1], f.focus, f.settings]).toEqual(["hidden", "actions", [["hide_log", true]]]);
    f.press("N");
    expect([f.shown[1], f.focus, f.settings[1]]).toEqual(["shown", "log", ["hide_log", false]]);
    expect(f.notices).toEqual(["Log hidden: N shows it", "Log shown"]);
  });

  it('Scenario "Esc hides nothing"', () => {
    const f = new Fight().press("N", "N", "esc");
    expect([f.shown[1], f.focus, f.settings]).toEqual(["shown", "actions", []]);
  });

  it('Scenario "The log on the whole screen": focused there, any panel\'s key back', () => {
    const f = new Fight().press("N", "N");
    expect([f.shown[1], f.focus]).toEqual(["full", "log"]);
    expect([f.press("D").shown[1], f.focus]).toEqual(["shown", "detailbox"]);
    expect(new Fight().press("N", "N", "x").focus).toBe("actions");
  });

  it('Scenario "The big log over the big map": N goes back to it and hides nothing', () => {
    const f = new Fight().press("M", "N");
    expect(f.focus).toBe("strip");
    expect(f.press("N").shown).toEqual(["big", "full"]);
    f.press("N");
    expect([...f.shown, f.focus, f.settings]).toEqual(["big", "shown", "map", []]);
    expect(f.press("N", "esc").focus).toBe("map"); // from the strip
  });

  it("hidden when the settings say so", () => {
    expect(new Fight([160, 45], { hide_log: true }).shown[1]).toBe("hidden");
  });
});

describe("the panels' keys and Esc", () => {
  it('Scenario "A hidden pane": a word, the focus where it was', () => {
    const f = new Fight().press("m", "m", "D");
    expect([f.notices, f.focus]).toEqual([["The details pane isn't shown now"], "map"]);
  });

  it("Esc goes back to the actions, and leaves the others to the server", () => {
    const f = new Fight().press("D", "esc");
    expect(f.focus).toBe("actions");
    expect(escape(f.state, f.page)).toBeNull();
    f.focus = "narration"; // not in a pane
    expect(escape({ ...f.state, full: true }, f.page)).toBeNull();
  });

  it("a focus the server moves shows a hidden map and takes the big log away", () => {
    const f = new Fight([90, 30]);
    expect(visible("map", focused(f.state, "map", f.page), f.page)).toBe(true);
    f.press("N", "N");
    expect(focused(f.state, "map", f.page).full).toBe(false);
    expect(focused(f.state, "log", f.page).full).toBe(true);
    expect(focused(f.state, "narration", f.page).full).toBe(true);
  });
});

describe("the sides and the 3D view", () => {
  it('Scenario "Toggled": S, and again', () => {
    const f = new Fight().press("S");
    expect([sidesOn(false, f.state), sidesOn(false, f.press("S").state)]).toEqual([true, false]);
    expect([f.notices, f.settings]).toEqual([[], []]);
  });

  it('Scenario "The key wins after the pick": on through a pick and after it', () => {
    const f = new Fight().press("S");
    expect([sidesOn(true, f.state), sidesOn(false, f.press("x").state)]).toEqual([true, true]);
    expect(sidesOn(true, new Fight().state)).toBe(true); // by itself while picking
  });

  it('Scenario "In the replay": S on a viewer with no pane to hide, no 3D view, whatever the settings', () => {
    const viewer = { ...PANES, switches: { S: "side_overlay" } } as unknown as PanesNode;
    const f = new Fight([90, 25], { map_3d: true, hide_log: true }, viewer);
    expect([...f.shown, f.state.view3d]).toEqual(["shown", "shown", false]);
    expect(sidesOn(false, f.press("S").state)).toBe(true);
  });

  it("3: the other view, its notice and its setting", () => {
    const f = new Fight().press("3", "3");
    expect(f.notices).toEqual(["3D view", "Tactical view"]);
    expect(f.settings).toEqual([["map_3d", true], ["map_3d", false]]);
    expect(new Fight([160, 45], { map_3d: true }).state.view3d).toBe(true);
  });
});
