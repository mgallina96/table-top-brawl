// What the 3D scene draws again when its node changes (web-map-3d): the cells that changed, the cards whose looks
// changed, and no shader thrown away before the ones made in its place are drawn. The renderer is a stub and the
// display frames are the tests'; the picture on a GPU is what the `web` Playwright tests check (tests/test_web_map_3d.py).
import { createCanvas, Path2D as SkiaPath2D } from "@napi-rs/canvas";
import * as THREE from "three";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ACTOR, MapCanvas, WATER, type Metrics } from "../src/grid";
import { YOUNG_FRAME_MS, type GroundMark } from "../src/ground";
import type { LivingEntry } from "../src/lying";
import { Scene3D, type SceneData } from "../src/map3d/scene";
import type { Cell, CellPatch } from "../src/protocol";

const COLS = 12;
const ROWS = 8;
const FLOOR: Cell = [". ", "#556655", "#101810", 0];
const METRICS: Metrics = { cw: 8, lh: 16, ascent: 12, dpr: 1, font: "monospace", fontSize: 13 };

const canvas = (w = 1, h = 1): HTMLCanvasElement =>
  Object.assign(createCanvas(w, h), { style: {}, dataset: {}, addEventListener: () => {}, removeEventListener: () => {} }) as unknown as HTMLCanvasElement;
const rows = (): Cell[][] => Array.from({ length: ROWS }, () => Array.from({ length: COLS }, (): Cell => [...FLOOR]));
const fighter = (x: number, y: number, key: string): LivingEntry => [x, y, key, undefined, undefined, "#7fb2ff", key.toUpperCase()];

function node(over: Partial<SceneData> = {}): SceneData {
  return {
    cells: rows(), floor: rows(), solids: { at: [0, 0], shapes: [], cells: Array.from({ length: ROWS }, () => Array(COLS).fill(0)) },
    living: [fighter(2, 2, "a"), fighter(8, 5, "b")], calls: [], upright: [], lying: [], figures: [], icons: {}, portraits: {}, portraitOf: {}, light: null, fog: null,
    ground: [], markStyle: { opacity: 1, blood: "#8a1f1f", scorch: "#111111" }, freshFrom: 0, round: 1, raised: [], liquid: null, wet: null, spills: null,
    paths: [], pathColours: undefined, flames: [], cold: [], gore: false, overkill: false, sideOverlay: false, bg: "#000000", ...over,
  };
}

let scene: Scene3D;
let frame: ((now: number) => void) | null = null;
let now = 0;
let render: ReturnType<typeof vi.fn>;
let drawAll: ReturnType<typeof vi.spyOn>;
let drawCells: ReturnType<typeof vi.spyOn>;

/** The next display frame, `ms` later. */
function tick(ms = 16): void {
  now += ms;
  const fn = frame;
  frame = null;
  fn?.(now);
}
/** The cells drawn since the last look, as "x,y". */
function drawn(): Set<string> {
  const calls = drawCells.mock.calls as unknown as [unknown, CellPatch[]][];
  const out = new Set(calls.flatMap(([, cells]) => cells.map(([x, y]) => `${x},${y}`)));
  drawCells.mockClear();
  return out;
}

beforeEach(() => {
  now = 1000;
  vi.stubGlobal("document", { createElement: () => canvas() });
  vi.stubGlobal("Path2D", SkiaPath2D);
  vi.stubGlobal("requestAnimationFrame", (fn: (now: number) => void) => ((frame = fn), 1));
  vi.stubGlobal("cancelAnimationFrame", () => {});
  vi.spyOn(performance, "now").mockImplementation(() => now);
  render = vi.fn();
  const renderer = { capabilities: { getMaxAnisotropy: () => 1 }, info: { render: { calls: 0 } }, setPixelRatio() {}, setSize() {}, dispose() {}, render };
  scene = new Scene3D(canvas(600, 400), renderer as unknown as THREE.WebGLRenderer, METRICS);
  scene.resize(600, 400, 1);
  scene.see({ cam: [0, 0, COLS, ROWS], flat: [0, 0, COLS, ROWS], zoom: 1 });
  drawAll = vi.spyOn(MapCanvas.prototype, "drawAll");
  drawCells = vi.spyOn(MapCanvas.prototype, "drawCells");
});
afterEach(() => {
  scene.dispose();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

/** The scene showing `d`, drawn whole once. */
function shown(d: SceneData): SceneData {
  scene.set(d);
  tick();
  expect(drawAll).toHaveBeenCalledTimes(1);
  drawAll.mockClear();
  drawCells.mockClear();
  return d;
}

it("A new node with one floor cell changed: that cell alone drawn, the canvas kept", () => {
  const d = shown(node());
  const floor = rows();
  floor[3][4] = ["# ", "#ffffff", "#000000", 0];
  scene.set({ ...d, cells: rows(), floor });
  tick();
  expect(drawAll).not.toHaveBeenCalled();
  expect(drawn()).toEqual(new Set(["4,3"]));
});

it("A map of another size: drawn whole", () => {
  const d = shown(node());
  const wide = rows().map((r) => [...r, [...FLOOR] as Cell]);
  scene.set({ ...d, cells: wide, floor: wide });
  tick();
  expect(drawAll).toHaveBeenCalledTimes(1);
});

const mark = (x: number, y: number, seed: number): GroundMark => [x, y, "pool", seed, 0, 0, -1, -1, 1];

it("A fresh mark: its steps draw the cells round it, never the whole floor", () => {
  const d = shown(node({ ground: [mark(9, 6, 3)] }));
  tick(20_000); // the first mark settled
  drawn();
  scene.set({ ...d, ground: [...d.ground, mark(2, 2, 7)], freshFrom: 1 });
  tick();
  drawn();
  tick(YOUNG_FRAME_MS + 1);
  const cells = drawn();
  expect(drawAll).not.toHaveBeenCalled();
  expect(cells.has("2,2")).toBe(true);
  expect(cells.size).toBeLessThan((COLS * ROWS) / 2);
});

it("The cursor moved just after a mark settled: the mark's cells are still drawn as they rest", () => {
  const d = shown(node({ ground: [mark(9, 6, 3)] }));
  scene.set({ ...d, ground: [...d.ground, mark(2, 2, 7)], freshFrom: 1 });
  tick();
  tick(YOUNG_FRAME_MS + 1);
  now += 6000;
  scene.set({ ...d, ground: [...d.ground, mark(2, 2, 7), mark(9, 2, 8)], freshFrom: 2 }); // young past the first one
  tick();
  now += 6000; // the first is settled now, the second is not
  scene.dress(null, [[0, 7]]);
  scene.dress(null, [[0, 7]]); // two composes: Ground.changed() has forgotten it
  drawn();
  tick(1);
  expect(drawn().has("2,2")).toBe(true);
});

it("A turn's new actor: their card and the last actor's built again, the others kept", () => {
  const stand = vi.spyOn(Scene3D.prototype as unknown as { stand: () => unknown }, "stand");
  const d = shown(node({ living: [fighter(2, 2, "a"), fighter(5, 5, "b"), fighter(8, 5, "c")] }));
  expect(stand).toHaveBeenCalledTimes(3);
  stand.mockClear();
  const living = [...d.living];
  living[1] = [5, 5, "b", undefined, undefined, "#ff0000", "B"];
  scene.set({ ...d, living });
  expect(stand).toHaveBeenCalledTimes(1);
  expect((stand.mock.calls[0] as unknown as [{ key: string }])[0].key).toBe("b");
});

it("A card built again: the old material given back after the render that draws the new one", () => {
  const d = shown(node());
  const order: string[] = [];
  render.mockImplementation(() => order.push("render"));
  vi.spyOn(THREE.ShaderMaterial.prototype, "dispose").mockImplementation(() => order.push("dispose"));
  scene.set({ ...d, living: [d.living[0], [8, 5, "b", undefined, undefined, "#ff0000", "B"]] });
  expect(order).toEqual([]);
  tick();
  expect(order[0]).toBe("render");
  expect(order).toContain("dispose");
});

it("The tactical sheet's water: its loop, never its glyph, and on the floor's clock", () => {
  const water = rows();
  for (let y = 0; y < ROWS; y++) for (const x of [5, 6]) water[y][x] = ["≈≈", "#5ab0e0", "#10263a", WATER];
  const cells = Array.from({ length: ROWS }, (_, y) => [[5, y], [6, y]] as [number, number][]).flat();
  shown(node({ cells: water, floor: water, liquid: { water: cells } as SceneData["liquid"] }));
  scene.flatBox = () => [0, 0, COLS * 2 * METRICS.cw, ROWS * METRICS.lh];
  const glyphs = vi.spyOn(MapCanvas.prototype as unknown as { drawLabel: (...a: unknown[]) => void }, "drawLabel");
  const sheet = (scene as unknown as { sheetCanvas: HTMLCanvasElement }).sheetCanvas;
  const look = () => {
    const [x, y] = [5 * 2 * METRICS.cw, 3 * METRICS.lh];
    return [...sheet.getContext("2d")!.getImageData(x, y, 4 * METRICS.cw, METRICS.lh).data].join();
  };
  scene.morphTo("tactical");
  while (!scene.canvas.dataset.sheet) tick();
  expect(glyphs.mock.calls.filter((c) => (c[5] as Cell)?.[0] === "≈≈")).toEqual([]);
  const first = look();
  drawAll.mockClear();
  drawn();
  tick(125); // the loop's next frame, the transition still on
  expect(scene.morphing).toBe(true);
  expect(drawAll).not.toHaveBeenCalled();
  expect(look()).not.toBe(first);
});

it('Scenario "A portrait in the overlay": bordered in the side\'s colour, its picture not filled; the others filled', () => {
  const halves = { width: 2, height: 96, palette: ["#c02020"], rows: Array(96).fill("00") };
  const d = shown(node({ portraits: { halves }, portraitOf: { a: "halves" } }));
  const standing = () => (scene as unknown as { standing: { card: { key: string }; mesh: THREE.Mesh; border: THREE.Mesh | null }[] }).standing;
  const ink = (m: THREE.Mesh) => ((m.material as THREE.ShaderMaterial).uniforms.sideInk.value as THREE.Vector4).toArray();
  expect(standing().map((s) => s.border)).toEqual([null, null]); // the overlay off
  scene.set({ ...d, sideOverlay: true });
  tick();
  const [a, b] = ["a", "b"].map((k) => standing().find((s) => s.card.key === k)!);
  expect(ink(a.mesh)[3]).toBe(0);
  expect(ink(a.border!).map((v) => Math.round(v * 255))).toEqual([0x7f, 0xb2, 0xff, 255]);
  expect(a.border!.parent).toBe(a.mesh);
  expect([ink(b.mesh)[3], b.border]).toEqual([1, null]);
});
