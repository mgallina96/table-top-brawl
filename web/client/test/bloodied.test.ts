/// <reference types="vite/client" />
// Stains in each material's look, on icons and on partial covers (gore-effects, gore-stains): the painter on a real
// canvas (@napi-rs/canvas, Skia), read back.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  BLOOD,
  COVER_LEVELS,
  STEPS,
  coverStains,
  figureStains,
  labelStains,
  lookOf,
  paletteOf,
  stainGlyph,
  stainLevel,
  stainShape,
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

/** A glyph bitmap (its left half drawn) stained at `level` in `look`: its pixels. */
function stained(level: number, look: StainLook = BLOOD): Uint8ClampedArray {
  const c = make(W, H);
  const g = c.getContext("2d")!;
  g.fillStyle = GLYPH;
  g.fillRect(0, 0, W / 2, H);
  stainGlyph(g, W, H, "AG", level, look);
  return c.getContext("2d")!.getImageData(0, 0, W, H).data;
}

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

  it("Below half / Healthy: a label stained in its look below half, never at or above", () => {
    const stains = labelStains([[2, 3, "c", 0.45, "oil:#1a4fd0"], [5, 5, "d", 0.7, "oil:#1a4fd0"]], []);
    expect(stains.get("2,3")).toEqual({ level: stainLevel(0.45), look: { mat: "oil", colour: "#1a4fd0" } });
    expect(stains.has("5,5")).toBe(false);
  });

  it("Dead: the lying label of the dead stained in full, in their material", () => {
    const stains = labelStains([], [[4, 4, "dead", 1, "ichor:"]]);
    expect(stains.get("4,4")).toEqual({ level: STEPS, look: { mat: "ichor" } });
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

describe("stains on icons", () => {
  it("An icon bleeds too: the stain alone, over the shape only, by the same share", () => {
    const mask = make(60, 60);
    const g = mask.getContext("2d")!;
    g.fillStyle = "#fff";
    g.fillRect(10, 10, 30, 30); // the icon's shape
    const s = stainShape(mask, "wyrm", stainLevel(0.2), BLOOD, make).getContext("2d")!.getImageData(0, 0, 60, 60).data;
    let inside = 0;
    for (let y = 0; y < 60; y++)
      for (let x = 0; x < 60; x++) {
        const a = s[(y * 60 + x) * 4 + 3];
        if (x >= 10 && x < 40 && y >= 10 && y < 40) inside += a ? 1 : 0;
        else expect(a).toBe(0); // the cells around it are not stained
      }
    expect(inside).toBeGreaterThan(0);
    expect(figureStains([[1, 1, "wyrm", 0.2, "oil:"]], []).get("wyrm")).toEqual({ level: stainLevel(0.2), look: { mat: "oil" } });
    expect(figureStains([[1, 1, "wyrm", 0.8]], []).has("wyrm")).toBe(false);
    expect(figureStains([], [[1, 1, "dead", 1]]).get("dead")?.level).toBe(STEPS); // a dead icon fully
  });
});

describe("stained covers", () => {
  const stain = (col: number, row: number, seed: number, extra: Partial<{ blood: string; gore: string }> = {}): GroundMark =>
    [col, row, "stain", seed, 0, 0, -1, -1, 3, extra.blood ?? "", extra.gore ? { gore: extra.gore } : {}];

  it("Blood on the sandbags: two stains stain the cover more than one and less than three", () => {
    const one = coverStains([stain(4, 1, 1)], 3).get("4,1")!;
    const two = coverStains([stain(4, 1, 1), stain(4, 1, 2)], 3).get("4,1")!;
    const three = coverStains([stain(4, 1, 1), stain(4, 1, 2), stain(4, 1, 3), stain(4, 1, 4)], 3).get("4,1")!;
    expect(one.level).toBe(COVER_LEVELS[1]);
    expect(two.level).toBeGreaterThan(one.level);
    expect(three.level).toBe(STEPS);
    expect(two.level).toBeLessThan(three.level);
    const [n1, n2, n3] = [one, two, three].map((s) => changed(stained(s.level, s.look)).length);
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
