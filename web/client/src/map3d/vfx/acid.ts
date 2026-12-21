// Acid in 3D (map-3d-vfx), with no three.js: a spray's droplets (acid.ts planAcid(), the flat ones) fly as specks
// from the spitter's mouth, MOUTH_HEIGHT up, to where the flat drops land, along the flat easing across the floor
// (dropAt()) and on the flights' arc in height, a short trail behind each; a landed drop is a flat blot of grains on
// the floor, fading as the flat splat does. A burn's fizz rises from its cell as specks, its cell flushed green first.
import { DROP_INK, FIZZ_RGB, HISS_MS, HISS_RGB, SPLAT_CORE_RGB, SPLAT_MS, SPLAT_RGB, SPRAY, TRAIL_RGB, TRAIL_STEP_MS, dropAt, type Drop, type PlannedAcid } from "../../acid";
import { CUBE, GRAIN, SPECK, arcHeight, rgbaOf, type Pieces } from "./arc";

export const MOUTH_HEIGHT = 0.9; // a spray leaves the mouth this high
export const BLOT_LIFT = 0.01; // a blot lies this far over the floor ...
export const BLOT_THICK = 0.002; // ... this thick
export const FIZZ_LOW = 0.1; // a burn's speck starts this high
const DROP = rgbaOf(DROP_INK);
const TRAIL = rgbaOf(TRAIL_RGB);
const SPLAT = rgbaOf(SPLAT_RGB);
const CORE = rgbaOf(SPLAT_CORE_RGB);
const HISS = rgbaOf(HISS_RGB);
const FIZZ = rgbaOf(FIZZ_RGB);

/** Where droplet `d` is `t` ms into its spray, in 3D (x, y up, z), null before it leaves; and whether it landed. */
export function dropPlace(d: Drop, t: number): { at: [number, number, number]; landed: boolean } | null {
  const now = dropAt(d, t);
  if (!now) return null;
  const k = Math.max(0, Math.min(1, (t - d.leave) / Math.max(1, d.land - d.leave)));
  const y = now.landed ? 0 : arcHeight(MOUTH_HEIGHT, Math.hypot(d.to[0] - d.from[0], d.to[1] - d.from[1]), k);
  return { at: [now.at[0], y, now.at[1]], landed: now.landed };
}

/** Spray or burn `p` at `now` (ms on its clock) into `out`, in its plan's order. */
export function writeAcid(p: PlannedAcid, now: number, out: Pieces): void {
  const t = now - p.start;
  if (t < 0 || t >= p.ends) return;
  if (p.effect.kind === SPRAY) {
    const ms = p.effect.ms ?? 450;
    const fade = t <= ms ? 1 : 1 - (t - ms) / SPLAT_MS;
    for (const d of p.drops) {
      const here = dropPlace(d, t);
      if (!here) continue;
      const [x, y, z] = here.at;
      if (here.landed) {
        const big = (d.size + 2) / GRAIN;
        out.push(CUBE, x, BLOT_LIFT, z, big, BLOT_THICK, big, SPLAT[0], SPLAT[1], SPLAT[2], 0.85 * fade);
        out.push(CUBE, x, BLOT_LIFT + BLOT_THICK, z, 1 / GRAIN, BLOT_THICK, 1 / GRAIN, CORE[0], CORE[1], CORE[2], 0.7 * fade);
        continue;
      }
      for (let k = 3; k >= 1; k--) {
        const back = dropPlace(d, t - k * TRAIL_STEP_MS); // its trail: where it was a few ms ago
        if (!back) continue;
        const s = d.size / GRAIN;
        out.push(SPECK, back.at[0], back.at[1], back.at[2], s, s, s, TRAIL[0], TRAIL[1], TRAIL[2], 0.5 - k * 0.12);
      }
      const s = (d.size + 1) / GRAIN;
      out.push(SPECK, x, y, z, s, s, s, DROP[0], DROP[1], DROP[2], DROP[3]);
    }
    return;
  }
  const cell = p.effect.cell;
  if (!cell) return;
  if (t < HISS_MS) out.push(CUBE, cell[0] + 0.5, BLOT_LIFT, cell[1] + 0.5, 1, BLOT_THICK, 1, HISS[0], HISS[1], HISS[2], 0.28 * (1 - t / HISS_MS));
  const k = 1 - Math.exp((-2 * t) / 1000);
  for (const s of p.specks) {
    if (t >= s.life) continue;
    const g = 1 / GRAIN;
    out.push(SPECK, s.x + (s.vx * k) / 2, fizzHeight(s.vy, t), s.y, g, g, g, FIZZ[0], FIZZ[1], FIZZ[2], (1 - t / s.life) * 0.8);
  }
}

/** A burn's speck's height `t` ms in, `vy` its flat drift up the map (negative): FIZZ_LOW, rising as it slows. */
export const fizzHeight = (vy: number, t: number): number => FIZZ_LOW - vy * (1 - Math.exp((-2 * t) / 1000));
