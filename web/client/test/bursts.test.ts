// The gore bursts of a motion (gore-effects): a crack and dust, planned from the effect and drawn on their canvas.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { BurstLayer, CRACK_MS, DUST_MS, lasts, planBurst, speckAt, type BurstEffect } from "../src/bursts";

const CELL = 20;
const make = (w: number, h: number) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const rect = (c: number, r: number): [number, number, number, number] => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];

const crack: BurstEffect = { at: 100, kind: "crack", cell: [3, 2], dir: null };
const wallDust: BurstEffect = { at: 400, kind: "dust", cell: [6, 2], dir: [1, 0] };
const fallDust: BurstEffect = { at: 0, kind: "dust", cell: [3, 4], dir: null };

function inked(c: HTMLCanvasElement): number {
  const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
  let n = 0;
  for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
  return n;
}

/** A layer whose clock the test turns (schedule never runs). */
function layer() {
  const canvas = make(10 * CELL, 8 * CELL);
  const l = new BurstLayer(canvas, () => {});
  l.setPlace(rect);
  return { l, canvas };
}

describe("gore bursts", () => {
  it("A crack: jagged lines on the held fighter's cell, gone in 0.4 s; nothing else moves", () => {
    const p = planBurst(crack, 0);
    expect(p.lines).toHaveLength(6);
    expect(p.specks).toHaveLength(0);
    for (const line of p.lines) for (const [x, y] of line) expect(Math.hypot(x, y)).toBeLessThan(1); // on its cell
    expect(lasts(crack)).toBe(CRACK_MS);
    const { l, canvas } = layer();
    l.start([crack], 1000);
    expect(l.draw(1000 + crack.at + 50)).toBe(true);
    expect(inked(canvas)).toBeGreaterThan(0);
    expect(l.draw(1000 + crack.at + CRACK_MS + 1)).toBe(false);
    expect(inked(canvas)).toBe(0);
  });

  it("Dust at a wall spreads away from it, with stone chips, and is gone within 1.2 s", () => {
    const p = planBurst(wallDust, 0);
    expect(p.specks.some((s) => s.chip)).toBe(true);
    const dust = p.specks.filter((s) => !s.chip);
    expect(dust.filter((s) => s.vx < 0).length).toBeGreaterThan(dust.length * 0.7); // toward -dir, off the wall
    expect(Math.max(...p.specks.map((s) => s.life))).toBeLessThanOrEqual(DUST_MS);
    const fall = planBurst(fallDust, 0);
    expect(fall.specks.some((s) => s.chip)).toBe(false); // a landing's: no chips
    for (const s of fall.specks) {
      const [x, y] = speckAt(s, DUST_MS);
      expect(Math.hypot(x - 3.5, y - 4.7)).toBeLessThan(1); // it stays on a cell or two
    }
  });

  it("Each starts at its `at`, the same every time; other effects are left to the flames", () => {
    expect(planBurst(wallDust, 0)).toEqual(planBurst(wallDust, 0));
    const { l, canvas } = layer();
    l.start([{ at: 0, kind: "fire", cell: [1, 1], dir: null } as BurstEffect], 0);
    expect(l.active(0)).toHaveLength(0);
    l.start([wallDust], 1000);
    l.draw(1000 + wallDust.at - 10);
    expect(inked(canvas)).toBe(0); // not yet
    l.draw(1000 + wallDust.at + 100);
    expect(inked(canvas)).toBeGreaterThan(0);
  });

  it("A key cutting the motion short drops them", () => {
    const { l, canvas } = layer();
    l.start([crack, wallDust], 0);
    l.draw(crack.at + 10);
    expect(inked(canvas)).toBeGreaterThan(0);
    l.drop();
    expect(l.active(crack.at + 20)).toHaveLength(0);
    expect(inked(canvas)).toBe(0);
  });
});
