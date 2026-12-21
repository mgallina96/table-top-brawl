// Dust and cracks in 3D (map-3d-vfx), with no three.js: a `dust` burst's specks (bursts.ts planBurst(), the flat
// specks' own) are squares facing the camera that drift across the floor as the flat ones do (speckAt()) and rise as
// they spread; its stone chips (dust at a wall) are cubes arcing from the burst's origin to where the flat chips stop.
// A `crack`'s lines are drawn by the scene on a square of their own over the held fighter (crackAlpha() its fade).
import { CHIP_INK, CRACK_MS, DUST_ALPHA, DUST_RGB, lasts, speckAt, type Planned } from "../../bursts";
import { CUBE, GRAIN, SPECK, arcHeight, rgbaOf, type Pieces } from "./arc";

export const DUST_LOW = 0.05; // a dust speck starts this high ...
export const DUST_RISE = 0.45; // ... and rises to this as it spreads
export const CHIP_FROM = 0.3; // a chip leaves the wall this high
export const CRACK_HEIGHT = 0.8; // a crack's square: this high over its cell ...
export const CRACK_SIZE = 0.6; // ... this wide
const DUST = rgbaOf(DUST_RGB);
const CHIP = rgbaOf(CHIP_INK);

/** A dust speck's height `t` ms in: from DUST_LOW up to DUST_RISE as it slows (speckAt()'s drag). */
export const dustHeight = (t: number): number => DUST_LOW + (DUST_RISE - DUST_LOW) * (1 - Math.exp((-3 * t) / 1000));

/** The specks and chips of dust burst `p` at `now` (ms on its clock) into `out`, in its plan's order. */
export function writeDust(p: Planned, now: number, out: Pieces): void {
  const t = now - p.start;
  if (t < 0 || p.effect.kind !== "dust") return;
  for (const s of p.specks) {
    if (t >= s.life) continue;
    const [x, z] = speckAt(s, t);
    const size = s.size / GRAIN;
    if (!s.chip) {
      out.push(SPECK, x, dustHeight(t), z, size, size, size, DUST[0], DUST[1], DUST[2], (1 - t / s.life) * DUST_ALPHA);
      continue;
    }
    // a chip arcs from the burst's origin to where the flat chip stops at its life
    const [ex, ez] = speckAt(s, s.life);
    const k = t / s.life;
    const y = arcHeight(CHIP_FROM, Math.hypot(ex - s.x, ez - s.y), k) + size / 2;
    out.push(CUBE, x, y, z, size, size, size, CHIP[0], CHIP[1], CHIP[2], 1, k * Math.PI * 3, s.vx);
  }
}

/** A crack's opacity at `now` (ms on its clock): its flat fade, null before it starts or once gone. */
export function crackAlpha(p: Planned, now: number): number | null {
  const t = now - p.start;
  if (p.effect.kind !== "crack" || t < 0 || t >= CRACK_MS) return null;
  return 1 - t / CRACK_MS;
}

/** Whether burst `p` is over at `now`. */
export const burstOver = (p: Planned, now: number): boolean => now >= p.start + lasts(p.effect);
