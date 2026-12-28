// The ground marks as shapes (web-ground-layers): a map node's `ground` drawn as seeded shapes in cell units, a run
// of marks of one layer (blood or soot) into one offscreen image, cut away on the raised cells, laid on the map's
// under-image at the tileset's opacity in list order (the newest on top); the glow and the sheen on an over-image.
// A mark at or past the node's `fresh_from` (made by the change shown) whose key the node has never drawn arrives
// animated on the client's clock (`Ground.update()`); the marks there at the first draw, a mark scrolled back into the
// window or shown again on another level, and one made earlier off-screen show as they are.
// Blood ages by rounds (mark-ageing): a blood mark's settled colour is mixed toward AGED by the rounds since it was
// made (the node's `round` less the mark's) over AGE_ROUNDS; the client works it out, so an entry never changes on
// the wire (stacking-marks: the server appends marks, it never resends them). The settled marks at the head of the
// list are baked into one floor image per node (`Ground.compose()`), rebuilt at a new round, a pan, a zoom, a level. The shapes are the prototype's
// (openspec/changes/archive/2026-11-05-web-ground-layers/prototype.html).
// Drawn as a mosaic of characters (mosaic-effects): the shapes rastered at the mosaic's resolution and turned into
// block, shade and braille characters (mosaic.ts), as the creature figures are.
// Marks meet the liquids (liquid-surfaces): every layer is cut away on the node's `liquid` cells as on the raised ones,
// and so are the glow, the sparks and the sheen, so no mark settles on water or lava; a mark that arrives with its shape
// over a liquid gets a short treatment made from that part of its shape (Treatment: a cloud, steam, a sizzle).
// prefers-reduced-motion is never read: the user wants the effects whatever the system says.
// The gore effects (gore-effects, gore.ts) come through the same shapes, clusters and caches: with the map's `gore`
// flag on (setGore()) a mark's gore fields shape it (a spray's cut, its overkill, the stuff it is made of), the gore
// kinds are drawn, heat and cold change how fast blood dries, a raised cell stops a spray's drops at its edge, and a
// pool by the water feeds clouds into it; with the flag off every mark is drawn as before and a gore kind is not.
// Marks meet the shallow wet floors (wet-surfaces, wet.ts): a shape is cut along the film's soft edge (not its
// cells), and its part on the puddle is drawn again treated (WetFx: blooming in water, beading on oil), stepped while
// young and then kept as any settled mark (in the floor, its characters cached); the film is laid over them last.
// What the dragged bodies laid (map-3d-smears, map3d/smears.ts) is a layer over the floor (smearlayer.ts), and what they wiped is
// cut out of a cluster's raster; a wiped cell bakes the floor again, the clusters that keep their blood from the cache.

import * as GO from "./gore";
import { type Bled, blitCells, type Lying, POOL_PX, PooledFloor } from "./onepool";
import { Field, Gpu, MosaicPass, QUAD_VS, bind, glsl, maskTexture } from "./gpu";
import { RX, RY, drawInked, mosaicOfImage, type Inked } from "./mosaic";
import type { LevelSmears } from "./map3d/smears";
import { SmearLayer, type SmearPlace } from "./smearlayer";
import { FILM, WET_KINDS, WetSurface, vnoise, type WetField, type WetKind } from "./wet";
import { ACID_FILM, AcidSurface, FADE_IN_MS, FADE_OUT_MS, drawBubbles, fizzAt, type SpillsField } from "./acid";

/** A mark on the wire: its column and row in the node's cells, kind, seed, direction, origin (-1: none), `round`
 * (the round it was made in, mark-ageing) and `blood` (a blood mark's own colour, the bleeder's sheet's: lighter
 * fresh, darker dried; "" or missing: the style's). Whether it is fresh is the node's `fresh_from`. */
export type GroundMark = [number, number, string, number, number, number, number, number, number, string?, GO.GoreFields?];
/** The tileset's look of the marks: the layers' opacity and the colours the blood and the soot shift toward. */
export interface MarkStyle {
  opacity: number;
  blood: string;
  scorch: string;
}
/** A canvas of `w` x `h` device pixels (document.createElement in the page, another in the tests). */
export type MakeCanvas = (w: number, h: number) => HTMLCanvasElement;
/** Where the node's cells are on the canvas: a cell's size and the first cell's corner, in device pixels. */
export interface Place {
  w: number;
  h: number;
  ox: number;
  oy: number;
}
/** A cell's box in device pixels, rounded as the map's cells are (MapCanvas.cellRect()). */
export type CellRect = (col: number, row: number) => [number, number, number, number];
/** A scorch's light for the fog over it: its centre and radius in cells, its strength now. */
export type Glow = [number, number, number, number];

type G = CanvasRenderingContext2D;
type Layer = "blood" | "soot" | "grit";
interface Shape {
  layer: Layer;
  keys: string[];
  fresh: boolean[]; // per key: that mark is at or past the node's `fresh_from`
  under(g: G, age: number): void;
  over?(g: G, age: number): void;
  flesh?(g: G, age: number): void; // of its under-shape, the pieces of flesh alone (the 3D scene's: onepool.ts)
  solid?: boolean; // blood that is no liquid: bone's chips, ash
  light?: [number, number, number]; // a burst's centre and glow radius, which lights the fog while it glows
  own?: string; // a blood shape's own colour (a sheet's), which its cloud in the water takes
  settle?: number; // its under-shape's own settling time (s), when not its layer's (blood drying slower on the ice)
  reach?: number; // how many cells past its own it draws (its box's margin), when more than REACH (an overkill's spray)
}
/** A shape with the cells of its marks and their signature (the marks on the wire less `fresh`, their cells and
 * origin from its first cell's: the same shape panned has the same; a cluster's cache key adds where it lies in its
 * box). */
export interface Located extends Shape {
  cells: [number, number][];
  sig: string;
}
interface Placed extends Located {
  born: number; // ms on the client's clock; -Infinity: there at the first draw
  id: string; // its keys, cells and signature: what the floor compares (Ground.compose())
}

/** A node's liquid cells (its `liquid` field): by liquid, [col, row] in its own cells. */
export interface LiquidCells {
  water?: [number, number][];
  lava?: [number, number][];
}

export const SEEN_MAX = 4096; // the mark keys a node remembers having drawn, past every key in the window
export const YOUNG_S = 10; // a map repaints on every display frame while a mark is younger than this
export const GLOW_S = 4; // a glow's last second
export const BLOOD_OPACITY = 0.92; // blood's layer over the tileset's opacity
const TAU = Math.PI * 2;
const DIRECTED = new Set(["drip", "spray"]);
const GORE_DIRECTED = new Set(["drip", "spray", "lumps", "smear", "track", "splash", "smudge"]); // with the flag on
const NO_ORIGIN = -1;
// the prototype's colours, for the tileset's default `blood` and `scorch`; another tileset's shift them alike
const BLOOD_BASE: RGB = [0x6a, 0x0d, 0x0d];
const SCORCH_BASE: RGB = [0x06, 0x04, 0x03];
const FRESH: RGB = [150, 14, 22];
const DRIED: RGB = [78, 8, 12];
export const AGED: RGB = [42, 24, 16]; // mark-ageing: blood's settled colour is mixed toward this ...
export const AGE_ROUNDS = 12; // ... by the rounds since it was made over this (all the way from then on)
// the kinds a blood mark can be (mark-ageing), when its material is blood
const AGEING = new Set(["drip", "blood", "spray", "pool", "lumps", "smear", "track", "splash", "splat", "smudge", "stain"]);
// a sheet's own blood: fresh and dried are that colour scaled by these (the prototype's FRESH and DRIED over its base,
// in brightness), so black oil stays black and green blood green
const OWN_FRESH = 1.41;
const OWN_DRIED = 0.74;
const OWN_CLOUD = 1.3; // the same for its cloud in the water (TREATMENTS' ink over the default blood, in brightness)
export const DRY_FROM_S = 0.5; // blood starts drying half a second in, dried 7 s later
export const DRY_S = 7;
export const POOL_S = 2.4;

type RGB = [number, number, number];
const ease = (t: number) => 1 - Math.pow(1 - t, 3);
const clamp01 = (t: number) => Math.max(0, Math.min(1, t));

/** mulberry32: a seeded stream of numbers in [0, 1). */
export function rng(seed: number): () => number {
  let s = seed | 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function rgbOf(hex: string): RGB {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) || 0) as RGB;
}

/** A colour of the prototype's shifted by how far the tileset's colour is from the default one. */
function shifted(c: RGB, shift: RGB): RGB {
  return c.map((v, i) => Math.max(0, Math.min(255, v + shift[i]))) as RGB;
}

const rgb = (c: RGB, alpha?: number) => (alpha === undefined ? `rgb(${c.join(",")})` : `rgba(${c.join(",")},${alpha})`);

function between(a: RGB, b: RGB, k: number): RGB {
  return a.map((v, i) => Math.round(v + (b[i] - v) * k)) as RGB;
}

/** The share of the way toward AGED blood mark `m` is on a node of round `round` (mark-ageing): its rounds since it
 * was made over AGE_ROUNDS (a mark of round 0 on a node of round 1 or more: an older fight's, all the way); 0 for a
 * mark that isn't blood (another kind, another material). */
export function ageOf(m: GroundMark, round: number): number {
  const f = GO.fieldsOf(m);
  if (!AGEING.has(m[2]) || (f.gore && f.gore !== "blood")) return 0;
  const made = typeof m[8] === "number" ? m[8] : 0;
  const rounds = made === 0 && round >= 1 ? AGE_ROUNDS : Math.max(0, Math.min(AGE_ROUNDS, round - made));
  return rounds / AGE_ROUNDS;
}

/** Blood's colour `d` of the way dried from `fresh` to `dried`, then aged `k` of the way toward AGED: the ageing
 * follows the drying, so a mark still arriving is aged only as far as it has dried. */
function dryAged(fresh: RGB, dried: RGB, d: number, k: number): string {
  const c = between(fresh, dried, d);
  return rgb(k > 0 ? between(c, AGED, k * d) : c);
}

/** The colours of one style: blood, fresh to dried, and the soot's. */
interface Inks {
  blood(age: number): string;
  soot: RGB;
}

/** The inks of a blood mark with the gore flag on: `mat` (a sheet's `gore`) gives its colours (ichor and oil take
 * `own`, a sheet's blood colour, when there is one); by a fire (`env` heat) it dries HEAT_RATE times faster toward
 * CHAR, on the ice COLD_RATE times as fast. `rate` is how fast it dries. */
export function goreInks(style: MarkStyle, own: string | undefined, mat: string, env: string, aged = 0): Inks & { rate: number } {
  const k = mat ? 0 : aged; // only blood ages (mark-ageing)
  const base = inks(style, mat === "bone" || mat === "ash" ? undefined : own, k);
  let [fresh, dried]: (RGB | null)[] = GO.MATERIALS[mat] && !(own && (mat === "ichor" || mat === "oil")) ? GO.MATERIALS[mat] : [null, null];
  if (!fresh && own && mat !== "bone" && mat !== "ash") {
    const o = rgbOf(own);
    [fresh, dried] = [o.map((v) => Math.min(255, Math.round(v * OWN_FRESH))) as RGB, o.map((v) => Math.round(v * OWN_DRIED)) as RGB];
  }
  const rate = env === "heat" ? GO.HEAT_RATE : env === "cold" ? GO.COLD_RATE : 1;
  if (!fresh) {
    if (rate === 1) return { ...base, rate };
    const b = rgbOf(style.blood).map((v, i) => v - BLOOD_BASE[i]) as RGB;
    [fresh, dried] = [FRESH, DRIED].map((c) => shifted(c, b));
  }
  if (env === "heat") dried = GO.CHAR;
  const [f, d] = [fresh, dried!];
  const dry = (age: number) => clamp01((age * rate - DRY_FROM_S) / DRY_S);
  return { blood: (age) => dryAged(f, d, dry(age), k), soot: base.soot, rate };
}

/** The inks of `style`; with `own` (a sheet's blood colour) the blood is that colour, lighter fresh, darker dried;
 * `aged`: the share of the way the dried colour goes toward AGED (ageOf()). */
function inks(style: MarkStyle, own?: string, aged = 0): Inks {
  const b = rgbOf(style.blood).map((v, i) => v - BLOOD_BASE[i]) as RGB;
  const s = rgbOf(style.scorch).map((v, i) => v - SCORCH_BASE[i]) as RGB;
  const scaled = (k: number) => rgbOf(own!).map((v) => Math.min(255, Math.round(v * k))) as RGB;
  const [fresh, dried] = own ? [scaled(OWN_FRESH), scaled(OWN_DRIED)] : [FRESH, DRIED].map((c) => shifted(c, b));
  const dry = (age: number) => clamp01((age - DRY_FROM_S) / DRY_S);
  return {
    blood: (age) => dryAged(fresh, dried, dry(age), aged),
    soot: shifted([8, 5, 3], s),
  };
}

function circ(g: G, x: number, y: number, r: number): void {
  if (r <= 0) return;
  g.beginPath();
  g.arc(x, y, r, 0, TAU);
  g.fill();
}

function oval(g: G, x: number, y: number, rx: number, ry: number, rot: number): void {
  if (rx <= 0 || ry <= 0) return;
  g.beginPath();
  g.ellipse(x, y, rx, ry, rot, 0, TAU);
  g.fill();
}

// ------------------------------------------------------------------------------------------------ the shapes

function drip(r: () => number, c: [number, number], dir: [number, number], ink: Inks): Shape["under"] {
  const an = dir[0] || dir[1] ? Math.atan2(dir[1], dir[0]) : r() * TAU;
  const n = 2 + Math.floor(r() * 2);
  const drops = Array.from({ length: n }, (_, i) => {
    const s = -0.35 + ((i + r() * 0.6) * 0.7) / n;
    const j = (r() - 0.5) * 0.26;
    const big = r() < 0.16;
    const rr = (0.05 + r() * 0.05) * (big ? 1.9 : 1);
    const sats = big
      ? Array.from({ length: 2 + Math.floor(r() * 2) }, () => [an + (r() - 0.5) * 1.2, rr + 0.06 + r() * 0.14, 0.018 + r() * 0.02])
      : [];
    return { x: c[0] + Math.cos(an) * s - Math.sin(an) * j, y: c[1] + Math.sin(an) * s + Math.cos(an) * j, rr, sats, dt: i * 0.08 };
  });
  return (g, a) => {
    for (const d of drops) {
      const b = a - d.dt;
      if (b < 0) continue;
      const q = ease(clamp01(b / 0.12));
      g.fillStyle = ink.blood(b);
      oval(g, d.x, d.y, d.rr * 1.35 * q, d.rr * q, an);
      for (const [sa, sd, sr] of d.sats) circ(g, d.x + Math.cos(sa) * sd, d.y + Math.sin(sa) * sd, sr * q);
    }
  };
}

/** A spray's drops `q` of the way out (1: landed) as [x, y, rx, ry, rotation], and its main splash. `big` scales the
 * count and, flattening past today's most (GO.coneReach()), the reach (an overkill's, gore on); with `edge` (gore on: the raised cells) a drop whose way out crosses
 * a raised cell stops at its edge, wider along it. Without either, today's spray. */
export function sprayDrops(r: () => number, c: [number, number], dir: [number, number], big = 1, edge: Set<string> | null = null) {
  const aimed = !!(dir[0] || dir[1]);
  const base = aimed ? Math.atan2(dir[1], dir[0]) : r() * TAU;
  const spread = aimed ? 0.55 : 2.2;
  const len = Math.hypot(dir[0], dir[1]) || 1;
  const o: [number, number] = aimed ? [c[0] - (dir[0] / len) * 0.62, c[1] - (dir[1] / len) * 0.62] : c; // the struck one
  const main = Array.from({ length: 6 }, () => [(r() - 0.5) * 0.26, (r() - 0.5) * 0.26, 0.09 + r() * 0.11]);
  const far = GO.coneReach(big);
  const drops = Array.from({ length: Math.round(26 * big) }, () => {
    const an = base + (r() + r() + r() - 1.5) * spread;
    const dist = ((aimed ? 0.4 : 0.15) + Math.pow(r(), 1.6) * 1.7) * far;
    return [an, dist, 0.11 * (1 - dist / (2.4 * far)) + 0.02, 1 + dist * 0.8];
  });
  const at = (q: number): [number, number, number, number, number][] =>
    drops.map(([an, dist, rr, st]) => {
      const [x, y] = [o[0] + Math.cos(an) * dist * q, o[1] + Math.sin(an) * dist * q];
      if (edge) {
        const [ex, ey, hit] = GO.toEdge(o[0], o[1], x, y, edge);
        if (hit) return [ex, ey, rr * 1.1, rr * 1.5, an]; // flattened against the wall: wider along its edge
      }
      return [x, y, rr * st, rr, an];
    });
  // the landed drops a raised cell stopped (the 3D view's splashes on its side, map3d/stains.ts): the `i`th drop, where
  // it stopped, its radius, its flight from the origin, the cell and the side it hit
  const walls = (): WallDrop[] =>
    edge
      ? drops.flatMap(([an, dist, rr], i) => {
          const [ex, ey, hit] = GO.edgeOf(o[0], o[1], o[0] + Math.cos(an) * dist, o[1] + Math.sin(an) * dist, edge);
          return hit ? [{ i, x: ex, y: ey, r: rr, d: Math.hypot(ex - o[0], ey - o[1]), ...hit }] : [];
        })
      : [];
  return { main, at, origin: o, walls };
}

/** A spray's drop a raised cell stopped (sprayDrops()'s `walls()`). */
export interface WallDrop extends GO.Edge {
  i: number;
  x: number;
  y: number;
  r: number;
  d: number;
}

/** The cone a spray mark's drops are drawn from with the gore flag on (goreShape()): the seed of its stream, its centre,
 * direction and scale, and its material ("" for blood); a blade's cone has a seed of its own. */
export function sprayCone(m: GroundMark, scene: GO.GoreScene): { seed: number; c: [number, number]; dir: [number, number]; big: number; mat: string } {
  const [col, row, , seed, dx, dy] = m;
  const f = GO.fieldsOf(m);
  const mat = f.gore && f.gore !== "blood" ? f.gore : "";
  const blade = (f.cut === "slash" || f.cut === "stab") && mat !== "bone";
  return { seed: blade ? seed ^ BLADE_SALT : seed, c: [col + 0.5, row + 0.5], dir: [dx, dy], big: GO.coneScale(f, GO.capsOf(scene)), mat };
}
const BLADE_SALT = 0x5bd1; // a blade's cone is drawn from the mark's seed xor this (its cast-off or spurts the seed's own)

/** How many cells past its own a spray scaled by `big` reaches (sprayDrops(): its farthest drop, on either axis, and
 * its size): REACH at 1, more for an overkill's or a heavy blow's, whose drops a box of REACH cut away.
 * Past CONE_FLAT a drop's streak, longer the farther it flies, takes a little more. */
export function sprayReach(big: number): number {
  const far = GO.coneReach(big);
  return Math.max(REACH, Math.ceil(2.1 * far - 0.7 + 0.06 * Math.max(0, far - GO.CONE_FLAT)));
}

export const BONE_CHIPS = 9; // bone's spray: chips of its first drops only, no blood
export const ASH_ALPHA = 0.55; // ash's spray: drawn this faint

/** A spray's shape: its main splash and its cone's drops flying out until GO.CONE_LAND_S; `airborne` (the 3D view's,
 * Ground.airborne): the drops drawn only once landed, the scene flying them (map3d/vfx/gore.ts). */
function spray(r: () => number, c: [number, number], dir: [number, number], ink: Inks, big = 1, edge: Set<string> | null = null, mat = "", airborne = false): Pick<Shape, "under" | "over" | "reach"> {
  const { main, at } = sprayDrops(r, c, dir, big, edge);
  return {
    reach: sprayReach(big),
    under(g, a) {
      const q = ease(clamp01(a / GO.CONE_LAND_S));
      const q2 = ease(clamp01(a / 0.15));
      const flying = airborne && a < GO.CONE_LAND_S;
      g.fillStyle = ink.blood(a);
      if (mat === "bone") {
        if (!flying) for (const [x, y, rx, ry, an] of at(q).slice(0, BONE_CHIPS)) oval(g, x, y, rx * 0.55, ry * 0.4, an); // no blood: chips
        return;
      }
      if (mat === "ash") g.globalAlpha = ASH_ALPHA;
      for (const [dx, dy, rr] of main) circ(g, c[0] + dx, c[1] + dy, rr * q2);
      if (!flying) for (const [x, y, rx, ry, an] of at(q)) oval(g, x, y, rx, ry, an);
      g.globalAlpha = 1;
    },
    over(g, a) {
      const q2 = ease(clamp01(a / 0.15));
      g.fillStyle = "rgba(255,225,225,0.08)";
      oval(g, c[0] - 0.06, c[1] - 0.07, 0.1 * q2, 0.04 * q2, -0.4);
    },
  };
}

function lobes(r: () => number, c: [number, number], n: number, wide: number, high: number, size: number, ink: Inks, grow: number) {
  const ls = Array.from({ length: n }, () => [(r() - 0.5) * wide + (n > 6 ? 0.12 : 0), (r() - 0.5) * high, size + r() * size]);
  return (g: G, a: number) => {
    const p = 1 - Math.pow(1 - clamp01(a / grow), 3);
    const sp = n > 6 ? 0.4 + 0.6 * p : p;
    g.fillStyle = ink.blood(a);
    for (const [dx, dy, rr] of ls) circ(g, c[0] + dx * sp, c[1] + dy * sp, rr * p);
  };
}

function scorchCore(g: G, c: [number, number], rad: number, al: number, s: RGB): void {
  if (rad <= 0) return;
  const gr = g.createRadialGradient(c[0], c[1], 0, c[0], c[1], rad);
  const lo = s.map((v) => Math.max(0, v - 4)) as RGB;
  gr.addColorStop(0, rgb(lo, al));
  gr.addColorStop(0.5, rgb(lo, al * 0.85));
  gr.addColorStop(0.85, rgb(s, al * 0.35));
  gr.addColorStop(1, rgb(s, 0));
  g.fillStyle = gr;
  circ(g, c[0], c[1], rad);
}

function softBlob(g: G, x: number, y: number, r: number, al: number, s: RGB): void {
  if (r <= 0) return;
  const gr = g.createRadialGradient(x, y, 0, x, y, r);
  gr.addColorStop(0, rgb(s, al));
  gr.addColorStop(0.6, rgb(s, al * 0.6));
  gr.addColorStop(1, rgb(s, 0));
  g.fillStyle = gr;
  circ(g, x, y, r);
}

/** A glow's strength `a` seconds in: up to 1 at GLOW_PEAK_S, then exp(-1.3 t). */
export function glowAt(a: number): number {
  if (a < 0 || a > GLOW_S) return 0;
  return a < 0.15 ? a / 0.15 : Math.exp(-(a - 0.15) * 1.3);
}

function glow(g: G, c: [number, number], radius: number, a: number, k: number): void {
  const strength = glowAt(a) * k;
  if (strength <= 0) return;
  const gr = g.createRadialGradient(c[0], c[1], 0, c[0], c[1], radius);
  gr.addColorStop(0, `rgba(255,170,70,${strength})`);
  gr.addColorStop(0.45, `rgba(255,100,25,${0.45 * strength})`);
  gr.addColorStop(1, "rgba(255,60,10,0)");
  g.globalCompositeOperation = "lighter";
  g.fillStyle = gr;
  circ(g, c[0], c[1], radius);
  g.globalCompositeOperation = "source-over";
}

function soot(r: () => number, rad: number, n: number): number[][] {
  return Array.from({ length: n }, () => {
    const a = r() * TAU;
    const dd = rad * (0.55 + r() * 0.5);
    return [Math.cos(a) * dd, Math.sin(a) * dd, 0.08 + r() * 0.26 * rad, 0.25 + r() * 0.3];
  });
}

/** A fire's burst round `c` of radius `rad`: soot, streaks, flecks, ash and embers; a glow, with `sparks`. */
function burst(r: () => number, c: [number, number], rad: number, ink: Inks, sparks: boolean, k: number): Shape {
  const s = ink.soot;
  const blobs = soot(r, rad, 46);
  const rays = Array.from({ length: 14 }, () => [r() * TAU, rad * (0.3 + r() * 0.2), rad * (1.05 + r() * 0.6), 0.03 + r() * 0.06]);
  const flecks = Array.from({ length: 16 }, () => {
    const a = r() * TAU;
    const dd = rad * (1.1 + r() * 0.9);
    return [c[0] + Math.cos(a) * dd, c[1] + Math.sin(a) * dd, 0.04 + r() * 0.09];
  });
  const ash = Array.from({ length: 70 }, () => {
    const a = r() * TAU;
    const dd = rad * Math.sqrt(r()) * 0.95;
    return [c[0] + Math.cos(a) * dd, c[1] + Math.sin(a) * dd, 0.015 + r() * 0.03, r() < 0.45 ? 1 : 0];
  });
  const embers = Array.from({ length: 9 }, () => {
    const a = r() * TAU;
    const dd = rad * Math.sqrt(r()) * 0.6;
    return [c[0] + Math.cos(a) * dd, c[1] + Math.sin(a) * dd, 0.02 + r() * 0.025];
  });
  const sparked = sparks ? Array.from({ length: 34 }, () => [r() * TAU, 0.5 + r() * 1.6, 0.6 + r() * 2.2, r() * TAU]) : [];
  return {
    layer: "soot",
    keys: [],
    fresh: [],
    light: sparks ? [c[0], c[1], rad * 2.2] : undefined,
    under(g, a) {
      const p = ease(clamp01(a / 0.35));
      scorchCore(g, c, rad * p, 0.9, s);
      for (const [x, y, rr, al] of blobs) softBlob(g, c[0] + x * p, c[1] + y * p, rr * p * 1.5, al * p, s);
      g.globalAlpha = 0.5 * p;
      g.strokeStyle = rgb(s);
      g.lineCap = "round";
      for (const [an, r0, r1, w] of rays) {
        g.lineWidth = w;
        g.beginPath();
        g.moveTo(c[0] + Math.cos(an) * r0 * p, c[1] + Math.sin(an) * r0 * p);
        g.lineTo(c[0] + Math.cos(an) * r1 * p, c[1] + Math.sin(an) * r1 * p);
        g.stroke();
      }
      g.globalAlpha = 0.7 * p;
      g.fillStyle = rgb(s);
      for (const [x, y, rr] of flecks) circ(g, x, y, rr);
      for (const [x, y, rr, light] of ash) {
        g.fillStyle = light ? "rgb(110,100,90)" : "rgb(40,30,22)";
        g.globalAlpha = (light ? 0.35 : 0.6) * p;
        circ(g, x, y, rr);
      }
      g.fillStyle = "rgb(120,44,14)";
      g.globalAlpha = 0.6 * p;
      for (const [x, y, rr] of embers) circ(g, x, y, rr);
      g.globalAlpha = 1;
    },
    over(g, a) {
      glow(g, c, rad * 2.2, a, k);
      if (!sparked.length) return;
      g.globalCompositeOperation = "lighter";
      for (const [an, sp, life, ph] of sparked) {
        if (a > life) continue;
        const t = a / life;
        const fl = 0.5 + 0.5 * Math.sin(a * 25 + ph);
        const x = c[0] + Math.cos(an) * sp * Math.sqrt(t) * 1.2;
        const y = c[1] + Math.sin(an) * sp * Math.sqrt(t) * 1.2 - t * 0.6;
        g.fillStyle = `rgba(255,${140 + Math.round(80 * fl)},60,${(1 - t) * 0.9})`;
        circ(g, x, y, 0.03 + 0.03 * fl);
      }
      g.globalCompositeOperation = "source-over";
    },
  };
}

function singe(r: () => number, cell: [number, number], ink: Inks): Shape {
  const c: [number, number] = [cell[0] + (r() - 0.5) * 0.3, cell[1] + (r() - 0.5) * 0.3];
  const rad = 0.42 + r() * 0.12;
  const blobs = soot(r, rad, 9);
  const s = ink.soot;
  return {
    layer: "soot",
    keys: [],
    fresh: [],
    under(g, a) {
      const p = ease(clamp01(a / 0.3));
      scorchCore(g, c, rad * p, 0.82, s);
      for (const [x, y, rr, al] of blobs) softBlob(g, c[0] + x * p, c[1] + y * p, rr * p * 1.5, al * p, s);
    },
    over(g, a) {
      glow(g, c, 0.85, a, 0.55);
    },
  };
}

/**
 * An area's scorch (web-fire-areas): one stain over the area's own `cells`, darker toward `origin` (1 - distance /
 * (extent + 1)), its streaks pointing away from the origin, clipped to the cells feathered by FEATHER; a glow over
 * the cells, with sparks, that lights the fog.
 */
function areaScorch(r: () => number, cells: [number, number][], origin: [number, number], ink: Inks): Shape {
  const s = ink.soot;
  const dist = (c: [number, number]) => Math.max(Math.abs(c[0] - origin[0]), Math.abs(c[1] - origin[1]));
  const extent = Math.max(1, ...cells.map(dist));
  const o: [number, number] = [origin[0] + 0.5, origin[1] + 0.5];
  const per = cells.map((cell) => {
    const c: [number, number] = [cell[0] + 0.5, cell[1] + 0.5];
    const k = 1 - dist(cell) / (extent + 1);
    const away = cell[0] === origin[0] && cell[1] === origin[1] ? r() * TAU : Math.atan2(c[1] - o[1], c[0] - o[0]);
    const blobs = Array.from({ length: 6 }, () => [c[0] + (r() - 0.5) * 0.9, c[1] + (r() - 0.5) * 0.9, 0.45 + r() * 0.35, 0.22 + r() * 0.28]);
    const streaks = Array.from({ length: r() < 0.7 ? 2 : 1 }, () => {
      const an = away + (r() - 0.5) * 0.5;
      const x = c[0] + (r() - 0.5) * 0.6;
      const y = c[1] + (r() - 0.5) * 0.6;
      const len = 0.35 + r() * 0.55;
      return [x, y, x + Math.cos(an) * len, y + Math.sin(an) * len, 0.03 + r() * 0.05];
    });
    const ash = Array.from({ length: 5 }, () => [c[0] + (r() - 0.5) * 0.9, c[1] + (r() - 0.5) * 0.9, 0.015 + r() * 0.03, r() < 0.45 ? 1 : 0]);
    const ember = r() < 0.3 ? [c[0] + (r() - 0.5) * 0.6, c[1] + (r() - 0.5) * 0.6, 0.02 + r() * 0.025] : null;
    return { c, k, blobs, streaks, ash, ember };
  });
  const sparked = Array.from({ length: Math.min(40, 6 + cells.length) }, () => {
    const cell = cells[Math.floor(r() * cells.length)];
    return [cell[0] + 0.2 + r() * 0.6, cell[1] + 0.2 + r() * 0.6, r() * TAU, 0.3 + r() * 0.9, 0.6 + r() * 2.2, r() * TAU];
  });
  const mid: [number, number] = [
    cells.reduce((sum, c) => sum + c[0] + 0.5, 0) / cells.length,
    cells.reduce((sum, c) => sum + c[1] + 0.5, 0) / cells.length,
  ];
  const clip = (g: G) => {
    g.beginPath();
    for (const [x, y] of cells) g.rect(x - FEATHER, y - FEATHER, 1 + 2 * FEATHER, 1 + 2 * FEATHER);
    g.clip();
  };
  return {
    layer: "soot",
    keys: [],
    fresh: [],
    light: [mid[0], mid[1], extent * 0.9 + 1],
    under(g, a) {
      const p = ease(clamp01(a / 0.35));
      if (p <= 0) return;
      g.save();
      clip(g);
      for (const { c, k, blobs } of per) {
        scorchCore(g, c, 0.8, 0.45 * k * p, s);
        for (const [x, y, rr, al] of blobs) softBlob(g, x, y, rr, al * k * p, s);
      }
      g.strokeStyle = rgb(s);
      g.lineCap = "round";
      for (const { k, streaks } of per) {
        g.globalAlpha = 0.5 * k * p;
        for (const [x0, y0, x1, y1, w] of streaks) {
          g.lineWidth = w;
          g.beginPath();
          g.moveTo(x0, y0);
          g.lineTo(x0 + (x1 - x0) * p, y0 + (y1 - y0) * p);
          g.stroke();
        }
      }
      for (const { k, ash, ember } of per) {
        for (const [x, y, rr, light] of ash) {
          g.fillStyle = light ? "rgb(110,100,90)" : "rgb(40,30,22)";
          g.globalAlpha = (light ? 0.35 : 0.6) * p * (0.5 + 0.5 * k);
          circ(g, x, y, rr);
        }
        if (ember) {
          g.fillStyle = "rgb(120,44,14)";
          g.globalAlpha = 0.6 * p;
          circ(g, ember[0], ember[1], ember[2]);
        }
      }
      g.globalAlpha = 1;
      g.restore();
    },
    over(g, a) {
      if (a > GLOW_S) return; // the glow and the sparks are over
      g.save();
      clip(g);
      for (const { c, k } of per) glow(g, c, 0.95, a, 0.5 * (0.4 + 0.6 * k));
      g.globalCompositeOperation = "lighter";
      for (const [x0, y0, an, sp, life, ph] of sparked) {
        if (a > life) continue;
        const t = a / life;
        const fl = 0.5 + 0.5 * Math.sin(a * 25 + ph);
        const x = x0 + Math.cos(an) * sp * Math.sqrt(t) * 0.5;
        const y = y0 + Math.sin(an) * sp * Math.sqrt(t) * 0.5 - t * 0.5;
        g.fillStyle = `rgba(255,${140 + Math.round(80 * fl)},60,${(1 - t) * 0.9})`;
        circ(g, x, y, 0.03 + 0.03 * fl);
      }
      g.globalCompositeOperation = "source-over";
      g.restore();
    },
  };
}

/** With the gore flag on, the shape of mark `m` (the `i`th of `ground`): a gore kind's, or a blood mark shaped by its
 * gore fields, its material and where it lies; null: nothing to draw (a pool under a char, a smudge on a clean
 * floor); undefined: the mark is drawn as today. */
function goreShape(
  m: GroundMark,
  i: number,
  ground: GroundMark[],
  style: MarkStyle,
  scene: GO.GoreScene,
  charredAt: Set<string>,
  base: { keys: string[]; fresh: boolean[]; own?: string },
  aged = 0,
  airborne = false,
): Shape | null | undefined {
  const [col, row, kind, seed, dx, dy] = m;
  const f = GO.fieldsOf(m);
  const mat = f.gore && f.gore !== "blood" ? f.gore : "";
  const env = GO.envOf(scene, col, row);
  const r = rng(seed);
  const c: [number, number] = [col + 0.5, row + 0.5];
  const dir: [number, number] = GORE_DIRECTED.has(kind) ? [dx, dy] : [0, 0];
  const ink = goreInks(style, m[9] || undefined, mat, env, aged);
  const blood = (a: number) => ink.blood(a);
  const settle = ink.rate !== 1 ? (DRY_FROM_S + DRY_S) / ink.rate : undefined;
  const stain = { layer: "blood" as const, ...base, settle, solid: mat === "bone" || mat === "ash" };
  const plain = !mat && env === "";
  const caps = GO.capsOf(scene);
  switch (kind) {
    case "spray": {
      // a harder blow (share: its damage over the target's max HP) draws more blood, a kill past the death line (over)
      // a bigger cone; a blade's cast-off or a stab's spurts lie over a cone of their own (its own seed): alone, their
      // thin drops mostly fell through the mosaic (a braille dot or nothing), the bloodiest blows the cleanest
      const target = GO.targetOf(c, dir, scene.raised);
      const big = GO.coneScale(f, caps);
      const cut = f.cut === "slash" ? GO.castoff : f.cut === "stab" ? GO.fountain : null;
      if (cut && mat !== "bone") {
        const blade = cut(r, target, dir, blood, GO.heavyScale(f.share, caps), airborne);
        const { under: cone, reach } = spray(rng(seed ^ BLADE_SALT), c, dir, ink, big, scene.raised, mat, airborne);
        return { ...stain, reach, under: (g, a) => (cone(g, a), blade(g, a)) };
      }
      return { ...stain, ...spray(r, c, dir, ink, big, scene.raised, mat, airborne) };
    }
    case "pool": {
      if (charredAt.has(`${col},${row}`)) return null; // the char hides it
      if (mat === "bone" || mat === "ash") return { ...stain, under: heap(r, c, mat, ink) };
      if (plain) return undefined;
      const at: [number, number] = [c[0], row + 0.55];
      return { ...stain, under: lobes(r, at, 11, 0.75, 0.45, 0.28, ink, POOL_S) };
    }
    case "drip":
      return plain ? undefined : { ...stain, under: drip(r, c, dir, ink) };
    case "blood": {
      if (plain) return undefined;
      const at: [number, number] = [c[0] + (r() - 0.5) * 0.2, c[1] + (r() - 0.5) * 0.2];
      return { ...stain, under: lobes(r, at, 6, 0.4, 0.25, 0.14, ink, 1.6) };
    }
    case "lumps": {
      const over = f.over ?? GO.LUMP_SHARE;
      const made = (of: (age: number) => string) => GO.lumps(seed, rng, c, dir, over, of, mat, caps, airborne);
      return { ...stain, reach: Math.max(REACH, GO.lumpReach(over, caps)), under: made(blood), flesh: made(() => GO.NO_INK) };
    }
    case "smear":
      return { ...stain, under: GO.smear(r, c, dir, blood) };
    case "track":
      return { ...stain, under: GO.track(r, c, f.left ?? 4, blood) };
    case "splash":
      return { ...stain, under: GO.splash(r, c, blood, airborne) };
    case "splat":
      return { ...stain, under: GO.splat(r, c, blood, airborne) };
    case "stain":
      return null; // a cover's stain: drawn on its glyph (bloodied.ts), never on the floor
    case "debris":
      return { layer: "grit", ...base, under: GO.debris(r, c, f.tone, airborne) };
    case "charred":
      return { layer: "soot", ...base, ...GO.charred(r, c) };
    case "smudge": {
      // the cell's pool or blood pushed outward; on a clean floor there is nothing to push
      const under = ground
        .slice(0, i)
        .reverse()
        .find((o) => o[0] === col && o[1] === row && (o[2] === "pool" || o[2] === "blood"));
      if (!under) return null;
      const uf = GO.fieldsOf(under);
      const uink = goreInks(style, under[9] || undefined, uf.gore && uf.gore !== "blood" ? uf.gore : "", env, aged);
      const o = under[2] === "pool" ? GO.poolCentre(c) : c;
      return { ...stain, own: under[9], under: GO.smudge(r, o, dir, (a) => uink.blood(a)) };
    }
  }
  return undefined;
}

/** A pool of a fighter with no blood: a heap of pale bone chips, or a grey heap of ash darker in the middle. */
function heap(r: () => number, c: [number, number], mat: string, ink: Inks): Shape["under"] {
  const at: [number, number] = [c[0], c[1] + 0.05];
  if (mat === "bone") {
    const chips = Array.from({ length: 12 }, () => [at[0] + (r() - 0.5) * 0.9, at[1] + (r() - 0.5) * 0.5, 0.05 + r() * 0.08, 0.025 + r() * 0.03, r() * TAU]);
    return (g, a) => {
      const p = ease(clamp01(a / POOL_S));
      g.fillStyle = ink.blood(a);
      for (const [x, y, rx, ry, rot] of chips) oval(g, x, y, rx * p, ry * p, rot);
    };
  }
  const blobs = Array.from({ length: 9 }, () => [(r() - 0.5) * 0.6, (r() - 0.5) * 0.35, 0.14 + r() * 0.16]);
  return (g, a) => {
    const p = ease(clamp01(a / POOL_S));
    const sp = 0.4 + 0.6 * p;
    g.fillStyle = ink.blood(a);
    for (const [x, y, rr] of blobs) circ(g, at[0] + x * sp, at[1] + y * sp, rr * p);
    g.fillStyle = "rgb(58,56,54)";
    circ(g, at[0], at[1], 0.16 * p);
  };
}

// an etch's inks (acid-splash), shifted as the soot is by the tileset's scorch: the bleached floor, a pock's pale
// bottom and its corroded rim
const ETCH_BLEACH: RGB = [138, 136, 104];
const ETCH_PALE: RGB = [196, 190, 138];
const ETCH_RIM: RGB = [34, 30, 12];
const ETCH_S = 0.6; // an etch eats in over this (s)

/** An etch's inks for `style`: the bleached floor, a pock's pale bottom, its corroded rim (a wall's etch's too). */
export function etchInks(style: MarkStyle): [RGB, RGB, RGB] {
  const s = rgbOf(style.scorch).map((v, i) => v - SCORCH_BASE[i]) as RGB;
  return [shifted(ETCH_BLEACH, s), shifted(ETCH_PALE, s), shifted(ETCH_RIM, s)];
}

/** An etch (acid-splash): where acid dried, a pitted, bleached patch on its cell: a few soft pale blots, then
 * irregular pocks, each a pale bottom in a dark corroded rim, their places and sizes from the mark's seed. */
function etch(r: () => number, cell: [number, number], style: MarkStyle): Shape {
  const [bleach, pale, rim] = etchInks(style);
  const c: [number, number] = [cell[0] + (r() - 0.5) * 0.16, cell[1] + (r() - 0.5) * 0.16];
  // the bleach reaches past the cell, so the etches of a puddle's cells make one stain
  const blots = Array.from({ length: 6 }, () => [(r() - 0.5) * 0.8, (r() - 0.5) * 0.8, 0.22 + r() * 0.16]);
  const pocks = Array.from({ length: 8 + Math.floor(r() * 5) }, () => {
    const [ang, d] = [r() * TAU, Math.sqrt(r()) * 0.42];
    return [Math.cos(ang) * d, Math.sin(ang) * d * 0.9, 0.045 + r() * 0.045, r() * TAU];
  });
  return {
    layer: "soot",
    keys: [],
    fresh: [],
    under(g, a) {
      const p = ease(clamp01(a / ETCH_S));
      for (const [x, y, rr] of blots) softBlob(g, c[0] + x, c[1] + y, rr * 1.3 * p, 0.3 * p, bleach);
      for (const [x, y, rr, rot] of pocks) {
        g.fillStyle = rgb(rim, 0.75 * p);
        oval(g, c[0] + x, c[1] + y, rr * 1.6 * p, rr * 1.35 * p, rot);
        g.fillStyle = rgb(pale, 0.7 * p);
        oval(g, c[0] + x - rr * 0.15, c[1] + y - rr * 0.15, rr * 0.75 * p, rr * 0.6 * p, rot);
      }
    },
  };
}

const FEATHER = 0.25; // an area's scorch reaches this far (cells) past its cells, no farther
const LONE_SCORCH_RAD = 0.9; // a scorch with no origin (a bottle's landing)

const keyOf = (m: GroundMark) => `${m[2]}:${m[3]}`;

/** The shapes of a node's `ground`, in its order: one per mark, one stain over its cells per run of an area's scorch.
 * The entries from `freshFrom` on are fresh (the node's `fresh_from`); `round` is the node's, which ages the blood.
 * `airborne` (the 3D view's): a mark's flying pieces drawn only once landed. */
export function shapes(ground: GroundMark[], style: MarkStyle, scene: GO.GoreScene = GO.NO_GORE, freshFrom = 0, round = 0, airborne = false): Located[] {
  const own = new Map<string, Inks>(); // the inks of each colour (a sheet's own blood, "": the style's) and age
  const inkOf = (blood: string | undefined, aged: number) => {
    const key = `${blood ?? ""}|${aged}`;
    let k = own.get(key);
    if (!k) own.set(key, (k = inks(style, blood || undefined, aged)));
    return k;
  };
  const ages = ground.map((m) => ageOf(m, round));
  const charredAt = new Set(scene.on ? ground.filter((m) => m[2] === "charred").map((m) => `${m[0]},${m[1]}`) : []);
  const out: Shape[] = [];
  const where: { cells: [number, number][]; sig: string }[] = [];
  const locate = (run: GroundMark[]) => {
    const [c0, r0] = [run[0][0], run[0][1]];
    const rel = (m: GroundMark) => {
      const none = m[6] === NO_ORIGIN && m[7] === NO_ORIGIN;
      return [m[0] - c0, m[1] - r0, m[2], m[3], m[4], m[5], none ? NO_ORIGIN : m[6] - c0, none ? NO_ORIGIN : m[7] - r0, ageOf(m, round), ...m.slice(9)];
    };
    while (where.length < out.length) where.push({ cells: run.map(([x, y]) => [x, y]), sig: JSON.stringify(run.map(rel)) });
  };
  for (let i = 0; i < ground.length; i++) {
    const m = ground[i];
    const [col, row, kind, seed, dx, dy, ocol, orow] = m;
    const ink = inkOf(m[9], ages[i]);
    const freshAt = (j: number) => j >= freshFrom;
    const r = rng(seed);
    const c: [number, number] = [col + 0.5, row + 0.5];
    const dir: [number, number] = DIRECTED.has(kind) ? [dx, dy] : [0, 0];
    if (kind === "scorch" && (ocol !== NO_ORIGIN || orow !== NO_ORIGIN)) {
      const run = [m]; // the area's cells, together in the list: one stain over them, darkest at the origin
      const first = i;
      while (i + 1 < ground.length && ground[i + 1][2] === "scorch" && ground[i + 1][6] === ocol && ground[i + 1][7] === orow) run.push(ground[++i]);
      const cells = run.map(([x, y]) => [x, y] as [number, number]);
      out.push({ ...areaScorch(r, cells, [ocol, orow], ink), keys: run.map(keyOf), fresh: run.map((_, j) => freshAt(first + j)) });
      locate(run);
      continue;
    }
    const keys = [keyOf(m)];
    const fresh = [freshAt(i)];
    const stain = { layer: "blood" as const, own: m[9], keys, fresh };
    if (scene.on) {
      const made = goreShape(m, i, ground, style, scene, charredAt, { keys, fresh, own: m[9] }, ages[i], airborne);
      if (made !== undefined) {
        if (made) out.push(made);
        locate([m]);
        continue;
      }
    } else if (GO.GORE_KINDS.has(kind)) continue; // the flag off: today's look, no gore kind
    if (kind === "scorch") out.push({ ...burst(r, c, LONE_SCORCH_RAD, ink, false, 0.7), keys, fresh });
    else if (kind === "singe") out.push({ ...singe(r, c, ink), keys, fresh });
    else if (kind === "etch") out.push({ ...etch(r, c, style), keys, fresh });
    else if (kind === "drip") out.push({ ...stain, under: drip(r, c, dir, ink) });
    else if (kind === "spray") out.push({ ...stain, ...spray(r, c, dir, ink, 1, null, "", airborne) });
    else if (kind === "pool") {
      const at: [number, number] = [c[0], row + 0.55];
      const under = lobes(r, at, 11, 0.75, 0.45, 0.28, ink, POOL_S);
      out.push({
        ...stain,
        under,
        over(g, a) {
          const p = 1 - Math.pow(1 - clamp01(a / POOL_S), 3);
          g.fillStyle = "rgba(255,225,225,0.07)";
          oval(g, at[0] - 0.12, at[1] - 0.12, 0.26 * p, 0.08 * p, -0.25);
        },
      });
    } else if (kind === "blood") {
      const at: [number, number] = [c[0] + (r() - 0.5) * 0.2, c[1] + (r() - 0.5) * 0.2];
      out.push({ ...stain, under: lobes(r, at, 6, 0.4, 0.25, 0.14, ink, 1.6) });
    }
    locate([m]);
  }
  return out.map((s, i) => ({ ...s, ...where[i] }));
}

/** A mark that arrived animated, and when (Ground.arrivals()). */
export interface Arrival {
  mark: GroundMark;
  born: number;
}

/** A map node's marks on the client's clock: their shapes, when each arrived, and the two images they make. */
export class Ground {
  private placed: Placed[] = [];
  // every mark key the node has drawn, for its life: when its copies arrived, in list order (-Infinity: shown as it
  // is). A key drawn once never arrives again, so a mark scrolled out and back, or on a level shown again, doesn't.
  private born = new Map<string, number[]>();
  private first = true;
  private scratch: HTMLCanvasElement | null = null;
  private cache = new Map<string, Inked[]>(); // the settled clusters' characters (a part's), by their key
  private images = new Map<string, Drawn | null>(); // their drawing, by their key and the place (null: nothing)
  private fresh = new Map<string, YoungStep>(); // the young clusters', rastered at `at`
  private gpuWanted = false; // the map draws through the GPU where it can (the tests' Ground never does)
  private gpu: Gpu | null = null; // the offscreen context, made when a cluster first needs one
  private pass: MosaicPass | null = null;
  private passBuilt = -1; // the context's generation `pass` was made on
  private scratchGl: HTMLCanvasElement | null = null; // the GPU path's raster, not read back
  private vao: WebGLVertexArrayObject | null = null;
  private vaoBuilt = -1;
  private lastDirty: Box[] | null = null; // what the last update changed (null: anything)
  private lastStyle = "";
  private youngBoxes: Box[] = []; // the young clusters' boxes the last compose drew
  private wereYoung: Box[] = []; // and the one before
  private treated = new Set<string>(); // the arrivals given their liquid treatments (a shape's keys and birth)
  private fx: Treatment[] = []; // the liquid treatments under way
  private wet = new Map<string, LiquidKind>(); // the node's liquid cells, "col,row" to their liquid
  private wetCells: [number, number][] = [];
  private gore: GO.GoreScene = GO.NO_GORE; // the gore flag and what its shapes need of the map (setGore())
  private sources: GO.Source[] = []; // the pools by the water feeding clouds into it (gore on)
  private sourceBorn = new Map<string, number>(); // when each pool's source started, by its mark key
  private cloudStep: { at: number; marks: [GO.Source, Inked[]][] } | null = null; // the clouds' last characters
  private round = 0; // the node's round (mark-ageing)
  private floor: Floor | null = null; // the settled head of the list, baked (compose())
  private builds = 0; // how many times the floor was baked from nothing (for the tests)
  private surface = new WetSurface(null); // the node's shallow wet floors (wet-surfaces)
  private wetFx = new Map<string, WetFx>(); // the shapes' parts on the film, by their shape's id and liquid
  private wetLife = new Map<string, number>(); // a shape's longest treatment on the film (s), by its id
  private wetDone = new Map<string, Inked[]>(); // the settled treated characters, by their key (CACHE_MAX)
  private filmDrawn: { key: string; drawn: Drawn | null } | null = null; // the film's drawing at the place
  private acid = new AcidSurface(null); // the node's acid spills (acid-splash)
  private acidBorn = -Infinity; // when the acid's film last changed (it fades in from then)
  private acidGone: { s: AcidSurface; from: number; ms: number } | null = null; // the film before, fading out
  private acidDrawn = new Map<string, Drawn | null>(); // the acid films' drawings at the place, by key
  style: MarkStyle = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
  /** The 3D scene's (map-3d-vfx): a fresh mark's flying pieces are drawn only from their landing on, the scene flying
   * them; the flat map's Ground never sets it. */
  airborne = false;
  /** The 3D scene's floor ("One pool of blood"): the marks one stain on square pixels, with what the bodies bled (`bled`);
   * null, the flat map's: characters. */
  pooled: PooledFloor | null = null;
  bled: Bled[] = [];
  /** What the dragged bodies laid and wiped on the level (map-3d-smears): the same in every view. */
  smears: LevelSmears | null = null;
  /** ... on its low tops, drawn over their cells' own drawing: as last composed (null: none). */
  tops: { image: HTMLCanvasElement; cells: ReadonlySet<string> } | null = null;
  private laid = new SmearLayer("floor", true); // the flat map's; the 3D floor's are in its one stain
  private laidTops: SmearLayer | null = null;
  private smearBoxes: Box[] = []; // the cells of both the last compose changed
  private pooledBoxes: Box[] = []; // what the last compose changed of it
  private pooledAt: { where: string; image: HTMLCanvasElement } | null = null; // its picture at the place
  private landing: Arrival[] = []; // the marks that arrived animated, with their birth (arrivals())

  /** The map's gore flag and its raised, burning, cold and water cells (gore-effects), read at the next update(). */
  setGore(scene: GO.GoreScene): void {
    this.gore = scene;
  }

  /** The pools feeding clouds into the water now (for the tests). */
  get poolSources(): readonly GO.Source[] {
    return this.sources;
  }

  /** Draw through the GPU where the browser can (the map's; the canvas path goes on otherwise). */
  useGpu(): void {
    this.gpuWanted = true;
  }

  /** The offscreen context given back (the map goes). */
  release(): void {
    this.gpu?.release();
    this.gpu = null;
    this.pass = null;
  }

  /** The mosaic passes drawn so far (for the tests). */
  get passes(): number {
    return this.pass?.draws ?? 0;
  }

  /** The offscreen GL canvas of `w` x `h` and its pass when the GPU path can draw now (its context made here, the
   * first time a cluster needs one). */
  private onGpu(w: number, h: number, make: MakeCanvas): { gpu: Gpu; pass: MosaicPass } | null {
    if (!this.gpuWanted) return null;
    this.gpu ??= new Gpu(make(w, h));
    const gpu = this.gpu;
    if (!gpu.can()) return null;
    if (gpu.canvas.width !== w || gpu.canvas.height !== h) [gpu.canvas.width, gpu.canvas.height] = [w, h];
    if (this.passBuilt !== gpu.generation) {
      this.pass = gpu.attempt(() => {
        const made = new MosaicPass(gpu);
        made.ready();
        gpu.program("treatment", QUAD_VS, TREATMENT_FS, TREATMENT_UNIFORMS);
        return made;
      });
      this.passBuilt = gpu.generation;
    }
    return this.pass ? { gpu, pass: this.pass } : null;
  }

  /** The node's liquid cells (its `liquid` field; null: none): the marks are cut away there and treated. */
  setLiquid(liquid: LiquidCells | null | undefined): void {
    this.wet = new Map();
    for (const kind of ["water", "lava"] as LiquidKind[]) for (const [c, r] of liquid?.[kind] ?? []) this.wet.set(`${c},${r}`, kind);
    this.wetCells = [...this.wet.keys()].map((k) => k.split(",").map(Number) as [number, number]);
  }

  /** The node's shallow wet floors (its `wet` field, wet-surfaces; null: none) and its raised cells: the film drawn
   * over the marks, the marks cut along its edge and treated on it. Returns whether they changed (the whole map is
   * drawn again then); the same field keeps the surface, its film and its masks. */
  setWet(wet: WetField | null | undefined, raised: [number, number][] = []): boolean {
    if (WetSurface.keyFor(wet, raised) === this.surface.key) return false;
    this.surface = new WetSurface(wet, raised); // the floor's key holds its key: baked anew, cut and treated so
    this.wetFx = new Map();
    this.filmDrawn = null;
    this.wetTreat();
    return true;
  }

  /** The node's wet surface (for the tests). */
  get wetSurface(): WetSurface {
    return this.surface;
  }

  /** Whether the node has a film to draw (wet cells, acid), marks or none. */
  get filmed(): boolean {
    return this.surface.any || this.acid.any || this.acidGone !== null;
  }

  /** The node's acid spills (its `spills`, acid-splash; null: none), the floor's tone and shift taken from its `wet`
   * field, and its raised cells: a film like the wet floors', fizzing. A change crossfades: the film before fades out
   * over FADE_OUT_MS when a cell dried (its etch shows through), else over FADE_IN_MS as the new one comes in.
   * Returns whether it changed (the whole map is drawn again). */
  setAcid(spills: SpillsField | null | undefined, wet: WetField | null | undefined, raised: [number, number][], now: number): boolean {
    const shift: [number, number] = [wet?.shift?.[0] ?? 0, wet?.shift?.[1] ?? 0];
    const light = !!wet?.light;
    if (AcidSurface.keyFor(spills, shift, light, raised) === this.acid.key) return false;
    const next = new AcidSurface(spills, shift, light, raised);
    if (this.acid.any) {
      const kept = new Set(next.cells);
      const dried = this.acid.cells.some((c) => !kept.has(c));
      this.acidGone = { s: this.acid, from: now, ms: dried ? FADE_OUT_MS : FADE_IN_MS };
    }
    this.acid = next;
    this.acidBorn = now;
    return true;
  }

  /** The node's acid surface (for the tests). */
  get acidSurface(): AcidSurface {
    return this.acid;
  }

  /** The shapes' parts on the film: their liquid, box and characters now (the last step, or the settled ones; for
   * the tests). */
  get wetTreatments(): readonly { kind: WetKind; box: Box; born: number; marks: Inked[] }[] {
    return [...this.wetFx.values()].map((e) => ({ kind: e.kind, box: e.box, born: e.born, marks: e.final ?? e.last?.marks ?? [] }));
  }

  /** Each shape whose box reaches the film gets a WetFx per liquid it reaches (kept while its shape is). */
  private wetTreat(): void {
    const s = this.surface;
    const out = new Map<string, WetFx>();
    this.wetLife = new Map();
    if (s.any)
      for (const p of this.placed) {
        if (p.layer === "grit" || !p.cells.length) continue;
        const box = reach(p);
        for (const kind of WET_KINDS) {
          if (!s.reaches(box, kind)) continue;
          const key = `${p.id}|${kind}`;
          const had = this.wetFx.get(key);
          const xs = p.cells.map((c) => c[0]);
          const ys = p.cells.map((c) => c[1]);
          const pivot: [number, number] = [xs.reduce((a, b) => a + b, 0) / xs.length + 0.5, ys.reduce((a, b) => a + b, 0) / ys.length + 0.5];
          out.set(key, had && had.born === p.born ? { ...had, shape: p } : { key, kind, shape: p, born: p.born, box, pivot, seed: seedOf(p.keys) });
          this.wetLife.set(p.id, Math.max(this.wetLife.get(p.id) ?? 0, WET_LIFE[kind] / 1000));
        }
      }
    this.wetFx = out;
  }

  /** The liquid treatments under way (cloud, steam, sizzle), with their last characters (for the tests). */
  get treatments(): readonly { fx: Fx; kind: LiquidKind; box: Box; marks: Inked[] }[] {
    return this.fx.map((e) => ({ fx: e.fx, kind: e.kind, box: e.box, marks: e.last?.marks ?? [] }));
  }

  /**
   * Take the node's `ground` at `now` (ms): a fresh mark (at or past `freshFrom`, the node's `fresh_from`; 0: every
   * one may be) whose key (its copy of it) the node never drew arrives now; one it drew keeps its arrival; a mark not
   * fresh, or any at the first draw, is there as it is. `round` is the node's, which ages the blood (mark-ageing).
   * Returns how many marks arrived now.
   */
  update(ground: GroundMark[], style: MarkStyle, now: number, freshFrom = 0, round = 0): number {
    this.style = style;
    this.round = round;
    let arrived = 0;
    const copies = new Map<string, number>();
    const bornOf = (key: string, fresh: boolean) => {
      const n = copies.get(key) ?? 0;
      copies.set(key, n + 1);
      let list = this.born.get(key);
      if (!list) this.born.set(key, (list = []));
      if (n >= list.length) {
        const animated = fresh && !this.first;
        if (animated) arrived++;
        list.push(animated ? now : -Infinity);
      }
      return list[n];
    };
    const before = this.placed;
    this.placed = shapes(ground, style, this.gore, freshFrom, round, this.airborne).map((s) => ({
      ...s,
      born: Math.max(...s.keys.map((k, i) => bornOf(k, s.fresh[i]))),
      id: `${s.keys.join(" ")}@${s.cells.map((c) => c.join(",")).join(";")}|${s.sig}`,
    }));
    this.landing = [];
    const seen = new Map<string, number>();
    ground.forEach((mark, i) => {
      const key = keyOf(mark);
      const n = seen.get(key) ?? 0;
      seen.set(key, n + 1);
      const born = this.born.get(key)?.[n];
      if (i >= freshFrom && born !== undefined && born > -Infinity) this.landing.push({ mark, born });
    });
    this.lastDirty = this.dirtyFrom(before, style);
    this.treat(now);
    this.wetTreat();
    this.feed(ground, now, freshFrom);
    for (const key of this.born.keys()) {
      if (this.born.size <= SEEN_MAX) break;
      if (!copies.has(key)) this.born.delete(key); // the oldest keys not shown now go first
    }
    this.first = false;
    return arrived;
  }

  /** Give each shape that arrived now and reaches a liquid cell its treatments (TREATMENTS), and drop those whose
   * shape the list no longer has (a pan, a level). */
  private treat(now: number): void {
    const id = (p: { keys: string[]; cells: [number, number][] }) => `${p.keys.join(" ")}@${p.cells[0]?.join(",")}`;
    const have = new Set(this.placed.map(id));
    this.fx = this.fx.filter((e) => have.has(e.id) || dropTexture(e));
    if (!this.wet.size) return;
    for (const p of this.placed) {
      if (p.born !== now || !p.cells.length) continue;
      const done = `${p.keys.join(" ")}|${p.born}`;
      if (this.treated.has(done)) continue;
      this.treated.add(done);
      if (this.treated.size > SEEN_MAX) this.treated.clear();
      const xs = p.cells.map((c) => c[0]);
      const ys = p.cells.map((c) => c[1]);
      const box = reach(p);
      const pivot: [number, number] = [xs.reduce((a, b) => a + b, 0) / xs.length + 0.5, ys.reduce((a, b) => a + b, 0) / ys.length + 0.5];
      for (const kind of ["water", "lava"] as LiquidKind[]) {
        const mask: [number, number][] = [];
        for (let r = box[1]; r <= box[3]; r++) for (let c = box[0]; c <= box[2]; c++) if (this.wet.get(`${c},${r}`) === kind) mask.push([c, r]);
        if (!mask.length) continue;
        for (const [fx, ink, life] of TREATMENTS[p.layer][kind]) this.fx.push({ id: id(p), fx, kind, shape: p, born: now, box, mask, pivot, ink: fx === "cloud" && p.own ? cloudOf(p.own) : ink, life });
      }
    }
  }

  /** The fresh marks that arrived animated, each with its birth (ms on the clock update() was given), in `ground`'s
   * order: the 3D scene flies their pieces (map3d/vfx/gore.ts). A mark there at the first draw, or not fresh, is not
   * one. */
  arrivals(): readonly Arrival[] {
    return this.landing;
  }

  /** The boxes of cells the last update() changed: the marks it added or took away, their cells grown by their reach (REACH, or more: reach());
   * null when anything may have (the first list, a new style, more than half the marks moved: a pan). */
  dirty(): Box[] | null {
    return this.lastDirty;
  }

  /** The pools by the water feeding clouds into it (gore on): one source a `pool` 8-adjacent to a water cell, from
   * when it was first seen (a pool there at the first draw feeds at once). */
  private feed(ground: GroundMark[], now: number, freshFrom: number): void {
    const water = this.gore.on ? this.gore.water : new Set<string>();
    const out: GO.Source[] = [];
    const seen = new Set<string>();
    for (let i = 0; i < ground.length; i++) {
      const m = ground[i];
      if (m[2] !== "pool" || !water.size) continue;
      const key = `${keyOf(m)}@${m[0]},${m[1]}`;
      seen.add(key);
      if (!this.sourceBorn.has(key)) this.sourceBorn.set(key, i >= freshFrom && !this.first ? now + POOL_FEEDS_MS : now);
      const own = m[9] ? cloudOf(m[9]) : TREATMENTS.blood.water[0][1];
      const s = GO.sourceOf(key, m[0], m[1], m[3], rgbOf(own), this.sourceBorn.get(key)!, water);
      if (s) out.push(s);
    }
    for (const k of this.sourceBorn.keys()) if (!seen.has(k)) this.sourceBorn.delete(k);
    this.sources = out;
    this.cloudStep = null;
  }

  /** The gore scene's part of a cluster's cache key: its flags, and the cells where blood dries otherwise. */
  private goreKey(): string {
    const s = this.gore;
    return s.on ? `|gore${s.overkill ? "+" : ""}:${[...s.heat].join(";")}|${[...s.cold].join(";")}` : "";
  }

  private dirtyFrom(before: Placed[], style: MarkStyle): Box[] | null {
    const look = JSON.stringify(style) + this.goreKey();
    const same = look === this.lastStyle;
    this.lastStyle = look;
    if (!same || !before.length) return null;
    const id = (p: Placed) => `${p.cells.map((c) => c.join(",")).join(";")}|${p.sig}`;
    const had = new Set(before.map(id));
    const has = new Set(this.placed.map(id));
    const changed = [...before.filter((p) => !has.has(id(p))), ...this.placed.filter((p) => !had.has(id(p)))];
    if (changed.length * 2 > before.length + this.placed.length) return null; // a pan, a level: everything moved
    return changed.map(reach);
  }

  /** Whether a mark is still young at `now` (the map repaints every display frame while one is). */
  young(now: number): boolean {
    return (
      this.placed.some((p) => (now - p.born) / 1000 < Math.max(YOUNG_S, p.settle ?? 0)) ||
      this.fx.some((e) => now - e.born < e.life) ||
      [...this.wetFx.values()].some((e) => now - e.born < WET_LIFE[e.kind]) ||
      this.acid.any || // it fizzes (the bubbles step every FIZZ_MS)
      (this.acidGone !== null && now - this.acidGone.from < this.acidGone.ms) ||
      this.sources.length > 0
    );
  }

  /** The bursts glowing at `now`: their centre and radius in cells and their strength, for the fog. */
  glows(now: number): Glow[] {
    const out: Glow[] = [];
    for (const p of this.placed) {
      const a = (now - p.born) / 1000;
      if (p.light && glowAt(a) > 0) out.push([...p.light, glowAt(a)]);
    }
    return out;
  }

  /** The boxes of cells the last compose may have drawn differently from the one before: its young clusters' and
   * the previous one's (a cluster that settled, or a young one that went), for a repaint of those cells only. */
  changed(): Box[] {
    return [...this.wereYoung, ...this.youngBoxes, ...this.pooledBoxes, ...this.smearBoxes];
  }

  /** How many times the floor was baked from nothing (a new round, a pan, a zoom, a level; for the tests). */
  get floorBuilds(): number {
    return this.builds;
  }

  /** How many shapes the floor holds now (the settled head of the list; for the tests). */
  get floorHolds(): number {
    return this.floor?.n ?? 0;
  }

  /** Whether the dragged bodies changed anything here. */
  get smeared(): boolean {
    return !!this.smears?.rev;
  }

  /** Whether there is anything to draw. */
  get empty(): boolean {
    return !this.placed.length || this.style.opacity <= 0;
  }

  /**
   * Draw the marks at `now` into `under` (the shapes as a mosaic of characters, a run of one layer at a time, cut
   * away on `raised`) and `over` (the glow, the sparks and the sheen, a mosaic too), both the map canvas's size.
   * Returns whether `over` holds anything.
   *
   * A run is drawn by its clusters (its shapes whose boxes, grown by their reach and clipped to the canvas's cells,
   * overlap): each rastered at RX x RY samples a cell whatever the zoom, opacity 1, read back and turned into
   * characters (mosaic.ts), drawn on each cell's own rounded edges. The settled marks (older than YOUNG_S) and the
   * young ones are clustered apart, the young drawn after: one fresh drop never makes a whole bloody floor young.
   * A settled cluster keeps its characters, and their drawing at the place, in caches: it is never rastered again,
   * and a repaint blits it. A young cluster is rastered again at most every YOUNG_FRAME_MS. On the GPU path
   * (gpu-mosaic) the raster is uploaded instead of read back, the characters are a shader's on an offscreen canvas,
   * and they reach the images by a copy in the same task (no preserveDrawingBuffer).
   *
   * The baked floor (stacking-marks): the head of the list whose shapes are all settled is drawn once onto the
   * node's floor images, which a compose lays first; the rest of the list is drawn over them as above. A shape that
   * settles at the floor's end is added to it; anything else that changes its head (a new round ageing the blood, a
   * pan, a zoom, a level, the gore flag, the raised or the liquid cells) bakes it again from nothing, once.
   */
  compose(under: HTMLCanvasElement, over: HTMLCanvasElement, at: Place, raised: [number, number][], rect: CellRect, now: number, make: MakeCanvas): boolean {
    const [w, h] = [under.width, under.height];
    const u = under.getContext("2d")!;
    const o = over.getContext("2d")!;
    for (const g of [u, o]) {
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.clearRect(0, 0, w, h);
    }
    if (!w || !h || !at.w || !at.h) return false; // a canvas not sized yet: nothing to draw
    const where = `${at.w},${at.h},${at.ox},${at.oy}`;
    const drawSmears = this.composeSmears({ w, h, where, rect, opacity: this.style.opacity, round: this.round, make });
    if (this.pooled && this.style.opacity > 0) return this.composePooled(this.pooled, u, o, at, raised, rect, now, make, where);
    if (this.empty) {
      this.wereYoung = this.youngBoxes;
      this.youngBoxes = [];
      drawSmears(u);
      this.drawFilm(u, rect, where, make); // no marks: the puddles' film alone
      this.drawAcid(u, rect, where, make, now);
      return false;
    }
    const grid: Box = [Math.floor(-at.ox / at.w), Math.floor(-at.oy / at.h), Math.ceil((w - at.ox) / at.w) - 1, Math.ceil((h - at.oy) / at.h) - 1];
    const style = JSON.stringify(this.style) + this.goreKey();
    const fresh = new Map<string, YoungStep>();
    let gl: { gpu: Gpu; pass: MosaicPass } | null | undefined; // asked once a compose, when a cluster needs it
    const gpuNow = () => (gl === undefined ? (gl = this.onGpu(w, h, make)) : gl);
    this.wereYoung = this.youngBoxes;
    this.youngBoxes = [];
    const pass: Pass = { at, grid, style, where, raised, rect, now, make, gpuNow, fresh };
    const head = this.settledHead(now);
    const floor = this.bake(head, w, h, pass);
    for (const [g, image] of [[u, floor.under], [o, floor.over]] as const) {
      g.globalCompositeOperation = "copy"; // the floor's pixels as they are (the images are cleared, the same size)
      g.drawImage(image, 0, 0);
      g.globalCompositeOperation = "source-over";
    }
    const any = this.drawList(this.placed.slice(head), u, o, pass) || floor.any;
    this.drawWet(this.placed.slice(head), u, pass);
    drawSmears(u);
    this.fresh = fresh; // only the young clusters drawn now are kept
    this.drawTreatments(u, at, rect, now, make, where, gpuNow);
    this.drawClouds(u, rect, now, make);
    this.drawFilm(u, rect, where, make);
    this.drawAcid(u, rect, where, make, now);
    return any;
  }

  /** The layers of what the dragged bodies laid, as it is now: what lays the floor's on the under-image. */
  private composeSmears(p: SmearPlace): (u: G) => void {
    this.laidTops ??= new SmearLayer("tops", !this.pooled);
    const tops = this.laidTops.draw(this.smears, p);
    this.tops = tops && { image: tops, cells: this.laidTops.cells };
    const floor = this.pooled ? null : this.laid.draw(this.smears, p);
    this.smearBoxes = [...this.laidTops.changed, ...(this.pooled ? [] : this.laid.changed)];
    return (u) => void (floor && u.drawImage(floor, 0, 0));
  }

  /** compose() for the 3D scene's floor: the blood one stain (onepool.ts), a fire's glow over it on the same pixels; what lies
   * in the water, in a puddle or in acid as on the flat map. */
  private composePooled(floor: PooledFloor, u: G, o: G, at: Place, raised: [number, number][], rect: CellRect, now: number, make: MakeCanvas, where: string): boolean {
    this.wereYoung = this.youngBoxes;
    this.youngBoxes = [];
    const [cols, rows] = [Math.round((u.canvas.width - at.ox) / at.w), Math.round((u.canvas.height - at.oy) / at.h)];
    const style = JSON.stringify(this.style) + this.goreKey();
    const head = this.settledHead(now);
    const lying = this.placed.map((p): Lying => {
      const age = (now - p.born) / 1000;
      const { flesh } = p;
      const kind = p.layer === "blood" && !p.solid ? "blood" : p.layer === "grit" ? "grit" : "solid";
      return { id: p.id, box: reach(p), kind, draw: (g) => p.under(g, age), flesh: flesh && ((g) => flesh(g, age)) };
    });
    const cut = [...raised, ...this.wetCells];
    const look = `${style}|${this.round}|${cut.join(";")}|${this.surface.key}`;
    const film = (box: Box) => this.surface.maskOf(box, make);
    const changed = floor.update(lying.slice(0, head), lying.slice(head), this.bled, { cols, rows, look, opacity: this.style.opacity, cut, film, make, smears: this.smears });
    let boxes = changed;
    const [w, h] = [u.canvas.width, u.canvas.height];
    if (this.pooledAt?.where !== where || this.pooledAt.image.width !== w || this.pooledAt.image.height !== h) {
      this.pooledAt = { where, image: make(w, h) };
      boxes = [[0, 0, cols - 1, rows - 1]];
    }
    const placed = this.pooledAt.image.getContext("2d")!;
    for (const box of boxes) floor.blit(placed, box, rect);
    this.pooledBoxes = changed;
    u.drawImage(this.pooledAt.image, 0, 0);
    let any = false;
    for (const p of this.placed.slice(head)) {
      if (p.layer !== "soot" || !p.over) continue; // the blood has its own shine
      const [c0, r0, c1, r1] = reach(p);
      const g = make((c1 - c0 + 1) * POOL_PX, (r1 - r0 + 1) * POOL_PX).getContext("2d") as G;
      g.setTransform(POOL_PX, 0, 0, POOL_PX, -c0 * POOL_PX, -r0 * POOL_PX);
      p.over(g, (now - p.born) / 1000);
      o.globalCompositeOperation = "lighter";
      blitCells(o, g.canvas, c0, r0, [Math.max(0, c0), Math.max(0, r0), Math.min(cols - 1, c1), Math.min(rows - 1, r1)], rect, false);
      o.globalCompositeOperation = "source-over";
      any = true;
    }
    const fresh = new Map<string, YoungStep>();
    this.drawWet(this.placed, u, { at, grid: [0, 0, cols - 1, rows - 1], style, where, raised, rect, now, make, gpuNow: () => null, fresh });
    this.drawTreatments(u, at, rect, now, make, where, () => null);
    this.drawClouds(u, rect, now, make);
    this.drawFilm(u, rect, where, make);
    this.drawAcid(u, rect, where, make, now);
    return any;
  }

  /** The acid (acid-splash) over the under-image at ACID_FILM: its film made once (AcidSurface.film()) and drawn once
   * at the place, fading in from its last change; the film before it fading out; then its bubbles at the fizz's step
   * (fizzAt(): every FIZZ_MS). Its box is painted again while it shows (Ground.changed()). */
  private drawAcid(u: G, rect: CellRect, where: string, make: MakeCanvas, now: number): void {
    if (this.acidGone && now - this.acidGone.from >= this.acidGone.ms) this.acidGone = null;
    const drawn = (s: AcidSurface) => {
      const key = `${s.key}|${where}`;
      if (!this.acidDrawn.has(key)) {
        if (this.acidDrawn.size >= 4) this.acidDrawn.clear();
        this.acidDrawn.set(key, s.box ? drawnOf(s.film(), s.box, rect, 1, false, make) : null);
      }
      return this.acidDrawn.get(key) ?? null;
    };
    const lay = (s: AcidSurface, k: number) => {
      const d = drawn(s);
      if (!d || k <= 0) return;
      u.globalAlpha = ACID_FILM * Math.min(1, k);
      u.drawImage(d.image, d.x, d.y);
      u.globalAlpha = 1;
      this.youngBoxes.push(s.box!);
    };
    const kin = Math.max(0, Math.min(1, (now - this.acidBorn) / FADE_IN_MS));
    if (this.acidGone) lay(this.acidGone.s, 1 - (now - this.acidGone.from) / this.acidGone.ms);
    if (!this.acid.any) return;
    lay(this.acid, kin);
    drawBubbles(u, this.acid.bubbles(fizzAt(now)), rect, kin);
  }

  /** The puddles' film (wet-surfaces) over the under-image at FILM: its characters made once (WetSurface.film()),
   * drawn once at the place and blitted after; nothing on it moves. */
  private drawFilm(u: G, rect: CellRect, where: string, make: MakeCanvas): void {
    const s = this.surface;
    if (!s.box) return;
    const key = `${s.key}|${where}`;
    if (this.filmDrawn?.key !== key) this.filmDrawn = { key, drawn: drawnOf(s.film(), s.box, rect, 1, false, make) };
    const d = this.filmDrawn.drawn;
    if (!d) return;
    u.globalAlpha = FILM;
    u.drawImage(d.image, d.x, d.y);
    u.globalAlpha = 1;
  }

  /** The parts on the film of `list`'s shapes (WetFx), treated, on `u`: stepped every YOUNG_FRAME_MS while young
   * (their boxes painted again), then settled: their characters cached (by the shape, the liquid and where the film
   * lies round it in the map's cells: a pan or a reload finds them) and their drawing at the place. */
  private drawWet(list: Placed[], u: G, pass: Pass): void {
    if (!this.wetFx.size) return;
    const { now, make, rect, where, style } = pass;
    for (const p of list)
      for (const kind of WET_KINDS) {
        const e = this.wetFx.get(`${p.id}|${kind}`);
        if (!e) continue;
        const k = clamp01((now - e.born) / WET_LIFE[kind]);
        let drawn: Drawn | null | undefined;
        if (k >= 1) {
          const ck = `${kind}|${style}|${p.sig}|${this.surface.keyOf(e.box)}`;
          let marks = this.wetDone.get(ck);
          if (!marks) {
            marks = this.wetRaster(e, 1, make);
            if (this.wetDone.size >= CACHE_MAX) this.wetDone.clear();
            this.wetDone.set(ck, marks);
          }
          e.final = marks;
          const placed = `wet|${ck}|${where}|${e.box}`;
          drawn = this.images.get(placed);
          if (drawn === undefined) {
            drawn = drawnOf(marks, e.box, rect, WET_DOTS, false, make);
            if (this.images.size >= CACHE_MAX) this.images.clear();
            this.images.set(placed, drawn);
          }
        } else {
          if (!e.last || now - e.last.at >= YOUNG_FRAME_MS || now < e.last.at) e.last = { at: now, marks: this.wetRaster(e, k, make) };
          drawn = drawnOf(e.last.marks, e.box, rect, WET_DOTS, false, make);
          this.youngBoxes.push(e.box);
        }
        if (!drawn) continue;
        u.globalAlpha = Math.min(1, this.style.opacity * WET_LIFT);
        u.drawImage(drawn.image, drawn.x, drawn.y);
        u.globalAlpha = 1;
      }
  }

  /** WetFx `e`'s characters `k` (0..1) through its life (the prototype's stains.ts): its source (its shape's part on
   * its liquid, read once at a quarter of the samples) grown or shrunk about its pivot, blurred, kept on the liquid,
   * pulled into drops (oil), tinted toward its diluted ink, doubled back to the half samples. The drops' noise is by
   * the map's cells and the marks' seed: the same marks give the same characters on every load. */
  private wetRaster(e: WetFx, k: number, make: MakeCanvas): Inked[] {
    const src = (e.src ??= this.wetSource(e, make));
    const { w, h, a, mask, out, tmp } = src;
    const [pcx, pcy] = [(e.pivot[0] - e.box[0]) * QX, (e.pivot[1] - e.box[1]) * QY];
    let [scale, blur, tint, alpha, beads] = [1, 0, 0, 1, 0];
    if (e.kind === "water") {
      const g = 1 - (1 - k) ** 2;
      [scale, blur, tint, alpha] = [1 + 0.8 * g, (0.03 + 0.18 * g) * QX, 0.7 * sstep(0, 0.5, k), 1 - 0.45 * sstep(0, 1, k)];
    } else [scale, tint, alpha, beads] = [1 - 0.12 * k, 0.35 * k, 1, sstep(0, 0.6, k)];
    const inv = 1 / scale;
    const at = (x: number, y: number) => (x >= 0 && x < w && y >= 0 && y < h ? a[y * w + x] : 0);
    for (let y = 0; y < h; y++) {
      const sy = (y + 0.5 - pcy) * inv + pcy - 0.5;
      const y0 = Math.floor(sy);
      const fy = sy - y0;
      for (let x = 0; x < w; x++) {
        const sx = (x + 0.5 - pcx) * inv + pcx - 0.5;
        const x0 = Math.floor(sx);
        const fx = sx - x0;
        out[y * w + x] = (at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx) * (1 - fy) + (at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx) * fy;
      }
    }
    const r = Math.round(blur);
    if (r > 0) blurBox(out, tmp, w, [0, 0, w - 1, h - 1], r);
    const inks = DILUTE[this.surface.light ? "light" : "dark"][e.kind];
    const ink = mixRgb(src.mean, rgbOf(e.shape.layer === "blood" ? inks.blood : inks.soot), tint);
    const [W, H] = [w * 2, h * 2];
    const rgba = new Uint8ClampedArray(W * H * 4);
    const [sx0, sy0] = [e.box[0] - this.surface.shift[0], e.box[1] - this.surface.shift[1]]; // the map's cells
    const seed = BEAD_SEED + (e.seed % 1000);
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        let v = out[y * w + x] * mask[y * w + x];
        if (beads) {
          const b = sstep(0.52, 0.64, vnoise((sx0 + x / QX) * 4.5, (sy0 + y / QY) * 4.5, seed));
          v = v * (1 - beads) + beads * Math.min(1, v * 3) * b; // pulled together into drops
        }
        if (v < 0.01) continue;
        for (const [ox, oy] of QUAD) {
          const i = ((2 * y + oy) * W + 2 * x + ox) * 4;
          rgba[i] = ink[0];
          rgba[i + 1] = ink[1];
          rgba[i + 2] = ink[2];
          rgba[i + 3] = Math.min(1, v) * 255;
        }
      }
    return mosaicOfImage({ width: W, height: H, data: rgba }, alpha, true);
  }

  /** WetFx `e`'s source: its shape as it lands (LANDING_S) at half the samples over its box, averaged 2 x 2, kept
   * on its liquid's soft mask (the film's samples), and the mean colour there. */
  private wetSource(e: WetFx, make: MakeCanvas): WetSrc {
    const [bx, by] = [e.box[0], e.box[1]];
    const [hx, hy] = [RX / 2, RY / 2];
    const [W, H] = [(e.box[2] - bx + 1) * hx, (e.box[3] - by + 1) * hy];
    const canvas = make(W, H);
    const s = canvas.getContext("2d", { willReadFrequently: true }) as G;
    s.setTransform(hx, 0, 0, hy, -bx * hx, -by * hy);
    e.shape.under(s, LANDING_S[e.shape.layer]);
    s.setTransform(1, 0, 0, 1, 0, 0);
    s.globalAlpha = 1;
    const d = s.getImageData(0, 0, W, H).data;
    const [w, h] = [W / 2, H / 2];
    const a = new Float32Array(w * h);
    const mask = new Float32Array(w * h);
    let [rr, gg, bb, ww] = [0, 0, 0, 0];
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        const p = this.surface.at(bx + (x + 0.5) / QX, by + (y + 0.5) / QY);
        const m = p.kind === e.kind ? p.m : 0;
        mask[y * w + x] = m;
        let v = 0;
        for (const [ox, oy] of QUAD) {
          const i = ((2 * y + oy) * W + 2 * x + ox) * 4;
          const al = d[i + 3] / 255;
          v += al;
          if (m > 0) [rr, gg, bb, ww] = [rr + d[i] * al, gg + d[i + 1] * al, bb + d[i + 2] * al, ww + al];
        }
        a[y * w + x] = (v / 4) * m;
      }
    const mean: RGB = ww ? [rr / ww, gg / ww, bb / ww] : [0, 0, 0];
    return { w, h, a, mask, mean, out: new Float32Array(w * h), tmp: new Float32Array(w * h) };
  }

  /** How many shapes at the head of the list are settled at `now`, their under- and over-shapes both. */
  private settledHead(now: number): number {
    const n = this.placed.findIndex((p) => {
      const [underS, overS] = SETTLE[p.layer];
      const age = (now - p.born) / 1000;
      return age < (p.settle ?? underS) || (!!p.over && age < overS) || age < (this.wetLife.get(p.id) ?? 0);
    });
    return n < 0 ? this.placed.length : n;
  }

  /** The floor holding the first `head` shapes: the one kept, with the shapes that settled at its end added, or one
   * baked from nothing when its look, its place or its head changed, or when a shape settling at its end reaches one
   * it holds (they would be one cluster: a floor baked from nothing draws them so, and its characters are cached so,
   * which a pan or a round then finds). */
  private bake(head: number, w: number, h: number, pass: Pass): Floor {
    const key = `${w}x${h}|${pass.where}|${pass.style}|${this.round}|${pass.raised.join(";")}|${this.wetCells.join(";")}|${this.surface.key}${this.smears?.leftKey() ?? ""}`;
    let f = this.floor;
    let kept = !!f && f.key === key && f.n <= head && f.ids.every((id, i) => this.placed[i]?.id === id);
    if (kept && f!.n < head) {
      const boxes = f!.boxes;
      kept = this.placed.slice(f!.n, head).every((p) => {
        const b = reach(p);
        return !boxes.some((o) => o[0] <= b[2] && b[0] <= o[2] && o[1] <= b[3] && b[1] <= o[3]);
      });
    }
    if (!f || !kept) {
      const fit = (c?: HTMLCanvasElement) => (c && c.width === w && c.height === h ? c : pass.make(w, h));
      f = { key, ids: [], boxes: [], n: 0, under: fit(f?.under), over: fit(f?.over), any: false };
      for (const c of [f.under, f.over]) {
        const g = c.getContext("2d")!;
        g.setTransform(1, 0, 0, 1, 0, 0);
        g.clearRect(0, 0, w, h);
      }
      this.builds++;
      this.floor = f;
    }
    if (f.n < head) {
      const adding = this.placed.slice(f.n, head);
      if (this.drawList(adding, f.under.getContext("2d")!, f.over.getContext("2d")!, pass)) f.any = true;
      this.drawWet(adding, f.under.getContext("2d")!, pass); // settled: their treated parts at rest
      f.ids.push(...adding.map((p) => p.id));
      f.boxes.push(...adding.filter((p) => p.cells.length).map((p) => reach(p)));
      f.n = head;
    }
    return f;
  }

  /** `list`'s shapes drawn onto `u` (their under-shapes) and `o` (their over-shapes), a run of one layer at a time,
   * each run's settled clusters and then its young ones (compose()). Returns whether `o` got anything. */
  private drawList(list: Placed[], u: G, o: G, pass: Pass): boolean {
    const { grid, style, where, raised, rect, now, make, gpuNow, fresh } = pass;
    let any = false;
    for (let i = 0; i < list.length; ) {
      const layer = list[i].layer;
      const run: Placed[] = [];
      for (; i < list.length && list[i].layer === layer; i++) run.push(list[i]);
      const scale = layer === "blood" ? BLOOD_OPACITY : 1;
      const [underS, overS] = SETTLE[layer];
      for (const part of ["under", "over"] as const) {
        const g = part === "under" ? u : o;
        const shapes = part === "under" ? run : run.filter((p) => p.over);
        const settleS = part === "under" ? underS : overS;
        const alpha = part === "under" ? this.style.opacity : 1;
        const isYoung = (p: Placed) => (now - p.born) / 1000 < (part === "under" && p.settle !== undefined ? p.settle : settleS);
        for (const young of [false, true]) {
          for (const [box, members] of clusters(shapes.filter((p) => isYoung(p) === young), grid)) {
            const within = ([c, r]: [number, number]) => c >= box[0] && c <= box[2] && r >= box[1] && r <= box[3];
            // the under-shapes cut on the raised and the liquid cells, the over-shapes on the liquid cells
            const inBox = [...(part === "under" ? raised.filter(within) : []), ...this.wetCells.filter(within)];
            // where in the box, not where on the map: a pan keeps every cluster's characters (the box clipped
            // differently by the window's edge changes its size, and so its key)
            const [bx, by] = [box[0], box[1]];
            const inside = members.map((p) => `${p.cells[0][0] - bx},${p.cells[0][1] - by}:${p.sig}`).join("|");
            const wet = layer === "grit" ? "" : this.surface.keyOf(box); // the film's cut (wet-surfaces)
            const wiped = layer === "blood" ? (this.smears?.leftKey(box) ?? "") : ""; // what the dragged bodies wiped of it
            const key = `${part}|${style}|${box[2] - bx},${box[3] - by}|${inBox.map(([c, r]) => `${c - bx},${r - by}`).join(";")}|${inside}${wet}${wiped}`;
            if (part === "over") g.globalCompositeOperation = "lighter";
            if (young) {
              let had = this.fresh.get(key);
              const due = !had || now - had.at >= YOUNG_FRAME_MS || now < had.at;
              const on = due || had?.place !== undefined ? gpuNow() : null;
              if (on) {
                if (due || had?.place !== where) had = { at: now, marks: [], place: where, drawn: this.throughGpu(on, members, box, inBox, part, scale, alpha, pass.at, rect, now, make, true, had?.drawn) };
                if (had!.drawn) g.drawImage(had!.drawn.image, had!.drawn.x, had!.drawn.y);
              } else {
                if (due || had?.place !== undefined) had = { at: now, marks: this.raster(members, box, inBox, part, scale, now, make, true) };
                drawInked(g, had!.marks, box[0], box[1], rect, alpha);
              }
              fresh.set(key, had!);
              this.youngBoxes.push(box);
            } else {
              const placed = `${key}|${where}|${box}`; // the drawing is on the canvas's pixels: by where the box lies
              let drawn = this.images.get(placed);
              if (drawn === undefined) {
                const on = gpuNow();
                if (on) drawn = this.throughGpu(on, members, box, inBox, part, scale, alpha, pass.at, rect, now, make, false);
                else {
                  let got = this.cache.get(key); // the characters: kept on the canvas path only
                  if (!got) {
                    got = this.raster(members, box, inBox, part, scale, now, make);
                    if (this.cache.size >= CACHE_MAX) this.cache.clear();
                    this.cache.set(key, got);
                  }
                  drawn = drawnOf(got, box, rect, alpha, part === "over", make);
                }
                if (this.images.size >= CACHE_MAX) this.images.clear();
                this.images.set(placed, drawn);
              }
              if (drawn) g.drawImage(drawn.image, drawn.x, drawn.y);
            }
            g.globalCompositeOperation = "source-over";
            if (part === "over") any = true;
          }
        }
      }
    }
    return any;
  }

  /** The clouds the pools by the water feed into it at `now` (gore on), on the under-image over the water's loop:
   * rastered at half the samples, kept on the water's cells, mixed toward its colour, worked again at most every
   * YOUNG_FRAME_MS. */
  private drawClouds(u: G, rect: CellRect, now: number, make: MakeCanvas): void {
    if (!this.sources.length) return;
    const step = this.cloudStep;
    if (!step || now - step.at >= YOUNG_FRAME_MS || now < step.at) {
      const marks: [GO.Source, Inked[]][] = [];
      for (const s of this.sources) {
        const clouds = GO.cloudsAt(s, now);
        if (!clouds.length || !s.cells.length) continue;
        const box = boxOf(s.cells);
        const [hx, hy] = [RX / 2, RY / 2];
        const [W, H] = [(box[2] - box[0] + 1) * hx, (box[3] - box[1] + 1) * hy];
        const canvas = make(W, H);
        const g = canvas.getContext("2d", { willReadFrequently: true }) as G;
        g.setTransform(hx, 0, 0, hy, -box[0] * hx, -box[1] * hy);
        GO.drawClouds(g, clouds);
        g.globalCompositeOperation = "destination-in"; // under the surface: only on the water
        g.fillStyle = "#000";
        g.beginPath();
        for (const [c, r] of s.cells) g.rect(c, r, 1, 1);
        g.fill();
        g.globalCompositeOperation = "source-over";
        g.setTransform(1, 0, 0, 1, 0, 0);
        marks.push([s, mosaicOfImage(g.getImageData(0, 0, W, H), 1, true)]);
      }
      this.cloudStep = { at: now, marks };
    }
    for (const [s, marks] of this.cloudStep!.marks) {
      const box = boxOf(s.cells);
      this.youngBoxes.push(box);
      drawInked(u, marks, box[0], box[1], rect, DOTS);
    }
  }

  /** The clouds' characters of the last step, by source (for the tests). */
  get clouds(): readonly [GO.Source, Inked[]][] {
    return this.cloudStep?.marks ?? [];
  }

  /** The liquid treatments at `now` drawn on the under-image (in the marks' slice, over the liquids' loop): their
   * characters worked again at most every YOUNG_FRAME_MS. On the canvas path each one's source is read at most
   * READS_A_STEP a compose; on the GPU path it is uploaded once, and each step is a field pass and the mosaic pass. */
  private drawTreatments(u: G, at: Place, rect: CellRect, now: number, make: MakeCanvas, where: string, gpuNow: () => { gpu: Gpu; pass: MosaicPass } | null): void {
    this.fx = this.fx.filter((e) => now - e.born < e.life || dropTexture(e));
    let reads = 0;
    for (const e of this.fx) {
      const age = now - e.born;
      if (age < 0) continue;
      const on = gpuNow();
      if (on) {
        if (!e.step || now - e.step.at >= YOUNG_FRAME_MS || now < e.step.at || e.step.place !== where) {
          e.step = { at: now, place: where, drawn: this.treatmentThroughGpu(on, e, age / 1000, at, rect, make, e.step?.drawn) };
        }
        this.youngBoxes.push(e.box);
        if (e.step.drawn) u.drawImage(e.step.drawn.image, e.step.drawn.x, e.step.drawn.y);
        continue;
      }
      if (!e.src) {
        if (reads >= READS_A_STEP) continue; // the rest wait for the next step: a turn's marks don't stall a frame
        reads++;
        e.src = readTreatment(e, make);
      }
      if (!e.last || now - e.last.at >= YOUNG_FRAME_MS || now < e.last.at) e.last = { at: now, marks: stepTreatment(e, age / 1000) };
      this.youngBoxes.push(e.box);
      drawInked(u, e.last.marks, e.box[0], e.box[1], rect, e.fx === "sizzle" ? 1 : DOTS);
    }
  }

  /** A step of treatment `e` through the GPU: the field pass over its uploaded source (lookOf()'s numbers), the mosaic
   * pass, and the copy onto its own image. */
  private treatmentThroughGpu(
    { gpu, pass }: { gpu: Gpu; pass: MosaicPass },
    e: Treatment,
    ageS: number,
    at: Place,
    rect: CellRect,
    make: MakeCanvas,
    into?: Drawn | null,
  ): Drawn | null {
    const [x, y] = rect(e.box[0], e.box[1]);
    const [, , x1, y1] = rect(e.box[2], e.box[3]);
    if (x1 <= x || y1 <= y) return null;
    const gl = gpu.context;
    const [cols, rows] = [e.box[2] - e.box[0] + 1, e.box[3] - e.box[1] + 1];
    const [W, H] = [cols * (RX / 2), rows * (RY / 2)];
    if (!e.gl || e.gl.generation !== gpu.generation) {
      const field = new Field(gl, W, H, Math.floor(Math.log2(Math.max(W, H))) + 1);
      field.upload(treatmentCanvas(e, make, false).canvas); // once: no read back, so no ration of reads
      const mask = new Uint32Array(cols * rows);
      for (const [c, r] of e.mask) mask[(r - e.box[1]) * cols + (c - e.box[0])] = 1;
      e.gl = { field, mask: maskTexture(gl, cols, rows, mask, null), generation: gpu.generation };
    }
    const look = lookOf(e, ageS);
    const out = gpu.field(W, H, HALF_LEVELS);
    const { program, u } = gpu.program("treatment", QUAD_VS, TREATMENT_FS, TREATMENT_UNIFORMS);
    gl.bindFramebuffer(gl.FRAMEBUFFER, out.fbo);
    gl.viewport(0, 0, W, H);
    gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(program);
    bind(gl, 0, e.gl.field.tex);
    bind(gl, 1, e.gl.mask);
    gl.uniform1i(u.uSrc, 0);
    gl.uniform1i(u.uCellMask, 1);
    gl.uniform1i(u.uMasked, e.fx === "steam" ? 0 : 1); // a cloud stays in the water, a sizzle on the lava; steam rises over the bank
    gl.uniform2f(u.uCells, cols, rows);
    gl.uniform2f(u.uPivot, e.pivot[0] - e.box[0], e.pivot[1] - e.box[1]);
    gl.uniform2f(u.uDrift, look.dx / QX, look.dy / QY);
    gl.uniform1f(u.uGrow, look.scale);
    gl.uniform1f(u.uLod, 1 + Math.log2(2 * look.blur + 1)); // level 1 is a quarter sample; a box 2r + 1 of those wide
    gl.uniform1f(u.uTop, e.gl.field.levels - 1);
    gl.uniform1f(u.uTint, look.tint);
    gl.uniform3f(u.uInk, look.ink[0] / 255, look.ink[1] / 255, look.ink[2] / 255);
    gl.bindVertexArray(this.emptyVao(gl));
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.bindVertexArray(null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    out.mips();
    pass.draw({ field: out, box: [e.box[0], e.box[1], cols, rows], place: at, scale: look.alpha, dots: e.fx === "sizzle" ? 1 : DOTS, half: true }, gpu.canvas.width, gpu.canvas.height);
    return copied(gpu.canvas, x, y, x1 - x, y1 - y, make, into);
  }

  /** A vertex array with no attributes (the quad is the vertex ID's), one for the context. */
  private emptyVao(gl: WebGL2RenderingContext): WebGLVertexArrayObject | null {
    if (this.vaoBuilt !== this.gpu!.generation) {
      this.vao = gl.createVertexArray();
      this.vaoBuilt = this.gpu!.generation;
    }
    return this.vao;
  }

  /** `shapes`' `part` over `box` through the GPU: rastered and uploaded, its characters drawn on the offscreen canvas
   * and copied in this same task onto the box's own image (`into` when it is still the box's size). */
  private throughGpu(
    { gpu, pass }: { gpu: Gpu; pass: MosaicPass },
    shapes: Placed[],
    box: Box,
    raised: [number, number][],
    part: "under" | "over",
    scale: number,
    alpha: number,
    at: Place,
    rect: CellRect,
    now: number,
    make: MakeCanvas,
    half: boolean,
    into?: Drawn | null,
  ): Drawn | null {
    const [x, y] = rect(box[0], box[1]);
    const [, , x1, y1] = rect(box[2], box[3]);
    if (x1 <= x || y1 <= y) return null;
    const [W, H] = half ? [(box[2] - box[0] + 1) * (RX / 2), (box[3] - box[1] + 1) * (RY / 2)] : [(box[2] - box[0] + 1) * RX, (box[3] - box[1] + 1) * RY];
    if (!this.scratchGl || this.scratchGl.width !== W || this.scratchGl.height !== H) this.scratchGl = make(W, H);
    this.drawShapes(this.scratchGl.getContext("2d") as G, W, H, shapes, box, raised, part, now, half, make);
    const field = gpu.field(W, H, half ? HALF_LEVELS : FULL_LEVELS);
    field.upload(this.scratchGl);
    const [cols, rows] = [box[2] - box[0] + 1, box[3] - box[1] + 1];
    pass.draw({ field, box: [box[0], box[1], cols, rows], place: at, scale: part === "under" ? scale : 1, dots: alpha, half }, gpu.canvas.width, gpu.canvas.height);
    return copied(gpu.canvas, x, y, x1 - x, y1 - y, make, into);
  }

  /** The characters of `shapes`' `part` over `box` (cells) at `now`: the under-shapes (their alpha times `scale`)
   * or the over-shapes, cut on `raised` (the cells they are hidden on); `half`: at half the samples (a young cluster's, rastered every step). */
  private raster(shapes: Placed[], box: Box, raised: [number, number][], part: "under" | "over", scale: number, now: number, make: MakeCanvas, half = false): Inked[] {
    const [rx, ry] = half ? [RX / 2, RY / 2] : [RX, RY];
    const [W, H] = [(box[2] - box[0] + 1) * rx, (box[3] - box[1] + 1) * ry];
    if (!this.scratch || this.scratch.width !== W || this.scratch.height !== H) this.scratch = make(W, H);
    const g = this.scratch.getContext("2d", { willReadFrequently: true }) as G;
    this.drawShapes(g, W, H, shapes, box, raised, part, now, half, make);
    return mosaicOfImage(g.getImageData(0, 0, W, H), part === "under" ? scale : 1, half);
  }

  /** What the dragged bodies wiped off the marks' blood over `box`, as an image's alpha (null: nothing). */
  private wipedOff(box: Box, make: MakeCanvas): HTMLCanvasElement | null {
    if (!this.smears?.leftKey(box)) return null;
    const image = make((box[2] - box[0] + 1) * POOL_PX, (box[3] - box[1] + 1) * POOL_PX);
    const g = image.getContext("2d")!;
    for (let r = box[1]; r <= box[3]; r++)
      for (let c = box[0]; c <= box[2]; c++) {
        const left = this.smears.left(c, r);
        if (!left) continue;
        const cell = g.createImageData(POOL_PX, POOL_PX);
        left.forEach((v, i) => (cell.data[4 * i + 3] = 255 * (1 - v)));
        g.putImageData(cell, (c - box[0]) * POOL_PX, (r - box[1]) * POOL_PX);
      }
    return image;
  }

  /** `shapes`' `part` over `box` on `g` (W x H samples), cut on `raised`. */
  private drawShapes(g: G, W: number, H: number, shapes: Placed[], box: Box, raised: [number, number][], part: "under" | "over", now: number, half: boolean, make: MakeCanvas): void {
    const [rx, ry] = half ? [RX / 2, RY / 2] : [RX, RY];
    const age = (p: Placed) => (now - p.born) / 1000;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.globalCompositeOperation = "source-over";
    g.clearRect(0, 0, W, H);
    g.setTransform(rx, 0, 0, ry, -box[0] * rx, -box[1] * ry);
    const draw = (p: Placed) => (part === "under" ? p.under(g, age(p)) : p.over?.(g, age(p)));
    const wiped = shapes[0]?.layer === "blood" ? this.wipedOff(box, make) : null;
    for (const p of shapes) if (!wiped || !p.solid) draw(p);
    if (wiped) {
      // map-3d-smears: what a dragged body wiped off; bone and ash, which it doesn't, after
      g.globalAlpha = 1;
      g.globalCompositeOperation = "destination-out";
      g.drawImage(wiped, box[0], box[1], box[2] - box[0] + 1, box[3] - box[1] + 1);
      g.globalCompositeOperation = "source-over";
      for (const p of shapes) if (p.solid) draw(p);
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = "destination-out"; // a mark under the bar is hidden by it, one on a liquid gone
    g.fillStyle = "#000";
    for (const [col, row] of raised) g.fillRect(col, row, 1, 1);
    g.setTransform(1, 0, 0, 1, 0, 0);
    // wet-surfaces: cut along the film's soft edge (its part on the puddle is drawn again, treated: drawWet()); the
    // grit (glass, debris) lies on under the water as it is
    const film = shapes[0]?.layer !== "grit" ? this.surface.maskOf(box, make) : null;
    if (film) g.drawImage(film, 0, 0, W, H);
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = 1;
  }
}

/** What one compose draws with (compose(), drawList()): the canvas's place and cells, the look's key, the clock. */
interface Pass {
  at: Place;
  grid: Box;
  style: string;
  where: string;
  raised: [number, number][];
  rect: CellRect;
  now: number;
  make: MakeCanvas;
  gpuNow: () => { gpu: Gpu; pass: MosaicPass } | null;
  fresh: Map<string, YoungStep>;
}

/** A node's baked floor (stacking-marks): the settled head of its list drawn once, the under- and over-shapes apart;
 * `key` its look and place, `ids` the shapes it holds (Placed.id), `n` how many, `any`: the over-image holds some. */
interface Floor {
  key: string;
  ids: string[];
  boxes: Box[]; // its shapes' cells grown by their reach (reach())
  n: number;
  under: HTMLCanvasElement;
  over: HTMLCanvasElement;
  any: boolean;
}

/** A young cluster's last step: when, its characters (canvas path) or its drawing and the place it was drawn at (GPU). */
interface YoungStep {
  at: number;
  marks: Inked[];
  place?: string;
  drawn?: Drawn | null;
}

const FULL_LEVELS = 3; // a field's mips: level 2 is a braille dot's box at full samples ...
const HALF_LEVELS = 2; // ... and level 1 at half samples

/** The box `x`, `y`, `w` x `h` of the GL `canvas` (drawn in this task) copied onto `into` (when it fits) or a new image. */
function copied(canvas: HTMLCanvasElement, x: number, y: number, w: number, h: number, make: MakeCanvas, into?: Drawn | null): Drawn {
  const image = into && into.image.width === w && into.image.height === h ? into.image : make(w, h);
  const g = image.getContext("2d")!;
  g.clearRect(0, 0, w, h);
  g.drawImage(canvas, x, y, w, h, 0, 0, w, h);
  return { image, x, y };
}

/** A box of cells: first column, first row, last column, last row. */
export type Box = [number, number, number, number];
/** A settled cluster's characters drawn at a place: its image and where its corner goes. */
interface Drawn {
  image: HTMLCanvasElement;
  x: number;
  y: number;
}

export const YOUNG_FRAME_MS = 80; // a young cluster is rastered again at most this often (the mosaic's arrival steps)

/** How long each layer's shapes change, in seconds: [their under-shapes, their over-shapes]. Blood dries for
 * DRY_FROM_S + DRY_S and a pool's sheen grows for POOL_S; soot spreads for 0.35 s and its glow and sparks last
 * GLOW_S. A shape past it is settled for that part: rastered once, cached, blitted. */
export const SETTLE: Record<Layer, [number, number]> = { blood: [DRY_FROM_S + DRY_S, POOL_S], soot: [0.35, GLOW_S], grit: [0.25, 0] };

/** `marks` over `box` drawn as drawInked() draws them onto the map, on an image of the box's own pixels (null:
 * nothing to draw); `lighter`: added, as the over-image is. */
function drawnOf(marks: Inked[], box: Box, rect: CellRect, alpha: number, lighter: boolean, make: MakeCanvas): Drawn | null {
  const [x, y] = rect(box[0], box[1]);
  const [, , x1, y1] = rect(box[2], box[3]);
  if (!marks.length || x1 <= x || y1 <= y) return null;
  const local: CellRect = (c, r) => {
    const [a, b, cc, d] = rect(c, r);
    return [a - x, b - y, cc - x, d - y];
  };
  const image = make(x1 - x, y1 - y);
  const g = image.getContext("2d")!;
  if (lighter) g.globalCompositeOperation = "lighter";
  drawInked(g, marks, box[0], box[1], local, alpha);
  return { image, x, y };
}

export const REACH = 2; // a shape's box: its cells grown by this many cells (a spray's drops, a burst's streaks)
export const POOL_FEEDS_MS = 1600; // a fresh pool by the water starts feeding clouds into it this long after it lands

/** The box of a shape's `cells` grown by its reach (REACH unless it says more; unclipped; empty cells: a box that
 * meets nothing). */
export function reach({ cells, reach: n = REACH }: { cells: [number, number][]; reach?: number }): Box {
  if (!cells.length) return [Infinity, Infinity, -Infinity, -Infinity];
  const b = boxOf(cells);
  return [b[0] - n, b[1] - n, b[2] + n, b[3] + n];
}

/** The box of `cells`. */
function boxOf(cells: [number, number][]): Box {
  const xs = cells.map((c) => c[0]);
  const ys = cells.map((c) => c[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}
export const CACHE_MAX = 512; // the settled clusters a node keeps the characters of

/** The clusters of `run`: its shapes whose boxes (their cells grown by their reach, clipped to `grid`) overlap, each
 * box and its shapes in run order. A shape whose box is off the grid is left out. */
export function clusters<T extends { cells: [number, number][]; reach?: number }>(run: T[], grid: Box): [Box, T[]][] {
  let out: [Box, T[]][] = [];
  for (const p of run) {
    if (!p.cells.length) continue;
    const r = reach(p);
    let box: Box = [Math.max(grid[0], r[0]), Math.max(grid[1], r[1]), Math.min(grid[2], r[2]), Math.min(grid[3], r[3])];
    if (box[0] > box[2] || box[1] > box[3]) continue;
    let members = [p];
    for (let merged = true; merged; ) {
      merged = false;
      const rest: [Box, T[]][] = [];
      for (const [b, ms] of out) {
        if (b[0] <= box[2] && box[0] <= b[2] && b[1] <= box[3] && box[1] <= b[3]) {
          box = [Math.min(b[0], box[0]), Math.min(b[1], box[1]), Math.max(b[2], box[2]), Math.max(b[3], box[3])];
          members = [...ms, ...members];
          merged = true;
        } else rest.push([b, ms]);
      }
      out = rest;
    }
    out.push([box, members]);
  }
  // each cluster's shapes back in run order
  const order = new Map(run.map((p, i) => [p, i]));
  for (const c of out) c[1].sort((a, b) => order.get(a)! - order.get(b)!);
  return out;
}

// ------------------------------------------------------------------------------------------------ marks on liquids

type LiquidKind = "water" | "lava";
type Fx = "cloud" | "steam" | "sizzle";

/** Each layer's treatments on each liquid: (what, its ink, its life in ms). Soot on lava: nothing (lava burns). */
export const TREATMENTS: Record<Layer, Record<LiquidKind, [Fx, string, number][]>> = {
  blood: {
    water: [["cloud", "#8a2a30", 7000]],
    lava: [
      ["sizzle", "#1a0a05", 1600],
      ["steam", "#d8d0c8", 1200],
    ],
  },
  soot: { water: [["steam", "#dfe9f2", 2000]], lava: [] },
  grit: { water: [], lava: [] }, // debris sinks or burns unseen
};
/** The ink of the cloud of a sheet's own blood colour: that colour, lighter, so oil clouds blue and tar stays black. */
function cloudOf(own: string): string {
  return `#${rgbOf(own)
    .map((v) => Math.min(255, Math.round(v * OWN_CLOUD)).toString(16).padStart(2, "0"))
    .join("")}`;
}
export const READS_A_STEP = 4; // the treatments' sources read back a compose at most (about 1.4 ms each)
export const DOTS = 1.8; // a treatment's braille drawn at this times its level (they stay under a half: dots)
const LANDING_S: Record<Layer, number> = { blood: 1.2, soot: 0.35, grit: 0.25 }; // a shape's age when its source is read
const CLOUD_GROW = 0.9; // a cloud grows to 1.9 times its size ...
const CLOUD_DRIFT = 0.1; // ... drifting with the water this many cells a second ...
const CLOUD_INK = 0.46; // ... its ink, once a cloud (under a half: braille)
const STEAM_RISE = 0.7; // steam rises this many cells
const STEAM_INK = 0.46;
const HOT = "#ffd27a"; // blood hitting the lava: white-hot, then the sizzle's own dark crust ink
const QX = RX / 4; // a treatment's source: a quarter of the samples (16 x 16 a cell)
const QY = RY / 4;

interface Treatment {
  id: string; // its shape's keys and first cell
  fx: Fx;
  kind: LiquidKind;
  shape: Placed;
  born: number; // ms
  life: number; // ms
  box: Box;
  mask: [number, number][]; // the box's cells of its liquid
  pivot: [number, number]; // its shape's middle, in cells
  ink: string;
  last?: { at: number; marks: Inked[] };
  src?: Source;
  gl?: { field: Field; mask: WebGLTexture | null; generation: number }; // its source on the GPU, uploaded once
  step?: { at: number; place: string; drawn: Drawn | null }; // the GPU path's last step
}
/** A treatment's source: the part of its shape on its liquid, read back once at a quarter of the samples. */
interface Source {
  W: number; // the half samples' size (the mosaic's)
  H: number;
  w: number; // the source's (a quarter of the samples)
  h: number;
  lit: Box; // the samples holding ink
  a: Float32Array; // the alpha of the shape's part on the liquid
  mean: RGB; // its colour
  mask: Uint8Array; // the box's cells of the liquid
  cells: number; // the box's width in cells
  tmp: Float32Array;
  out: Float32Array;
  rgba: Uint8ClampedArray;
}

const sstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const mixRgb = (x: RGB, y: RGB, k: number): RGB => x.map((v, i) => v + (y[i] - v) * k) as RGB;

/** `e`'s shape as it lands (LANDING_S), kept on its liquid's cells, on a canvas of its own at half the samples. */
function treatmentCanvas(e: Treatment, make: MakeCanvas, reading: boolean): { canvas: HTMLCanvasElement; g: G; W: number; H: number } {
  const [bx, by] = [e.box[0], e.box[1]];
  const [hx, hy] = [RX / 2, RY / 2];
  const [W, H] = [(e.box[2] - bx + 1) * hx, (e.box[3] - by + 1) * hy];
  const canvas = make(W, H);
  const g = canvas.getContext("2d", { willReadFrequently: reading }) as G;
  g.setTransform(hx, 0, 0, hy, -bx * hx, -by * hy);
  e.shape.under(g, LANDING_S[e.shape.layer]);
  g.globalAlpha = 1;
  g.globalCompositeOperation = "destination-in";
  g.beginPath();
  for (const [c, r] of e.mask) g.rect(c, r, 1, 1);
  g.fill();
  g.globalCompositeOperation = "source-over";
  g.setTransform(1, 0, 0, 1, 0, 0);
  return { canvas, g, W, H };
}

/** Its GPU source given back (a treatment over or dropped); false, so a filter drops the treatment too. */
function dropTexture(e: Treatment): false {
  e.gl?.field.delete();
  e.gl = undefined;
  return false;
}

/** The field pass of a treatment: its source moved and grown about its pivot, blurred by a mip level, kept on its
 * liquid's cells (not steam), tinted toward its ink; the alpha fades through the mosaic's scale. */
const TREATMENT_UNIFORMS = ["uSrc", "uCellMask", "uMasked", "uCells", "uPivot", "uDrift", "uGrow", "uLod", "uTop", "uTint", "uInk"];
const TREATMENT_FS = `#version 300 es
precision highp float;
precision highp int;
precision highp usampler2D;
precision highp sampler2D;
uniform sampler2D uSrc;
uniform usampler2D uCellMask;
uniform bool uMasked;
uniform vec2 uCells, uPivot, uDrift;
uniform float uGrow, uLod, uTop, uTint;
uniform vec3 uInk;
out vec4 color;
void main() {
  vec2 c = gl_FragCoord.xy / ${glsl(RX / 2)};
  vec2 uv = ((c - uPivot - uDrift) / uGrow + uPivot) / uCells;
  color = vec4(0.0);
  if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return;
  if (uMasked && texelFetch(uCellMask, ivec2(c), 0).r == 0u) return;
  float v = min(1.0, textureLod(uSrc, uv, uLod).a);
  vec4 top = textureLod(uSrc, vec2(0.5), uTop); // its mean colour: the top of the mips, premultiplied
  vec3 mean = top.a > 0.0 ? top.rgb / top.a : vec3(0.0);
  color = vec4(mix(mean, uInk, uTint) * v, v);
}`;

/** `e`'s shape as it lands, read back once and averaged 2 x 2 from the half
 * samples: its alpha, where it lies and its mean colour (every step after works on these arrays: a canvas read back
 * on every step cost about 3 ms a treatment). */
function readTreatment(e: Treatment, make: MakeCanvas): Source {
  const [bx, by] = [e.box[0], e.box[1]];
  const { g: s, W, H } = treatmentCanvas(e, make, true);
  const d = s.getImageData(0, 0, W, H).data;
  const [w, h] = [W / 2, H / 2];
  const a = new Float32Array(w * h);
  let [rr, gg, bb, ww] = [0, 0, 0, 0];
  let [x0, y0, x1, y1] = [w, h, -1, -1];
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      let v = 0;
      for (const [ox, oy] of QUAD) {
        const k = ((2 * y + oy) * W + 2 * x + ox) * 4;
        const al = d[k + 3] / 255;
        v += al;
        [rr, gg, bb, ww] = [rr + d[k] * al, gg + d[k + 1] * al, bb + d[k + 2] * al, ww + al];
      }
      a[y * w + x] = v / 4;
      if (v > 0.04) [x0, y0, x1, y1] = [Math.min(x0, x), Math.min(y0, y), Math.max(x1, x), Math.max(y1, y)];
    }
  const cells = e.box[2] - bx + 1;
  const mask = new Uint8Array(cells * (e.box[3] - by + 1));
  for (const [c, r] of e.mask) mask[(r - by) * cells + (c - bx)] = 1;
  const mean: RGB = ww ? [rr / ww, gg / ww, bb / ww] : [0, 0, 0];
  return { W, H, w, h, a, lit: [x0, y0, x1, y1], mean, mask, cells, tmp: new Float32Array(w * h), out: new Float32Array(w * h), rgba: new Uint8ClampedArray(W * H * 4) };
}

const QUAD: [number, number][] = [
  [0, 0],
  [1, 0],
  [0, 1],
  [1, 1],
];

/** How `e` looks `ageS` seconds in: its scale about its pivot, its drift (samples), its blur (samples), how far its
 * colour goes to its ink, its alpha, its ink. */
function lookOf(e: Treatment, ageS: number): { scale: number; dx: number; dy: number; blur: number; tint: number; alpha: number; ink: RGB } {
  const k = ageS / (e.life / 1000);
  if (e.fx === "cloud")
    return {
      scale: 1 + CLOUD_GROW * (1 - (1 - k) ** 2),
      dx: CLOUD_DRIFT * ageS * QX,
      dy: CLOUD_DRIFT * 0.35 * ageS * QY,
      blur: (0.03 + 0.12 * k) * QX,
      tint: 0.75 * sstep(0, 0.35, k),
      alpha: (1 - k) ** 0.9 * (0.92 + (CLOUD_INK - 0.92) * sstep(0.04, 0.3, k)),
      ink: rgbOf(e.ink),
    };
  if (e.fx === "steam")
    return { scale: 1 + 0.6 * k, dx: 0, dy: -STEAM_RISE * k * QY, blur: (0.08 + 0.15 * k) * QX, tint: 1, alpha: STEAM_INK * (1 - k) ** 0.8 * sstep(0, 0.08, k), ink: rgbOf(e.ink) };
  // a sizzle: it flares, then shrinks as it crusts, white-hot as it hits, then dark
  return {
    scale: 1 + 0.25 * sstep(0, 0.2, k) - 0.45 * sstep(0.2, 1, k),
    dx: 0,
    dy: 0,
    blur: 0,
    tint: 1,
    alpha: 0.95 * (1 - k) ** 1.2,
    ink: mixRgb(rgbOf(HOT), rgbOf(e.ink), sstep(0.05, 0.45, k)),
  };
}

/** A step of `e` at `ageS`, in plain arrays over its lit part: the source moved and grown (bilinear), its alpha
 * box-blurred, kept on its liquid's cells (not steam: it rises over the bank), tinted, doubled back to the half
 * samples and turned into characters. */
function stepTreatment(e: Treatment, ageS: number): Inked[] {
  const src = e.src!;
  const { W, w, h, a, tmp, out, rgba, mask, cells } = src;
  const { scale, dx, dy, blur, tint, alpha, ink } = lookOf(e, ageS);
  const [pcx, pcy] = [(e.pivot[0] - e.box[0]) * QX, (e.pivot[1] - e.box[1]) * QY];
  const r = Math.round(blur);
  const [lx0, ly0, lx1, ly1] = src.lit;
  const map = (v: number, p: number, d: number) => (v - p) * scale + p + d;
  const X0 = Math.max(0, Math.floor(map(lx0, pcx, dx)) - r - 1);
  const X1 = Math.min(w - 1, Math.ceil(map(lx1 + 1, pcx, dx)) + r + 1);
  const Y0 = Math.max(0, Math.floor(map(ly0, pcy, dy)) - r - 1);
  const Y1 = Math.min(h - 1, Math.ceil(map(ly1 + 1, pcy, dy)) + r + 1);
  out.fill(0);
  rgba.fill(0);
  if (lx1 < 0 || X1 < X0 || Y1 < Y0 || scale <= 0) return [];
  const inv = 1 / scale;
  const at = (x: number, y: number) => (x >= 0 && x < w && y >= 0 && y < h ? a[y * w + x] : 0);
  for (let y = Y0; y <= Y1; y++) {
    const sy = (y + 0.5 - pcy - dy) * inv + pcy - 0.5;
    const y0 = Math.floor(sy);
    const fy = sy - y0;
    for (let x = X0; x <= X1; x++) {
      const sx = (x + 0.5 - pcx - dx) * inv + pcx - 0.5;
      const x0 = Math.floor(sx);
      const fx = sx - x0;
      const t0 = at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx;
      const t1 = at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx;
      out[y * w + x] = t0 * (1 - fy) + t1 * fy;
    }
  }
  if (r > 0) blurBox(out, tmp, w, [X0, Y0, X1, Y1], r);
  const col = mixRgb(src.mean, ink, tint);
  const keep = e.fx !== "steam"; // a cloud stays in the water, a sizzle on the lava; steam rises over the bank
  for (let y = Y0; y <= Y1; y++) {
    const row = Math.floor(y / QY) * cells;
    for (let x = X0; x <= X1; x++) {
      let v = out[y * w + x];
      if (keep && !mask[row + Math.floor(x / QX)]) v = 0;
      if (v < 0.01) continue;
      for (const [ox, oy] of QUAD) {
        const i = ((2 * y + oy) * W + 2 * x + ox) * 4;
        rgba[i] = col[0];
        rgba[i + 1] = col[1];
        rgba[i + 2] = col[2];
        rgba[i + 3] = Math.min(1, v) * 255;
      }
    }
  }
  return mosaicOfImage({ width: W, height: src.H, data: rgba }, alpha, true);
}

// ------------------------------------------------------------------------------------------- marks on a wet floor

/** How long a stain's part on a puddle is treated (ms): it blooms in water, beads on oil (wet-surfaces). */
export const WET_LIFE: Record<WetKind, number> = { water: 3000, oil: 700 };
const WET_DOTS = 1.6; // a treated part's braille drawn at this times its level ...
const WET_LIFT = 1.25; // ... and the part at the marks' opacity times this
const BEAD_SEED = 41; // the drops' noise, plus the marks' seed
/** What blood and soot turn toward on each liquid, per tileset tone: diluted in water, darkened on oil. */
export const DILUTE: Record<"dark" | "light", Record<WetKind, { blood: string; soot: string }>> = {
  dark: { water: { blood: "#a8404a", soot: "#4a4e52" }, oil: { blood: "#4a0a0a", soot: "#1a1814" } },
  light: { water: { blood: "#d0606a", soot: "#8a8e92" }, oil: { blood: "#5a0a0a", soot: "#2a2620" } },
};

/** A shape's part on a liquid's film: its box (its cells grown by REACH), pivot, the seed of its marks, when it
 * arrived; its source (read once), its last young step and its settled characters. */
interface WetFx {
  key: string;
  kind: WetKind;
  shape: Placed;
  born: number;
  box: Box;
  pivot: [number, number];
  seed: number;
  src?: WetSrc;
  last?: { at: number; marks: Inked[] };
  final?: Inked[];
}
/** A WetFx's source at a quarter of the samples: the alpha of its shape on the liquid, the liquid's soft mask, the
 * mean colour, and the work arrays. */
interface WetSrc {
  w: number;
  h: number;
  a: Float32Array;
  mask: Float32Array;
  mean: RGB;
  out: Float32Array;
  tmp: Float32Array;
}

/** A stable number from a shape's mark keys ("kind:seed"): the treatment's randomness, never the clock's. */
function seedOf(keys: string[]): number {
  let h = 2166136261;
  for (const ch of keys.join(" ")) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

/** A box blur of radius `r` of `out` (`w` samples a line) over `box`, horizontal then vertical, through `tmp`. */
function blurBox(out: Float32Array, tmp: Float32Array, w: number, box: Box, r: number): void {
  const [X0, Y0, X1, Y1] = box;
  const n = 2 * r + 1;
  for (let y = Y0; y <= Y1; y++) {
    let sum = 0;
    for (let x = X0 - r; x <= X0 + r; x++) sum += x >= 0 && x < w ? out[y * w + x] : 0;
    for (let x = X0; x <= X1; x++) {
      tmp[y * w + x] = sum / n;
      const [add, sub] = [x + r + 1, x - r];
      sum += (add < w ? out[y * w + add] : 0) - (sub >= 0 ? out[y * w + sub] : 0);
    }
  }
  for (let x = X0; x <= X1; x++) {
    let sum = 0;
    for (let y = Y0 - r; y <= Y0 + r; y++) sum += y >= Y0 && y <= Y1 ? tmp[y * w + x] : 0;
    for (let y = Y0; y <= Y1; y++) {
      out[y * w + x] = sum / n;
      const [add, sub] = [y + r + 1, y - r];
      sum += (add <= Y1 ? tmp[add * w + x] : 0) - (sub >= Y0 ? tmp[sub * w + x] : 0);
    }
  }
}
