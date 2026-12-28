// The 3D view's stained sides (web-map-3d, map-3d-wall-stains): blood, char, etch, acid and scuffs on the sides of
// the standing cells, made from the node's `ground`, `spills` and `raised` alone (no field of their own on the wire).
//
// The placement (placeStains()) is pure: it asks the floor's own geometry where a stain goes, so a wall's splash is a
// drop the floor stops at that wall's edge (ground.ts sprayDrops()'s `walls()`, drawn from the same stream as the
// floor's), a lump's splat one whose landing lies inside the wall. Whatever a wall adds (heights, specks, drips,
// scrapes, a ragged char) comes from the mark's seed xor WALL_SALT, so the floor draws exactly as before. A stain
// meant for a side the scene doesn't build (builtSides(): joined, flat, off the level) is dropped.
//
// The painting (StainAtlas) puts each stained side's stains on a slot of one canvas, STAIN_PX a cell, the slots in
// shelves STAIN_WIDTH wide with a GUTTER round each; a slot is painted again only when its stains change (a
// signature a side) or while a fresh one lands, dries and runs. A slot is drawn as the floor's marks are: its shapes
// rastered at the mosaic's resolution, then turned into block, shade and braille characters (mosaic.ts), whose lines
// stand on the side's foot. The scene reads it through the sides' `suv`
// attribute under the STAINS define (scene.ts): no draw call is added, nothing z-fights, and a stain is lit as its
// face. Coordinates on a side: `u` 0 to 1 across its cell's whole edge (the face atlas's: west to east on a south
// side, east to west on a north side, south to north on an east side, north to south on a west side), `y` in cells
// over the floor, up to the shape's full height (a cut side shows what is under its drawn height).
import { INK as ACID_INK, type SpillsField } from "../acid";
import * as GO from "../gore";
import { DRY_FROM_S, DRY_S, YOUNG_FRAME_MS, ageOf, etchInks, goreInks, rng, sprayCone, sprayDrops, sprayReach, type GroundMark, type MakeCanvas, type MarkStyle, type WallDrop } from "../ground";
import { POOL_PX, Rasters, toned, type Smeared } from "../onepool";
import { ACROSS } from "../icons";
import type { LevelSmears } from "./smears";
import { CUT_FROM, type Facing, type Quad, type Shape } from "./solids";

export const WALL_SALT = 0x2f6b; // a wall's own draws: the mark's seed xor this
export const STAIN_PX = 64; // a slot's pixels a cell
export const STAIN_WIDTH = 2048; // the stain canvas's width: its slots in shelves this wide
export const GUTTER = 2; // transparent pixels round each slot (the mip bias never reads a neighbour)
export const STAIN_SLOTS_MAX = 1024; // past this many stained sides, those whose newest stain is oldest are left plain
export const LAND_S = 0.25; // a fresh splash shows when its drop lands on the floor (the floor's spray: 0.25 s) ...
export const RUN_S = 1.5; // ... and its drip runs down over this
export const SCUFF_INK = "#6b6258";
const SCUFF_ALPHA = 0.55;
const CRACK_INK = "#3a332c";
export const SPLASH_Y: [number, number] = [0.75, 0.35]; // a splash's centre: 0.75 less 0.35 a cell of its drop's flight ...
export const JITTER = 0.08; // ... up or down by at most this ...
export const LOWEST = 0.08; // ... never under this ...
export const UNDER_TOP = 0.05; // ... nor over the side's height less this
export const DRIP_FROM_R = 0.08; // a drop at least this big runs down a side at least CUT_FROM tall ...
export const DRIP_LEN: [number, number] = [0.15, 0.5]; // ... this far below its splash ...
export const DRIP_W = 1 / (2 * ACROSS); // a drip is at least this wide, half a character, and stands on such a column: thinner or
// across two, the mosaic left a few faint dots of it
export const SPECK_FAT = 1.7; // a splash's specks, this many times the prototype's, for the same reason
export const DRIP_FOOT = 0.02; // ... ending at least this over the foot
export const DRIP_BY_MAT: Record<string, number> = { ichor: 0.5, oil: 1.5, bone: 0, ash: 0 }; // a drip's length, by material
export const BONE_DROPS = 9; // bone's spray: chips of its first drops only, as the floor draws them
export const LUMP_Y: [number, number] = [0.3, 0.7];
export const SCUFF_Y: [number, number] = [0.35, 0.75];
export const SCUFF_W: [number, number] = [0.35, 0.55];
export const CHAR_Y: [number, number] = [0.3, 0.4]; // char up to 0.3 + 0.4 k over the floor ...
export const CHAR_LONE = 0.5; // ... k for a scorch of no area
export const RAGGED = 0.08; // its top edge, up or down by this
export const ETCH_TOP = 0.25;
export const ACID_TOP = 0.12;
export const ACID_ALPHA = 0.45; // at 0.45 x (0.5 + 0.5 x left / turns)
const NO_ORIGIN = -1;
const TAU = Math.PI * 2;
const FACINGS: Facing[] = ["s", "n", "e", "w"];
// the four neighbours of a cell and the side of each that faces it
const AROUND: [number, number, Facing][] = [
  [1, 0, "w"],
  [-1, 0, "e"],
  [0, 1, "n"],
  [0, -1, "s"],
];

export type StainKind = "splash" | "lump" | "char" | "etch" | "acid" | "scuff" | "smear";

/** A blood stain's inks, as the floor inks its mark (goreInks()): the sheet's colour, the material, where it lies, its
 * age by rounds. */
export interface BloodInk {
  own?: string;
  mat: string;
  env: string;
  aged: number;
}

/** One stain on a side: its kind, its mark's key (the Ground's `kind:seed`; a spill's `acid:col,row`) and place in
 * `ground` (`order`; the spills come after every mark), whether it is fresh, its own seed, its centre (`u` across, `y`
 * over the floor; char, etch and acid: `y` its top), its half width and half height, and what its kind needs. */
export interface Stain {
  kind: StainKind;
  key: string;
  order: number;
  fresh: boolean;
  seed: number;
  u: number;
  y: number;
  w: number;
  h: number;
  drip?: number; // a splash's drip: the height its bead ends at
  blood?: BloodInk; // a splash's or a lump's
  look?: "clot" | "splat"; // a lump's
  alpha?: number; // the acid film's
  ink?: string; // the acid film's colour
  rev?: number; // a smear's: which change of it this is (a slot is painted again after one)
  laid?: (rows: number) => Smeared | null; // ... and its pixels, on a side so many cells tall (in no signature)
}

/** A side the scene builds: its shape's full height. */
export interface BuiltSide {
  height: number;
}

/** A side's key: its cell and the way it looks. */
export const sideKey = (x: number, z: number, face: Facing): string => `${x},${z},${face}`;

/** The sides the scene builds (buildSolids()'s), by key, with their shape's height (`shapes`: the node's). */
export function builtSides(sides: Quad[], shapes: Shape[]): Map<string, BuiltSide> {
  const out = new Map<string, BuiltSide>();
  for (const q of sides) if (q.face) out.set(sideKey(q.cell[0], q.cell[1], q.face), { height: shapes[q.shape]?.[0] ?? 0 });
  return out;
}

/** Point (`x`, `y`) on the floor as `u` across side `face` of cell `cell` (0 to 1). */
export function uAt(face: Facing, cell: [number, number], x: number, y: number): number {
  const [cx, cy] = cell;
  const u = face === "s" ? x - cx : face === "n" ? cx + 1 - x : face === "e" ? cy + 1 - y : y - cy;
  return Math.max(0, Math.min(1, u));
}

/** Corner `i` of a side's quad as `u` across its side. */
export function cornerU(q: Quad, i: number): number {
  return uAt(q.face ?? "s", q.cell, q.p[i][0], q.p[i][2]);
}

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
const ease = (t: number) => 1 - Math.pow(1 - t, 3);
const clamp01 = (t: number) => Math.max(0, Math.min(1, t));
const seedOf = (r: () => number) => Math.floor(r() * 2147483647);
const keyOf = (m: GroundMark) => `${m[2]}:${m[3]}`;

// a spray's wall drops, by the mark and the raised cells (the placement runs again on every change of the node)
const WALLS_MAX = 2048;
const wallsCache = new Map<string, WallDrop[]>();

function wallDrops(m: GroundMark, scene: GO.GoreScene, raisedKey: string): WallDrop[] {
  const cone = sprayCone(m, scene);
  const key = `${m[0]},${m[1]},${m[3]},${m[4]},${m[5]},${cone.seed},${cone.big}|${raisedKey}`;
  let got = wallsCache.get(key);
  if (!got) {
    got = sprayDrops(rng(cone.seed), cone.c, cone.dir, cone.big, scene.raised).walls();
    if (wallsCache.size >= WALLS_MAX) wallsCache.delete(wallsCache.keys().next().value!);
    wallsCache.set(key, got);
  }
  return got;
}

/** A spray's drop a wall stopped, with the wall's own draws for its splash (rng(seed ^ WALL_SALT), in the drops'
 * order): its height's jitter, its drip's run, its seed. */
export interface WallSplash {
  d: WallDrop;
  jit: number;
  run: number;
  own: number;
}

/** The splashes of spray mark `m` on the walls (with the gore flag on: `scene`), in its drops' order. The 3D view's
 * flying drops (map3d/vfx/gore.ts) end where these are. */
export function sprayWalls(m: GroundMark, scene: GO.GoreScene, raisedKey = [...scene.raised].join(";")): WallSplash[] {
  const w = rng(m[3] ^ WALL_SALT);
  return wallDrops(m, scene, raisedKey).map((d) => {
    const [jit, run, own] = [(w() * 2 - 1) * JITTER, lerp(DRIP_LEN[0], DRIP_LEN[1], w()), seedOf(w)];
    return { d, jit, run, own };
  });
}

/** A wall splash's centre over the floor on a side `height` tall: lower the farther its drop flew. */
export const splashY = (s: WallSplash, height: number): number => clamp(SPLASH_Y[0] - SPLASH_Y[1] * s.d.d + s.jit, LOWEST, Math.max(LOWEST, height - UNDER_TOP));

/** A lump of a `lumps` mark that lands in a raised cell: its index and plan, its splat's centre over the floor
 * (unclamped), and where its way crossed into the cell. */
export interface WallLump {
  j: number;
  l: GO.Lump;
  y: number;
  x: number;
  z: number;
  edge: GO.Edge;
}

/** The lumps of `lumps` mark `m` that a wall stops, in its lumps' order (rng(seed ^ WALL_SALT) gives each a height). */
export function lumpWalls(m: GroundMark, scene: GO.GoreScene): WallLump[] {
  const [col, row, , seed, dx, dy] = m;
  const c: [number, number] = [col + 0.5, row + 0.5];
  const { lumps } = GO.lumpPlan(rng(seed), c, [dx, dy], GO.fieldsOf(m).over ?? GO.LUMP_SHARE, GO.capsOf(scene));
  const w = rng(seed ^ WALL_SALT);
  const out: WallLump[] = [];
  lumps.forEach((l, j) => {
    const y = lerp(LUMP_Y[0], LUMP_Y[1], w());
    const at = `${Math.floor(l.x)},${Math.floor(l.y)}`;
    if (!scene.raised.has(at)) return;
    const [x, z, edge] = GO.edgeOf(c[0], c[1], l.x, l.y, new Set([at]));
    if (edge) out.push({ j, l, y, x, z, edge });
  });
  return out;
}

/** A wall lump's splat's centre over the floor on a side `height` tall. */
export const lumpY = (w: WallLump, height: number): number => clamp(w.y, LOWEST, Math.max(LOWEST, height - UNDER_TOP));

/** Whether a raised cell lies within `reach` cells of (`col`, `row`). */
function nearRaised(raised: Set<string>, col: number, row: number, reach: number): boolean {
  for (let y = row - reach; y <= row + reach; y++) for (let x = col - reach; x <= col + reach; x++) if (raised.has(`${x},${y}`)) return true;
  return false;
}

/** Each area scorch's k (1 - its distance from the origin / (the area's extent + 1), as the floor darkens it: a run
 * of entries sharing their origin), CHAR_LONE for a lone scorch; by index in `ground`. */
function scorchKs(ground: readonly GroundMark[]): Map<number, number> {
  const out = new Map<number, number>();
  for (let i = 0; i < ground.length; i++) {
    const m = ground[i];
    if (m[2] !== "scorch") continue;
    const [ox, oy] = [m[6], m[7]];
    if (ox === NO_ORIGIN && oy === NO_ORIGIN) {
      out.set(i, CHAR_LONE);
      continue;
    }
    const first = i;
    while (i + 1 < ground.length && ground[i + 1][2] === "scorch" && ground[i + 1][6] === ox && ground[i + 1][7] === oy) i++;
    const run = ground.slice(first, i + 1);
    const dist = (e: GroundMark) => Math.max(Math.abs(e[0] - ox), Math.abs(e[1] - oy));
    const extent = Math.max(1, ...run.map(dist));
    run.forEach((e, j) => out.set(first + j, 1 - dist(e) / (extent + 1)));
  }
  return out;
}

/** What placeStains() needs beside the marks: the tileset's look of the marks, the node's round and `fresh_from`, its
 * spills, and whether the acid takes the light tileset's ink. */
export interface PlaceOptions {
  style: MarkStyle;
  round: number;
  freshFrom: number;
  spills?: SpillsField | null;
  light?: boolean;
}

/** The stains of each side `sides` holds (builtSides()), from `ground` in its order (then the live acid of `spills`):
 * blood (sprays, lumps) with the gore flag on (`scene.on`), char, etch, acid and scuffs whatever it says. */
export function placeStains(ground: readonly GroundMark[], sides: Map<string, BuiltSide>, scene: GO.GoreScene, o: PlaceOptions): Map<string, Stain[]> {
  const out = new Map<string, Stain[]>();
  if (!sides.size) return out;
  const put = (cell: [number, number], face: Facing, make: (side: BuiltSide) => Stain) => {
    const k = sideKey(cell[0], cell[1], face);
    const side = sides.get(k);
    if (!side) return;
    const list = out.get(k);
    if (list) list.push(make(side));
    else out.set(k, [make(side)]);
  };
  const raised = scene.raised;
  const raisedKey = [...raised].join(";");
  const ks = scorchKs(ground);
  ground.forEach((m, i) => {
    const [col, row, kind, seed, dx, dy] = m;
    const fresh = i >= o.freshFrom;
    const key = keyOf(m);
    const base = { key, order: i, fresh };
    const blood = (): BloodInk => {
      const f = GO.fieldsOf(m);
      const mat = f.gore && f.gore !== "blood" ? f.gore : "";
      const ink: BloodInk = { mat, env: GO.envOf(scene, col, row), aged: ageOf(m, o.round) };
      if (m[9]) ink.own = m[9];
      return ink;
    };
    if (kind === "spray" && scene.on) {
      if (!nearRaised(raised, col, row, sprayReach(sprayCone(m, scene).big))) return;
      const ink = blood();
      const most = DRIP_BY_MAT[ink.mat] ?? 1;
      for (const s of sprayWalls(m, scene, raisedKey)) {
        const { d, run, own } = s;
        if (ink.mat === "bone" && d.i >= BONE_DROPS) continue;
        put(d.cell, d.face, (side) => {
          const y = splashY(s, side.height);
          const st: Stain = { kind: "splash", ...base, seed: own, u: uAt(d.face, d.cell, d.x, d.y), y, w: d.r * 1.1, h: d.r * 1.5, blood: ink };
          if (side.height >= CUT_FROM && d.r >= DRIP_FROM_R && most > 0) st.drip = Math.max(DRIP_FOOT, y - run * most);
          return st;
        });
      }
    } else if (kind === "lumps" && scene.on) {
      const ink = blood();
      for (const wl of lumpWalls(m, scene)) {
        const { j, l, edge } = wl;
        put(edge.cell, edge.face, (side) => ({
          kind: "lump",
          ...base,
          seed: seed + 31 * (j + 1), // the floor's stream for the lump's bits (GO.lumps())
          u: uAt(edge.face, edge.cell, wl.x, wl.z),
          y: lumpY(wl, side.height),
          w: l.r,
          h: l.r,
          blood: ink,
          look: l.style,
        }));
      }
    } else if (kind === "scorch" || kind === "etch") {
      const top = kind === "scorch" ? CHAR_Y[0] + CHAR_Y[1] * (ks.get(i) ?? CHAR_LONE) : ETCH_TOP;
      for (const [ax, ay, face] of AROUND) {
        const cell: [number, number] = [col + ax, row + ay];
        const own = (seed ^ WALL_SALT ^ Math.imul(cell[0], 73856093) ^ Math.imul(cell[1], 19349663) ^ FACINGS.indexOf(face)) | 0;
        put(cell, face, () => ({ kind: kind === "scorch" ? "char" : "etch", ...base, seed: own, u: 0.5, y: top, w: 0.5, h: 0 }));
      }
    } else if (kind === "scuff") {
      const along = dx && dy ? (raised.has(`${col + dx},${row}`) ? "x" : raised.has(`${col},${row + dy}`) ? "y" : "") : dx ? "x" : dy ? "y" : "";
      if (!along) return;
      const cell: [number, number] = along === "x" ? [col + dx, row] : [col, row + dy];
      if (!raised.has(`${cell[0]},${cell[1]}`)) return;
      const face: Facing = along === "x" ? (dx > 0 ? "w" : "e") : dy > 0 ? "n" : "s";
      const w = rng(seed ^ WALL_SALT);
      const [u, y, wide, own] = [0.5 + (w() - 0.5) * 0.3, lerp(SCUFF_Y[0], SCUFF_Y[1], w()), lerp(SCUFF_W[0], SCUFF_W[1], w()), seedOf(w)];
      put(cell, face, () => ({ kind: "scuff", ...base, seed: own, u, y, w: wide / 2, h: 0.07 + wide * 0.1, ink: SCUFF_INK }));
    }
  });
  for (const [col, row, left, turns] of o.spills?.acid ?? []) {
    const alpha = ACID_ALPHA * (0.5 + (0.5 * left) / Math.max(1, turns));
    const ink = ACID_INK[o.light ? "light" : "dark"];
    for (const [ax, ay, face] of AROUND) {
      const cell: [number, number] = [col + ax, row + ay];
      put(cell, face, () => ({ kind: "acid", key: `acid:${col},${row}`, order: ground.length, fresh: false, seed: col * 131 + row, u: 0.5, y: ACID_TOP, w: 0.5, h: 0, alpha, ink }));
    }
  }
  return out;
}

/** What the dragged bodies left on the sides (map-3d-smears) in `placed`, after the marks' and the spills': one stain a side, that
 * grows as they touch it. One for a side the scene doesn't build is dropped. */
export function smearStains(placed: Map<string, Stain[]>, sides: Map<string, BuiltSide>, smears: LevelSmears, order: number): void {
  for (const [key, rev] of smears.sided()) {
    const side = sides.get(key);
    if (!side) continue;
    const [c, r] = key.split(",").map(Number);
    const stain: Stain = { kind: "smear", key: `smear:${key}`, order, fresh: false, seed: c * 131 + r, u: 0.5, y: side.height, w: 0.5, h: 0, rev, laid: (rows) => smears.side(key, rows) };
    const list = placed.get(key);
    if (list) list.push(stain);
    else placed.set(key, [stain]);
  }
}

/** A blood stain's colour `age` seconds after it arrived: the floor's ink of its mark (goreInks()). */
export function stainInk(style: MarkStyle, b: BloodInk, age: number): string {
  return goreInks(style, b.own, b.mat, b.env, b.aged).blood(age);
}

/** How long a fresh stain of `s` keeps moving or changing colour (s): a splash lands, runs and dries. */
function youngFor(s: Stain): number {
  return s.kind === "splash" || s.kind === "lump" ? Math.max(LAND_S + RUN_S, DRY_FROM_S + DRY_S) : LAND_S;
}

type G = CanvasRenderingContext2D;

function oval(g: G, x: number, y: number, rx: number, ry: number, rot = 0): void {
  if (rx <= 0 || ry <= 0) return;
  g.beginPath();
  g.ellipse(x, y, rx, ry, rot, 0, TAU);
  g.fill();
}

const rgba = (c: [number, number, number], a: number) => `rgba(${c.join(",")},${a})`;

function hexRgb(hex: string): [number, number, number] {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) || 0) as [number, number, number];
}

/** Stain `s` on `g` (cell units, y up from the side's foot) `age` seconds after it arrived. */
export function paintStain(g: G, s: Stain, style: MarkStyle, age: number, flesh = false): void {
  const r = rng(s.seed);
  if (s.kind === "splash" || s.kind === "lump") {
    const k = ease(clamp01(age / LAND_S));
    if (k <= 0) return;
    const b = s.blood!;
    const ink = flesh ? GO.NO_INK : stainInk(style, b, age);
    if (s.kind === "lump") {
      GO.drawLump(g, { x: s.u, y: s.y, r: s.w, ang: -Math.PI / 2, style: s.look ?? "splat" }, s.u, s.y, 0.5 + 0.5 * k, ink, b.mat, r);
      return;
    }
    g.fillStyle = ink;
    if (b.mat === "bone") {
      oval(g, s.u, s.y, s.w * 0.55 * k, s.h * 0.4 * k, r() * TAU); // no blood: a chip
      return;
    }
    if (b.mat === "ash") g.globalAlpha = 0.55;
    oval(g, s.u, s.y, s.w * k, s.h * k);
    const specks = 2 + Math.floor(r() * 2);
    for (let i = 0; i < specks; i++) {
      const [a, d] = [r() * TAU, s.w + 0.03 + r() * 0.08];
      const [rx, ry] = [0.012 + r() * 0.014, 0.012 + r() * 0.014].map((v) => v * SPECK_FAT * k);
      oval(g, s.u + Math.cos(a) * d, s.y + Math.sin(a) * d * 1.2, rx, ry);
    }
    if (s.drip !== undefined) {
      const p = clamp01((age - LAND_S) / RUN_S);
      const end = s.y - (s.y - s.drip) * ease(p);
      const foot = Math.max(s.w * 0.14, DRIP_W / 2);
      const top = Math.max(s.w * 0.4, foot);
      const x = (Math.min(1 / DRIP_W - 1, Math.floor(s.u / DRIP_W)) + 0.5) * DRIP_W;
      g.beginPath();
      g.moveTo(x - top, s.y);
      g.lineTo(x + top, s.y);
      g.lineTo(x + foot, (s.y + end) / 2);
      g.lineTo(x + foot, end);
      g.lineTo(x - foot, end);
      g.lineTo(x - foot, (s.y + end) / 2);
      g.closePath();
      g.fill();
      oval(g, x, end, foot * 1.8, foot * 2.2);
    }
    g.globalAlpha = 1;
    return;
  }
  if (s.kind === "char") {
    const soot = hexRgb(style.scorch);
    const grad = g.createLinearGradient(0, 0, 0, s.y + RAGGED);
    grad.addColorStop(0, rgba(soot, 0.9));
    grad.addColorStop(1, rgba(soot, 0));
    g.fillStyle = grad;
    g.beginPath();
    g.moveTo(0, 0);
    for (let i = 0; i <= 10; i++) g.lineTo(i / 10, s.y + (r() * 2 - 1) * RAGGED);
    g.lineTo(1, 0);
    g.closePath();
    g.fill();
    return;
  }
  if (s.kind === "etch") {
    const [bleach, pale, rim] = etchInks(style);
    for (let i = 0; i < 5; i++) {
      g.fillStyle = rgba(bleach, 0.22);
      oval(g, 0.1 + r() * 0.8, r() * s.y * 0.6, 0.12 + r() * 0.1, 0.06 + r() * 0.05);
    }
    const pocks = 7 + Math.floor(r() * 5);
    for (let i = 0; i < pocks; i++) {
      const [x, y, rr, rot] = [0.06 + r() * 0.88, 0.03 + r() * (s.y - 0.06), 0.02 + r() * 0.025, r() * TAU];
      g.fillStyle = rgba(rim, 0.75);
      oval(g, x, y, rr * 1.6, rr * 1.35, rot);
      g.fillStyle = rgba(pale, 0.7);
      oval(g, x - rr * 0.15, y + rr * 0.15, rr * 0.75, rr * 0.6, rot);
    }
    return;
  }
  if (s.kind === "acid") {
    g.fillStyle = rgba(hexRgb(s.ink ?? ACID_INK.dark), s.alpha ?? ACID_ALPHA);
    g.beginPath();
    g.moveTo(0, 0);
    for (let i = 0; i <= 8; i++) g.lineTo(i / 8, s.y + (r() * 2 - 1) * 0.015);
    g.lineTo(1, 0);
    g.closePath();
    g.fill();
    return;
  }
  // a scuff: a pale scrape, then two to four short cracks in it
  g.fillStyle = rgba(hexRgb(s.ink ?? SCUFF_INK), SCUFF_ALPHA);
  oval(g, s.u, s.y, s.w, s.h, (r() - 0.5) * 0.3);
  g.strokeStyle = CRACK_INK;
  g.lineWidth = 1 / STAIN_PX;
  const cracks = 2 + Math.floor(r() * 3);
  for (let i = 0; i < cracks; i++) {
    const [x, y, a, len] = [s.u + (r() - 0.5) * s.w * 1.4, s.y + (r() - 0.5) * s.h * 1.2, (r() - 0.5) * 0.8, s.w * (0.3 + r() * 0.5)];
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x + Math.cos(a) * len, y + Math.sin(a) * len);
    g.stroke();
  }
}

/** Whether `s` is of the floor's blood layer (the rest: soot, acid, scuffs), whose raster BLOOD_OPACITY scales. */
const isBlood = (s: Stain): boolean => s.kind === "splash" || s.kind === "lump";

/** The stain canvas: a slot a stained side, painted from placeStains()'s stains, read through the sides' `suv`. */
export class StainAtlas {
  readonly canvas: HTMLCanvasElement;
  private g: CanvasRenderingContext2D;
  private index = new Map<string, number>(); // each stained side's slot
  private sigs = new Map<string, string>(); // each slot's stains as last painted
  private born = new Map<string, number>(); // when each stain's mark arrived (ms; -Infinity: there as it is)
  private placed = new Map<string, Stain[]>();
  private tall = 0; // a slot's painted height (px): the tallest shape's
  private shelves = 0;
  private round = 0; // the node's, as last painted
  dropped = 0; // the stained sides past STAIN_SLOTS_MAX, left plain

  constructor(private make: MakeCanvas) {
    this.canvas = make(STAIN_WIDTH, 1);
    this.g = this.canvas.getContext("2d")!;
  }

  /** A slot's width with its gutters, and how many a shelf holds. */
  private get slotW(): number {
    return STAIN_PX + 2 * GUTTER;
  }
  private get perShelf(): number {
    return Math.floor(STAIN_WIDTH / this.slotW);
  }
  private get slotH(): number {
    return this.tall + 2 * GUTTER;
  }

  /** The stained sides and their slots. */
  get sides(): number {
    return this.placed.size;
  }
  get slots(): number {
    return this.index.size;
  }

  /** The stains to show (placeStains()'s) on sides at most `tallest` cells tall, at `now` (ms): slots given and
   * freed, the changed ones painted. `painted`: a pixel changed; `moved`: the slots moved (every `suv` again);
   * `resized`: the canvas changed its size (its texture made anew). */
  set(placed: Map<string, Stain[]>, tallest: number, style: MarkStyle, now: number, round = 0): { painted: boolean; moved: boolean; resized: boolean } {
    if (round !== this.round) this.sigs.clear(); // the blood on them is older
    this.round = round;
    let kept = placed;
    if (placed.size > STAIN_SLOTS_MAX) {
      const newest = (list: Stain[]) => Math.max(...list.map((s) => s.order));
      const order = [...placed].sort((a, b) => newest(b[1]) - newest(a[1])).slice(0, STAIN_SLOTS_MAX);
      kept = new Map(order);
    }
    this.dropped = placed.size - kept.size;
    // when each mark arrived: a fresh one now (once), any other as it is
    const keys = new Set<string>();
    for (const list of kept.values())
      for (const s of list) {
        keys.add(s.key);
        if (!this.born.has(s.key)) this.born.set(s.key, s.fresh ? now : -Infinity);
      }
    for (const k of [...this.born.keys()]) if (!keys.has(k)) this.born.delete(k);
    this.placed = kept;
    let moved = false;
    let resized = false;
    const tall = Math.ceil(STAIN_PX * Math.max(0.1, tallest));
    if (tall !== this.tall) {
      this.tall = tall;
      this.sigs.clear();
      moved = true;
    }
    // slots: the sides gone give theirs back, a new one takes the lowest free one
    for (const k of [...this.index.keys()])
      if (!kept.has(k)) {
        this.clearSlot(this.index.get(k)!);
        this.index.delete(k);
        this.sigs.delete(k);
        moved = true;
      }
    const used = new Set(this.index.values());
    let next = 0;
    for (const k of kept.keys()) {
      if (this.index.has(k)) continue;
      while (used.has(next)) next++;
      this.index.set(k, next);
      used.add(next);
      moved = true;
    }
    const most = Math.max(-1, ...used) + 1;
    let shelves = Math.max(1, this.shelves);
    while (shelves * this.perShelf < most) shelves *= 2;
    if (shelves !== this.shelves || this.canvas.height !== shelves * this.slotH) {
      this.shelves = shelves;
      this.canvas.height = shelves * this.slotH;
      this.sigs.clear();
      resized = moved = true;
    }
    return { painted: this.paint(style, now) || resized, moved, resized };
  }

  /** The slots whose stains changed or still move painted at `now`: whether any was. */
  paint(style: MarkStyle, now: number): boolean {
    let painted = false;
    for (const [k, list] of this.placed) {
      const young = this.youngList(list, now);
      const sig = JSON.stringify(list);
      if (!young && this.sigs.get(k) === sig) continue;
      this.sigs.set(k, young ? "" : sig);
      this.paintSlot(this.index.get(k)!, list, style, now);
      painted = true;
    }
    return painted;
  }

  /** Whether a stain still lands, runs or dries at `now`. */
  young(now: number): boolean {
    for (const list of this.placed.values()) if (this.youngList(list, now)) return true;
    return false;
  }

  private youngList(list: Stain[], now: number): boolean {
    return list.some((s) => {
      const born = this.born.get(s.key) ?? -Infinity;
      return born > -Infinity && (now - born) / 1000 < youngFor(s) + YOUNG_FRAME_MS / 1000;
    });
  }

  /** Slot `i`'s corner: its left and its painted area's top (px). */
  private corner(i: number): [number, number] {
    return [(i % this.perShelf) * this.slotW + GUTTER, Math.floor(i / this.perShelf) * this.slotH + GUTTER];
  }

  private clearSlot(i: number): void {
    const [x, y] = this.corner(i);
    this.g.setTransform(1, 0, 0, 1, 0, 0);
    this.g.clearRect(x - GUTTER, y - GUTTER, this.slotW, this.slotH);
  }

  private paintSlot(i: number, list: Stain[], style: MarkStyle, now: number): void {
    const g = this.g;
    this.clearSlot(i);
    const [x, y] = this.corner(i);
    g.save();
    g.beginPath();
    g.rect(x, y, STAIN_PX, this.tall);
    g.clip();
    const rows = Math.max(1, Math.ceil(this.tall / STAIN_PX)); // the raster's whole cells, its last one on the foot
    const top = y + this.tall - rows * STAIN_PX;
    const [w, h] = [POOL_PX, rows * POOL_PX];
    const r = new Rasters(w, h, this.make).place(POOL_PX, -POOL_PX, 0, h); // cell units, y up from the foot
    let laid: Smeared | null = null;
    for (const s of list) {
      if (s.laid) {
        laid = s.laid(rows);
        continue;
      }
      const born = this.born.get(s.key) ?? -Infinity;
      const age = born === -Infinity ? Infinity : Math.max(0, (now - born) / 1000);
      const wet = isBlood(s) && s.blood!.mat !== "bone" && s.blood!.mat !== "ash";
      r.add({ kind: wet ? "blood" : "solid", draw: (to) => paintStain(to, s, style, age), flesh: s.kind === "lump" ? (to) => paintStain(to, s, style, age, true) : undefined });
    }
    const picture = this.make(w, h);
    picture.getContext("2d")!.putImageData(toned(r, null, null, (list[0].seed % 997) * POOL_PX, 0, style.opacity, laid), 0, 0);
    g.imageSmoothingEnabled = false;
    g.drawImage(picture, x, top, STAIN_PX, rows * STAIN_PX);
    g.restore();
  }

  /** Side `side`'s point (`u` across, `y` over the floor) on the canvas as texture coordinates (v up, as the GPU
   * reads a canvas), null for a side with no slot. */
  suv(side: string, u: number, y: number): [number, number] | null {
    const i = this.index.get(side);
    if (i === undefined) return null;
    const [x, top] = this.corner(i);
    const py = top + this.tall - y * STAIN_PX;
    return [(x + u * STAIN_PX) / this.canvas.width, 1 - py / this.canvas.height];
  }
}
