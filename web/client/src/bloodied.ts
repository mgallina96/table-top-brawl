// Bloodied labels (gore-effects): with the gore flag on, a living fighter's label below half their HP is stained,
// drawn only over the label's glyphs (`source-atop` on the glyph's own bitmap), more of it the lower the share, in the
// look of their material (paletteOf(): blood in their colour, ichor with clots, glossy oil, bone chips, ash smudges).
// Nothing moves; the stain is cached with the glyph, one per step of the share (STEPS) and look. A dead fighter's lying
// label keeps a full stain. A figure (a fighter drawn as an icon) gets the same stain over its shape (figureStains(),
// stainShape()), and a partial cover's glyph one from its `stain` marks (coverStains()).
import { AGED, ageOf, rng, type GroundMark } from "./ground";
import { MATERIALS, fieldsOf, type RGB } from "./gore";
import type { LivingEntry, LyingEntry } from "./lying";

export const HALF = 0.5; // a label is stained below this share of HP
export const STEPS = 8; // the stain's steps between none and full (the glyph cache's key)
const BLOTS = 30; // blotches at a full stain
const AGE_STEPS = 4; // a cover's stain ages in this many steps (the glyph cache's key)
export const COVER_LEVELS = [0, 3, 5, STEPS]; // a cover's stain level by its stain marks: none, one, two, three or more

/** What a stain looks like: the material (`gore`: blood, ichor, oil, bone, ash), the fighter's own colour (none: the
 * material's, or for blood the default dark reds) and how far it has aged toward AGED (0 to 1, blood only). */
export interface StainLook {
  mat: string;
  colour?: string;
  aged?: number;
}

/** A stain to draw: its level (1 to STEPS) and its look. */
export interface Stain {
  level: number;
  look: StainLook;
}

export const BLOOD: StainLook = { mat: "blood" };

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

/** How stained a label is at HP share `share`: 0 at or above HALF, else 1 to STEPS (more the lower the share). */
export function stainLevel(share: number | undefined): number {
  if (share === undefined || !(share < HALF)) return 0;
  const stain = 0.3 + ((HALF - Math.max(0, share)) / HALF) * 0.7;
  return Math.max(1, Math.round(stain * STEPS));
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

/** Paint the stain of `level` in `look` on `g` (a bitmap `w` x `h`) with the current composite operation: blotches
 * and runs (a liquid), chips (bone) or smudges (ash), seeded by `text` so the same thing is always stained alike. */
function paint(g: CanvasRenderingContext2D, w: number, h: number, text: string, level: number, look: StainLook): void {
  const stain = level / STEPS;
  let seed = 7;
  for (const ch of text) seed = (seed * 31 + ch.charCodeAt(0)) | 0;
  const r = rng(seed);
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

/** The label's glyphs on `g` (a bitmap `w` x `h`, the glyphs already drawn) stained at `level` (stainLevel()) in
 * `look` (blood by default), `source-atop`: only over what is drawn. */
export function stainGlyph(g: CanvasRenderingContext2D, w: number, h: number, text: string, level: number, look: StainLook = BLOOD): void {
  if (level <= 0) return;
  g.save();
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.globalCompositeOperation = "source-atop";
  paint(g, w, h, text, level, look);
  g.restore();
}

/** The stain alone of a shape: `mask` (anything drawn on it is the shape) stained at `level` in `look`, on a new
 * bitmap of its size from `make`, transparent outside the shape (`destination-in`). An icon's stain (figures). */
export function stainShape(
  mask: HTMLCanvasElement,
  text: string,
  level: number,
  look: StainLook,
  make: (w: number, h: number) => HTMLCanvasElement,
): HTMLCanvasElement {
  const out = make(mask.width, mask.height);
  const g = out.getContext("2d")!;
  if (level <= 0) return out;
  paint(g, mask.width, mask.height, text, level, look);
  g.globalCompositeOperation = "destination-in";
  g.drawImage(mask, 0, 0);
  g.globalCompositeOperation = "source-over";
  return out;
}

/** {"col,row": stain} of the labels to stain: the living below HALF (stainLevel() of their share), and every lying
 * label of a fighter not among the living (the dead) at a full stain (STEPS), each in their look (lookOf()). */
export function labelStains(living: readonly LivingEntry[], lying: readonly LyingEntry[]): Map<string, Stain> {
  const out = new Map<string, Stain>();
  const alive = new Set(living.map((e) => e[2]).filter((k) => k !== undefined));
  for (const e of lying) if (!alive.has(e[2])) out.set(`${e[0]},${e[1]}`, { level: STEPS, look: lookOf(e[4]) });
  for (const e of living) {
    const level = stainLevel(e[3]);
    if (level > 0) out.set(`${e[0]},${e[1]}`, { level, look: lookOf(e[4]) });
  }
  return out;
}

/** {fighter key: stain} of the fighters to stain, by key (the figures, drawn as an icon): as labelStains(). */
export function figureStains(living: readonly LivingEntry[], lying: readonly LyingEntry[]): Map<string, Stain> {
  const out = new Map<string, Stain>();
  const alive = new Set(living.map((e) => e[2]).filter((k) => k !== undefined));
  for (const e of lying) if (!alive.has(e[2])) out.set(e[2], { level: STEPS, look: lookOf(e[4]) });
  for (const e of living) {
    const level = stainLevel(e[3]);
    if (level > 0 && e[2] !== undefined) out.set(e[2], { level, look: lookOf(e[4]) });
  }
  return out;
}

/** {"col,row": stain} of the partial covers to stain: each cell holding `stain` marks (map-effects), its level by
 * their count (COVER_LEVELS: one light, three or more full), in the newest one's material and colour, aged as blood
 * on the floor is by the newest's rounds (ageOf(), in AGE_STEPS steps) against the node's `round`. */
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
    out.set(k, { level: COVER_LEVELS[Math.min(n, COVER_LEVELS.length - 1)], look });
  }
  return out;
}
