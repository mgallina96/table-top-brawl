// A colour image's mosaic (mosaic-effects): the picker and the ink, on images built by hand.
import { describe, expect, it } from "vitest";
import { SH, SW } from "../src/icons";
import { level, mosaicOfImage, type Image } from "../src/mosaic";

/** An image of `cols` x `lines` characters, each sample's colour and alpha (0..1) from `at(x, y)`. */
function image(cols: number, lines: number, at: (x: number, y: number) => [number, number, number, number]): Image {
  const [width, height] = [cols * SW, lines * SH];
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      const [r, g, b, a] = at(x, y);
      data.set([r, g, b, Math.round(a * 255)], (y * width + x) * 4);
    }
  return { width, height, data };
}

describe("a colour image's mosaic", () => {
  it("a solid square is full blocks at the full shade", () => {
    const marks = mosaicOfImage(image(2, 2, () => [200, 10, 10, 1]));
    expect(marks.length).toBe(4);
    for (const m of marks) {
      expect(m.quads).toEqual([true, true, true, true]);
      expect(m.level).toBe(1);
      expect(m.ink).toBe("#c80a0a");
    }
  });

  it("a half-alpha square is a medium shade, a faint one light", () => {
    expect(mosaicOfImage(image(1, 1, () => [0, 0, 0, 0.52]))[0].level).toBe(level(0.52));
    expect(level(0.52)).toBe(0.5);
    expect(mosaicOfImage(image(1, 1, () => [0, 0, 0, 0.06]))).toEqual([]);
  });

  it("a clean edge is a quadrant block, a soft edge braille", () => {
    const [half] = mosaicOfImage(image(1, 1, (x) => [9, 9, 9, x < SW / 2 ? 1 : 0]));
    expect(half.quads).toEqual([true, false, true, false]);
    // a ramp across the character, 0 to 0.6: ragged, so braille, the dots where the ink is
    const [soft] = mosaicOfImage(image(1, 1, (x) => [9, 9, 9, (x / SW) * 0.6]));
    expect(soft.quads).toBeUndefined();
    expect(soft.dots).toEqual([false, true, false, true, false, true, false, true]);
  });

  it("an empty image has no marks", () => {
    expect(mosaicOfImage(image(3, 2, () => [255, 255, 255, 0]))).toEqual([]);
  });

  it("a character's ink is the alpha-weighted mean of its colours", () => {
    // left half red at alpha 1, right half blue at alpha 1/3: the mean is 3/4 red, 1/4 blue
    const [m] = mosaicOfImage(image(1, 1, (x) => (x < SW / 2 ? [255, 0, 0, 1] : [0, 0, 255, 1 / 3])));
    const n = parseInt(m.ink.slice(1), 16);
    expect(Math.abs(((n >> 16) & 255) - 191)).toBeLessThanOrEqual(2);
    expect(Math.abs((n & 255) - 64)).toBeLessThanOrEqual(2);
  });
});

describe("the half-detail mosaic (a young mark's)", () => {
  it("reads a raster drawn at half the size into the same characters for a solid square", () => {
    const solid = (w: number, h: number) => {
      const data = new Uint8ClampedArray(w * h * 4);
      for (let i = 0; i < w * h; i++) data.set([200, 20, 20, 255], i * 4);
      return { width: w, height: h, data };
    };
    const full = mosaicOfImage(solid(SW * 2, SH * 2));
    const half = mosaicOfImage(solid(SW, SH), 1, true);
    expect(half.map((m) => [m.col, m.row, m.quads, m.level])).toEqual(full.map((m) => [m.col, m.row, m.quads, m.level]));
  });
});
