// The flights of a motion (web-shot-lines): what flies goes along the straight line between the two cells' centres.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { ShotLayer, STREAK, shotAt, tailAt, type ShotEffect } from "../src/shots";

const CELL = 20;
const make = (w: number, h: number) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const shot: ShotEffect = { at: 100, kind: "shot", from: [1, 1], to: [9, 4], ms: 300, glyph: "•", colour: "#ffe08a" };

function inkedAt(c: HTMLCanvasElement, x: number, y: number, r = 6): boolean {
  const d = c.getContext("2d")!.getImageData(Math.max(0, x - r), Math.max(0, y - r), 2 * r, 2 * r).data;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 0) return true;
  return false;
}

describe("shotAt", () => {
  it("runs from the first centre to the last along the line", () => {
    expect(shotAt(shot, 0)).toEqual([1.5, 1.5]);
    expect(shotAt(shot, 150)).toEqual([5.5, 3]);
    expect(shotAt(shot, 300)).toEqual([9.5, 4.5]);
  });

  it("is nowhere before it starts or once landed", () => {
    expect(shotAt(shot, -1)).toBeNull();
    expect(shotAt(shot, 301)).toBeNull();
  });

  it("is on the line at every moment: never from cell to cell", () => {
    for (let t = 0; t <= 300; t += 7) {
      const [x, y] = shotAt(shot, t)!;
      expect((x - 1.5) * 3 - (y - 1.5) * 8).toBeCloseTo(0, 9); // collinear with the centres' line
    }
  });
});

describe("tailAt", () => {
  it("trails STREAK cells behind, never behind the start", () => {
    expect(tailAt(shot, 0)).toEqual([1.5, 1.5]);
    const [hx, hy] = shotAt(shot, 300)!;
    const [tx, ty] = tailAt(shot, 300)!;
    expect(Math.hypot(hx - tx, hy - ty)).toBeCloseTo(STREAK, 9);
  });
});

describe("ShotLayer", () => {
  it("draws the glyph where it flies, and nothing once it landed", () => {
    const c = make(12 * CELL, 6 * CELL);
    const frames: ((now: number) => void)[] = [];
    const layer = new ShotLayer(c, (fn) => frames.push(fn));
    layer.setPlace(() => ({ w: CELL, h: CELL, ox: 0, oy: 0 }), () => "16px sans-serif");
    layer.start([shot, { at: 0, kind: "fire", origin: [0, 0], cells: [], aim: null } as unknown as ShotEffect], 1000);
    expect(layer.active(1000)).toHaveLength(1); // the fire is another layer's
    expect(layer.draw(1000 + 100 + 150)).toBe(true);
    expect(inkedAt(c, 5.5 * CELL, 3 * CELL)).toBe(true);
    expect(inkedAt(c, 9.5 * CELL, 4.5 * CELL)).toBe(false);
    expect(layer.draw(1000 + 100 + 301)).toBe(false);
    expect(inkedAt(c, 5.5 * CELL, 3 * CELL)).toBe(false);
  });

  it("drops what flies when the motion is cut short", () => {
    const c = make(12 * CELL, 6 * CELL);
    const layer = new ShotLayer(c, () => {});
    layer.start([shot], 0);
    layer.drop();
    expect(layer.active(150)).toHaveLength(0);
  });
});
