// The liquids (liquid-surfaces): the loop's characters, their inks from each cell's own colours, the shore, the clock.
import { createCanvas } from "@napi-rs/canvas";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { ACROSS, DOWN } from "../src/icons";
import { MapCanvas } from "../src/grid";
import {
  LAVA,
  LIQUID_FRAMES,
  LOOP_CELLS,
  LiquidClock,
  LiquidLayer,
  WATER,
  buildLoop,
  frameAt,
  liquidInk,
  type LiquidBatch,
  type Loop,
  type LoopChar,
  type LoopSource,
} from "../src/liquid";
import type { CellRect } from "../src/ground";
import type { Cell } from "../src/protocol";
import liquidSource from "../src/liquid.ts?raw";
import mapSource from "../src/kit/Map.svelte?raw";

const BG = "#10263a";
const FG = "#5ab0e0";
const CELL = 32;
const rect: CellRect = (c, r) => [c * CELL, r * CELL, (c + 1) * CELL, (r + 1) * CELL];
const water = (bg = BG, fg = FG): Cell => ["≈≈", fg, bg, WATER];
const floor: Cell = ["· ", "#46505a", "#2a2a2a", 16];

let waterLoop: Loop;
let lavaLoop: Loop;
beforeAll(() => {
  waterLoop = buildLoop("water");
  lavaLoop = buildLoop("lava");
});
const fromMade: LoopSource = (kind, done) => done(kind === "water" ? waterLoop : lavaLoop);

/** A layer over `rows`, the cells of `wet` water though not flagged, its loops at once. */
function layerOver(rows: Cell[][], wet: string[] = []): LiquidLayer {
  const layer = new LiquidLayer(fromMade);
  layer.prepare({ rows }, new Set(wet), "size");
  layer.prepare({ rows }, new Set(wet), "size"); // the loops arrived while the first looked
  return layer;
}

const charKey = (m: LoopChar) => `${m.quads ?? ""}|${m.dots ?? ""}|${m.level}`;
function changed(a: LoopChar[], b: LoopChar[]): number {
  const [x, y] = [new Map(a.map((m) => [`${m.col},${m.row}`, charKey(m)])), new Map(b.map((m) => [`${m.col},${m.row}`, charKey(m)]))];
  let [same, all] = [0, new Set([...x.keys(), ...y.keys()]).size];
  for (const [k, v] of x) if (y.get(k) === v) same++;
  return (all - same) / all;
}

const channels = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const mixed = (a: string, b: string, k: number) => channels(a).map((v, i) => v + (channels(b)[i] - v) * k);
const inks = (bs: LiquidBatch[]) => bs.map((b) => b.ink);
const SLACK = 6; // an ink is quantized (24 levels a channel: at most this far off)

describe("the loop", () => {
  it("It ripples: a second later the characters differ, and nothing goes to the server", () => {
    const layer = layerOver([[water(), water()]]);
    const sig = (f: number) => layer.batches(f).map((b) => b.chars.map(({ c, x }) => `${x}:${c.col},${c.row},${charKey(c)}`).join(";")).join("|");
    expect(layer.batches(0).length).toBeGreaterThan(0);
    expect(sig(frameAt(1000))).not.toBe(sig(frameAt(0)));
    expect(frameAt(1000) - frameAt(0)).toBe(8); // 8 steps a second
    for (const source of [liquidSource, mapSource.slice(mapSource.indexOf("liquidClock"), mapSource.indexOf("liquidClock") + 1)])
      expect(source).not.toContain("send("); // the loop never messages the server
    expect(liquidSource).not.toMatch(/from "\.\/net"/);
    expect(liquidSource).not.toContain("matchMedia");
  });

  it("A seamless loop: the 24th frame leads into the 1st with no jump", () => {
    for (const loop of [waterLoop, lavaLoop]) {
      const shares = loop.frames.map((f, i) => changed(f, loop.frames[(i + 1) % LIQUID_FRAMES]));
      const last = shares[LIQUID_FRAMES - 1];
      const most = Math.max(...shares.slice(0, -1));
      expect(loop.frames).toHaveLength(LIQUID_FRAMES);
      expect(last).toBeLessThanOrEqual(2 * most);
    }
  });

  it("Tiles without a seam: the characters across a square's edge change no more than across one inside it", () => {
    const edgeDiff = (loop: Loop, left: number) => {
      // the mean change in a character's coverage across the edge after column `left` of a line of cells (the square repeating)
      const cols = LOOP_CELLS * ACROSS;
      const rows = LOOP_CELLS * DOWN;
      let [sum, n] = [0, 0];
      for (const frame of loop.frames) {
        const level = new Float64Array(cols * rows);
        for (const m of frame) level[m.row * cols + m.col] = m.level;
        for (let r = 0; r < rows; r++) {
          sum += Math.abs(level[r * cols + left] - level[r * cols + ((left + 1) % cols)]);
          n++;
        }
      }
      return sum / n;
    };
    for (const loop of [waterLoop, lavaLoop]) {
      const seam = edgeDiff(loop, LOOP_CELLS * ACROSS - 1); // the last column against the first: the square's edge
      const inside = [...Array(LOOP_CELLS - 1).keys()].map((i) => edgeDiff(loop, (i + 1) * ACROSS - 1));
      expect(seam).toBeLessThanOrEqual(Math.max(...inside));
    }
  });

  it("Bubbles: the lava's square has some, a chance of one a cell, gone between two swells", () => {
    const cellsWithBubble = new Set<string>();
    for (const frame of lavaLoop.frames) for (const m of frame) if (m.alt) cellsWithBubble.add(`${Math.floor(m.col / ACROSS)},${Math.floor(m.row / DOWN)}`);
    const n = LOOP_CELLS * LOOP_CELLS;
    expect(cellsWithBubble.size).toBeGreaterThan(0);
    expect(cellsWithBubble.size).toBeLessThan(n * 0.7); // not every cell: "less frequent"
    for (const cell of cellsWithBubble) {
      const shown = lavaLoop.frames.filter((f) => f.some((m) => m.alt && `${Math.floor(m.col / ACROSS)},${Math.floor(m.row / DOWN)}` === cell));
      expect(shown.length).toBeLessThan(LIQUID_FRAMES); // it swells and pops: there a part of the loop only
    }
  });
});

describe("the paint", () => {
  it("Its own colours: a ripple's ink is between the background 0.2 toward the foreground and white, no foam at sea", () => {
    const wet = ["0,-1", "1,0", "0,1", "-1,0", "1,-1", "1,1", "-1,1", "-1,-1"];
    const layer = layerOver([[water()]], wet); // every neighbour is water
    const foam = liquidInk("water", { tone: 1, alt: true }, FG, BG);
    const least = mixed(BG, FG, 0.2);
    for (let f = 0; f < LIQUID_FRAMES; f += 5)
      for (const ink of inks(layer.batches(f))) {
        expect(ink).not.toBe(foam);
        channels(ink).forEach((v, i) => {
          expect(v).toBeGreaterThanOrEqual(least[i] - SLACK);
          expect(v).toBeLessThanOrEqual(255);
        });
      }
  });

  it("A lit pond: the lit cell's ripples are inked from its own lighter background", () => {
    const layer = layerOver([[water("#10263a"), water("#406a8a")]], ["0,-1", "1,-1", "2,-1", "2,0", "0,1", "1,1", "2,1", "-1,0", "-1,-1", "-1,1"]);
    const inkOf = (cell: number) => {
      for (let f = 0; f < LIQUID_FRAMES; f++) {
        for (const b of layer.batches(f)) if (b.chars.some(({ x }) => x === cell)) return channels(b.ink).reduce((a, v) => a + v, 0);
      }
      throw new Error("no characters");
    };
    expect(inkOf(1)).toBeGreaterThan(inkOf(0));
  });

  it("Foam on the bank: floor to the north and water elsewhere: foam along the north edge only", () => {
    const wet = ["1,1", "-1,1", "0,2", "-1,2", "1,2", "1,0", "-1,0"]; // every neighbour but the row above
    const rows: Cell[][] = [[floor], [water()]];
    const layer = layerOver(rows, wet);
    const foam = liquidInk("water", { tone: 1, alt: true }, FG, BG);
    let lines = new Set<number>();
    for (let f = 0; f < LIQUID_FRAMES; f++) for (const b of layer.batches(f)) if (b.ink === foam) for (const { c } of b.chars) lines.add(c.row);
    expect(lines.size).toBeGreaterThan(0);
    expect([...lines].every((r) => r === 0)).toBe(true); // the top line of the cell
    const none = layerOver([[water()]], ["0,-1", "1,0", "0,1", "-1,0", "1,-1", "1,1", "-1,1", "-1,-1"]);
    for (let f = 0; f < LIQUID_FRAMES; f++) expect(none.batches(f).some((b) => b.ink === foam)).toBe(false);
  });

  it("Only the liquid: no character is drawn on a cell without the flag", () => {
    const layer = layerOver([[water(), floor, water()]]);
    for (let f = 0; f < LIQUID_FRAMES; f++) for (const b of layer.batches(f)) for (const { x } of b.chars) expect(x).not.toBe(1);
  });

  it("Lava's inks: the crust is the foreground, its cracks toward the background, a bubble the background toward white", () => {
    const [fg, bg] = ["#2a0c05", "#d0400c"];
    channels(liquidInk("lava", { tone: 0, alt: false }, fg, bg)).forEach((v, i) => expect(Math.abs(v - channels(fg)[i])).toBeLessThanOrEqual(SLACK));
    const near = channels(liquidInk("lava", { tone: 1, alt: false }, fg, bg));
    const crust = channels(fg);
    expect(near[0]).toBeGreaterThan(crust[0]);
    expect(channels(liquidInk("lava", { tone: 1, alt: true }, fg, bg))[0]).toBeGreaterThan(near[0]);
  });

  it("A flagged cell paints on a real canvas, and LAVA cells draw lava's loop", () => {
    const c = createCanvas(4 * CELL, CELL);
    const g = c.getContext("2d") as unknown as CanvasRenderingContext2D;
    const layer = layerOver([[water(), ["≈≈", "#2a0c05", "#d0400c", LAVA], floor]]);
    layer.paint(g, rect, 3);
    const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
    const inCell = (i: number) => {
      let n = 0;
      for (let y = 0; y < CELL; y++) for (let x = i * CELL; x < (i + 1) * CELL; x++) if (d[(y * c.width + x) * 4 + 3]) n++;
      return n;
    };
    expect(inCell(0)).toBeGreaterThan(0);
    expect(inCell(1)).toBeGreaterThan(0);
    expect(inCell(2)).toBe(0);
  });
});

describe("the clock", () => {
  it("Paused while hidden: no step for two seconds hidden, and it goes on when shown", () => {
    let hidden = true;
    const queue: ((now: number) => void)[] = [];
    let steps = 0;
    const clock = new LiquidClock(
      () => steps++,
      (fn) => queue.push(fn),
      () => hidden,
    );
    clock.start();
    const run = (from: number, to: number) => {
      for (let t = from; t < to; t += 16) queue.shift()!(t);
    };
    run(0, 2000);
    expect(steps).toBe(0);
    hidden = false;
    run(2000, 3000);
    expect(steps).toBeGreaterThanOrEqual(7);
    clock.stop();
    const n = queue.length;
    queue.shift()?.(3100);
    expect(queue.length).toBeLessThanOrEqual(n - 1); // stopped: it asks for no more frames
  });

  it("A step when the frame changes only, every 125 ms", () => {
    const seen: number[] = [];
    const queue: ((now: number) => void)[] = [];
    const clock = new LiquidClock(
      (f) => seen.push(f),
      (fn) => queue.push(fn),
      () => false,
    );
    clock.start();
    for (let t = 0; t < 1000; t += 16) queue.shift()!(t);
    expect(seen).toEqual([0, 1, 2, 3, 4, 5, 6, 7]);
    clock.stop();
  });
});

describe("before the loop arrives", () => {
  const real = (globalThis as { document?: unknown }).document;
  afterEach(() => {
    (globalThis as { document?: unknown }).document = real;
  });

  it("Before the loop arrives: a WATER cell shows its glyph, and its characters once the loop has come", () => {
    const log: string[] = [];
    const ctx = { fillStyle: "", globalAlpha: 1, globalCompositeOperation: "source-over", fillRect: () => log.push("fill"), drawImage: (img: { tag?: string }) => log.push(img.tag ?? "glyph"), scale() {}, fillText() {}, font: "", textBaseline: "" };
    (globalThis as { document?: unknown }).document = { createElement: () => ({ getContext: () => ctx, width: 0, height: 0 }) };
    const mc = new MapCanvas({ getContext: () => ctx, style: {}, width: 0, height: 0 } as unknown as HTMLCanvasElement);
    mc.setup({ cw: 10, lh: 20, ascent: 15, dpr: 1, font: "Fira Code", fontSize: 16 }, 8, 4, [0, 0], "#000000");
    let give: (loop: Loop) => void = () => {};
    const later: LoopSource = (_kind, done) => {
      give = done;
    };
    const layer = new LiquidLayer(later);
    const rows = [[water()]];
    expect(layer.prepare({ rows }, new Set(), "size")).toBe(true);
    expect(layer.has("water")).toBe(false);
    const image = { tag: "liquid" } as unknown as CanvasImageSource;
    mc.ground = { under: { tag: "marks" } as unknown as CanvasImageSource, over: null, liquid: { image, ready: layer.ready } };
    log.length = 0;
    mc.drawCell(0, 0, water());
    expect(log).toEqual(["fill", "marks", "glyph"]); // its `≈≈`, as without the flag
    give(waterLoop);
    expect(layer.has("water")).toBe(true);
    layer.prepare({ rows }, new Set(), "size");
    mc.ground = { under: { tag: "marks" } as unknown as CanvasImageSource, over: null, liquid: { image, ready: layer.ready } };
    log.length = 0;
    mc.drawCell(0, 0, water());
    expect(log).toEqual(["fill", "liquid", "marks"]); // the loop in the glyph's place, under the marks
  });
});
