import { describe, expect, it } from "vitest";
import type { Role, Size } from "../src/layout";
import { act, escape, focused, opening, press, settled, shownOf, sidesOn, turnsOver, VIEW_3D, visible, type Move, type Page, type PanesNode, type ScreenState, type Settings } from "../src/screen";

const KEYS: Record<string, string> = { a: "focus_pane('actions')", f: "focus_pane('side')", d: "focus_pane('detailbox')", l: "focus_pane('log')", m: "focus_pane('map')", z: "maximise", q: "hide_panel", g: "grab", "ctrl+i": "side_overlay" };
const ROLES: Role[] = ["bar", "turn", "details", "map", "strip", "note", "log"];
const PANES = {
  k: "Panes",
  id: "fight",
  roles: { side: "bar", turn: "turn", detailbox: "details", mappane: "map", strippane: "strip", stripnote: "note", logpane: "log" },
  switches: KEYS,
  acts: ["x", "X", "s"],
  opens: ["ctrl+k"],
  home: ["side", "detailbox", "log", "targets"],
  names: { turn: "action", map: "map", bar: "fighters", details: "details", log: "log" },
  beside: 0,
  strip: 5,
  fight: "f",
  back: 0,
} as unknown as PanesNode;
const HOLDER: Record<string, Role> = { actions: "turn", targets: "turn", side: "bar", detailbox: "details", map: "map", log: "log" };
const DEFAULTS: Settings = { map_3d: false, hide_log: false };

/** A fight open on a screen of `size`: `press("m", ...)` as App.svelte does them. */
class Fight {
  state: ScreenState;
  focus: string | null = "actions";
  notices: string[] = [];
  in3d = true;
  settings: unknown[] = [];
  looks: (string | undefined)[] = [];
  constructor(public size: Size = [160, 45], settings: Partial<Settings> = {}, public panes = PANES) {
    this.state = opening({ ...DEFAULTS, ...settings }, panes);
  }
  get page(): Page {
    return { panes: this.panes, size: this.size, focus: this.focus, holds: (id) => HOLDER[id] ?? null, in3d: this.in3d };
  }
  done(move: Move | null): void {
    if (!move) return;
    this.state = settled(move.state, this.page);
    this.focus = move.focus ?? this.focus;
    if (move.notice) this.notices.push(move.notice[0]);
    if (move.setting) this.settings.push(move.setting);
    this.looks.push(move.look);
  }
  press(...keys: string[]): this {
    for (const k of keys) this.done(k === "esc" ? escape(this.state, this.page) : k === "x" ? act(this.state, this.page) : press(this.state, k === "v" ? VIEW_3D : KEYS[k], this.page));
    return this;
  }
  /** The hidden panes. */
  get off(): Role[] {
    return shownOf(this.state, this.size).hidden;
  }
  /** Every pane that shows. */
  get showing(): Role[] {
    return ROLES.filter((r) => visible(r, this.state, this.page));
  }
}

describe("a panel's key goes to the panel", () => {
  it('Scenario "Pressed twice": the log focused in its own place, nothing more', () => {
    const f = new Fight().press("l");
    const [state, focus] = [f.state, f.focus];
    f.press("l");
    expect([focus, f.focus, f.state, f.looks]).toEqual(["log", "log", state, [undefined, undefined]]);
    expect([f.off, f.notices, f.settings]).toEqual([[], [], []]);
  });

  it('Scenario "Already maximised": still maximised', () => {
    const f = new Fight().press("l", "z", "l");
    expect([f.state.full, f.focus]).toEqual(["log", "log"]);
  });

  it('Scenario "A hidden panel": shown and focused', () => {
    const f = new Fight().press("d", "q");
    expect(f.off).toEqual(["details"]);
    expect([f.press("d").off, f.focus]).toEqual([[], "detailbox"]);
  });

  it('Scenario "Another panel maximised": every panel back, the log focused', () => {
    const f = new Fight().press("m", "z", "l");
    expect([f.state.full, f.off, f.focus]).toEqual([null, [], "log"]);
  });

  it("the map hidden on a small window: shown anyway; it follows the window's size until a key says", () => {
    expect(new Fight([120, 25]).off).toEqual(["map"]);
    const f = new Fight([90, 30]);
    expect(f.off).toEqual(["map"]);
    f.size = [200, 55];
    expect(f.off).toEqual([]);
    f.size = [90, 30];
    expect([f.press("m").off, f.focus]).toEqual([[], "map"]);
  });

  it("Esc goes back to the actions, and leaves the others to the server", () => {
    const f = new Fight().press("d", "esc");
    expect(f.focus).toBe("actions");
    expect(escape(f.state, f.page)).toBeNull();
    f.focus = "map";
    expect(escape({ ...f.state, full: "map" }, f.page)).toBeNull(); // the map's own Esc
    f.focus = "narration"; // not in a pane
    expect(escape({ ...f.state, full: "log" }, f.page)).toBeNull();
  });

  it("a focus the server moves shows its pane and takes another's room", () => {
    const f = new Fight([90, 30]);
    expect(visible("map", focused(f.state, "map", f.page), f.page)).toBe(true);
    f.press("l", "z");
    expect(focused(f.state, "map", f.page).full).toBeNull();
    expect(focused(f.state, "log", f.page).full).toBe("log");
    expect(focused(f.state, "narration", f.page).full).toBe("log");
  });
});

describe("z: maximise", () => {
  it('Scenario "The log maximised": all the room, then its place, focused throughout', () => {
    const f = new Fight().press("l", "z");
    expect([f.showing, f.focus]).toEqual([["log"], "log"]);
    expect([f.press("z").off, f.state.full, f.focus]).toEqual([[], null, "log"]);
  });

  it('Scenario "The fighters maximised": only their panel shows', () => {
    expect(new Fight().press("f", "z").showing).toEqual(["bar"]);
  });

  it("the map keeps its log strip, and is looked at both ways", () => {
    const f = new Fight().press("m", "z");
    expect(f.showing).toEqual(["map", "strip", "note"]);
    expect(f.press("z").looks.slice(-2)).toEqual(["turn", "show"]);
  });

  it("a one-line choice counts as the actions, and keeps the focus", () => {
    const f = new Fight();
    f.focus = "targets";
    expect([f.press("z").showing, f.focus]).toEqual([["turn"], "targets"]);
    expect([f.press("x").state.full, f.focus]).toEqual([null, "targets"]);
  });

  it('Scenario "Acting": the panes back first, the actions focused but on the map', () => {
    const f = new Fight().press("l", "z", "x");
    expect([f.state.full, f.focus]).toEqual([null, "actions"]);
    expect(new Fight().press("m", "z", "x").focus).toBe("map");
  });

  it("Esc gives the room back and focuses the actions", () => {
    const f = new Fight().press("l", "z", "esc");
    expect([f.state.full, f.off, f.focus, f.settings]).toEqual([null, [], "actions", []]);
  });

  it("the story's are the server's", () => {
    const f = new Fight();
    f.focus = "narration";
    expect([press(f.state, "maximise", f.page), press(f.state, "hide_panel", f.page)]).toEqual([null, null]);
  });
});

describe("q: hide a panel", () => {
  it('Scenario "The log hidden and shown": the actions focused, the setting written both ways', () => {
    const f = new Fight([120, 35]).press("l", "q");
    expect([f.off, f.focus, f.settings]).toEqual([["log"], "actions", [["hide_log", true]]]);
    f.press("l");
    expect([f.off, f.focus, f.settings[1]]).toEqual([[], "log", ["hide_log", false]]);
    expect(f.notices).toEqual(["Log hidden: l shows it"]);
  });

  it('Scenario "The details hidden": not kept for the next fight', () => {
    const f = new Fight().press("d", "q");
    expect([f.off, f.settings, new Fight().off]).toEqual([["details"], [], []]);
  });

  it('Scenario "The actions stay"', () => {
    const f = new Fight();
    const was = f.state;
    f.press("q");
    expect([f.state, f.focus, f.notices]).toEqual([was, "actions", []]);
  });

  it("a maximised one hidden all the same, any mix of them", () => {
    const f = new Fight().press("f", "z", "q");
    expect([f.state.full, f.off]).toEqual([null, ["bar"]]);
    expect(f.press("m", "q", "l", "q", "d", "q").showing).toEqual(["turn"]);
  });

  it("the log hidden from the start when the settings say so", () => {
    expect(new Fight([160, 45], { hide_log: true }).off).toEqual(["log"]);
  });
});

describe("the sides and the 3D view", () => {
  it('Scenario "Toggled": ctrl+i, and again', () => {
    const f = new Fight().press("ctrl+i");
    expect([sidesOn(false, f.state), sidesOn(false, f.press("ctrl+i").state)]).toEqual([true, false]);
    expect([f.notices, f.settings]).toEqual([[], []]);
  });

  it('Scenario "The key wins after the pick": on through a pick and after it', () => {
    const f = new Fight().press("ctrl+i");
    expect([sidesOn(true, f.state), sidesOn(false, f.press("x").state)]).toEqual([true, true]);
    expect(sidesOn(true, new Fight().state)).toBe(true); // by itself while picking
  });

  it("nothing with the map hidden", () => {
    expect(new Fight().press("m", "q", "ctrl+i").state.sides).toBe(false);
  });

  it('Scenario "In the replay": ctrl+i on a viewer with no pane to hide, no 3D view, whatever the settings', () => {
    const viewer = { ...PANES, switches: { "ctrl+i": "side_overlay" } } as unknown as PanesNode;
    const f = new Fight([90, 25], { map_3d: true, hide_log: true }, viewer);
    expect([f.off, f.state.view3d]).toEqual([[], false]);
    expect(sidesOn(false, f.press("ctrl+i").state)).toBe(true);
  });

  it('Scenario "The map\'s view": v, the other view, its notice and its setting', () => {
    const f = new Fight().press("m", "v", "v");
    expect(f.notices).toEqual(["3D view", "Tactical view"]);
    expect(f.settings).toEqual([["map_3d", true], ["map_3d", false]]);
    expect(new Fight([160, 45], { map_3d: true }).state.view3d).toBe(true);
  });
});

describe("the grab mode (map-3d-drag)", () => {
  const ON = "Grab: drag a body, Shift lifts it";
  it('Scenarios "On and off" and "Grab from any panel": g turns it on and off, the focus where it was', () => {
    const f = new Fight([160, 45], { map_3d: true }).press("l", "g");
    expect([f.state.grab, f.focus, f.notices, f.settings]).toEqual([true, "log", [ON], []]);
    f.press("g");
    expect([f.state.grab, f.focus, f.settings]).toEqual([false, "log", []]);
    expect(new Fight([160, 45], { map_3d: true }).state.grab).toBe(false); // a fight opens with it off
  });

  it('Scenario "Two uses of a letter": f is the body\'s while one is in the hand, the Fighters panel\'s otherwise', () => {
    const f = new Fight([160, 45], { map_3d: true }).press("l");
    expect(turnsOver(f.state, "f", true)).toBe(false); // the mode off
    f.press("g");
    expect([turnsOver(f.state, "f", true), turnsOver(f.state, "f", false), turnsOver(f.state, "d", true)]).toEqual([true, false, false]);
    expect(f.press("f").focus).toBe("side");
  });

  it('Scenario "In the tactical view": it stays off, with a notice', () => {
    const f = new Fight();
    f.in3d = false;
    f.press("g");
    expect([f.state.grab, f.notices]).toEqual([false, ["Grab works in the 3D view"]]);
  });

  it('Scenario "Esc leaves it first": the log still maximised, then the room given back', () => {
    const f = new Fight([160, 45], { map_3d: true }).press("l", "z", "g", "esc");
    expect([f.state.grab, f.state.full]).toEqual([false, "log"]);
    expect(f.focus).toBe("log");
    f.press("g");
    expect(f.state.grab).toBe(true);
  });

  it('Scenario "A switch of view": off, also after the switch back; off with the map hidden', () => {
    const f = new Fight([160, 45], { map_3d: true }).press("g", "v");
    expect(f.state.grab).toBe(false);
    f.press("v");
    expect(f.state.grab).toBe(false);
    f.press("g", "m", "q");
    expect([f.off.includes("map"), f.state.grab]).toEqual([true, false]);
  });
});
