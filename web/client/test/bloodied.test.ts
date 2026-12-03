/// <reference types="vite/client" />
// Stains in each material's look and each look of soil, on labels, icons and partial covers (gore-effects, gore-stains,
// fighter-soil): the painter on a real canvas (@napi-rs/canvas, Skia), read back.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  BLOOD,
  CHAR,
  COVER_LEVELS,
  LIVID,
  STEPS,
  bloodStain,
  coatLevel,
  coatsOf,
  coverStains,
  figureStains,
  labelStains,
  lookOf,
  paletteOf,
  stainGlyph,
  stainKey,
  stainShape,
  type Stain,
  type StainLook,
} from "../src/bloodied";
import { MapCanvas } from "../src/grid";
import type { GroundMark } from "../src/ground";
import type { Cell } from "../src/protocol";
import mapSource from "../src/kit/Map.svelte?raw";

const make = (w: number, h: number) => {
  const c = createCanvas(w, h);
  (c as unknown as { style: object }).style = {};
  return c as unknown as HTMLCanvasElement;
};
const real = (globalThis as { document?: unknown }).document;
beforeEach(() => {
  (globalThis as { document?: unknown }).document = { createElement: () => make(1, 1) };
});
afterEach(() => {
  (globalThis as { document?: unknown }).document = real;
});

const [W, H] = [40, 24];
const GLYPH = "#e9bf5a"; // the glyphs' stand-in: the left half of the bitmap

/** A glyph bitmap (its left half drawn) soiled with `stain`: its pixels. */
function soiled(stain: Stain, text = "AG"): Uint8ClampedArray {
  const c = make(W, H);
  const g = c.getContext("2d")!;
  g.fillStyle = GLYPH;
  g.fillRect(0, 0, W / 2, H);
  stainGlyph(g, W, H, text, stain);
  return c.getContext("2d")!.getImageData(0, 0, W, H).data;
}

/** A glyph bitmap stained with one blood coat at `level` in `look`: its pixels. */
const stained = (level: number, look: StainLook = BLOOD) => soiled(bloodStain(level, look));

/** A glyph bitmap with one coat of `soil` at its full level. */
const coated = (soil: string, light = false) => soiled({ coats: coatsOf({ [soil]: 0.5 }), look: BLOOD, light });

/** The pixels of `d` the stain changed (not the glyph's colour, not empty). */
function changed(d: Uint8ClampedArray): number[][] {
  const out: number[][] = [];
  for (let i = 0; i < d.length; i += 4) if (d[i + 3] && !(d[i] === 0xe9 && d[i + 1] === 0xbf && d[i + 2] === 0x5a)) out.push([d[i], d[i + 1], d[i + 2]]);
  return out;
}

describe("stains in the material's look", () => {
  it("reads the material and colour off a wire entry (none: blood)", () => {
    expect(lookOf(undefined)).toEqual(BLOOD);
    expect(lookOf("oil:#1a4fd0")).toEqual({ mat: "oil", colour: "#1a4fd0" });
    expect(lookOf("bone:")).toEqual({ mat: "bone" });
    expect(lookOf("blood:#22aa22")).toEqual({ mat: "blood", colour: "#22aa22" });
  });

  it("A machine leaking oil: its blood coat in its material and colour", () => {
    const stains = labelStains([[2, 3, "c", { blood: 0.45 }, "oil:#1a4fd0"]], []);
    expect(stains.get("2,3")).toEqual({ coats: [{ soil: "blood", level: coatLevel(0.45) }], look: { mat: "oil", colour: "#1a4fd0" } });
  });

  it("A machine leaking oil: its stain is drawn in its colour, not dark red", () => {
    const oil = changed(stained(STEPS, lookOf("oil:#1a4fd0")));
    expect(oil.length).toBeGreaterThan(0);
    const blue = oil.filter(([r, , b]) => b > r + 40).length;
    expect(blue / oil.length).toBeGreaterThan(0.5); // its blue, a gloss here and there
    const red = changed(stained(STEPS));
    expect(red.filter(([r, , b]) => r > b + 40).length / red.length).toBeGreaterThan(0.9); // blood: dark red
  });

  it("each material has its own look: ichor green, bone pale chips without runs, ash grey", () => {
    const ichor = paletteOf({ mat: "ichor" });
    const [r, g] = ichor.ink.match(/\d+/g)!.map(Number);
    expect(g).toBeGreaterThan(r);
    expect(paletteOf({ mat: "bone" }).form).toBe("chips");
    expect(paletteOf({ mat: "ash" }).form).toBe("smudges");
    expect(paletteOf({ mat: "oil" }).gloss).toBeDefined();
    expect(paletteOf({ mat: "blood", colour: "#22aa22" }).ink).toBe("rgb(34,170,34)");
    const bone = changed(stained(STEPS, { mat: "bone" }));
    expect(bone.length).toBeGreaterThan(0);
    expect(bone.every(([r, g]) => r > 150 && g > 150)).toBe(true); // pale, no dark run (the edges blend the glyph)
  });

  it("the stain stays on the glyph, the same every time", () => {
    for (const look of [BLOOD, lookOf("oil:#1a4fd0"), lookOf("ash:"), lookOf("bone:")]) {
      const d = stained(STEPS, look);
      for (let y = 0; y < H; y++) for (let x = W / 2; x < W; x++) expect(d[(y * W + x) * 4 + 3]).toBe(0);
      expect(Array.from(d)).toEqual(Array.from(stained(STEPS, look)));
    }
  });
});

/** The mean colour of the pixels in `px`. */
function mean(px: number[][]): number[] {
  return [0, 1, 2].map((k) => px.reduce((s, p) => s + p[k], 0) / Math.max(1, px.length));
}

describe("soil by look (fighter-soil)", () => {
  it("Cut and burnt: a blood coat and a char coat, burnt drawn first", () => {
    const stains = labelStains([[2, 3, "aida", { blood: 0.3, burnt: 0.2 }]], []);
    const s = stains.get("2,3")!;
    expect(s.coats.map((c) => c.soil)).toEqual(["burnt", "blood"]);
    expect(s.coats.map((c) => c.level)).toEqual([coatLevel(0.2), coatLevel(0.3)]);
    const both = changed(soiled(s));
    const blood = changed(soiled({ ...s, coats: [s.coats[1]] }));
    const burnt = changed(soiled({ ...s, coats: [s.coats[0]] }));
    expect(both.length).toBeGreaterThan(Math.max(blood.length, burnt.length));
    expect(both.some(([r, g, b]) => r > 100 && g < 40 && b < 40)).toBe(true); // the blood's red
    expect(both.some(([r, g, b]) => r < 60 && g < 60 && b < 60)).toBe(true); // the char's black-brown
  });

  it("Clean: no soil, no stain, the label as with the flag off", () => {
    expect(labelStains([[2, 3, "aida", {}]], []).size).toBe(0);
    expect(labelStains([[2, 3, "aida"]], []).size).toBe(0); // an old entry
    expect(labelStains([[2, 3, "aida", 0.2 as unknown as Record<string, number>]], []).size).toBe(0); // an old share
    expect(changed(soiled({ coats: [], look: BLOOD })).length).toBe(0);
  });

  it("Dead: a lying entry's soil, charred in full with no blood", () => {
    const s = labelStains([], [[4, 4, "dead", 1, { burnt: 0.6 }]]).get("4,4")!;
    expect(s.coats).toEqual([{ soil: "burnt", level: STEPS }]);
    const px = changed(soiled(s));
    expect(px.length).toBeGreaterThan(0);
    expect(px.filter(([r, g, b]) => r > 100 && g < 30 && b < 40).length).toBe(0); // no blood red (an ember is browner)
    expect(Math.max(...mean(px))).toBeLessThan(110); // dark: char and soot
    expect(labelStains([[4, 4, "dead", { blood: 0.1 }]], [[4, 4, "dead", 1, { burnt: 0.6 }]]).get("4,4")!.coats[0].soil).toBe("blood"); // up again
  });

  it("each look reads as its own: char dark, acid yellow-green, poison purple", () => {
    const char = mean(changed(coated("burnt")));
    expect(Math.max(...char)).toBeLessThan(110);
    for (const light of [false, true]) {
      const [r, g, b] = mean(changed(coated("acid", light)));
      expect(g).toBeGreaterThan(b + 30); // yellow-green
      expect(g).toBeGreaterThan(r - 10);
    }
    const poison = changed(coated("poison"));
    expect(poison.filter(([r, g, b]) => b > g + 20 && r > g + 10).length).toBeGreaterThan(poison.length / 4); // livid
    expect(CHAR).not.toBe(LIVID);
  });

  it("the coats are seeded by the fighter and the look", () => {
    const one = coatsOf({ acid: 0.5 });
    expect(Array.from(soiled({ coats: one, look: BLOOD }, "aida"))).not.toEqual(Array.from(soiled({ coats: one, look: BLOOD }, "bo")));
    expect(coatsOf({ smoke: 0.5, blood: "x" })).toEqual([]); // unknown looks and junk: nothing
    expect(stainKey({ coats: coatsOf({ blood: 0.2, acid: 0.3 }), look: BLOOD, light: true })).not.toBe(stainKey({ coats: coatsOf({ blood: 0.2, acid: 0.3 }), look: BLOOD }));
  });

  it("Same look on every load: the same entry drawn twice is identical", () => {
    const entry = [[3, 3, "ogre", { blood: 0.25, burnt: 0.15, acid: 0.4, poison: 0.1 }, "ichor:"]] as const;
    const draw = () => Array.from(soiled(labelStains([[...entry[0]]], [], true).get("3,3")!, "ogre"));
    expect(draw()).toEqual(draw());
    expect(labelStains([[...entry[0]]], [], true)).toEqual(labelStains([[...entry[0]]], [], true));
  });
});

describe("stains on icons", () => {
  it("An icon gets dirty too: an acid tint over the shape only", () => {
    const mask = make(60, 60);
    const g = mask.getContext("2d")!;
    g.fillStyle = "#fff";
    g.fillRect(10, 10, 30, 30); // the icon's shape
    const stain = figureStains([[1, 1, "wyrm", { acid: 0.3 }]], []).get("wyrm")!;
    expect(stain.coats).toEqual([{ soil: "acid", level: coatLevel(0.3) }]);
    const s = stainShape(mask, "wyrm", stain, make).getContext("2d")!.getImageData(0, 0, 60, 60).data;
    let inside = 0;
    for (let y = 0; y < 60; y++)
      for (let x = 0; x < 60; x++) {
        const i = (y * 60 + x) * 4;
        if (x >= 10 && x < 40 && y >= 10 && y < 40) inside += s[i + 3] ? 1 : 0;
        else expect(s[i + 3]).toBe(0); // the cells around it are not stained
      }
    expect(inside).toBe(30 * 30); // a tint: the whole shape
    expect(figureStains([[1, 1, "wyrm", {}]], []).has("wyrm")).toBe(false);
    expect(figureStains([], [[1, 1, "dead", 1, { poison: 0.5 }]]).get("dead")?.coats).toEqual([{ soil: "poison", level: STEPS }]);
  });
});

describe("stained covers", () => {
  const stain = (col: number, row: number, seed: number, extra: Partial<{ blood: string; gore: string }> = {}): GroundMark =>
    [col, row, "stain", seed, 0, 0, -1, -1, 3, extra.blood ?? "", extra.gore ? { gore: extra.gore } : {}];

  it("Blood on the sandbags: two stains stain the cover more than one and less than three", () => {
    const one = coverStains([stain(4, 1, 1)], 3).get("4,1")!;
    const two = coverStains([stain(4, 1, 1), stain(4, 1, 2)], 3).get("4,1")!;
    const three = coverStains([stain(4, 1, 1), stain(4, 1, 2), stain(4, 1, 3), stain(4, 1, 4)], 3).get("4,1")!;
    expect(one.coats[0].level).toBe(COVER_LEVELS[1]);
    expect(two.coats[0].level).toBeGreaterThan(one.coats[0].level);
    expect(three.coats[0].level).toBe(STEPS);
    expect(two.coats[0].level).toBeLessThan(three.coats[0].level);
    const [n1, n2, n3] = [one, two, three].map((s) => changed(soiled(s)).length);
    expect(n2).toBeGreaterThan(n1);
    expect(n3).toBeGreaterThan(n2);
    expect(coverStains([stain(4, 1, 1, { blood: "#1a4fd0", gore: "oil" })], 3).get("4,1")!.look).toEqual({ mat: "oil", colour: "#1a4fd0" });
    expect(coverStains([[4, 1, "spray", 1, 1, 0, -1, -1, 3]], 3).size).toBe(0); // only `stain` marks
  });

  it("aged as blood on the floor is: an old stain darker toward AGED", () => {
    const fresh = coverStains([stain(4, 1, 1)], 3).get("4,1")!;
    const old = coverStains([stain(4, 1, 1)], 15).get("4,1")!;
    expect(fresh.look.aged).toBeUndefined();
    expect(old.look.aged).toBe(1);
    expect(paletteOf(old.look).ink).not.toBe(paletteOf(fresh.look).ink);
  });

  it("drawn on the cover's glyph by MapCanvas; Flag off: the map sets no cover stains", () => {
    const draw = (covers: boolean) => {
      const c = make(80, 40);
      const mc = new MapCanvas(c);
      mc.setup({ cw: 20, lh: 40, ascent: 30, dpr: 1, font: "sans-serif", fontSize: 30 }, 4, 1, [0, 0], "#000000");
      if (covers) mc.coverStains = coverStains([stain(0, 0, 1), stain(0, 0, 2), stain(0, 0, 3)], 3);
      const cover: Cell = ["##", "#c8c8c8", "#202020", 0]; // a partial cover's glyph (no LABEL)
      mc.drawCell(0, 0, cover);
      return Array.from(c.getContext("2d")!.getImageData(0, 0, 40, 40).data);
    };
    expect(draw(true)).not.toEqual(draw(false));
    // gore-effects: the cover stains only with the flag on (as the labels')
    expect(mapSource).toContain("canvas.coverStains = layered && goreOn ? coverStains(marks, roundNow) : new Map();");
  });
});
