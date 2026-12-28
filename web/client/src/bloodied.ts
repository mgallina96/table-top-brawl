// Soiled labels (gore-effects, fighter-soil): with the gore flag on, a fighter's label carries their soil, one coat per
// look (`blood`, `burnt`, `acid`, `poison`), drawn only over the label's glyphs (`source-atop` on the glyph's own
// bitmap), each its own blotches seeded by the fighter and the look, more of them the higher that look's share of their
// max HP (full at FULL), layered SOILS from the bottom: blood in the look of their material (paletteOf(): blood in
// their colour, ichor with clots, glossy oil, bone chips, ash smudges), burnt as char with ember flecks, acid as the
// puddles' yellow-green tint with pale pits, poison as livid purple blotches with sickly green veins. Nothing moves;
// the stain is cached with the glyph, keyed by its coats and look (stainKey()). A dead fighter keeps the soil they died
// with. A figure (a fighter drawn as an icon) gets the same stain over its shape (figureStains(), stainShape()), and a
// partial cover's glyph a blood coat from its `stain` marks (coverStains()).
import { GLOW as ACID_GLOW, INK as ACID_INK, RIM as ACID_RIM } from "./acid";
import { AGED, ageOf, rng, type GroundMark } from "./ground";
import { MATERIALS, fieldsOf, type RGB } from "./gore";
import type { LivingEntry, LyingEntry } from "./lying";

export const FULL = 0.5; // a look's share of max HP at which its coat is full
export const LEAST = 0.05; // a look's share below this draws nothing
export const STEPS = 8; // a coat's steps between none and full (the glyph cache's key)
const BLOTS = 30; // blotches at a full coat
const AGE_STEPS = 4; // a cover's stain ages in this many steps (the glyph cache's key)
export const COVER_LEVELS = [0, 3, 5, STEPS]; // a cover's stain level by its stain marks: none, one, two, three or more

/** A look of soil (fighter-soil: vocab.SOIL_LOOKS's values). */
export type Soil = "blood" | "burnt" | "acid" | "poison";
export const SOILS: readonly Soil[] = ["burnt", "poison", "acid", "blood"]; // drawn in this order, bottom to top

/** What a blood coat looks like: the material (`gore`: blood, ichor, oil, bone, ash), the fighter's own colour (none:
 * the material's, or for blood the default dark reds) and how far it has aged toward AGED (0 to 1, blood only). */
export interface StainLook {
  mat: string;
  colour?: string;
  aged?: number;
}

/** One look's coat: the look and its level (1 to STEPS). */
export interface Coat {
  soil: Soil;
  level: number;
}

/** A stain to draw: its coats (in SOILS order), the look of its blood coat and whether the floor is light (the acid's
 * ink is the puddles', by the tileset's floor). */
export interface Stain {
  coats: Coat[];
  look: StainLook;
  light?: boolean;
  cover?: Cover; // on a 3D card (cardsoil.ts); none: its defaults
}

/** How the 3D cards are stained (settings.json's `gore_most_covered` and `gore_spare_face`): the share of the ink a look
 * covers at its fullest, and how much later the middle of the face is reached. */
export type Cover = readonly [most: number, spared: number];

export const BLOOD: StainLook = { mat: "blood" };

/** A stain of one blood coat at `level` in `look` (a cover's). */
export function bloodStain(level: number, look: StainLook = BLOOD): Stain {
  return { coats: [{ soil: "blood", level }], look };
}

/** The look a wire entry's material element names ("oil:#1a4fd0", "blood:#aa1010", "bone:"); none or junk: blood. */
export function lookOf(wire: unknown): StainLook {
  if (typeof wire !== "string" || !wire) return BLOOD;
  const [mat, colour] = wire.split(":", 2);
  const out: StainLook = { mat: mat || "blood" };
  if (colour && /^#[0-9a-fA-F]{6}$/.test(colour)) out.colour = colour;
  return out;
}

/** A look's part of a glyph cache key. */
export function lookKey(look: StainLook): string {
  return `${look.mat}:${look.colour ?? ""}:${look.aged ?? 0}`;
}

/** A stain's glyph cache key: its coats, its look and the floor's tone. */
export function stainKey(stain: Stain): string {
  return `${stain.coats.map((c) => `${c.soil}${c.level}`).join(",")}|${lookKey(stain.look)}|${stain.light ? "l" : "d"}`;
}

/** A look's coat level at `share` of the max HP: 0 below LEAST, else 1 to STEPS (full at FULL). */
export function coatLevel(share: unknown): number {
  if (typeof share !== "number" || !(share >= LEAST)) return 0;
  return Math.max(1, Math.round(Math.min(1, share / FULL) * STEPS));
}

/** The coats of a wire soil ({look: share}), in SOILS order; junk and unknown looks: none. */
export function coatsOf(soil: unknown): Coat[] {
  if (!soil || typeof soil !== "object") return [];
  const shares = soil as Record<string, unknown>;
  return SOILS.map((s) => ({ soil: s, level: coatLevel(shares[s]) })).filter((c) => c.level > 0);
}

type Form = "runs" | "chips" | "smudges";

/** How a look is painted: its two inks (`dark` the clots, `ink` the rest), its form (runs of a liquid, bone's chips,
 * ash's smudges) and, for oil, a gloss. */
export interface Palette {
  ink: string;
  dark: string;
  form: Form;
  gloss?: string;
}

const rgb = (c: RGB) => `rgb(${c.map((v) => Math.max(0, Math.min(255, Math.round(v)))).join(",")})`;
const mix = (a: RGB, b: RGB, k: number): RGB => a.map((v, i) => v + (b[i] - v) * k) as RGB;
const scale = (c: RGB, k: number): RGB => c.map((v) => v * k) as RGB;
function hexRgb(hex: string): RGB {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) || 0) as RGB;
}
const rgba = (hex: string, a: number) => {
  const [r, g, b] = hexRgb(hex);
  return `rgba(${r},${g},${b},${a})`;
};

/** The palette of `look`: blood its colour (dark red by default), ichor green with darker clots, oil its colour or
 * near-black with a gloss, bone pale chips, ash grey smudges; blood mixed toward AGED by its `aged`. */
export function paletteOf(look: StainLook): Palette {
  const own = look.colour ? hexRgb(look.colour) : null;
  const mat = look.mat in MATERIALS || look.mat === "blood" ? look.mat : "blood";
  const aged = mat === "blood" ? Math.max(0, Math.min(1, look.aged ?? 0)) : 0;
  const age = (c: RGB) => rgb(aged ? mix(c, AGED, aged) : c);
  if (mat === "bone") return { ink: rgb(MATERIALS.bone[0]), dark: rgb(MATERIALS.bone[1]), form: "chips" };
  if (mat === "ash") return { ink: rgb(MATERIALS.ash[0]), dark: rgb(MATERIALS.ash[1]), form: "smudges" };
  if (mat === "ichor" || mat === "oil") {
    const [fresh, dried] = own ? [own, scale(own, 0.6)] : MATERIALS[mat];
    const dark = mat === "ichor" ? scale(dried, 0.7) : dried;
    return { ink: rgb(fresh), dark: rgb(dark), form: "runs", gloss: mat === "oil" ? "rgba(235,240,255,0.55)" : undefined };
  }
  const [ink, dark]: RGB[] = own ? [own, scale(own, 0.66)] : [[128, 12, 20], [84, 8, 12]];
  return { ink: age(ink), dark: age(dark), form: "runs" };
}

// the inks of the other looks (fighter-soil)
export const CHAR = "#1e1712"; // burnt: the char
export const SOOT = "#3a332c"; // its softer soot round it
export const SINGE = "#6b3a1a"; // the singed brown round the soot
export const EMBER = "#a8461a"; // the dull ember flecks at the char's edges
export const PIT = "#d8e6a0"; // acid: the pale pits it etches
export const LIVID = "#5a2a6a"; // poison: the livid blotches
export const SICKLY = "#6a8a3a"; // their sickly green edges and veins
export const VEIN = "#3a1446"; // the darker veins among them

/** A generator seeded by `text` and `soil`: the same fighter and look are always soiled alike. */
function seeded(text: string, soil: Soil): () => number {
  let seed = 7;
  for (const ch of `${text}:${soil}`) seed = (seed * 31 + ch.charCodeAt(0)) | 0;
  return rng(seed);
}

/** A blob of a few overlapping circles round `x`, `y` (radius `size`): a ragged patch rather than a disc. */
function blob(g: CanvasRenderingContext2D, r: () => number, x: number, y: number, size: number, lobes = 3): void {
  g.beginPath();
  g.arc(x, y, size, 0, Math.PI * 2);
  for (let k = 0; k < lobes; k++) {
    const a = r() * Math.PI * 2;
    const d = size * (0.5 + r() * 0.5);
    const [cx, cy, rk] = [x + Math.cos(a) * d, y + Math.sin(a) * d, size * (0.45 + r() * 0.35)];
    g.moveTo(cx + rk, cy);
    g.arc(cx, cy, rk, 0, Math.PI * 2);
  }
  g.fill();
}

/** The blood coat: blotches and runs (a liquid), chips (bone) or smudges (ash) in the material's palette. */
function paintBlood(g: CanvasRenderingContext2D, w: number, h: number, r: () => number, stain: number, look: StainLook): void {
  const [sx, sy] = [w / 64, h / 40]; // the prototype's 64 x 40 label box
  const u = Math.min(sx, sy);
  const p = paletteOf(look);
  for (let i = 0, n = Math.round(stain * BLOTS); i < n; i++) {
    const [x, y] = [r() * w, (6 + r() * 28) * sy];
    const size = (2 + r() * 4.5 * stain) * u;
    const run = r();
    const len = (4 + r() * 10 * stain) * sy;
    g.fillStyle = i % 3 ? p.ink : p.dark;
    if (p.form === "chips") {
      // pale chips: small angular flakes, no liquid
      g.beginPath();
      g.ellipse(x, y, size * 0.7, size * 0.35, run * Math.PI, 0, Math.PI * 2);
      g.fill();
      continue;
    }
    if (p.form === "smudges") {
      g.globalAlpha = 0.65;
      g.beginPath();
      g.arc(x, y, size * 1.4, 0, Math.PI * 2);
      g.fill();
      g.globalAlpha = 1;
      continue;
    }
    g.beginPath();
    g.arc(x, y, size, 0, Math.PI * 2);
    g.fill();
    if (run < 0.6) g.fillRect(x - sx, y, 2 * sx, len);
    if (p.gloss && i % 4 === 0) {
      g.fillStyle = p.gloss;
      g.beginPath();
      g.ellipse(x - size * 0.3, y - size * 0.35, size * 0.35, size * 0.18, -0.5, 0, Math.PI * 2);
      g.fill();
    }
  }
}

/** The burnt coat: ragged char patches in soot and a singed brown halo, a few dull ember flecks at their edges; no runs. */
function paintBurnt(g: CanvasRenderingContext2D, w: number, h: number, r: () => number, stain: number): void {
  const [sx, sy] = [w / 64, h / 40];
  const u = Math.min(sx, sy);
  for (let i = 0, n = Math.round(stain * BLOTS * 0.8); i < n; i++) {
    const [x, y] = [r() * w, (4 + r() * 32) * sy];
    const size = (3.5 + r() * 5.5 * stain) * u;
    g.fillStyle = rgba(SINGE, 0.5);
    blob(g, r, x, y, size * 1.45);
    g.fillStyle = SOOT;
    blob(g, r, x, y, size * 1.2);
    g.fillStyle = CHAR;
    blob(g, r, x, y, size);
    for (let k = 0, m = 1 + Math.floor(r() * 2.4); k < m; k++) {
      const a = r() * Math.PI * 2;
      g.fillStyle = EMBER;
      g.beginPath();
      g.arc(x + Math.cos(a) * size * 1.2, y + Math.sin(a) * size * 1.2, 1.3 * u, 0, Math.PI * 2);
      g.fill();
    }
  }
}

/** The acid coat: the glyphs tinted in the puddles' ink (stronger the higher the coat), brighter patches of it and
 * pale pits, each with a darker rim. */
function paintAcid(g: CanvasRenderingContext2D, w: number, h: number, r: () => number, stain: number, light: boolean): void {
  const [sx, sy] = [w / 64, h / 40];
  const u = Math.min(sx, sy);
  const tone = light ? "light" : "dark";
  g.fillStyle = rgba(ACID_INK[tone], 0.25 + 0.4 * stain);
  g.fillRect(0, 0, w, h);
  for (let i = 0, n = Math.round(stain * BLOTS * 0.5); i < n; i++) {
    const [x, y] = [r() * w, (4 + r() * 32) * sy];
    const size = (3 + r() * 5 * stain) * u;
    g.fillStyle = rgba(ACID_GLOW[tone], 0.55);
    blob(g, r, x, y, size, 2);
  }
  for (let i = 0, n = Math.round(stain * BLOTS * 0.6); i < n; i++) {
    const [x, y] = [r() * w, (4 + r() * 32) * sy];
    const size = (1 + r() * 1.6) * u;
    g.fillStyle = ACID_RIM[tone];
    g.beginPath();
    g.arc(x, y, size * 1.5, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = PIT;
    g.beginPath();
    g.arc(x, y, size, 0, Math.PI * 2);
    g.fill();
  }
}

/** The poison coat: livid purple blotches with sickly green edges, and short veins of that green off them. */
function paintPoison(g: CanvasRenderingContext2D, w: number, h: number, r: () => number, stain: number): void {
  const [sx, sy] = [w / 64, h / 40];
  const u = Math.min(sx, sy);
  for (let i = 0, n = Math.round(stain * BLOTS * 0.6); i < n; i++) {
    const [x, y] = [r() * w, (4 + r() * 32) * sy];
    const size = (3 + r() * 5 * stain) * u;
    g.fillStyle = SICKLY;
    blob(g, r, x, y, size * 1.12, 2);
    g.fillStyle = LIVID;
    blob(g, r, x, y, size, 2);
    g.strokeStyle = i % 2 ? SICKLY : VEIN;
    g.lineWidth = 1.2 * u;
    for (let k = 0, m = 1 + Math.floor(r() * 3); k < m; k++) {
      const a = r() * Math.PI * 2;
      const [x0, y0] = [x + Math.cos(a) * size, y + Math.sin(a) * size];
      const len = size * (1 + r() * 1.5);
      const bend = (r() - 0.5) * 1.2;
      g.beginPath();
      g.moveTo(x0, y0);
      g.quadraticCurveTo(x0 + Math.cos(a + bend) * len * 0.6, y0 + Math.sin(a + bend) * len * 0.6, x0 + Math.cos(a) * len, y0 + Math.sin(a) * len);
      g.stroke();
    }
  }
}

/** Paint `stain` on `g` (a bitmap `w` x `h`) with the current composite operation, coat after coat (SOILS order),
 * each seeded by `text` and its look so the same thing is always soiled alike. */
function paint(g: CanvasRenderingContext2D, w: number, h: number, text: string, stain: Stain): void {
  for (const coat of stain.coats) {
    if (coat.level <= 0) continue;
    const r = seeded(text, coat.soil);
    const k = Math.min(1, coat.level / STEPS);
    if (coat.soil === "burnt") paintBurnt(g, w, h, r, k);
    else if (coat.soil === "acid") paintAcid(g, w, h, r, k, !!stain.light);
    else if (coat.soil === "poison") paintPoison(g, w, h, r, k);
    else paintBlood(g, w, h, r, k, stain.look);
  }
}

/** Whether `stain` draws anything. */
export function stained(stain: Stain | undefined): stain is Stain {
  return !!stain && stain.coats.some((c) => c.level > 0);
}

/** The label's glyphs on `g` (a bitmap `w` x `h`, the glyphs already drawn) soiled with `stain`, `source-atop`: only
 * over what is drawn. */
export function stainGlyph(g: CanvasRenderingContext2D, w: number, h: number, text: string, stain: Stain): void {
  if (!stained(stain)) return;
  g.save();
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.globalCompositeOperation = "source-atop";
  paint(g, w, h, text, stain);
  g.restore();
}

/** The stain alone of a shape: `mask` (anything drawn on it is the shape) soiled with `stain`, on a new bitmap of its
 * size from `make`, transparent outside the shape (`destination-in`). An icon's stain (figures). */
export function stainShape(mask: HTMLCanvasElement, text: string, stain: Stain, make: (w: number, h: number) => HTMLCanvasElement): HTMLCanvasElement {
  const out = make(mask.width, mask.height);
  const g = out.getContext("2d")!;
  if (!stained(stain)) return out;
  paint(g, mask.width, mask.height, text, stain);
  g.globalCompositeOperation = "destination-in";
  g.drawImage(mask, 0, 0);
  g.globalCompositeOperation = "source-over";
  return out;
}

/** Each fighter's stain from the wire, by key: the living's soil (their 4th element) and every lying fighter's (their
 * 5th, the dead keeping the soil they died with), each in their look (their last element, lookOf()); `light`: the
 * floor is light. A living entry wins over a lying one of the same fighter. Only the soiled are in it. */
function soiledByKey(living: readonly LivingEntry[], lying: readonly LyingEntry[], light: boolean): Map<string, { at: string; stain: Stain }> {
  const out = new Map<string, { at: string; stain: Stain }>();
  const put = (key: string | undefined, at: string, soil: unknown, look: unknown) => {
    const coats = coatsOf(soil);
    if (key === undefined || !coats.length) return;
    out.set(key, { at, stain: { coats, look: lookOf(look), ...(light ? { light } : {}) } });
  };
  const alive = new Set(living.map((e) => e[2]).filter((k) => k !== undefined));
  for (const e of lying) if (!alive.has(e[2])) put(e[2], `${e[0]},${e[1]}`, e[4], e[5]);
  for (const e of living) put(e[2], `${e[0]},${e[1]}`, e[3], e[4]);
  return out;
}

/** {"col,row": stain} of the labels to soil: the living and the dead with any soil (soiledByKey()). */
export function labelStains(living: readonly LivingEntry[], lying: readonly LyingEntry[], light = false): Map<string, Stain> {
  return new Map([...soiledByKey(living, lying, light).values()].map(({ at, stain }) => [at, stain]));
}

/** {fighter key: stain} of the fighters to soil, by key (the figures, drawn as an icon): as labelStains(). */
export function figureStains(living: readonly LivingEntry[], lying: readonly LyingEntry[], light = false): Map<string, Stain> {
  return new Map([...soiledByKey(living, lying, light)].map(([k, { stain }]) => [k, stain]));
}

/** {"col,row": stain} of the partial covers to stain: each cell holding `stain` marks (map-effects), a blood coat whose
 * level is by their count (COVER_LEVELS: one light, three or more full), in the newest one's material and colour, aged
 * as blood on the floor is by the newest's rounds (ageOf(), in AGE_STEPS steps) against the node's `round`. */
export function coverStains(ground: readonly GroundMark[], round: number): Map<string, Stain> {
  const count = new Map<string, number>();
  const newest = new Map<string, GroundMark>();
  for (const m of ground) {
    if (m[2] !== "stain") continue;
    const k = `${m[0]},${m[1]}`;
    count.set(k, (count.get(k) ?? 0) + 1);
    newest.set(k, m);
  }
  const out = new Map<string, Stain>();
  for (const [k, n] of count) {
    const m = newest.get(k)!;
    const f = fieldsOf(m);
    const look: StainLook = { mat: f.gore || "blood" };
    if (m[9]) look.colour = m[9];
    const aged = Math.round(ageOf(m, round) * AGE_STEPS) / AGE_STEPS;
    if (aged > 0) look.aged = aged;
    out.set(k, bloodStain(COVER_LEVELS[Math.min(n, COVER_LEVELS.length - 1)], look));
  }
  return out;
}
