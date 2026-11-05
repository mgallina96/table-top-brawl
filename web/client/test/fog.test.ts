// The fog as a drifting layer (web-ground-layers): drawn on a real canvas (@napi-rs/canvas, Skia) and read back.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { FogLayer, type FogArea } from "../src/fog";
import type { MakeCanvas } from "../src/ground";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const CELL = 20;
const area: FogArea = { w: CELL, h: CELL, ox: 0, oy: 0, cols: 12, rows: 8 };
const FOG = { density: 0.5, color: "#b8c2ca" };

function layer(): { fog: FogLayer; canvas: HTMLCanvasElement; ticks: number[] } {
  const canvas = make(area.cols * CELL, area.rows * CELL);
  const ticks: number[] = [];
  const fog = new FogLayer(canvas, make, () => ticks.push(1), () => false); // the clock driven by hand
  return { fog, canvas, ticks };
}

const pixels = (c: HTMLCanvasElement) => Array.from(c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data);
const alphaAt = (c: HTMLCanvasElement, col: number, row: number) =>
  c.getContext("2d")!.getImageData((col + 0.5) * CELL, (row + 0.5) * CELL, 1, 1).data[3];

describe("fog drawn as a drifting layer", () => {
  it("drifts on its own clock: a second later the canvas differs", () => {
    const { fog, canvas, ticks } = layer();
    fog.set(FOG, [], area);
    expect(ticks.length).toBe(1); // the display frames' clock asked for
    fog.draw(0);
    const first = pixels(canvas);
    fog.draw(1000);
    expect(pixels(canvas)).not.toEqual(first);
  });

  it("is thinner round a living fighter", () => {
    const { fog, canvas } = layer();
    fog.set(FOG, [], area);
    fog.draw(0);
    const thick = alphaAt(canvas, 5, 4);
    fog.set(FOG, [[5, 4]], area);
    fog.draw(0);
    expect(alphaAt(canvas, 5, 4)).toBeLessThan(thick);
  });

  it("Fog cleared: a null fog empties the canvas", () => {
    const { fog, canvas } = layer();
    fog.set(FOG, [], area);
    fog.draw(0);
    expect(pixels(canvas).some((v) => v > 0)).toBe(true);
    fog.set(null, [], area);
    expect(pixels(canvas).every((v) => v === 0)).toBe(true);
  });
});
