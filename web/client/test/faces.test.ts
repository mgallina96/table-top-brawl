// The faces of the fighters' bar and their wounds (fighter-faces): paintFace()'s pixels, on the fixture portrait
// `faced` (dark hair with a fringe-high brow, open eyes, lips, a neck, a collar) and on it changed, and on `looked`, the
// same face with every look but `fierce`.
import { describe, expect, it } from "vitest";
import { FACE_SIDE as N, faceKey, Flinch, FLINCH, paintFace, withLook, type Face, type Look, type Wounds } from "../src/faces";
import fixture from "../../../tests/fixtures/data/portraits/faced.json";
import withLooks from "../../../tests/fixtures/data/portraits/looked.json";

const FACE = fixture.face as unknown as Face;
const LOOKED = withLooks.face as unknown as Face;
const LOOKS = ["", "limp", "shock", "wince", "spent", "scream"] as const;
const ALL = N * N;
const parts = (f: Face) => f.parts.join("");
const pixel = (a: Uint8ClampedArray, i: number) => [...a.subarray(4 * i, 4 * i + 4)];
const lum = ([r, g, b]: number[]) => 0.3 * r + 0.59 * g + 0.11 * b;
const at = (x: number, y: number) => y * N + x;
/** The pixels of `b` that aren't as in `a`. */
const changed = (a: Uint8ClampedArray, b: Uint8ClampedArray) => Array.from({ length: ALL }, (_, i) => i).filter((i) => pixel(a, i).join() !== pixel(b, i).join());
const paint = (wounds: Wounds = {}, { face = FACE, who = "zoe", blood = "", dead = false, look = "" as Look | "" } = {}) => paintFace(face, who, wounds, blood, dead, look);
/** The face with what `edit` makes of each pixel's [colour, part]. */
function edited(edit: (x: number, y: number, colour: string, part: string) => [string, string], of = FACE): Face {
  const grid = of.rows.map((row, y) => [...row].map((c, x) => edit(x, y, c, of.parts[y][x])));
  return { ...of, rows: grid.map((r) => r.map((p) => p[0]).join("")), parts: grid.map((r) => r.map((p) => p[1]).join("")) };
}
const DARK = "0"; // the fixture's hair, in its palette
const red = ([r, g, b]: number[]) => r > 1.6 * g && r > 1.6 * b && r > 60;

describe("the same wounds, larger", () => {
  // Scenario "The same wounds, larger"
  for (const look of ["slashing", "blunt", "piercing", "acid"] as const)
    it(look, () => {
      for (const who of ["zoe", "aida", "b3"]) {
        const clean = paint({}, { who });
        let last: number[] = [];
        for (let k = 1; k <= 20; k++) {
          const now = changed(clean, paint({ [look]: k / 20 }, { who }));
          const held = new Set(now);
          expect(last.filter((i) => !held.has(i)), `${who} ${k / 20}`).toEqual([]);
          if (k % 6 === 0) expect(now.length).toBeGreaterThan(last.length);
          last = now;
        }
      }
    });
  // and on each look of a face
  for (const look of LOOKS.slice(1))
    it(`looking ${look}`, () => {
      for (const kind of ["slashing", "blunt", "piercing", "acid"] as const) {
        const clean = paint({}, { face: LOOKED, look });
        let last: number[] = [];
        for (let k = 1; k <= 20; k++) {
          const now = changed(clean, paint({ [kind]: k / 20 }, { face: LOOKED, look }));
          const held = new Set(now);
          expect(last.filter((i) => !held.has(i)), `${kind} ${k / 20}`).toEqual([]);
          last = now;
        }
        expect(last.length).toBeGreaterThan(20);
      }
    });
});

it("told apart", () => {
  const clean = paint();
  const [blunt, slashing, piercing] = (["blunt", "slashing", "piercing"] as const).map((look) => paint({ [look]: 0.5 }));
  expect(changed(blunt, slashing).length && changed(slashing, piercing).length && changed(blunt, piercing).length).toBeGreaterThan(0);
  // round an eye: under it, where a bruise's ink is bluer than the skin and no blood is
  const livid = (a: Uint8ClampedArray) =>
    [20, 36].reduce((n, ex) => n + [-3, -2, -1, 0, 1, 2, 3].filter((d) => changed(clean, a).includes(at(ex + d, 30)) && !red(pixel(a, at(ex + d, 30)))).length, 0);
  expect(livid(blunt)).toBeGreaterThan(3);
  expect(livid(slashing)).toBe(0);
  expect(livid(piercing)).toBe(0);
});

it("two fighters, one face", () => {
  const wounds = { slashing: 0.6, blunt: 0.4 };
  const [one, two] = ["zoe", "aida"].map((who) => paint(wounds, { who }));
  expect(changed(one, two).length).toBeGreaterThan(0);
  expect(changed(one, paint(wounds, { who: "zoe" }))).toEqual([]);
});

it("blue blood", () => {
  const clean = paint();
  const cut = paint({ slashing: 0.5 }, { blood: "blood:#1a4fd0" });
  const ink = changed(clean, cut).map((i) => pixel(cut, i));
  expect(ink.filter(([r, , b]) => b > 1.5 * r).length).toBeGreaterThan(20);
  expect(ink.filter(red)).toEqual([]);
});

it("off the figure", () => {
  const all = { blunt: 1, slashing: 1, piercing: 1, burnt: 1, acid: 1, poison: 1 };
  const rim = pixel(paint(), at(28, 0)).map(() => 0);
  const a = paint(all);
  const bare = Array.from({ length: ALL }, (_, i) => i).filter((i) => parts(FACE)[i] === ".");
  const inks = new Set(bare.map((i) => pixel(a, i).join()));
  expect([...inks].sort()).toEqual([rim.join(), "5,4,4,255"].sort());
});

it("a fringe", () => {
  // the hair comes down to the eyes, as far as their lids
  const face = edited((x, y, c, p) => (p === "s" && y < 24 ? [DARK, "h"] : [c, p]));
  const clean = paint({}, { face });
  for (const look of ["slashing", "piercing", "blunt"] as const) {
    const now = changed(clean, paint({ [look]: 0.5 }, { face }));
    expect(now.length).toBeGreaterThan(0);
    expect(now.filter((i) => parts(face)[i] === "h"), look).toEqual([]);
  }
});

it("blood in the hair", () => {
  const clean = paint();
  for (const look of ["slashing", "blunt"] as const)
    for (const who of ["zoe", "aida", "b3"]) {
      const soaked = (k: number) => changed(clean, paint({ [look]: k }, { who })).filter((i) => parts(FACE)[i] === "h");
      const [some, most] = [soaked(0.8), soaked(1)];
      expect(some.length).toBeGreaterThan(0);
      expect(most.length).toBeGreaterThan(some.length);
      const opens = most.filter((i) => parts(FACE)[i + N] === "s"); // it touches the brow
      expect(opens.length).toBeGreaterThan(0);
      // one patch, from there
      const left = new Set(most);
      const next = [opens[0]];
      while (next.length) {
        const i = next.pop()!;
        if (!left.delete(i)) continue;
        for (const d of [1, -1, N, -N, N + 1, N - 1, -N + 1, -N - 1]) next.push(i + d);
      }
      expect([...left], `${look} ${who}`).toEqual([]);
    }
});

it("off the jaw", () => {
  const clean = paint();
  let found = 0;
  for (let k = 0; k < 24; k++) {
    const hurt = paint({ piercing: 0.25 }, { who: `b${k}` }); // one hole, one run
    const held = new Set(changed(clean, hurt));
    const wet = (i: number) => held.has(i) && red(pixel(hurt, i));
    for (let x = 20; x < 36; x++) {
      const jaw = Array.from({ length: N }, (_, y) => y).filter((y) => FACE.parts[y][x] === "s").pop()!;
      const neck = [jaw + 1, jaw + 2, jaw + 3, jaw + 4].filter((y) => y < N && FACE.parts[y][x] === "n").map((y) => at(x, y));
      const run = neck.filter(wet);
      if (!wet(at(x, jaw)) || !run.length) continue;
      found++;
      expect(pixel(hurt, neck[0])).toEqual(pixel(clean, neck[0])); // dry right under the jaw
      expect(Math.max(...run.map((i) => lum(pixel(hurt, i))))).toBeLessThan(lum([165, 20, 24]));
    }
  }
  expect(found).toBeGreaterThan(0);
});

it("round the eye", () => {
  for (const who of ["zoe", "aida", "b3"]) {
    const clean = paint({}, { who });
    const cut = paint({ slashing: 1 }, { who });
    const now = changed(clean, cut);
    expect(now.filter((i) => parts(FACE)[i] === "e")).toEqual([]);
    expect(now.some((i) => Math.floor(i / N) < 24)).toBe(true); // ... though there is one over it
  }
});

it("poisoned", () => {
  const face = edited((x, y, c, p) => (p === "s" && y === 31 ? ["1", "g"] : [c, p]));
  const clean = paint({}, { face });
  const now = new Set(changed(clean, paint({ poison: 1 }, { face })));
  const share = (kind: string) => {
    const own = [...parts(face)].flatMap((c, i) => (c === kind ? [i] : []));
    return own.filter((i) => now.has(i)).length / own.length;
  };
  for (const kind of "snl") expect(share(kind), kind).toBeGreaterThan(0.95);
  for (const kind of "hgc") expect(share(kind), kind).toBe(0);
});

it("hair on fire", () => {
  const a = paint({ burnt: 0.8 });
  const on = [...parts(FACE)].flatMap((c, i) => (c === "." ? [] : [i]));
  const isRim = (i: number) => pixel(a, i).join() === "5,4,4,255";
  const gone = on.filter((i) => pixel(a, i)[3] === 0 || isRim(i));
  expect(gone.length).toBeGreaterThan(20);
  expect(new Set(gone.map((i) => parts(FACE)[i]))).toEqual(new Set(["h"]));
  // the rim is round what is left: every pixel of it touches one of the figure's, and no hole of it is bare
  const left = new Set(on.filter((i) => !gone.includes(i)));
  const about = (i: number) => [-1, 0, 1].flatMap((dy) => [-1, 0, 1].map((dx) => [(i % N) + dx, Math.floor(i / N) + dy])).filter(([x, y]) => x >= 0 && x < N && y >= 0 && y < N);
  for (let i = 0; i < ALL; i++) if (!left.has(i)) expect(isRim(i)).toBe(about(i).some(([x, y]) => left.has(at(x, y))));
});

it("features under the char", () => {
  // the nose's shaded side beside the lit one
  const clean = paint();
  const burnt = paint({ burnt: 1 });
  const wide = [...Array(ALL).keys()].filter((i) => i % N && parts(FACE)[i] === "s" && parts(FACE)[i - 1] === "s" && lum(pixel(clean, i)) > lum(pixel(clean, i - 1)) * 1.1);
  const charred = (i: number) => lum(pixel(burnt, i)) < 75 && !red(pixel(burnt, i));
  const pairs = wide.filter((i) => charred(i) && charred(i - 1));
  expect(pairs.length).toBeGreaterThan(0);
  // char has two depths of its own; where both are of one, the features stay
  const kept = pairs.filter((i) => lum(pixel(burnt, i - 1)) < lum(pixel(burnt, i)));
  expect(kept.length / pairs.length).toBeGreaterThan(0.8);
});

it("killed", () => {
  const [clean, dead, cut] = [paint(), paint({}, { dead: true }), paint({ slashing: 0.7 }, { dead: true })];
  const spread = ([r, g, b]: number[]) => (Math.max(r, g, b) - Math.min(r, g, b)) / Math.max(r, g, b);
  const cheek = at(28, 38);
  expect(spread(pixel(dead, cheek))).toBeLessThan(0.45 * spread(pixel(clean, cheek)));
  expect(lum(pixel(dead, cheek))).toBeLessThan(0.9 * lum(pixel(clean, cheek)));
  // brown hair: dimmer, still brown
  const hair = at(8, 20);
  const [was, now] = [pixel(clean, hair), pixel(dead, hair)];
  expect(now[0]).toBeLessThan(was[0]);
  expect(now[0] > now[1] && now[1] > now[2]).toBe(true);
  expect(spread(now)).toBeGreaterThan(0.5 * spread(was));
  // closed: the white of the eye is gone, its pixel the lid's tone; the cut shows over it all
  const white = at(17, 26);
  expect(FACE.closed[26][17]).not.toBe(".");
  expect(lum(pixel(dead, white))).toBeLessThan(0.75 * lum(pixel(clean, white)));
  expect(changed(dead, cut).length).toBeGreaterThan(20);
});

it("painted again only for what shows", () => {
  const key = faceKey("faced", "zoe", { blunt: 0.2, acid: 0.1 }, "", false);
  expect(faceKey("faced", "zoe", { acid: 0.1, blunt: 0.2 }, undefined, false)).toBe(key);
  expect(faceKey("faced", "zoe", { blunt: 0.25, acid: 0.1 }, "", false)).not.toBe(key);
  expect(faceKey("faced", "zoe", { blunt: 0.2, acid: 0.1 }, "", true)).not.toBe(key);
});

/** The parts of a face in one of its looks. */
const partsIn = (look: Look) => parts(withLook(LOOKED, look).face);

it("a look the face lacks", () => {
  // closed eyes for shock, the neutral face for the rest
  const clean = paint();
  const shut = paint({}, { look: "shock" });
  const lids = [...FACE.closed.join("")].flatMap((c, i) => (c === "." ? [] : [i]));
  expect(changed(clean, shut).length).toBeGreaterThan(0);
  expect(changed(clean, shut).filter((i) => !lids.includes(i))).toEqual([]);
  expect(changed(shut, paint({}, { look: "limp" }))).toEqual([]);
  for (const look of ["spent", "fierce", "wince", "scream"] as const) expect(changed(clean, paint({}, { look })), look).toEqual([]);
  // with some: shock falls back on limp, scream on wince
  const { limp, wince } = LOOKED.looks!;
  const face = { ...LOOKED, looks: { limp, wince } };
  expect(changed(paint({}, { face, look: "shock" }), paint({}, { face: LOOKED, look: "limp" }))).toEqual([]);
  expect(changed(paint({}, { face, look: "scream" }), paint({}, { face: LOOKED, look: "wince" }))).toEqual([]);
});

it("another look", () => {
  const cuts = (look: Look | "") => changed(paint({}, { face: LOOKED, look }), paint({ slashing: 0.5 }, { face: LOOKED, look }));
  const calm = parts(LOOKED);
  const still = (i: number) => calm[i] === "s" && partsIn("wince")[i] === "s" && Math.floor(i / N) < 40; // the cheeks and the brow
  const [neutral, wince] = [cuts("").filter(still), cuts("wince").filter(still)];
  expect(neutral.length).toBeGreaterThan(20);
  expect(wince).toEqual(neutral);
});

it("into the mouth", () => {
  const inside = [...partsIn("scream")].flatMap((c, i) => (c === "m" ? [i] : []));
  const bottom = Math.max(...inside.map((i) => Math.floor(i / N)));
  const teeth = new Set<string>(); // the inside as `blunt` 0.7 leaves it: bloodied, and the same for whoever, as no run is
  let past = 0;
  for (let k = 0; k < 12; k++) {
    const who = `b${k}`;
    const clean = paint({}, { face: LOOKED, look: "scream", who });
    const some = new Set(changed(clean, paint({ blunt: 0.3 }, { face: LOOKED, look: "scream", who })));
    expect(inside.filter((i) => some.has(i))).toEqual([]);
    const hurt = paint({ blunt: 0.7 }, { face: LOOKED, look: "scream", who });
    const now = new Set(changed(clean, hurt));
    expect(inside.filter((i) => !now.has(i))).toEqual([]);
    teeth.add(inside.map((i) => pixel(hurt, i).join()).join(" "));
    const under = inside.filter((i) => Math.floor(i / N) === bottom).map((i) => i + N);
    past += under.filter((i) => now.has(i) && red(pixel(hurt, i))).length;
  }
  expect(teeth.size).toBe(1);
  expect(past).toBeGreaterThan(0);
});

it("one eye left", () => {
  // the hair hangs over the right eye
  const hide = (x: number, y: number, c: string, p: string): [string, string] => (p !== "." && x > 28 && y < 36 ? [DARK, "h"] : [c, p]);
  const bare = (look: Look) => {
    const patch = LOOKED.looks![look]!;
    const over = (rows: string[]) => rows.map((row, k) => [...row].map((c, j) => (patch.x + j > 28 && patch.y + k < 36 ? "." : c)).join(""));
    return { ...patch, rows: over(patch.rows), parts: over(patch.parts), closed: over(patch.closed) };
  };
  const face: Face = { ...edited(hide, LOOKED), closed: LOOKED.closed.map((row) => row.slice(0, 29) + ".".repeat(N - 29)), looks: { limp: bare("limp"), shock: bare("shock"), spent: bare("spent") } };
  const eye = at(20, 26);
  for (const who of ["zoe", "aida", "b3"]) {
    const [shock, spent] = (["shock", "spent"] as const).map((look) => lum(pixel(paint({ blunt: 0.9 }, { face, look, who }), eye)));
    expect(shock).toBeGreaterThan(140);
    expect(spent).toBeLessThan(90);
  }
});

it("killed outright", () => {
  const [dead, alive] = [true, false].map((d) => paint({}, { face: LOOKED, look: "shock", dead: d }));
  const spread = ([r, g, b]: number[]) => Math.max(r, g, b) - Math.min(r, g, b);
  expect(spread(pixel(dead, at(28, 38)))).toBeLessThan(0.45 * spread(pixel(alive, at(28, 38))));
  const [eye, lid] = [pixel(dead, at(17, 26)), pixel(paint({}, { face: LOOKED, look: "limp", dead: true }), at(17, 26))];
  expect(lum(eye)).toBeGreaterThan(1.3 * lum(lid)); // open
  // and with no look told, its eyes are closed
  expect(changed(paint({}, { face: LOOKED, dead: true }), paint({}, { face: LOOKED, look: "limp", dead: true }))).toEqual([]);
});

it("for a moment", () => {
  const f = new Flinch(undefined);
  expect(f.shown(undefined, "fierce", 0)).toEqual({ look: "fierce", left: 0 });
  expect(f.shown("wince:3", "fierce", 1000)).toEqual({ look: "wince", left: FLINCH });
  expect(f.shown("wince:3", "fierce", 1500)).toEqual({ look: "wince", left: FLINCH - 500 }); // the same again: not anew
  expect(f.shown("wince:3", "fierce", 1000 + FLINCH)).toEqual({ look: "fierce", left: 0 });
  f.shown("wince:4", "fierce", 2000);
  expect(f.shown(undefined, "fierce", 2100).look).toBe("wince"); // the next turn doesn't cut it short
  expect(f.shown("scream:4", "fierce", 3000).look).toBe("scream");
  expect(f.shown("scream:4", "shock", 3100)).toEqual({ look: "shock", left: 0 }); // down: at once
  expect(f.shown("scream:4", "", 3200).look).toBe("");
  expect(new Flinch("wince:3").shown("wince:3", "", 0)).toEqual({ look: "", left: 0 }); // there from the start
});

it("painted again for another look", () => {
  const key = (look: Look | "") => faceKey("looked", "zoe", {}, "", false, look);
  expect(new Set(LOOKS.map(key)).size).toBe(LOOKS.length);
});
