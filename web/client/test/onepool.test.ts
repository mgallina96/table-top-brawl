// The 3D floor's blood as one stain on square pixels (web-map-3d, "One pool of blood"): drawn on a real canvas
// (@napi-rs/canvas) at a pixel of the canvas to one of the stain's, and read back.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { Ground, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
import * as GO from "../src/gore";
import { PooledFloor, POOL_PX, type Bled } from "../src/onepool";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const [COLS, ROWS] = [14, 12];
const P = POOL_PX;
const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const GORE = GO.sceneOf(true, [], [], [], []);
const mark = (col: number, row: number, kind: string, seed: number, blood = "", gore: GO.GoreFields = {}): GroundMark => [col, row, kind, seed, 1, 0, -1, -1, 1, blood, gore];

function floor(k = 1) {
  const g = new Ground();
  g.pooled = new PooledFloor();
  const [w, h] = [COLS * P * k, ROWS * P * k];
  const [under, over] = [make(w, h), make(w, h)];
  const rect: CellRect = (c, r) => [c * P * k, r * P * k, (c + 1) * P * k, (r + 1) * P * k];
  const draw = (now: number, raised: [number, number][] = []) => {
    g.compose(under, over, { w: P * k, h: P * k, ox: 0, oy: 0 }, raised, rect, now, make);
    return under.getContext("2d")!.getImageData(0, 0, w, h).data;
  };
  return { g, draw, over };
}
/** The marks at rest, drawn. */
function still(marks: GroundMark[], raised: [number, number][] = [], bled: Bled[] = []) {
  const { g, draw } = floor();
  g.setGore(GORE);
  g.update(marks, STYLE, 0, marks.length, 1);
  g.bled = bled;
  return draw(60_000, raised);
}
const at = (d: Uint8ClampedArray, x: number, y: number) => [...d.slice((y * COLS * P + x) * 4, (y * COLS * P + x) * 4 + 4)];
const inks = (d: Uint8ClampedArray) => Array.from({ length: d.length / 4 }, (_, i) => [...d.slice(i * 4, i * 4 + 4)]).filter((p) => p[3]);
const inCell = (d: Uint8ClampedArray, c: number, r: number) => {
  let n = 0;
  for (let y = r * P; y < (r + 1) * P; y++) for (let x = c * P; x < (c + 1) * P; x++) n += at(d, x, y)[3] ? 1 : 0;
  return n;
};
/** A body's blood: a disc of `r` units round its cell's middle. */
function bledAt(x: number, z: number, r: number, ink: [number, number, number] = [113, 16, 16], painted = 1): Bled {
  const side = 128;
  const spot = new Uint8Array(side * side);
  for (let i = 0; i < spot.length; i++) if (Math.hypot((i % side) - 64, Math.floor(i / side) - 64) < r) spot[i] = 1;
  return { key: `b${x},${z}`, floor: spot, side, box: [64 - r, 64 - r, 64 + r, 64 + r], painted, x, z, unit: 1 / 64, ink };
}

describe("one pool of blood", () => {
  it('Scenario "Thin at the edge": see-through at its rim, darker and denser in its middle, in a few opacities alone', () => {
    const d = still([mark(6, 5, "pool", 42)]);
    const all = inks(d);
    const alphas = new Set(all.map((p) => p[3]));
    expect(alphas.size).toBeGreaterThan(2);
    expect(alphas.size).toBeLessThanOrEqual(6);
    const middle = at(d, 6.5 * P, 5.6 * P | 0);
    expect(middle[3]).toBeGreaterThan(210);
    expect(Math.min(...alphas)).toBeLessThan(middle[3] - 20);
  });

  it('Scenario "Square pixels": on a canvas of four pixels to one, each block of four by four is one colour', () => {
    const { g, draw } = floor(4);
    g.setGore(GORE);
    g.update([mark(6, 5, "pool", 42), mark(8, 5, "spray", 7)], STYLE, 0, 2, 1);
    const d = draw(60_000);
    const W = COLS * P * 4;
    let mixed = 0;
    for (let y = 0; y < ROWS * P * 4; y++)
      for (let x = 0; x < W; x++) for (let k = 0; k < 4; k++) if (d[(y * W + x) * 4 + k] !== d[((y - (y % 4)) * W + x - (x % 4)) * 4 + k]) mixed++;
    expect(mixed).toBe(0);
  });

  it('Scenario "New blood joins the old": two pools that overlap are no more opaque where they do, and make one stain', () => {
    const d = still([mark(6, 5, "pool", 42), mark(7, 5, "pool", 43)]);
    expect(Math.max(...inks(d).map((p) => p[3]))).toBeLessThanOrEqual(245);
    for (let x = 6.5 * P; x < 7.5 * P; x++) expect(at(d, x, 5.6 * P | 0)[3]).toBeGreaterThan(210); // no edge between
  });

  it('Scenario "A torn body\'s blood": it is in the same stain, in the same tones, and gone with the body', () => {
    const pool = mark(6, 5, "pool", 42);
    const [bare, bled] = [still([pool]), still([pool], [], [bledAt(8.5, 5.5, 50)])];
    expect(inCell(bare, 8, 5)).toBeLessThan(inCell(bled, 8, 5));
    const tones = (d: Uint8ClampedArray) => new Set(inks(d).map((p) => p[3]));
    for (const a of tones(bled)) expect([158, 219, 237, 242, 245, 204, 247]).toContain(a);
    const { g, draw } = floor();
    g.bled = [bledAt(8.5, 5.5, 50)];
    expect(inks(draw(0)).length).toBeGreaterThan(100); // with no mark at all
    g.bled = [];
    expect(inks(draw(100))).toEqual([]);
  });

  it('Scenario "Under a wall": none on a raised cell, a mark\'s or a body\'s', () => {
    const d = still([mark(6, 5, "pool", 42)], [[7, 5]], [bledAt(7.5, 6.5, 60)]);
    expect(inCell(d, 7, 5)).toBe(0);
    expect(inCell(d, 6, 5)).toBeGreaterThan(50);
    expect(inCell(d, 7, 6)).toBeGreaterThan(50);
  });

  it('Scenario "Another blood": green blood is green, oil is not red, bone stays chips', () => {
    for (const [r, g] of inks(still([mark(6, 5, "pool", 42, "#0d5a0d")]))) expect(g).toBeGreaterThan(r);
    for (const [r, , b] of inks(still([mark(6, 5, "pool", 42, "#1a4fd0", { gore: "oil" })]))) expect(b).toBeGreaterThanOrEqual(r);
    const bone = inks(still([mark(6, 5, "pool", 42, "", { gore: "bone" })]));
    expect(bone.length).toBeGreaterThan(10);
    for (const [r, g] of bone) expect(r - g).toBeLessThan(60);
  });

  it('Scenario "Pieces of flesh": a kill\'s lumps are paler than any of its blood', () => {
    const palest = (d: Uint8ClampedArray) => Math.max(...inks(d).map((p) => p[1]));
    const [blood, lumps] = [still([mark(6, 5, "pool", 42)]), still([mark(6, 5, "pool", 42), mark(6, 5, "lumps", 9, "", { over: 1 })])];
    expect(palest(lumps)).toBeGreaterThan(palest(blood) + 15);
  });

  it("The newest on top: soot over blood darkens it, blood over soot covers it", () => {
    const [soot, blood] = [mark(6, 5, "scorch", 3), mark(6, 5, "pool", 42)];
    const red = (d: Uint8ClampedArray) => at(d, 6.5 * P, 5.6 * P | 0)[0];
    expect(red(still([blood, soot]))).toBeLessThan(red(still([soot, blood])));
  });

  it("Only what changed is worked out again, and it is what a floor drawn from nothing has", () => {
    const { g, draw } = floor();
    g.setGore(GORE);
    const old = [mark(2, 2, "pool", 1), mark(11, 9, "pool", 2)];
    g.update(old, STYLE, 0, 2, 1);
    draw(0);
    const first = g.pooled!.worked;
    draw(100);
    expect(g.pooled!.worked).toBe(first); // nothing new
    const all = [...old, mark(3, 3, "pool", 5)];
    g.update(all, STYLE, 1000, 2, 1);
    const landing = draw(1100);
    expect(g.changed().length).toBeGreaterThan(0);
    expect(g.pooled!.worked - first).toBeLessThan(first);
    const settled = draw(90_000);
    expect(settled).not.toEqual(landing); // it spread and dried
    expect(settled).toEqual(still(all));
    draw(90_100);
    expect(g.changed()).toEqual([]);
  });
});
