// Acid (acid-splash): the spills' fizzing film through Ground.compose(), and the spray and the burns (AcidLayer), on
// a real canvas (@napi-rs/canvas) read back.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import {
  ACID_FILM,
  AcidLayer,
  AcidSurface,
  FADE_OUT_MS,
  FIZZ_MS,
  INK,
  PUFF_MS,
  SPLAT_MS,
  dropAt,
  fizzAt,
  planAcid,
  strength,
  type AcidEffect,
  type SpillsField,
} from "../src/acid";
import { Ground, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
import { ACROSS, DOWN } from "../src/icons";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const CELL = 20;
const [COLS, ROWS] = [16, 12];
const place = { w: CELL, h: CELL, ox: 0, oy: 0 };
const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const TWO: SpillsField = { acid: [[5, 5, 3, 3], [6, 5, 3, 3]] };

function composed(g: Ground, now: number) {
  const under = make(COLS * CELL, ROWS * CELL);
  const over = make(COLS * CELL, ROWS * CELL);
  g.compose(under, over, place, [], rect, now, make);
  return under;
}
const pixels = (c: HTMLCanvasElement, col: number, row: number) => c.getContext("2d")!.getImageData(col * CELL, row * CELL, CELL, CELL).data;
const alphaSum = (c: HTMLCanvasElement, col: number, row: number) => pixels(c, col, row).reduce((s, v, i) => (i % 4 === 3 ? s + v : s), 0);
const rgb = (ink: string) => [1, 3, 5].map((i) => parseInt(ink.slice(i, i + 2), 16));

/** The mean colour of the film's characters (their inks, alpha-free) in cell (c, r) of surface `s`. */
function inkIn(s: AcidSurface, c: number, r: number): number[] {
  const marks = s.film().filter((m) => s.box![0] + Math.floor(m.col / ACROSS) === c && s.box![1] + Math.floor(m.row / DOWN) === r);
  const sum = [0, 0, 0];
  for (const m of marks) rgb(m.ink).forEach((v, i) => (sum[i] += v));
  return sum.map((v) => v / Math.max(1, marks.length));
}

describe("acid puddles (acid-splash)", () => {
  it("Acid looks like acid: two adjacent cells hold the film's characters in the acid ink, continuous across their side", () => {
    const g = new Ground();
    expect(g.setAcid(TWO, null, [], 0)).toBe(true);
    expect(g.filmed && g.empty).toBe(true);
    const s = g.acidSurface;
    for (let y = 5.2; y <= 5.8; y += 0.1) expect(s.at(6, y)).toBeGreaterThan(0); // one puddle across the shared side
    const [r, gr, b] = inkIn(s, 5, 5);
    expect(gr).toBeGreaterThan(r); // yellow-green: green over red over blue
    expect(r).toBeGreaterThan(b);
    const ink = rgb(INK.dark);
    expect(Math.abs(gr - ink[1])).toBeLessThan(70);
    const under = composed(g, 10_000); // faded in
    for (const [c, row] of TWO.acid!) {
      const a = Array.from(pixels(under, c, row).filter((_, i) => i % 4 === 3)).filter((v) => v > 0).sort((x, y) => x - y);
      expect(a.length).toBeGreaterThan(0);
      // composited at 0.45: most of its pixels no stronger (the bubbles, beads in dark rims, may be)
      expect(a[Math.floor(a.length * 0.5)]).toBeLessThanOrEqual(Math.ceil(ACID_FILM * 255));
    }
  });

  it("Light tileset: the light ink", () => {
    const dark = new AcidSurface(TWO);
    const light = new AcidSurface(TWO, [0, 0], true);
    expect(inkIn(light, 5, 5)[1]).toBeLessThan(inkIn(dark, 5, 5)[1]); // #6a9a10 is darker than #9ccc2c
  });

  it("Thinning: a spill's left going from 3 to 1 draws its film fainter", () => {
    expect(strength(3, 3)).toBe(1);
    expect(strength(1, 3)).toBeCloseTo(0.5 + 0.5 / 3);
    const sum = (spills: SpillsField) => {
      const g = new Ground();
      g.setAcid(spills, null, [], 0);
      return alphaSum(composed(g, 10_000), 5, 5) - 0;
    };
    const fresh = new AcidSurface({ acid: [[5, 5, 3, 3]] }).film();
    const thin = new AcidSurface({ acid: [[5, 5, 1, 3]] }).film();
    expect(fresh.length).toBeGreaterThan(0);
    expect(sum({ acid: [[5, 5, 1, 3]] })).toBeLessThan(sum({ acid: [[5, 5, 3, 3]] }));
    expect(thin.length).toBeLessThanOrEqual(fresh.length);
  });

  it("It fizzes, cheaply: a second shown, the bubbles step no more often than every 120 ms and the film is made once", () => {
    const g = new Ground();
    g.setAcid({ acid: [[5, 5, 3, 3], [6, 5, 3, 3], [5, 6, 3, 3]] }, null, [], 0);
    const steps = new Set<string>();
    let last = -1;
    const times: number[] = [];
    for (let now = 1000; now <= 2000; now += 16) {
      expect(g.young(now)).toBe(true); // the map repaints while it fizzes ...
      composed(g, now);
      const step = fizzAt(now);
      const shape = JSON.stringify(g.acidSurface.bubbles(step));
      if (step !== last) {
        times.push(now);
        last = step;
      }
      steps.add(shape);
    }
    expect(steps.size).toBeGreaterThan(1); // they move
    for (let i = 2; i < times.length; i++) expect(times[i] - times[i - 1]).toBeGreaterThanOrEqual(FIZZ_MS - 16); // ... stepped every 120 ms
    expect(g.acidSurface.rasters).toBe(1); // the film itself made once
    expect(g.changed().length).toBeGreaterThan(0); // only its box painted again
  });

  it("Bubbles are seeded by the cell: the same on every load", () => {
    const a = new AcidSurface(TWO).bubbles(42);
    const b = new AcidSurface(TWO).bubbles(42);
    expect(a).toEqual(b);
    expect(a.length).toBeGreaterThan(0);
  });

  it("Drying fades: a cell leaving `spills` while an etch arrives fades out over 800 ms over the etch", () => {
    const g = new Ground();
    g.setAcid({ acid: [[5, 5, 1, 3]] }, null, [], 0);
    g.update([], STYLE, 0);
    expect(alphaSum(composed(g, 5000), 5, 5)).toBeGreaterThan(0);
    const etch: GroundMark = [5, 5, "etch", 77, 0, 0, -1, -1, 3];
    expect(g.setAcid(null, null, [], 6000)).toBe(true);
    g.update([etch], STYLE, 6000, 0, 3);
    const at = (t: number) => alphaSum(composed(g, 6000 + t), 5, 5);
    const mid = at(FADE_OUT_MS * 0.5);
    expect(g.young(6000 + FADE_OUT_MS / 2)).toBe(true);
    const end = at(FADE_OUT_MS + 20_000);
    expect(g.filmed).toBe(false); // the film gone ...
    expect(end).toBeGreaterThan(0); // ... the etch stays
    expect(mid).toBeGreaterThan(end); // the film still over it at half way
    expect(at(FADE_OUT_MS + 1)).toBe(end); // gone at 800 ms
  });
});

describe("the spray and the burns (acid-splash)", () => {
  const spray: AcidEffect = { at: 0, kind: "acid", origin: [5, 5], cells: [[6, 4], [6, 5], [6, 6], [7, 4], [7, 5], [7, 6]], aim: [7, 5], ms: 450 };

  it("A fan of drops from the mouth across the area's cells, a few past its edge, all landed by the spray's end", () => {
    const p = planAcid(spray, 0);
    expect(p.drops.length).toBe(6 * 7);
    for (const d of p.drops) {
      expect(d.from[0]).toBeGreaterThan(5.5); // the mouth: toward the aim
      expect(d.land).toBeLessThanOrEqual(450);
      expect(dropAt(d, d.leave - 1)).toBeNull();
      expect(dropAt(d, d.land)!.landed).toBe(true);
    }
    const inArea = (x: number, y: number) => spray.cells!.some(([c, r]) => x >= c && x < c + 1 && y >= r && y < r + 1);
    const past = p.drops.filter((d) => !inArea(d.to[0], d.to[1]));
    expect(past.length).toBeGreaterThan(0);
    expect(past.length).toBeLessThan(p.drops.length / 2);
    expect(planAcid(spray, 0)).toEqual(p); // seeded: the same on every load
  });

  it("Drawn over its time, then the splats fade as the film comes in", () => {
    const canvas = make(COLS * CELL, ROWS * CELL);
    const layer = new AcidLayer(canvas, () => {});
    layer.setPlace(rect);
    layer.start([spray], 0);
    const inkAt = (t: number) => {
      layer.draw(t);
      return canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data.reduce((s, v, i) => (i % 4 === 3 ? s + v : s), 0);
    };
    expect(inkAt(200)).toBeGreaterThan(0);
    expect(inkAt(450)).toBeGreaterThan(inkAt(450 + SPLAT_MS * 0.8));
    expect(layer.draw(450 + SPLAT_MS + 1)).toBe(false);
  });

  it("A burn: a puff of pale fizz on the fighter's cell, gone within PUFF_MS", () => {
    const canvas = make(COLS * CELL, ROWS * CELL);
    const layer = new AcidLayer(canvas, () => {});
    layer.setPlace(rect);
    layer.start([{ at: 100, kind: "acid_puff", cell: [3, 3] }, { at: 0, kind: "fire", cells: [] } as unknown as AcidEffect], 0);
    expect(layer.active(0).length).toBe(1);
    layer.draw(200);
    const near = canvas.getContext("2d")!.getImageData(2 * CELL, 2 * CELL, 3 * CELL, 3 * CELL).data;
    expect(near.some((v, i) => i % 4 === 3 && v > 0)).toBe(true);
    expect(layer.draw(100 + PUFF_MS + 1)).toBe(false);
  });
});
