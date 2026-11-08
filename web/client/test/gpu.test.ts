// The GPU path's logic through a fake context (fakegl.ts): which path a layer takes, no read back on a step, the plan's
// instance data, the shader holding mosaic.ts's numbers. The characters themselves are the `web` test's.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FireLayer, FIRE_STEP_MS, instances, plan, type FireEffect } from "../src/fire";
import { Ground, YOUNG_FRAME_MS, type CellRect, type GroundMark, type MakeCanvas } from "../src/ground";
import { Gpu, mosaicSource, resetGpuWarning, setGpuOff } from "../src/gpu";
import { DOT_R } from "../src/icons";
import { CLEAN, DOT, FAINT, SOLID } from "../src/mosaic";
import { fakeGl, glCanvas, type FakeGl } from "./fakegl";

const CELL = 20;
const COLS = 16;
const ROWS = 12;
const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const DISPLAY_FRAME_MS = FIRE_STEP_MS / 2.5; // a display frame, under the canvas path's throttle
const PLACE = { w: CELL, h: CELL, ox: 0, oy: 0 };
const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
const make2d: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const ctxProto = Object.getPrototypeOf(createCanvas(1, 1).getContext("2d")) as CanvasRenderingContext2D;

const FX: FireEffect = {
  at: 0,
  kind: "fire",
  origin: [3, 5],
  cells: [
    [4, 5],
    [5, 5],
    [5, 4],
    [5, 6],
  ],
  aim: [8, 5],
};

let reads: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  reads = vi.spyOn(ctxProto, "getImageData");
});

afterEach(() => {
  vi.restoreAllMocks();
  setGpuOff(false);
  resetGpuWarning();
});

/** A FireLayer on a real 2D canvas with a GL canvas giving `fake`, its display frames driven by the test's draw(). */
function flames(fake: FakeGl | null) {
  const flat = make2d(COLS * CELL, ROWS * CELL);
  const gl = glCanvas(COLS * CELL, ROWS * CELL, fake);
  const f = new FireLayer(flat, make2d, () => {}, gl.canvas);
  f.setPlace(PLACE, rect);
  return { f, flat, gl };
}

function makeGlCanvases(fake: FakeGl | null): MakeCanvas {
  return (w, h) => glCanvas(w, h, fake).canvas;
}

function composer(fake: FakeGl | null) {
  const ground = new Ground();
  ground.useGpu();
  const make = makeGlCanvases(fake);
  const under = make2d(COLS * CELL, ROWS * CELL);
  const over = make2d(COLS * CELL, ROWS * CELL);
  return { ground, make, under, over, compose: (now: number) => ground.compose(under, over, PLACE, [], rect, now, make) };
}

const POOL = (fresh: 0 | 1): GroundMark => [5, 5, "pool", 42, 0, 0, -1, -1, fresh];

describe("the mosaic shader", () => {
  it("The same numbers in the shader: it holds FAINT, SOLID, CLEAN, DOT and DOT_R", () => {
    const src = mosaicSource(0);
    for (const v of [FAINT, SOLID, CLEAN, DOT, DOT_R]) expect(src).toContain(v.toFixed(6));
  });
});

describe("the contexts", () => {
  it("No context before it's needed: a layer that drew nothing has asked for none", () => {
    const { f, gl } = flames(fakeGl());
    expect(f.draw(0)).toBe(false);
    f.drop();
    expect(gl.asked).toBeNull();
    const c = composer(fakeGl());
    c.ground.update([], STYLE, 0);
    c.compose(0);
    expect(c.ground.passes).toBe(0);
  });

  it("Contexts given back: the flames' and the marks' contexts are both released, once each", () => {
    const fakeF = fakeGl();
    const { f } = flames(fakeF);
    f.start([FX], 0);
    f.draw(100);
    const fakeM = fakeGl();
    const c = composer(fakeM);
    c.ground.update([POOL(1)], STYLE, 0); // first list: there from the start
    c.compose(50);
    f.release();
    c.ground.release();
    expect([fakeF.loses, fakeM.loses]).toEqual([1, 1]);
  });

  it("Turned off by hand: with ?gpu=0 no context is made and every effect is on the canvas path", () => {
    setGpuOff(true);
    const fake = fakeGl();
    const { f, gl } = flames(fake);
    f.start([FX], 0);
    f.draw(100);
    expect(gl.asked).toBeNull();
    expect(f.mosaic?.marks.length).toBeGreaterThan(0);
    const c = composer(fake);
    c.ground.update([POOL(1)], STYLE, 0);
    c.compose(50);
    expect(c.ground.passes).toBe(0);
    expect(fake.calls).toEqual([]);
  });

  it("No WebGL2: the flames are drawn on the 2D canvas and FireLayer.mosaic holds their characters", () => {
    const { f, gl } = flames(null);
    f.start([FX], 0);
    f.draw(100);
    expect(gl.asked).not.toBeNull();
    expect(f.mosaic?.marks.length).toBeGreaterThan(0);
  });

  it("A software renderer: a context asked for with failIfMajorPerformanceCaveat can't be made, so the canvas path draws", () => {
    const { f, gl } = flames(null); // getContext's null for a major performance caveat
    f.start([FX], 0);
    f.draw(100);
    expect(gl.asked?.attrs?.failIfMajorPerformanceCaveat).toBe(true);
    expect(f.mosaic?.marks.length).toBeGreaterThan(0);
  });

  it("A shader that won't compile: the canvas path draws, one warning however many effects follow", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const fake = fakeGl();
    fake.fail.shader = true;
    const a = flames(fake);
    a.f.start([FX], 0);
    a.f.draw(100);
    a.f.draw(200);
    const b = flames(fake);
    b.f.start([FX], 0);
    b.f.draw(100);
    expect(a.f.mosaic?.marks.length).toBeGreaterThan(0);
    expect(b.f.mosaic?.marks.length).toBeGreaterThan(0);
    expect(warn).toHaveBeenCalledTimes(1);
  });

  it("A Gpu answers no once given back", () => {
    const fake = fakeGl();
    const gpu = new Gpu(glCanvas(4, 4, fake).canvas);
    expect(gpu.can()).toBe(true);
    gpu.release();
    expect(gpu.can()).toBe(false);
  });
});

describe("the flames on the GPU", () => {
  it("Flames with no read back: ten display frames, ten frames drawn, no getImageData", () => {
    const fake = fakeGl();
    const { f, gl } = flames(fake);
    f.start([FX], 0);
    for (let i = 1; i <= 10; i++) f.draw(100 + i * DISPLAY_FRAME_MS);
    expect(fake.count("drawArraysInstanced")).toBe(10);
    expect(reads).not.toHaveBeenCalled();
    expect(f.mosaic).toBeNull(); // no JavaScript picking
    expect(gl.canvas.style.display).toBe("");
  });

  it("The plan's instance data: five quads a cell, from the shared plan, on a clock counted from the load", () => {
    const burning = plan(FX, 5000);
    const data = instances([burning], 5000);
    expect(data.length).toBe(13 * 5 * FX.cells.length);
    expect(data[2]).toBeCloseTo(burning.cells[0].d * burning.step, 4); // a delay, not an absolute time
  });

  it("The context lost mid-burn: the next frame is on the 2D canvas at 200 ms and later, the GL canvas hidden, no error", () => {
    const fake = fakeGl();
    const { f, flat, gl } = flames(fake);
    f.start([FX], 0);
    f.draw(100);
    expect(f.mosaic).toBeNull();
    gl.fire("webglcontextlost");
    expect(() => f.draw(200)).not.toThrow();
    expect(gl.canvas.style.display).toBe("none");
    expect(f.mosaic?.marks.length).toBeGreaterThan(0);
    const inked = flat.getContext("2d")!.getImageData(0, 0, flat.width, flat.height).data;
    expect(inked.some((v, i) => i % 4 === 3 && v > 0)).toBe(true);
    expect(() => f.draw(300)).not.toThrow(); // and later
  });

  it("The context comes back: the next effect is drawn on the GPU path", () => {
    const fake = fakeGl();
    const { f, gl } = flames(fake);
    f.start([FX], 0);
    f.draw(100);
    gl.fire("webglcontextlost");
    f.draw(200);
    f.drop();
    gl.fire("webglcontextrestored");
    const before = fake.count("drawArraysInstanced");
    f.start([FX], 1000);
    f.draw(1100);
    expect(fake.count("drawArraysInstanced")).toBe(before + 1);
    expect(f.mosaic).toBeNull();
  });
});

describe("the marks on the GPU", () => {
  it("A young mark with no read back: raster uploaded, characters copied into the under-image, no getImageData", () => {
    const fake = fakeGl();
    const c = composer(fake);
    c.ground.update([], STYLE, 0);
    c.ground.update([POOL(1)], STYLE, 100);
    const copy = vi.spyOn(c.under.getContext("2d")!, "drawImage");
    c.compose(200);
    expect(fake.count("texSubImage2D")).toBeGreaterThan(0);
    expect(c.ground.passes).toBeGreaterThan(0);
    expect(copy).toHaveBeenCalled();
    expect(reads).not.toHaveBeenCalled();
  });

  it("A settled mark drawn once: a second compose at the same place runs no mosaic pass and blits the cached image", () => {
    const fake = fakeGl();
    const c = composer(fake);
    c.ground.update([POOL(0)], STYLE, 0); // first list: settled
    c.compose(50);
    const after = c.ground.passes;
    expect(after).toBeGreaterThan(0);
    const copy = vi.spyOn(c.under.getContext("2d")!, "drawImage");
    c.compose(50 + YOUNG_FRAME_MS);
    expect(c.ground.passes).toBe(after);
    expect(copy).toHaveBeenCalled();
    expect(reads).not.toHaveBeenCalled();
  });

  it("A treatment with no read back: its source uploaded once, each step a field and a mosaic pass, no getImageData", () => {
    const fake = fakeGl();
    const c = composer(fake);
    c.ground.setLiquid({ water: [[5, 5]] });
    c.ground.update([], STYLE, 0);
    c.ground.update([POOL(1)], STYLE, 100); // the pool's over-image and under-image young too
    expect(c.ground.treatments).toHaveLength(1);
    const uploadsPerStep = () => fake.count("texSubImage2D");
    c.compose(100);
    const first = uploadsPerStep();
    c.compose(100 + YOUNG_FRAME_MS);
    const second = uploadsPerStep();
    c.compose(100 + 2 * YOUNG_FRAME_MS);
    const third = uploadsPerStep();
    expect(second - first).toBe(third - second); // the young rasters' steps, the treatment's source only in the first
    expect(first - (second - first)).toBe(1);
    // three steps, each: the young pool's under and over clusters (a mosaic pass each), the treatment's field and mosaic passes
    expect(fake.count("drawArrays")).toBe(12);
    expect(reads).not.toHaveBeenCalled();
  });
});
