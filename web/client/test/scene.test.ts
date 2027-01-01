// What the 3D scene draws again when its node changes (web-map-3d): the cells that changed, the cards whose looks
// changed, and no shader thrown away before the ones made in its place are drawn. The renderer is a stub and the
// display frames are the tests'; the picture on a GPU is what the `web` Playwright tests check (tests/test_web_map_3d.py).
import { createCanvas, Path2D as SkiaPath2D } from "@napi-rs/canvas";
import * as THREE from "three";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ACTOR, MapCanvas, WATER, type Metrics } from "../src/grid";
import { YOUNG_FRAME_MS, type GroundMark } from "../src/ground";
import type { LivingEntry } from "../src/lying";
import { BODY_Y, Scene3D, type SceneData } from "../src/map3d/scene";
import { inkAt, type Portrait } from "../src/map3d/cards";
import { cause } from "../src/map3d/hand";
import type { FallEntry, LostEntry } from "../src/map3d/ragdoll";
import type { Bent } from "../src/map3d/spine";
import type { TwitchEntry } from "../src/map3d/twitch";
import { FallWait } from "../src/follow";
import type { Cell, CellPatch } from "../src/protocol";
import jointed from "../../../tests/fixtures/data/portraits/jointed.json";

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
    living: [fighter(2, 2, "a"), fighter(8, 5, "b")], calls: [], upright: [], lying: [], covered: [], figures: [], icons: {}, portraits: {}, portraitOf: {}, falls: {}, lost: {}, twitches: {}, light: null, fog: null,
    ground: [], markStyle: { opacity: 1, blood: "#8a1f1f", scorch: "#111111" }, freshFrom: 0, round: 1, raised: [], liquid: null, wet: null, spills: null,
    paths: [], pathColours: undefined, flames: [], cold: [], gore: false, overkill: false, mostCovered: 0.35, spareFace: 0.6, sideOverlay: false, bg: "#000000", ...over,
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

describe("a body in parts (map-3d-ragdoll)", () => {
  type Card = { card: { key: string }; mesh: THREE.Mesh; border: THREE.Mesh | null; picture: HTMLCanvasElement };
  const portraits = { jointed: jointed as unknown as Portrait };
  const HEAD = portraits.jointed.palette[0];
  const STOOD: FallEntry = [1, "heavy", 7, [1, 0], true, [3, 3, 3, 3]];
  const LAY: FallEntry = [1, "normal", 8, [1, 0], false, [3, 3, 3, 3]];
  const a = fighter(5, 4, "a");
  const at = (x: number, y: number) => ({ portraits, portraitOf: { a: "jointed", b: "jointed" }, living: [fighter(x, y, "a"), fighter(9, 6, "b")] });
  const down = (soil?: Record<string, number>): SceneData["lying"] => [[5, 4, "a", 1, soil]];
  const alive = () => node({ ...at(5, 4) });
  const dead = (fall: FallEntry | null, over: Partial<SceneData> = {}) => node({ ...at(5, 4), living: [fighter(9, 6, "b")], lying: down(), falls: fall ? { a: fall } : {}, ...over });
  const card = (key = "a") => (scene as unknown as { standing: Card[] }).standing.find((s) => s.card.key === key)!;
  const falls = () => scene.canvas.dataset.falls;
  const turn = () => Number(scene.canvas.dataset.places!.split(";").find((e) => e.startsWith("a:"))!.split(",")[3]);

  /** The picture's ink: its colours by pixel, and the pixels. */
  function ink(c: HTMLCanvasElement, only?: string): [number, number][] {
    const data = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
    const out: [number, number][] = [];
    for (let i = 0; i < data.length; i += 4) {
      if (!data[i + 3]) continue;
      if (!only || (data[i] << 16) + (data[i + 1] << 8) + data[i + 2] === parseInt(only.slice(1), 16)) out.push([(i / 4) % c.width, Math.floor(i / 4 / c.width)]);
    }
    return out;
  }
  /** A pixel of a card's picture in the scene. */
  function placed(s: Card, [x, y]: [number, number]): THREE.Vector3 {
    s.mesh.geometry.computeBoundingBox();
    const { min, max } = s.mesh.geometry.boundingBox!;
    scene["scene"].updateMatrixWorld();
    return s.mesh.localToWorld(new THREE.Vector3(min.x + ((x + 0.5) / s.picture.width) * (max.x - min.x), max.y - ((y + 0.5) / s.picture.height) * (max.y - min.y), 0));
  }
  /** The middle of a card's ink (of that colour) in the scene. */
  function middle(s: Card, only?: string): THREE.Vector3 {
    const all = ink(s.picture, only);
    return placed(s, all.reduce((m, p) => [m[0] + p[0] / all.length, m[1] + p[1] / all.length], [0, 0]));
  }
  /** The shape of the card's ink, as a number. */
  function look(): number {
    const c = card().picture;
    const data = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
    let h = 7;
    for (let i = 3; i < data.length; i += 4) if (data[i]) h = (h * 31 + i) | 0;
    return h;
  }

  /** Ticks until the body is at rest: its picture at each. */
  function followed(): number[] {
    const seen: number[] = [];
    for (let i = 0; i < 200 && falls() !== "a,rest"; i++) {
      tick(32);
      seen.push(look());
    }
    return seen;
  }

  it('Scenario "A death seen": the picture changes as the card tips, then stays, flat, where the fall left it', () => {
    shown(alive());
    scene.set(dead(STOOD));
    expect([falls(), turn()]).toEqual(["a,running", 0]);
    const foot = () => [card().mesh.position.x, card().mesh.position.z];
    const start = foot();
    tick(16);
    tick(284);
    expect([turn() > 0, turn() < 1]).toEqual([true, true]);
    expect(new Set(followed()).size).toBeGreaterThan(10);
    expect(turn()).toBe(1);
    const m = middle(card());
    expect(m.y).toBeCloseTo(BODY_Y, 5); // flat on the floor
    expect(m.x - 5.5).toBeGreaterThan(0.6); // about a cell away, along the blow
    expect(m.x - 5.5).toBeLessThan(1.4);
    expect(Math.abs(m.z - 4.5)).toBeLessThan(0.5);
    expect(foot()).toEqual(start); // "Never back": the foot is where they stood
    tick(); // the last pose's own render
    const [rest, renders] = [look(), scene.renders];
    for (let i = 0; i < 5; i++) tick();
    expect([look(), scene.renders]).toEqual([rest, renders]); // nothing more is drawn
  });

  it('Scenario "Never back": the foot never moves against the blow, and a blow from above or below carries it along', () => {
    for (const push of [[1, 0], [0, 1], [0, -1]] as [number, number][]) {
      scene.set(alive());
      tick(400);
      scene.set(dead([1, "heavy", 7, push, true, [3, 3, 3, 3]]));
      let [x, z] = [card().mesh.position.x, card().mesh.position.z];
      const from = z;
      for (let i = 0; i < 200 && falls() !== "a,rest"; i++) {
        tick(32);
        const { x: nx, z: nz } = card().mesh.position;
        expect(nx).toBeGreaterThanOrEqual(x);
        expect((nz - z) * push[1]).toBeGreaterThanOrEqual(0);
        [x, z] = [nx, nz];
      }
      expect(falls()).toBe("a,rest");
      if (push[1]) expect((z - from) * push[1]).toBeGreaterThan(0.3);
      else expect(z).toBe(from);
    }
  });

  it("A body stops at the solid cells its entry tells of", () => {
    shown(alive());
    scene.set(dead([1, "heavy", 7, [1, 0], true, [3, 3, 0, 3]]));
    followed();
    const s = card();
    const far = ink(s.picture).map((p) => placed(s, p).x).filter((x) => x > 6.12); // a hand's or a head's half past it
    expect(far.length).toBe(0);
  });

  it('Scenario "Killed while down": flat throughout, from where and how their card lay, then limp', () => {
    shown(node({ ...at(5, 4), lying: down() }));
    tick();
    const [was, head] = [middle(card()), middle(card(), HEAD)];
    expect([falls(), turn()]).toEqual(["", 1]);
    scene.set(dead(LAY));
    expect([falls(), turn()]).toEqual(["a,running", 1]);
    expect(middle(card()).distanceTo(was)).toBeLessThan(0.08);
    expect(middle(card(), HEAD).distanceTo(head)).toBeLessThan(0.12);
    const turns: number[] = [];
    const seen = new Set<number>();
    for (let i = 0; i < 200 && falls() !== "a,rest"; i++) {
      tick(32);
      turns.push(turn());
      seen.add(look());
      expect(middle(card()).y).toBeCloseTo(BODY_Y, 5);
    }
    expect(new Set(turns)).toEqual(new Set([1]));
    expect(seen.size).toBeGreaterThan(10);
    expect(middle(card()).x).toBeGreaterThan(was.x); // shoved along the push
  });

  describe("a fall between levels", () => {
    const DROPPED: FallEntry = [1, "normal", 7, [1, 0], true, [3, 3, 3, 3], null, [0, 0, 1]];
    const MS = 150; // the landing's frame
    const level = (z: number, over: Partial<SceneData>) => ({ id: `map@${z}`, z, data: node({ portraits, portraitOf: { a: "jointed", b: "jointed" }, living: [], ...over }) });
    const ends = (fall: FallEntry | null): Partial<SceneData> => ({ lying: down(), living: [], falls: fall ? { a: fall } : {} });
    const height = () => (scene as unknown as { standing: { card: { key: string }; body: THREE.Group }[] }).standing.find((s) => s.card.key === "a")!.body.position;
    let shownAt = 1;
    let start = 0;
    const set = (ground: Partial<SceneData>, above: Partial<SceneData>) => scene.setLevels({ levels: [level(0, ground), level(1, above)], shown: shownAt });

    /** "a" stands over the edge on level 1 and the turn's motion starts: one frame with them below, then `walk` ms of another's. */
    function go(fall: FallEntry | null, living: LivingEntry[] = [fighter(9, 6, "b")], walk = 0): void {
      set({}, { living: [a, ...living] });
      tick();
      start = now;
      scene.motionTime = (at) => (at - start < MS + walk ? at - start : null);
      const ops = [{ op: "set" as const, s: 0, id: "map@0", f: { living: [a] } }, { op: "set" as const, s: 0, id: "map@1", f: { living } }];
      const frames = [{ ms: MS, cells: [], ops }, ...(walk ? [{ ms: walk, cells: [], ops: [] }] : [])];
      const { lying, falls } = ends(fall);
      scene.play(frames, [{ op: "set", s: 0, id: "map@0", f: { living: [], lying, falls } }]);
      set({ living: [a] }, { living }); // the first frame is painted
      tick(0);
    }

    for (const shown of [1, 0])
      it(`Scenario "Off the mezzanine", level ${shown} shown: limp from the edge, only ever down, a storey in all`, () => {
        shownAt = shown;
        go(DROPPED);
        expect(falls()).toBe("a,running");
        const top = height().y;
        if (!shown) expect(scene.canvas.dataset.ghosts!.split(";")).toContain("a");
        let [was, pose] = [top, look()];
        let patched = false;
        for (let i = 0; i < 24; i++) {
          tick(16);
          if (!patched && now - start > MS + 20) {
            set(ends(DROPPED), { living: [fighter(9, 6, "b")] }); // the turn's end, a frame late: the same fall goes on
            patched = true;
          }
          expect(falls()).toBe("a,running");
          expect(height().y).toBeLessThan(was);
          expect(look()).not.toBe(pose);
          [was, pose] = [height().y, look()];
        }
        tick(32);
        expect(top - height().y).toBeCloseTo(1.6, 6);
        followed();
        expect([falls(), turn()]).toEqual(["a,rest", 1]);
        expect(scene.canvas.dataset.ghosts!.split(";")).not.toContain("a");
      });

    it('Scenario "The actor walks on": the body falls and lies while the motion goes on', () => {
      shownAt = 1;
      go(DROPPED, [fighter(9, 6, "b")], 4000);
      const top = height().y;
      for (let i = 0; i < 30; i++) tick(16);
      expect(top - height().y).toBeCloseTo(1.6, 6);
      for (let i = 0; i < 80; i++) tick(32);
      expect([scene.motionTime(now) !== null, falls(), turn()]).toEqual([true, "a,rest", 1]);
    });

    it('Scenario "On their feet": the card slides down, never limp', () => {
      shownAt = 1;
      go(null);
      const top = height().y;
      for (let i = 0; i < 12; i++) {
        tick(16);
        expect([falls(), turn()]).toEqual(["", 0]);
      }
      expect(top - height().y).toBeCloseTo(1.6, 6);
    });

    it('Scenario "Opened again after a drop": at rest at once, in the same place and pose', () => {
      shownAt = 0;
      go(DROPPED);
      tick(MS);
      set(ends(DROPPED), { living: [fighter(9, 6, "b")] });
      followed();
      const rest = [falls(), turn(), look(), height().toArray()];
      set({}, { living: [fighter(9, 6, "b")] }); // gone, then there again not seen alive
      tick();
      set(ends(DROPPED), { living: [fighter(9, 6, "b")] });
      tick();
      expect([falls(), turn(), look(), height().toArray()]).toEqual(rest);
      expect(falls()).toBe("a,rest");
    });

    it("With no motion the body falls as the turn's end comes, from the edge's height", () => {
      shownAt = 1;
      set({}, { living: [a] });
      tick();
      set(ends(DROPPED), {});
      tick(0);
      const top = height().y;
      for (let i = 0; i < 30; i++) tick(16);
      expect(top - height().y).toBeCloseTo(1.6, 6);
      expect(falls()).toBe("a,running");
    });

    it("What came off falls too, and no blood is on any floor before the landing", () => {
      shownAt = 1;
      set({}, { living: [a] });
      tick();
      set({ ...ends(DROPPED), lost: { a: ["slashing", 1.5, ["left_lower_arm"]] }, gore: true, overkill: true }, {});
      tick(0);
      const bled = () => (scene as unknown as { storeys: { drawn: { bled: { floor: Uint8Array }[] } | null }[] }).storeys.flatMap((s) => s.drawn?.bled ?? []);
      for (let t = 0; t < 384; t += 32) {
        tick(32);
        expect(bled()).toEqual([]);
      }
      followed();
      expect(bled().some((b) => b.floor.some((v) => v))).toBe(true);
    });
  });

  it('Scenario "Opened again": at rest at once, in the same pose', () => {
    shown(alive());
    scene.set(dead(STOOD));
    followed();
    const rest = look();
    const other = new Scene3D(canvas(600, 400), scene.renderer, METRICS);
    [scene, other].forEach((s) => s.resize(600, 400, 1));
    const first = scene;
    scene = other;
    other.see({ cam: [0, 0, COLS, ROWS], flat: [0, 0, COLS, ROWS], zoom: 1 });
    other.set(dead(STOOD));
    expect([falls(), turn(), look()]).toEqual(["a,rest", 1, rest]);
    first.dispose();
  });

  it("A frame that comes late draws the pose of its own time", () => {
    shown(alive());
    scene.set(dead(STOOD));
    tick(5000);
    const late = [falls(), look()];
    scene.set(alive());
    tick(400);
    scene.set(dead(STOOD)); // undone, then the same death: from its start again
    expect([falls(), turn()]).toEqual(["a,running", 0]);
    followed();
    expect([falls(), look()]).toEqual(late);
  });

  it('Scenario "No parts": the card tips over whole, or stays as it lies', () => {
    const { parts: _, ...whole } = portraits.jointed;
    const plain = { portraits: { jointed: whole } };
    for (const lying of [[], down()]) {
      scene.set({ ...alive(), ...plain, lying });
      tick(400);
      tick(400);
      const was = look();
      scene.set(dead(STOOD, plain));
      expect([falls(), turn(), look()]).toEqual(["", lying.length, was]);
      tick(400);
      expect([turn(), look()]).toEqual([1, was]);
    }
  });

  it('Scenarios "A death with no ragdoll" and "Lying down with care": one not in `falls` turns down whole; one alive gets up again', () => {
    shown(alive());
    const was = look();
    scene.set(dead(null, { lying: [[5, 4, "a", -1]] }));
    tick(400);
    expect([falls(), turn(), look()]).toEqual(["", -1, was]);
    scene.set({ ...alive(), lying: down() });
    tick(400);
    expect([falls(), turn(), look()]).toEqual(["", 1, was]);
    scene.set({ ...alive(), living: [a, fighter(9, 6, "b")] });
    tick(400);
    expect([falls(), turn(), look()]).toEqual(["", 0, was]);
  });

  const downed = (fall: FallEntry | null) => node({ ...at(5, 4), lying: down(), falls: fall ? { a: fall } : {} });

  it('Scenario "A knockdown": one downed alive collapses as the dead do, keeps their cell, and stands up on it again', () => {
    shown(alive());
    const [was, stood] = [look(), middle(card())];
    scene.set(downed(STOOD));
    expect([falls(), turn()]).toEqual(["a,running", 0]);
    expect(new Set(followed()).size).toBeGreaterThan(10);
    const m = middle(card());
    expect([turn(), m.x - 5.5 > 0.6]).toEqual([1, true]);
    const { x, y } = m.clone().project(scene["camera"]);
    const [px, py] = [((x + 1) / 2) * 600, ((1 - y) / 2) * 400];
    expect(scene.pick(px, py)).toEqual({ cell: [5, 4], z: 0 });
    expect(scene.canGrab(px, py)).toBe(false); // no body to drag
    scene.set(alive());
    tick(400);
    tick(400);
    expect([falls(), turn(), look()]).toEqual(["", 0, was]);
    expect(middle(card()).distanceTo(stood)).toBeLessThan(1e-6);
  });

  const colours = () => {
    const c = card().picture;
    return Buffer.from(c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data.buffer).toString("base64");
  };

  it('Scenario "Hit while down": the pose stays, with the new stains', () => {
    shown(alive());
    scene.set(downed(STOOD));
    followed();
    const [pose, at0] = [look(), middle(card())];
    const clean = colours();
    const hurt: SceneData["living"] = [[5, 4, "a", { blood: 3 }, undefined, "#7fb2ff", "A"], fighter(9, 6, "b")];
    scene.set({ ...downed(STOOD), gore: true, living: hurt, lying: down({ blood: 3 }) });
    tick(16);
    expect([falls(), turn(), look()]).toEqual(["a,rest", 1, pose]);
    expect(middle(card()).distanceTo(at0)).toBeLessThan(1e-6);
    expect(scene.canvas.dataset.soil).toContain("a=");
    expect(colours()).not.toBe(clean);
  });

  it('Scenario "Moved while down": out of `falls` they lie whole on their cell', () => {
    shown(node({ ...at(5, 4), lying: down() }));
    tick(400);
    const [was, lay] = [look(), middle(card())];
    scene.set(alive());
    tick(400);
    scene.set(downed(STOOD));
    followed();
    expect(middle(card()).distanceTo(lay)).toBeGreaterThan(0.3);
    scene.set(downed(null));
    tick(16);
    expect([falls(), turn(), look()]).toEqual(["", 1, was]);
    expect(middle(card()).distanceTo(lay)).toBeLessThan(1e-6);
  });

  it('Scenario "Killed as they lay thrown": struck on from the pose and the place they lay in', () => {
    for (const push of [[1, 0], [0, -1], [0, 1]] as [number, number][]) {
      const first: FallEntry = [1, "heavy", 7, push, true, [3, 3, 3, 3]];
      scene.set(alive());
      tick(400);
      scene.set(downed(first));
      followed();
      const [was, head] = [middle(card()), middle(card(), HEAD)];
      scene.set(dead([1, "heavy", 7, push, false, [3, 3, 3, 3], first]));
      expect([falls(), turn()]).toEqual(["a,running", 1]);
      expect(middle(card()).distanceTo(was)).toBeLessThan(0.05);
      expect(middle(card(), HEAD).distanceTo(head)).toBeLessThan(0.05);
      followed();
      const m = middle(card());
      expect((m.x - was.x) * push[0] + (m.z - was.z) * push[1]).toBeGreaterThan(0.1);
      expect([falls(), turn()]).toEqual(["a,rest", 1]);
    }
  });

  describe("what it does by itself", () => {
    const UNIT = 1.45 / 100; // a card is 96 rows of the portrait and its rim wide
    type Fallen = { fallen: { shown: Bent } };
    const how = (...a: TwitchEntry) => ({ twitches: { a } });
    const pictures = () => Number(scene.canvas.dataset.twitches!.split(";").find((e) => e.startsWith("a,"))?.split(",")[1]);
    /** Where the joints are drawn, in cells of the map. */
    const joints = (key = "a") => {
      const s = card(key);
      const { points } = (s as unknown as Fallen).fallen.shown;
      const unit = UNIT;
      return Object.fromEntries(Object.entries(points).map(([k, q]) => [k, [q.x * unit, s.mesh.position.z + (q.y - 96) * unit]]));
    };
    const furthest = (a: Record<string, number[]>, b: Record<string, number[]>) => Math.max(...Object.keys(a).map((k) => Math.hypot(a[k][0] - b[k][0], a[k][1] - b[k][1]))) / UNIT;
    /** `s` seconds of display frames. */
    const pass = (s: number, ms = 16) => {
      for (let t = 0; t < s * 1000; t += ms) tick(ms);
    };

    it('Scenarios "Idle between twitches" and "A knockdown": it renders while a twitch lasts, at most 12 times a second, and not between two', () => {
      shown(alive());
      scene.set({ ...downed(STOOD), ...how("out", 0.8) });
      followed();
      pass(0.2);
      const [first, drawnAt]: [number, number[]] = [look(), []];
      for (let i = 0, was = scene.renders; i < 1000; i++) {
        const [before, shots] = [look(), pictures()];
        tick(16);
        if (scene.renders > was) drawnAt.push(now);
        expect(scene.renders - was).toBe(pictures() - shots); // a render for a picture, and for nothing else
        if (pictures() === shots) expect(look()).toBe(before);
        was = scene.renders;
      }
      expect(look()).not.toBe(first);
      expect(drawnAt.length).toBeGreaterThan(12);
      expect(drawnAt.length).toBeLessThan(16 * 12 * 0.6); // over 16 s: still for much of it
      const second = drawnAt.map((t) => drawnAt.filter((u) => u >= t && u < t + 1000).length);
      expect(Math.max(...second)).toBeLessThanOrEqual(13);
      expect([falls(), turn(), scene.fallsNow]).toEqual(["a,rest", 1, false]);
    });

    it('Scenario "The turn goes on": the wait ends once the body has lain for its moment, though it twitches', () => {
      shown(alive());
      const wait = new FallWait(() => scene.fallsNow);
      scene.set({ ...downed(STOOD), ...how("dead", 1) });
      const start = now;
      let rest = 0;
      for (tick(); wait.waits(now) && now - start < 6000; tick()) if (!rest && falls() === "a,rest") rest = now;
      expect(rest).toBeGreaterThan(0);
      expect(now - rest).toBeLessThan(800);
      const had = pictures();
      expect(had).toBeGreaterThan(0);
      pass(1);
      expect(pictures()).toBeGreaterThan(had);
    });

    it('Scenario "A death seen": its last twitches, then the picture never changes; "Opened again": that one at once', () => {
      shown(alive());
      const over = how("dead", 0.8);
      scene.set(dead(STOOD, over));
      followed();
      const fallen = look();
      pass(6);
      const [rest, renders] = [look(), scene.renders];
      expect(rest).not.toBe(fallen);
      pass(4, 50);
      expect([look(), scene.renders]).toEqual([rest, renders]);
      const first = scene;
      scene = new Scene3D(canvas(600, 400), first.renderer, METRICS);
      scene.resize(600, 400, 1);
      scene.see({ cam: [0, 0, COLS, ROWS], flat: [0, 0, COLS, ROWS], zoom: 1 });
      scene.set(dead(STOOD, over));
      expect([falls(), look(), pictures()]).toEqual(["a,rest", rest, 0]);
      const seen = scene.renders;
      tick();
      pass(4, 50);
      expect([look(), scene.renders - seen]).toEqual([rest, 1]);
      first.dispose();
    });

    it("The tactical view meanwhile: a scene made again, given the page's, goes on from the pose it had", () => {
      shown(alive());
      const over = how("out", 0.8);
      scene.set({ ...downed(STOOD), ...over });
      followed();
      pass(20, 50);
      const was = joints();
      const first = scene;
      scene = new Scene3D(canvas(600, 400), first.renderer, METRICS);
      scene.twitches = first.twitches;
      scene.resize(600, 400, 1);
      scene.see({ cam: [0, 0, COLS, ROWS], flat: [0, 0, COLS, ROWS], zoom: 1 });
      scene.set({ ...downed(STOOD), ...over });
      expect(furthest(was, joints())).toBeLessThan(1e-6);
      first.dispose();
    });

    it('Scenarios "Killed after a minute on the ground" and "Hit while down": the pose stays, then goes on from where it was', () => {
      shown(alive());
      scene.set({ ...downed(STOOD), ...how("out", 0.5) });
      followed();
      const fell = joints();
      pass(60, 50);
      const was = joints();
      expect(furthest(fell, was)).toBeGreaterThan(5);
      const hurt: SceneData["living"] = [[5, 4, "a", { blood: 3 }, undefined, "#7fb2ff", "A"], fighter(9, 6, "b")];
      const [clean, moved] = [colours(), look()];
      scene.set({ ...downed(STOOD), ...how("out", 0.5), gore: true, living: hurt, lying: down({ blood: 3 }) });
      expect([look(), falls()]).toEqual([moved, "a,rest"]);
      expect(furthest(was, joints())).toBeLessThan(1e-6);
      expect(colours()).not.toBe(clean);
      scene.set(dead([1, "heavy", 7, [1, 0], false, [3, 3, 3, 3], STOOD], how("dead", 0.8, 0.5)));
      expect([falls(), turn()]).toEqual(["a,running", 1]);
      expect(furthest(was, joints())).toBeLessThan(1);
      followed();
      pass(6);
      expect(furthest(was, joints())).toBeGreaterThan(5);
      const [rest, renders] = [look(), scene.renders];
      pass(2, 50);
      expect([look(), scene.renders]).toEqual([rest, renders]);
    });

    it('Scenario "Passing out": another state and share, and they don\'t fall again', () => {
      shown(alive());
      scene.set({ ...downed(STOOD), ...how("awake", 0.1) });
      followed();
      pass(10, 50);
      const [was, stand] = [joints(), vi.spyOn(Scene3D.prototype as unknown as { stand: () => unknown }, "stand")];
      scene.set({ ...downed(STOOD), ...how("out", 0.6) });
      expect(stand).not.toHaveBeenCalled();
      expect([falls(), furthest(was, joints())]).toEqual(["a,rest", 0]);
      tick();
      expect(falls()).toBe("a,rest");
      pass(8, 50);
      expect(furthest(was, joints())).toBeGreaterThan(3);
    });

    it('Scenario "Only lying down": one not in `falls`, or with no parts, never moves', () => {
      shown(alive());
      const { parts: _, ...whole } = portraits.jointed;
      for (const d of [{ ...downed(null), ...how("awake", 1) }, { ...downed(STOOD), ...how("awake", 1), portraits: { jointed: whole } }]) {
        scene.set(d);
        pass(1);
        const [was, renders] = [look(), scene.renders];
        pass(10, 50);
        expect([look(), scene.renders, scene.canvas.dataset.twitches]).toEqual([was, renders, ""]);
      }
    });

    it('Scenario "Several at once": no frame draws two, and each goes on; none on a level that isn\'t drawn', () => {
      const keys = ["a", "b", "c", "d"];
      const all = (over: Partial<SceneData>) => node({ portraits, portraitOf: Object.fromEntries(keys.map((k) => [k, "jointed"])), living: keys.map((k, i) => fighter(2 + 2 * i, 4, k)), ...over });
      const each = <T,>(v: (i: number) => T) => Object.fromEntries(keys.map((k, i) => [k, v(i)]));
      shown(all({}));
      const fallen = all({ lying: keys.map((k, i) => [2 + 2 * i, 4, k, 1]), falls: each((i): FallEntry => [1, "heavy", i, [1, 0], true, [3, 3, 3, 3]]), twitches: each((): TwitchEntry => ["out", 1]) });
      scene.set(fallen);
      pass(4);
      const counts = () => scene.canvas.dataset.twitches!.split(";").map((e) => Number(e.split(",")[1]));
      const before = counts();
      let busy = 0;
      for (let i = 0; i < 1200; i++) {
        const was = counts();
        tick(16);
        const drew = counts().reduce((n, v, k) => n + v - was[k], 0);
        expect(drew).toBeLessThanOrEqual(1);
        busy += drew;
      }
      counts().forEach((n, i) => expect(n - before[i]).toBeGreaterThan(12));
      expect(busy).toBeGreaterThan(100);
      const level = scene["level"];
      vi.spyOn(level, "resting", "get").mockReturnValue(true);
      const off = counts();
      for (let i = 0; i < 300; i++) scene["stepTwitches"]((now += 16));
      expect(counts()).toEqual(off);
    });

    const grabbed = () => {
      const at = middle(card()).project(scene["camera"]);
      return scene.grab(((at.x + 1) / 2) * 600, ((1 - at.y) / 2) * 400, false);
    };
    const body3 = () => {
      const { rag, unit } = scene.hand.of("a")[0];
      return Object.fromEntries(rag.pts.map((q) => [q.key, [q.x * unit - 5.5, q.z * unit - 4.5]]));
    };

    it('Scenario "Taken after its twitches": from the joints as drawn, and at the first step within 3 units of them', () => {
      shown(alive());
      scene.set(dead(STOOD, how("dead", 1)));
      followed();
      const fell = joints();
      pass(8);
      const was = joints();
      expect(furthest(fell, was)).toBeGreaterThan(5);
      expect(grabbed()).toBe(true);
      const { rag } = scene.hand.of("a")[0];
      const same = () => {
        const got = body3();
        const both = Object.fromEntries(Object.keys(was).filter((k) => got[k]).map((k) => [k, got[k]]));
        // the plane of the card has its foot a rim over its edge: the same for every joint
        const off = [0, 1].map((i) => both.pelvis[i] - was.pelvis[i]);
        expect(Math.hypot(...off)).toBeLessThan(0.05);
        return furthest(both, Object.fromEntries(Object.entries(was).map(([k, p]) => [k, [p[0] + off[0], p[1] + off[1]]])));
      };
      expect(same()).toBeLessThan(1e-6);
      rag.step();
      expect(same()).toBeLessThan(3);
    });

    it('Scenario "Taken while it twitches": the hand and its own fall alone move it, and it rests in that pose', () => {
      shown(alive());
      scene.set(dead(STOOD, how("dead", 1)));
      followed();
      pass(1);
      const had = pictures();
      expect(had).toBeGreaterThan(0);
      expect(grabbed()).toBe(true);
      scene.hand.release();
      pass(6);
      const [rest, renders] = [body3(), scene.renders];
      expect(scene.canvas.dataset.dragged).toContain("rest");
      pass(4, 50);
      expect([body3(), scene.renders, pictures()]).toEqual([rest, renders, had]);
    });
  });

  describe("with parts lost (dismemberment)", () => {
    type Plates = { pieces: { mesh: THREE.Mesh; picture: { canvas: HTMLCanvasElement } }[] };
    const LOST = { lost: { a: ["slashing", 1.9, ["right_upper_leg"]] as LostEntry } };
    const plates = () => card() as unknown as Plates;
    /** The floor's marks as they are drawn, the bodies' blood among them. */
    const pool = () => {
      const c = scene["level"]["under"];
      return Buffer.from(c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data.buffer).toString("base64");
    };
    const reds = () => Buffer.from(pool(), "base64").filter((v, i) => i % 4 === 3 && v > 0).length;
    /** The middle of the leg's ink in the scene. */
    const leg = () => {
      const { mesh, picture } = plates().pieces[0];
      return middle({ card: card().card, mesh, border: null, picture: picture.canvas });
    };

    it('Scenario "A click on a piece": the cell is the body\'s', () => {
      shown(alive());
      scene.set(dead(STOOD, LOST));
      expect([falls(), scene.canvas.dataset.lost]).toEqual(["a,running", "a=right_upper_leg"]);
      followed();
      const at = leg();
      expect(Math.hypot(at.x - 5.5, at.z - 4.5)).toBeGreaterThan(1); // well off the body's cell
      expect(at.y).toBeGreaterThan(BODY_Y); // over the body, and no more than a hair
      expect(at.y).toBeLessThan(BODY_Y + 0.001);
      const { x, y } = at.clone().project(scene["camera"]);
      expect(scene.pick(((x + 1) / 2) * 600, ((1 - y) / 2) * 400)).toEqual({ cell: [5, 4], z: 0 });
    });

    it('Scenario "Opened again": the body, the leg and the pools at once where they were, with no spurt', () => {
      shown(alive());
      scene.set(dead(STOOD, LOST));
      followed();
      tick(400);
      expect(reds()).toBeGreaterThan(20);
      const rest = [look(), leg().toArray(), pool()];
      const other = new Scene3D(canvas(600, 400), scene.renderer, METRICS);
      other.resize(600, 400, 1);
      const first = scene;
      scene = other;
      other.see({ cam: [0, 0, COLS, ROWS], flat: [0, 0, COLS, ROWS], zoom: 1 });
      other.set(dead(STOOD, LOST));
      expect([falls(), turn()]).toEqual(["a,rest", 1]);
      tick(100);
      expect([look(), leg().toArray(), pool()]).toEqual(rest);
      expect(scene["storeys"].flatMap((s) => s.drawn?.spurts ?? [])).toEqual([]);
      first.dispose();
    });

    it('Scenario "Flags off": without `lost` the whole body, no piece and no pool', () => {
      shown(alive());
      scene.set(dead(STOOD));
      followed();
      expect([plates().pieces, scene["level"].bled, reds(), scene.canvas.dataset.lost]).toEqual([[], [], 0, ""]);
    });
  });

  describe("the grab mode's hand (map-3d-drag)", () => {
    const pixelOf = (at: THREE.Vector3): [number, number] => {
      const { x, y } = at.clone().project(scene["camera"]);
      return [((x + 1) / 2) * 600, ((1 - y) / 2) * 400];
    };
    const hook = (id = "a") => {
      const e = scene.canvas.dataset.dragged!.split(";").find((q) => q.startsWith(`${id}:`));
      const [x, y, z, how] = e?.slice(id.length + 1).split(",") ?? [];
      return e ? { x: Number(x), y: Number(y), z: Number(z), how } : null;
    };
    /** Where the middle of a part of the resting body, or of one of its pieces, is on the canvas. */
    const press = (only?: string) => pixelOf(middle(card(), only));
    const till = (ok: () => boolean) => {
      for (let i = 0; i < 400 && !ok(); i++) tick(16);
      expect(ok()).toBe(true);
    };
    const rested = (over: Partial<SceneData> = {}) => {
      shown(alive());
      scene.set(dead(STOOD, over));
      followed();
      tick(400);
    };
    /** Dragged by the trunk to a cell's place and let go. */
    const moved = (x: number, z: number, id = "a", from = press()) => {
      expect(scene.grab(...from, false)).toBe(true);
      scene.drag(...pixelOf(new THREE.Vector3(x, 0.09, z)), false);
      till(() => Math.hypot(hook(id)!.x - x, hook(id)!.z - z) < 1);
      for (let i = 0; i < 60; i++) tick(16);
      scene.hand.release();
      till(() => hook(id)!.how === "rest");
    };

    it('Scenario "Taken by a leg": held by the lower leg pressed on, at the point pressed, and no point has moved', () => {
      rested();
      const [joint, end] = ["left_knee", "left_ankle"];
      // its shin, by the solver's own places: taken by the trunk first, and let go before a step
      expect(scene.grab(...press(), false)).toBe(true);
      const [thing] = scene.hand.of("a");
      const { rag, unit } = thing;
      const places = () => rag.pts.map((q) => [q.x, q.y, q.z]);
      const was = places();
      scene.hand.release();
      const [p, q] = [rag.p[joint], rag.p[end]];
      const shin = new THREE.Vector3(((p.x + q.x) / 2) * unit, ((p.y + q.y) / 2) * unit, ((p.z + q.z) / 2) * unit);
      expect(scene.canGrab(...pixelOf(shin))).toBe(true);
      expect(scene.grab(...pixelOf(shin), false)).toBe(true);
      const held = rag.grip!.filter(([, w]) => w > 0.01).map(([k]) => k.key);
      expect(new Set(held)).toEqual(new Set([joint, end]));
      expect(rag.held()[0] * unit).toBeCloseTo(shin.x, 1);
      expect(rag.held()[2] * unit).toBeCloseTo(shin.z, 1);
      expect(places()).toEqual(was);
      expect(hook()!.how).toBe("held");
    });

    it('Scenario "Behind a fighter": the body is taken, not the living one who stands before it', () => {
      rested();
      const at = middle(card());
      scene.set(dead(STOOD, { living: [fighter(Math.floor(at.x), Math.floor(at.z) + 1, "b")] }));
      tick(400);
      const spot = ink(card().picture).map((p) => pixelOf(placed(card(), p))).find(([x, y]) => scene.pick(x, y)?.cell[1] === Math.floor(at.z) + 1);
      expect(spot).toBeDefined(); // a click there is the living one's
      expect(scene.canGrab(...spot!)).toBe(true);
      expect(scene.grab(...spot!, false)).toBe(true);
      expect(scene.hand.held!.key).toBe("a");
    });

    it('Scenario "Not yet": nothing is taken 1 s after the blow; nor a living fighter, nor a body with no parts', () => {
      shown(alive());
      scene.set(dead(STOOD));
      tick(1000);
      tick(16);
      expect(falls()).toBe("a,running");
      expect([scene.canGrab(...press()), scene.grab(...press(), false), scene.canvas.dataset.dragged]).toEqual([false, false, ""]);
      expect(scene.canGrab(...pixelOf(middle(card("b"))))).toBe(false);
      const { parts: _, ...whole } = portraits.jointed;
      scene.set(alive());
      tick(400);
      scene.set(dead(STOOD, { portraits: { jointed: whole } }));
      tick(400);
      tick(400);
      expect(scene.canGrab(...press())).toBe(false);
    });

    it('Scenario "A piece": the forearm moves three cells and the body does not', () => {
      rested({ lost: { a: ["slashing", 1.9, ["right_lower_arm"]] as LostEntry } });
      const pieces = (card() as unknown as { pieces: { mesh: THREE.Mesh; picture: { canvas: HTMLCanvasElement } }[] }).pieces;
      const at = middle({ card: card().card, mesh: pieces[0].mesh, border: null, picture: pieces[0].picture.canvas });
      const [body, was] = [look(), middle(card())];
      const to = at.x > 6 ? at.x - 3 : at.x + 3;
      moved(to, at.z, "a/right_lower_arm", pixelOf(at));
      expect(Math.abs(hook("a/right_lower_arm")!.x - at.x)).toBeGreaterThan(2);
      expect([hook("a"), look(), middle(card())]).toEqual([null, body, was]);
      const drawn = (m: THREE.Mesh) => (m.material as THREE.Material).visible;
      expect([drawn(card().mesh), drawn(pieces[0].mesh)]).toEqual([true, false]);
    });

    it('Scenario "The pool stays": a body that lost a leg dragged away, its blood where it was', () => {
      rested({ gore: true, lost: { a: ["slashing", 1.9, ["right_upper_leg"]] as LostEntry } });
      const pool = () => {
        const c = scene["level"]["under"];
        return Buffer.from(c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data.buffer).toString("base64");
      };
      const was = pool();
      expect(Buffer.from(was, "base64").some((v, i) => i % 4 === 3 && v > 0)).toBe(true);
      moved(1.5, 4.5);
      expect(hook()!.x).toBeLessThan(2.5);
      expect(pool()).toBe(was);
    });

    it('Scenario "A turn meanwhile": new data and another\'s step leave the body in the hand', () => {
      rested();
      expect(scene.grab(...press(), true)).toBe(true);
      for (let i = 0; i < 30; i++) tick(16);
      scene.set(dead(STOOD, { living: [fighter(8, 6, "b")], round: 2, lying: down({ blood: 0.3 }), gore: true }));
      tick(16);
      expect([hook()!.how, scene.hand.held?.key]).toEqual(["held", "a"]);
      const high = hook()!.y;
      for (let i = 0; i < 60; i++) tick(16);
      expect(hook()!.y).toBeGreaterThan(high); // still being lifted
    });

    it('Scenario "Clicked where it lies now": the cell is the one it died on', () => {
      rested();
      moved(9, 2.5);
      const [d] = (card() as unknown as { dragged: { mesh: THREE.Mesh }[] }).dragged;
      const { rag, unit } = scene.hand.of("a")[0];
      const m = rag.middle().map((v) => v * unit);
      expect(d.mesh.position.x).toBeCloseTo(m[0], 5);
      expect(scene.pick(...pixelOf(new THREE.Vector3(m[0], m[1], m[2])))).toEqual({ cell: [5, 4], z: 0 });
    });

    it('Scenario "Through the tactical view": a scene made again shows it where it was dragged, in the same pose', () => {
      rested();
      moved(9, 3);
      const [was, points] = [hook(), scene.hand.of("a")[0].rag.pts.map((q) => [q.x, q.y, q.z])];
      const first = scene;
      const other = new Scene3D(canvas(600, 400), scene.renderer, METRICS);
      other.hand = first.hand;
      other.resize(600, 400, 1);
      first.dispose();
      scene = other;
      other.see({ cam: [0, 0, COLS, ROWS], flat: [0, 0, COLS, ROWS], zoom: 1 });
      other.set(dead(STOOD));
      tick(16);
      expect([hook(), other.hand.of("a")[0].rag.pts.map((q) => [q.x, q.y, q.z])]).toEqual([was, points]);
      expect((card().mesh.material as THREE.Material).visible).toBe(false);
    });

    it('Scenario "Undone": the fighter stands, then the body lies as its fall leaves it', () => {
      rested();
      const rest = look();
      moved(9, 3);
      // as Map.svelte does when the entry goes
      const known = (d: SceneData) => scene.hand.forget((key) => cause(d.falls[key], d.lost[key]));
      expect(known(dead(STOOD))).toBe(false);
      expect(known(alive())).toBe(true);
      scene.set(alive());
      tick(400);
      expect([scene.canvas.dataset.dragged, (card().mesh.material as THREE.Material).visible]).toEqual(["", true]);
      scene.set(dead(STOOD));
      followed();
      expect([falls(), look(), scene.canvas.dataset.dragged]).toEqual(["a,rest", rest, ""]);
    });

    it("Off the floor it casts a shadow on what is under it, and none at rest; its border follows it", () => {
      rested({ sideOverlay: true });
      expect(scene.grab(...press(), true)).toBe(true);
      const d = () => (card() as unknown as { dragged: { shade: number; mesh: THREE.Mesh; border: THREE.Mesh | null }[] }).dragged[0];
      expect(d().shade).toBeLessThan(0.05);
      for (let i = 0; i < 120; i++) tick(16);
      expect(d().shade).toBeGreaterThan(0.3);
      expect(d().border!.position.x).toBeCloseTo(d().mesh.position.x, 5);
      scene.hand.release();
      till(() => hook()!.how === "rest");
      expect(d().shade).toBeLessThan(0.05);
      const renders = scene.renders;
      for (let i = 0; i < 5; i++) tick(16);
      expect(scene.renders - renders).toBeLessThanOrEqual(1); // at rest it costs nothing
    });
  });

  it('Scenario "Soiled after death": a body at rest drawn again with more soil in the pose it lies in', () => {
    const reds = () => {
      const c = card().picture;
      const data = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
      let n = 0;
      for (let i = 0; i < data.length; i += 4) if (data[i + 3] && data[i] > 60 && data[i] > 3 * data[i + 1] && data[i] > 3 * data[i + 2]) n++;
      return n;
    };
    shown(alive());
    scene.set(dead(STOOD, { gore: true, lying: down({ blood: 0.2 }) }));
    followed();
    const [shape, few] = [look(), reds()];
    scene.set(dead(STOOD, { gore: true, lying: down({ blood: 0.9 }) }));
    expect([falls(), look()]).toEqual(["a,rest", shape]);
    expect(reds()).toBeGreaterThan(few);
    scene.set(dead(STOOD, { gore: false, lying: down({ blood: 0.9 }) })); // "The gore flag off"
    expect([look(), reds()]).toEqual([shape, 0]);
  });

  it('Scenario "The border of a body": the overlay\'s border round it as it lies, no ring and no tag', () => {
    shown(alive());
    scene.set(dead(STOOD, { sideOverlay: true }));
    followed();
    const s = card();
    const outline = ((s.border!.material as THREE.ShaderMaterial).uniforms.map.value as THREE.Texture).image as HTMLCanvasElement;
    expect(outline.width).toBeGreaterThan(s.picture.width);
    expect(ink(outline).length).toBeGreaterThan(ink(s.picture).length);
    const m = middle({ ...s, mesh: s.border!, picture: outline });
    expect(Math.hypot(m.x - middle(s).x, m.z - middle(s).z)).toBeLessThan(0.05);
    expect(scene.canvas.dataset.tags).toBe("b");
    expect(scene.canvas.dataset.rings).toBe("b");
  });

  it('Scenario "A click on a body": on an arm over the next cell, the cell is the body\'s', () => {
    shown(alive());
    scene.set(dead(STOOD));
    followed();
    const s = card();
    const far = ink(s.picture).map((p) => ({ p, w: placed(s, p) })).filter(({ w }) => Math.floor(w.x) !== 5 || Math.floor(w.z) !== 4);
    expect(far.length).toBeGreaterThan(100);
    const inner = far[Math.floor(far.length / 2)].w.clone().project(scene["camera"]);
    expect(scene.pick(((inner.x + 1) / 2) * 600, ((1 - inner.y) / 2) * 400)?.cell).toEqual([5, 4]);
  });

  it.each([false, true])('Scenario "Someone stands over it": a click on a living fighter over a body is theirs (levels: %s)', (leveled) => {
    shown(alive());
    const over = { living: [fighter(6, 4, "b")] };
    scene.set(dead(STOOD, over));
    followed();
    if (leveled) Object.defineProperty(scene, "leveled", { get: () => true });
    const [body, one] = [card(), card("b")];
    scene["scene"].updateMatrixWorld();
    // the places where the living one's ink is, and the body's under it on the same line of sight
    const seen = ink(one.picture).map((p) => placed(one, p).project(scene["camera"])).map((v) => [((v.x + 1) / 2) * 600, ((1 - v.y) / 2) * 400]);
    const ray = scene["ray"] as THREE.Raycaster;
    const both = seen.filter(([x, y]) => {
      scene.pick(x, y);
      const hit = ray.intersectObject(body.mesh, false)[0];
      return hit?.uv && inkAt(body.picture, hit.uv.x, hit.uv.y);
    });
    expect(both.length).toBeGreaterThan(20);
    for (const [x, y] of both) expect(scene.pick(x, y)?.cell).toEqual([6, 4]);
  });
});
