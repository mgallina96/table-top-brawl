// Bloodied labels (gore-effects): with the gore flag on, a living fighter's label below half their HP is stained
// with dark red blotches and short runs, drawn only over the label's glyphs (`source-atop` on the glyph's own
// bitmap), more of them the lower the share. Nothing moves; the stain is cached with the glyph, one per step of the
// share (STEPS). A dead fighter's lying label keeps a full stain; the fighters drawn as an icon (whose cells draw no
// label) get none.
import { rng } from "./ground";
import type { LivingEntry, LyingEntry } from "./lying";

export const HALF = 0.5; // a label is stained below this share of HP
export const STEPS = 8; // the stain's steps between none and full (the glyph cache's key)
const BLOTS = 30; // blotches at a full stain

/** How stained a label is at HP share `share`: 0 at or above HALF, else 1 to STEPS (more the lower the share). */
export function stainLevel(share: number | undefined): number {
  if (share === undefined || !(share < HALF)) return 0;
  const stain = 0.3 + ((HALF - Math.max(0, share)) / HALF) * 0.7;
  return Math.max(1, Math.round(stain * STEPS));
}

/** The label's glyphs on `g` (a bitmap `w` x `h`, the glyphs already drawn) stained at `level` (stainLevel()):
 * blotches and runs in two dark reds, seeded by the glyph text so the same label is always stained alike. */
export function stainGlyph(g: CanvasRenderingContext2D, w: number, h: number, text: string, level: number): void {
  if (level <= 0) return;
  const stain = level / STEPS;
  let seed = 7;
  for (const ch of text) seed = (seed * 31 + ch.charCodeAt(0)) | 0;
  const r = rng(seed);
  const [sx, sy] = [w / 64, h / 40]; // the prototype's 64 x 40 label box
  g.save();
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.globalCompositeOperation = "source-atop";
  for (let i = 0, n = Math.round(stain * BLOTS); i < n; i++) {
    g.fillStyle = i % 3 ? "rgb(128,12,20)" : "rgb(84,8,12)";
    const [x, y] = [r() * w, (6 + r() * 28) * sy];
    g.beginPath();
    g.arc(x, y, (2 + r() * 4.5 * stain) * Math.min(sx, sy), 0, Math.PI * 2);
    g.fill();
    if (r() < 0.6) g.fillRect(x - sx, y, 2 * sx, (4 + r() * 10 * stain) * sy);
  }
  g.restore();
}

/** {"col,row": stain level} of the labels to stain: the living below HALF (stainLevel() of their share), and every
 * lying label of a fighter not among the living (the dead) at a full stain (STEPS). */
export function labelStains(living: readonly LivingEntry[], lying: readonly LyingEntry[]): Map<string, number> {
  const out = new Map<string, number>();
  const alive = new Set(living.map((e) => e[2]).filter((k) => k !== undefined));
  for (const e of lying) if (!alive.has(e[2])) out.set(`${e[0]},${e[1]}`, STEPS);
  for (const e of living) {
    const level = stainLevel(e[3]);
    if (level > 0) out.set(`${e[0]},${e[1]}`, level);
  }
  return out;
}
