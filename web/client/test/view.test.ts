import { beforeEach, describe, expect, it } from "vitest";
import { MapView, forgetViews, offScreen, placeCalls, viewOf, type LevelInfo, type ViewFields, type XY } from "../src/view";

/** A map's one level of `size`. */
const one = (size: XY): LevelInfo[] => [{ z: 0, name: "", size, origin: [0, 0], ready: true }];

/** Two levels of `size`, as the engine lays them: the second under the first, a row between. */
const loft = (size: XY): LevelInfo[] => [
  { z: 0, name: "the bar floor", size, origin: [0, 0], ready: true },
  { z: 1, name: "the mezzanine", size, origin: [0, size[1] + 1], ready: true },
];
const LOFT = loft([10, 6]);

const FIELDS: ViewFields = {
  levels: one([50, 50]),
  shade: "all",
  home: null,
  actor: null,
  name: "Aida",
  jumps: [],
  cursor: null,
  look: null,
  opens: "",
  fixed: null,
  rulers: false,
  loose: false,
};

/** A view of a map with `f` over FIELDS, in a pane of `cols` x `rows` cells at 100%. */
function made(f: Partial<ViewFields> = {}, cols = 20, rows = 10): MapView & { told: XY[]; levels: [number, XY | null][]; notes: string[]; now: (g: Partial<ViewFields>) => void } {
  const v = new MapView() as ReturnType<typeof made>;
  v.told = [];
  v.levels = [];
  v.notes = [];
  v.hooks = { changed: () => {}, cursorMoved: (c) => v.told.push(c), levelShown: (z, c) => v.levels.push([z, c]), notice: (t, s) => v.notes.push(`${s}: ${t}`) };
  let fields = { ...FIELDS, ...f };
  v.now = (g) => v.take((fields = { ...fields, ...g }));
  v.resize(2 * cols, rows);
  v.take(fields);
  return v;
}

const win = (v: MapView) => v.layout().win;
const corner = (v: MapView) => win(v).slice(0, 2);

describe("the window", () => {
  it('Scenario "A big map": the cells the pane holds, no more', () => {
    expect(win(made({}, 39, 18))).toEqual([0, 0, 39, 18]);
  });

  it('Scenario "A small map is shown whole": every cell, centred', () => {
    const l = made({ levels: one([10, 10]) }, 40, 18).layout();
    expect(l.win).toEqual([0, 0, 10, 10]);
    expect(l.tactical).toEqual([30, 4]);
  });

  it('Scenario "Panning stops at the map\'s edge"', () => {
    const v = made();
    v.act("pan(30,0)");
    expect(corner(v)).toEqual([30, 0]);
    v.act("pan(4,0)");
    expect(corner(v)).toEqual([30, 0]);
    v.act("page(1)");
    expect(corner(v)).toEqual([30, 10]);
    expect(v.follow).toBe(false);
  });

  it('Scenario "A fitted window": Night Alley in 40 x 10 characters, the cursor inside', () => {
    const v = made({ levels: one([32, 12]), cursor: [1, 25, 11] }, 20, 5);
    v.resize(40, 10);
    const [x, y, cols, rows] = win(v);
    expect([cols, rows]).toEqual([20, 10]);
    expect(x <= 25 && 25 < x + cols && y <= 11 && 11 < y + rows).toBe(true);
  });

  it('Scenario "Click with an offset", "A click through the window": through the rulers and the window', () => {
    const v = made();
    v.pan(20, 10);
    expect(v.cellAt(2 * 10 + 1, 5 * 20 - 1, 10, 20)).toEqual([21, 14]);
    const r = made({ rulers: true }, 21, 11); // the rulers take a cell column and a line
    r.pan(10, 0);
    expect(r.layout().tactical).toEqual([2, 1]);
    expect(r.cellAt((2 + 2 * 2) * 10 + 5, 3 * 20 + 5, 10, 20)).toEqual([12, 2]);
    expect(r.cellAt(5, 5, 10, 20)).toBeNull(); // on a ruler
  });

  it("a level's cells are the map's own", () => {
    const v = made({ levels: LOFT, actor: [3, 8] });
    expect(v.level).toBe(1); // it opens on the actor's
    expect(v.cellAt(v.layout().tactical[0] * 10 + 1, v.layout().tactical[1] * 20 + 1, 10, 20)).toEqual([0, 7]);
    expect(v.actorOff).toBe(false);
    v.act("level(-1)"); // `<`: another level, not following any more
    expect([v.follow, v.actorOff]).toEqual([false, true]);
  });
});

describe("the levels", () => {
  const SHADE: XY[] = [[2, 2], [8, 3], [4, 9], [7, 10]];

  it('Scenarios "Up a level" and "Looking right": the cursor on its nearest shaded cell, following off', () => {
    const v = made({ levels: LOFT, shade: SHADE, cursor: [1, 2, 2], actor: [2, 2] });
    v.act("level(1)");
    expect([v.level, v.cursor, v.follow]).toEqual([1, [4, 9], false]);
    expect(v.levels).toEqual([[1, [4, 9]]]); // the server told once
  });

  it('Scenario "Looking left": the ground, its cells under the mouse', () => {
    const v = made({ levels: LOFT, shade: SHADE, actor: [3, 8] });
    v.act("level(-1)");
    const [c, r] = v.layout().tactical;
    expect(v.cellAt((c + 2 * 8) * 10 + 5, (r + 3) * 20 + 5, 10, 20)).toEqual([8, 3]);
    expect(v.levels).toEqual([[0, null]]); // no cursor: the map isn't focused
  });

  it('Scenario "The end of the levels"', () => {
    const v = made({ levels: LOFT, actor: [3, 8] });
    v.act("level(1)");
    v.act("level(-1)");
    v.act("level(-1)");
    expect([v.level, v.notes]).toEqual([0, ["information: No level above the mezzanine", "information: No level below the bar floor"]]);
  });

  it('Scenarios "One level" and "A single-level map": a warning, the window still', () => {
    const v = made();
    v.act("pan(5,5)");
    v.act("level(1)");
    expect([corner(v), v.notes]).toEqual([[5, 5], ["warning: This map has one level"]]);
  });

  it('Scenario "Following the turn": a `follow` on the other level goes there while following, and tells', () => {
    const v = made({ levels: LOFT, actor: [2, 2] });
    v.now({ actor: [3, 8], look: [1, 3, 8, "follow"] });
    expect([v.level, v.follow, v.levels]).toEqual([1, true, [[1, null]]]);
    v.act("level(-1)");
    v.now({ look: [2, 3, 8, "follow"] });
    expect(v.level).toBe(0);
  });

  it("the server's own looks aren't told back; `level` leaves the window", () => {
    const v = made({ levels: loft([40, 40]) });
    v.act("pan(6,6)");
    v.now({ look: [1, 20, 60, "level"] });
    expect([v.level, corner(v), v.levels]).toEqual([1, [6, 6], []]);
    v.now({ look: [2, 30, 30, "turn"] });
    expect([v.level, corner(v), v.levels]).toEqual([0, [20, 25], []]);
  });

  it("[ and ] go to a fighter's level, c to the actor's, following again", () => {
    const v = made({ levels: LOFT, actor: [2, 2], jumps: [[2, 2], [3, 8]] });
    v.act("jump(1)");
    expect([v.level, v.follow]).toEqual([1, false]);
    v.act("recentre");
    expect([v.level, v.follow]).toEqual([0, true]);
  });

  it("a level asked for before it is in shows as soon as it is", () => {
    const [ground, up] = LOFT;
    const v = made({ levels: [ground, { ...up, ready: false }] });
    v.act("level(1)");
    expect([v.level, v.levels]).toEqual([0, []]);
    v.now({ levels: LOFT });
    expect([v.level, v.levels]).toEqual([1, [[1, null]]]);
  });
});

describe("the focus the page gives", () => {
  it("the cursor where the server will put it, the steps since kept", () => {
    const v = made({ shade: [[3, 3], [4, 3], [5, 3]], home: [3, 3] });
    v.focus();
    expect(v.cursor).toEqual([3, 3]);
    v.act("step(1,0)");
    v.now({ cursor: [7, 3, 3] }); // the answer to the focus
    expect(v.cursor).toEqual([4, 3]);
    v.now({ cursor: [7, 4, 3] }); // ... and to the step
    expect(v.cursor).toEqual([4, 3]);
    v.now({ cursor: [8, 5, 3] }); // the server puts it elsewhere
    expect(v.cursor).toEqual([5, 3]);
  });

  it("an answer older than the page's move says nothing of the cursor", () => {
    const v = made({ cursor: [1, 5, 5] });
    v.blur();
    v.now({ cursor: undefined });
    expect(v.cursor).toBeNull();
  });

  it("a look of the page's own holds through a resize", () => {
    const v = made();
    v.lookAt([25, 25], "turn");
    v.resize(80, 20);
    expect(corner(v)).toEqual([5, 15]);
  });
});

describe("the host's looks", () => {
  it('Scenario "A user turn recentres": a `turn` is always followed', () => {
    const v = made();
    v.pan(30, 30);
    v.now({ look: [1, 25, 20, "turn"] });
    expect(corner(v)).toEqual([15, 15]);
  });

  it('Scenario "Applied once": the same number again leaves the window where the user put it', () => {
    const v = made({ look: [1, 25, 20, "turn"] });
    v.pan(4, 0);
    v.now({ look: [1, 25, 20, "turn"], actor: [25, 20] });
    expect(corner(v)).toEqual([19, 15]);
  });

  it('Scenarios "An AI turn while looking elsewhere", "Looking elsewhere during AI turns": the window stays, the border says who', () => {
    const v = made();
    v.pan(4, 0);
    v.now({ look: [2, 40, 40, "follow"], actor: [40, 40] });
    expect(corner(v)).toEqual([4, 0]);
    expect(v.words()).toEqual(["Aida off screen (c)"]);
    expect(v.words("^home")).toEqual(["Aida off screen (^home)"]); // a fight's key
    v.act("recentre");
    expect([corner(v), v.follow, v.words()]).toEqual([[30, 35], true, []]);
  });

  it('Scenario "Following during AI turns"', () => {
    const v = made();
    v.now({ look: [2, 40, 20, "follow"] });
    expect(corner(v)).toEqual([30, 15]);
  });

  it("`show` scrolls the least that shows the cell 2 from the edge", () => {
    const v = made();
    v.now({ look: [1, 21, 5, "show"] });
    expect(corner(v)).toEqual([4, 0]);
    v.now({ look: [2, 10, 5, "show"] });
    expect(corner(v)).toEqual([4, 0]);
  });

  it("one followed onto a level not in yet: applied when it comes", () => {
    const [ground, up] = loft([40, 40]);
    const v = made({ levels: [ground, { ...up, ready: false }] });
    v.now({ look: [3, 30, 71, "follow"] });
    expect(v.level).toBe(0);
    v.now({ levels: [ground, up] });
    expect([v.level, corner(v), v.follow]).toEqual([1, [20, 25], true]);
  });

  it("one that came before the pane had a size waits for it, and holds through a resize until a gesture", () => {
    const v = new MapView();
    v.take({ ...FIELDS, look: [1, 25, 25, "turn"] });
    v.resize(40, 10);
    expect(corner(v)).toEqual([15, 20]);
    v.resize(20, 10);
    expect(corner(v)).toEqual([20, 20]);
    v.pan(-4, 0);
    v.resize(40, 10);
    expect(corner(v)).toEqual([16, 20]);
  });
});

describe("the cursor", () => {
  it('Scenario "The cursor skips what isn\'t shaded"', () => {
    const v = made({ shade: [[3, 2], [4, 2], [6, 2]], cursor: [1, 3, 2] });
    v.act("step(1,0)");
    expect(v.cursor).toEqual([4, 2]);
    v.act("step(1,0)");
    v.act("step(1,0)");
    v.act("step(0,1)");
    expect(v.cursor).toEqual([6, 2]);
    expect(v.told).toEqual([[4, 2], [6, 2]]);
  });

  it('Scenario "The cursor scrolls the window": 2 cells from the edge', () => {
    const v = made({ cursor: [1, 17, 5] });
    v.act("step(1,0)");
    expect(corner(v)).toEqual([1, 0]);
  });

  it("the server's answer to a step doesn't move it back; one it placed does", () => {
    const v = made({ cursor: [1, 5, 5] });
    v.step(1, 0);
    v.step(1, 0);
    v.now({ cursor: [1, 6, 5] }); // the first step's answer
    expect(v.cursor).toEqual([7, 5]);
    v.now({ cursor: [2, 9, 9] });
    expect(v.cursor).toEqual([9, 9]);
    v.now({ cursor: null });
    expect(v.cursor).toBeNull();
  });
});

describe("the zoom", () => {
  it('Scenario "Zoomed in": 125%, fewer cells, round the cursor', () => {
    const v = made({ cursor: [1, 25, 25] });
    v.act("zoom(1)");
    expect(win(v)).toEqual([17, 21, 16, 8]);
    expect(v.words()).toEqual(["zoom 125%"]);
  });

  it('Scenario "A fixed zoom isn\'t stepped"', () => {
    const v = made({ fixed: 1.5 });
    expect(v.zoomStep(1)).toBe(false);
    v.act("fit");
    expect([v.zoom, v.words()]).toEqual([1.5, []]);
  });

  it('Scenarios "Zoom to fit", "Fit and back": the biggest that holds it all, again on a resize, then as it was', () => {
    const v = made({ cursor: [1, 45, 45] }, 40, 20);
    v.pan(-3, -2);
    const before = [...win(v)];
    v.act("fit");
    expect([v.zoom, win(v)]).toEqual([0.4, [0, 0, 50, 50]]);
    expect(v.words()).toEqual(["zoom fit 40%"]);
    v.resize(160, 40);
    expect(v.zoom).toBe(0.8);
    v.resize(80, 20);
    v.act("fit");
    expect([v.zoom, win(v)]).toEqual([1, before]);
  });

  it('Scenario "Even steps": each leaves four fifths of the distance, and as many back are 100% again', () => {
    const v = made();
    const seen = [v.zoom];
    while (v.zoomStep(1)) seen.push(v.zoom);
    expect(v.zoom).toBe(5);
    for (let i = 1; i < seen.length - 1; i++) expect(seen[i - 1] / seen[i]).toBeCloseTo(0.8, 6); // the last: what is left
    const w = made();
    for (let i = 0; i < 5; i++) w.zoomStep(1);
    for (let i = 0; i < 5; i++) w.zoomStep(-1);
    expect(w.zoom).toBe(1);
  });

  it('Scenario "The farthest is the fit": the whole map, kept whole; ctrl+0 goes back a step', () => {
    const v = made({}, 40, 20); // fits at 40%
    while (v.zoomStep(-1));
    expect([v.zoom, v.fitted, win(v)]).toEqual([0.4, true, [0, 0, 50, 50]]);
    v.resize(160, 40);
    expect(v.zoom).toBe(0.8);
    v.resize(80, 20);
    v.act("fit");
    expect([v.zoom, v.fitted]).toEqual([0.512, false]);
  });

  it("a small map opened at 100% steps back there, no farther", () => {
    const v = made({ levels: one([10, 10]) }, 40, 20); // it would fit at 200%
    expect(v.zoomStep(-1)).toBe(false);
    v.zoomStep(1);
    v.zoomStep(-1);
    expect([v.zoom, v.zoomStep(-1)]).toEqual([1, false]);
  });

  it('Scenario "The closest": two cells across the pane\'s shorter side, whatever its size', () => {
    for (const [cols, rows] of [[80, 35], [128, 56], [20, 60]]) {
      const v = made({}, cols, rows);
      while (v.zoomStep(1));
      expect(Math.min(win(v)[2], win(v)[3])).toBe(2);
    }
  });

  it("a zoom key from a fit steps from the fit's distance and ends it; out, there is nowhere to go", () => {
    const v = made({}, 40, 20); // fits at 40%
    v.act("fit");
    v.act("zoom(1)");
    expect([v.zoom, v.fitted]).toEqual([0.5, false]);
    const w = made({ levels: one([30, 15]) }, 40, 20); // fits at 130%
    w.act("fit");
    expect(w.zoom).toBe(1.3);
    w.act("zoom(-1)");
    expect([w.zoom, w.fitted]).toEqual([1.3, true]);
  });

  it("the view a player panned keeps its middle", () => {
    const v = made({ cursor: [1, 5, 5] });
    v.pan(20, 20);
    v.act("zoom(1)");
    expect(win(v)).toEqual([22, 21, 16, 8]);
  });

  it("opens at 100%, whole when it doesn't fit (the placer) or when it does (the 3D view)", () => {
    expect(made({}, 40, 20).zoom).toBe(1);
    expect(made({ opens: "shrink" }, 40, 20).zoom).toBe(0.4);
    expect(made({ opens: "shrink", levels: one([10, 10]) }, 40, 20).zoom).toBe(1);
    expect(made({ opens: "grow", levels: one([10, 10]) }, 40, 20).zoom).toBe(2);
    expect(made({ opens: "grow" }, 40, 20).zoom).toBe(1);
  });
});

describe("a drag", () => {
  it('Scenario "Drag to pan": with the mouse to the pixel, the release on the nearest cell', () => {
    const v = made();
    v.pan(10, 10);
    v.grab();
    v.drag(45 / 20, -32 / 16);
    expect(corner(v)).toEqual([7.75, 12]);
    v.drop();
    expect(corner(v)).toEqual([8, 12]);
  });

  it('Scenario "The map\'s edge": it stops there, and moves again once the mouse is back', () => {
    const v = made();
    v.pan(4, 0);
    v.grab();
    v.drag(10, 0);
    expect(corner(v)).toEqual([0, 0]);
    v.drag(6, 0);
    expect(corner(v)).toEqual([0, 0]);
    v.drag(3, 0);
    expect(corner(v)).toEqual([1, 0]);
    v.drag(9, 0);
    v.drop();
    expect(corner(v)).toEqual([0, 0]);
  });
});

describe("the fighters in order", () => {
  it("`]` and `[` from the actor on, following off", () => {
    const v = made({ actor: [10, 10], jumps: [[30, 30], [10, 10], [20, 20]] });
    v.act("jump(1)");
    expect(corner(v)).toEqual([10, 15]);
    v.act("jump(1)");
    expect(corner(v)).toEqual([20, 25]);
    v.act("jump(-1)");
    expect([corner(v), v.follow]).toEqual([[10, 15], false]);
  });
});

describe("the loose window (3D)", () => {
  it('Scenario "Nobody to look at": a finished fight opens on the middle of its map', () => {
    const [x, y, cols, rows] = made({ levels: one([10, 10]), loose: true, opens: "grow" }, 40, 20).layout().cam;
    expect([x + Math.floor(cols / 2), y + Math.floor(rows / 2)]).toEqual([5, 5]);
  });

  it('Scenario "Past the map\'s edge": the middle cell on the map, the strict one inside it', () => {
    const v = made({ levels: one([40, 40]), loose: true, actor: [3, 3] });
    v.act("recentre");
    expect(v.layout().cam).toEqual([-7, -2, 20, 10]);
    v.pan(-40, -40);
    expect(v.layout().cam).toEqual([-10, -5, 20, 10]); // its middle on 0,0
    expect(win(v)).toEqual([0, 0, 20, 10]);
    v.now({ loose: false }); // `3`
    expect(win(v)).toEqual([0, 0, 20, 10]);
  });

  it('Scenario "Every zoom step": what the camera frames shrinks at each, the middle stays', () => {
    const v = made({ levels: one([10, 10]), loose: true, opens: "grow", actor: [2, 2] }, 40, 20);
    expect(v.fitted).toBe(true);
    while (v.zoomStep(-1));
    v.pan(2, -1);
    const middle = () => {
      const [x, y, c, r] = v.layout().cam;
      return [x + Math.floor(c / 2), y + Math.floor(r / 2)];
    };
    const at = middle();
    let [zoom, cols] = [v.zoom, v.layout().look[2]];
    while (v.zoomStep(1)) {
      expect(v.layout().look[2] / cols).toBeCloseTo(zoom / v.zoom, 6);
      [zoom, cols] = [v.zoom, v.layout().look[2]];
      expect(middle()).toEqual(at);
    }
    expect(v.zoom).toBe(10);
    const [x, y, c, r] = v.layout().look;
    expect([x + c / 2, y + r / 2]).toEqual([at[0] + 0.5, at[1] + 0.5]); // the middle cell's own middle
  });

  it('Scenario "The tactical view\'s place": the padding and the rulers before the window', () => {
    const v = made({ levels: one([10, 10]), loose: true, rulers: true }, 40, 20);
    const l = v.layout();
    expect(l.tactical).toEqual([40 - 1 - 10 + 2, Math.floor((20 - 1 - 10) / 2) + 1]);
    expect(v.cellAt(l.tactical[0] * 10 + 1, l.tactical[1] * 20 + 1, 10, 20)).toEqual([0, 0]);
  });

  it("with room for the whole map the actor's look centres the map", () => {
    const v = made({ levels: one([10, 10]), loose: true, look: [1, 0, 0, "turn"] }, 40, 20);
    expect(v.layout().cam).toEqual([-15, -5, 40, 20]);
  });
});

describe("the views of the page", () => {
  beforeEach(forgetViews);

  it('Scenario "The pane replaced": the same map keeps its view, another starts afresh', () => {
    const v = viewOf("map", "bar");
    v.resize(40, 10);
    v.take(FIELDS);
    v.pan(10, 5);
    expect(corner(viewOf("map", "bar"))).toEqual([10, 5]);
    expect(viewOf("map", "alley")).not.toBe(v);
  });
});

describe("the fighters off screen", () => {
  const RED = "#ff0000";
  const text = (living: [XY, string][], at: [number, number, number, number], width = 60) =>
    offScreen(living, at, [30, 5], [], width).map((p) => p.t).join("");
  const two: [XY, string][] = [[[1, 5], RED], [[2, 6], RED], [[30, 5], RED], [[12, 5], RED]];

  it('Scenario "Two enemies to the west": the arrow, the count and the side\'s square', () => {
    expect(text(two, [10, 3, 20, 10])).toBe("off screen:  ← 2 ■");
    expect(offScreen(two, [10, 3, 20, 10], [30, 5], [], 60).at(-1)).toEqual({ t: "■", colour: RED });
  });

  it('Scenario "Panned onto them": blank', () => {
    expect(text(two, [0, 3, 20, 10])).toBe("");
  });

  it("the other levels' after them, cut to the width", () => {
    const pieces = offScreen([[[1, 1], RED]], [10, 3, 20, 10], null, [["above", RED, 2], ["below", "", 1]], 60);
    expect(pieces.map((p) => p.t).join("")).toBe("off screen:  ↖ 1 ■  2 above ■  1 below ■");
    expect(text(two, [10, 3, 20, 10], 15)).toBe("off screen:  ←…");
  });
});

describe("the flat map's callouts", () => {
  const call = (x: number, y: number, words: string): [number, number, string, string, string] => [x, y, words, "#fff", "#101010"];

  it('Scenario "At the view\'s edge": the whole label inside the window', () => {
    const [c] = placeCalls([call(29, 5, "heavy hook")], [10, 0, 20, 10]);
    expect([c.cell, c.chars.join("")]).toEqual([[25, 4], "heavy hook"]);
  });

  it("above, else below, else beside, never on a cell another is about; off the window, none", () => {
    expect(placeCalls([call(5, 0, "hit")], [0, 0, 10, 10])[0].cell).toEqual([5, 1]);
    expect(placeCalls([call(5, 5, "jab"), call(5, 4, "hit")], [0, 0, 10, 10]).map((c) => c.cell)).toEqual([[5, 6], [5, 3]]);
    expect(placeCalls([call(5, 0, "hit")], [0, 0, 10, 1])[0].cell).toEqual([6, 0]);
    expect(placeCalls([call(12, 5, "hit")], [0, 0, 10, 10])).toEqual([]);
  });
});
