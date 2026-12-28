// The world of the smears' tests (map-3d-smears): a room of solids, a body of the portraits' on its cell with its blood, dragged by
// the game's own solver.
import { createCanvas } from "@napi-rs/canvas";
import type { GroundMark, MakeCanvas } from "../src/ground";
import { Rag, Room, STEP } from "../src/map3d/drag";
import { Fall, partsOff, type FallEntry, type LostEntry } from "../src/map3d/ragdoll";
import { Bloody, LevelSmears, rawEnds, type Laid, type Stage, type Start } from "../src/map3d/smears";
import type { Solids } from "../src/map3d/solids";
import { CELL, FLOOR, WHO } from "./dragged";

export const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
export const PX = 16;
export const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
export const [COLS, ROWS] = [16, 10];
export const COUNTER = 0.62;

/** Bare floor in walls 1.15 tall, `more` standing on it ([col, row, height, inset]). */
export function solids(more: [number, number, number, number?][] = []): Solids {
  const shapes: Solids["shapes"] = [[1.15, 0, "#", "#999999", "#444444"]] as unknown as Solids["shapes"];
  const cells: number[][] = Array.from({ length: ROWS }, (_, r) => Array.from({ length: COLS }, (_, c) => (c && r && c < COLS - 1 && r < ROWS - 1 ? 0 : 1)));
  for (const [c, r, h, inset] of more) {
    shapes.push([h, inset ?? 0, "=", "#999999", "#444444"] as unknown as Solids["shapes"][number]);
    cells[r][c] = shapes.length;
  }
  return { at: [0, 0], shapes, cells } as Solids;
}
export const stage = (o: Partial<Stage> = {}): Stage => ({ solids: solids(), ground: [], markStyle: STYLE, round: 0, gore: true, overkill: false, raised: [], flames: [], cold: [], liquid: null, wet: null, ...o });
export const pool = (c: number, r: number, round = 0, seed = 5, blood = "", gore?: GroundMark[10]): GroundMark => [c, r, "pool", seed, 0, 0, -1, -1, round, blood, gore];

export const fresh = (s: Stage) => {
  const l = new LevelSmears(make);
  l.set(s);
  return l;
};

export interface World {
  level: LevelSmears;
  rag: Rag;
  b: Bloody | null;
  at: Stage;
}
export interface Who extends Partial<Start> {
  at?: [number, number];
  lost?: LostEntry;
  key?: string;
  blood?: boolean;
}
export function world(s: Stage, who: Who = {}, level = new LevelSmears(make)): World {
  level.set(s);
  const p = WHO[0];
  const entry: FallEntry = [1, "normal", 4, [0, 0], true, [3, 3, 3, 3]];
  const lost = who.lost ?? null;
  const fall = new Fall(p.parts, p.height - p.raised, entry, lost).at(Infinity);
  const [x, z] = who.at ?? [3, 5];
  const rag = new Rag(fall, [x * CELL, (z + 0.3) * CELL + fall.carry - FLOOR], Room.of(s.solids, CELL));
  const start: Start = { own: 1, look: { mat: "blood" }, stumps: lost ? rawEnds(partsOff(p.parts, lost)) : [], ...who };
  return { level, rag, b: who.blood === false ? null : new Bloody(rag, 1 / CELL, level, who.key ?? "a", start, s.markStyle), at: s };
}
export function run(o: World, s: number, each?: (t: number) => void): void {
  for (let i = 0; i < s / STEP; i++) {
    each?.(i * STEP);
    o.rag.step();
    o.b?.step();
    o.level.step();
  }
}
export function grab(o: World, name = "left_lower_arm"): void {
  const q = o.rag.p[o.rag.fall.bone[name].end];
  o.rag.take(name, [q.x, q.y, q.z]);
}
export function slide(o: World, dx: number, s: number, dz = 0): void {
  const [x, z] = o.rag.goal;
  run(o, s, (t) => (o.rag.goal = [x + dx * CELL * Math.min(1, (t / s) * 1.05), z + dz * CELL * Math.min(1, (t / s) * 1.05)]));
}
type Tiles = Laid["floor"];
export const total = (a: ArrayLike<number>) => Array.from(a).reduce((s, v) => s + v, 0);
export const sum = (t: Tiles) => [...t.values()].reduce((s, r) => s + total(r.much), 0);
export const laid = (o: World, key = "a") => sum(o.level.of(key).floor);
/** What lies on each column of the floor. */
export const columns = (o: World, key = "a") => Array.from({ length: COLS }, (_, c) => [...o.level.of(key).floor].reduce((s, [id, r]) => s + (id % 4096 === c ? total(r.much) : 0), 0));
export const load = (o: World) => [...o.b!.parts.values()].reduce((s, q) => s + q.load, 0);
export const ALL: [number, number, number, number] = [0, 0, COLS - 1, ROWS - 1];
/** The pixels of the floor, with how much the bodies laid there. */
export function* pixels(o: World): Generator<{ x: number; y: number; much: number; ink: number[] }> {
  const w = COLS * PX;
  const f = o.level.floor(ALL);
  if (f) for (let i = 0; i < f.much.length; i++) if (f.much[i]) yield { x: i % w, y: Math.floor(i / w), much: f.much[i], ink: [...f.ink.slice(3 * i, 3 * i + 3)] };
}
