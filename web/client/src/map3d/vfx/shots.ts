// A shot's trail in 3D (map-3d-vfx), with no three.js: SHOT_TRAIL square specks in the shot's colour, spaced evenly
// along its line over the flat streak behind its head (shots.ts tailAt(): STREAK cells, never behind where it left
// from), SHOT_HEIGHT over the floor, fading from the head back. The glyph itself is the scene's sprite.
import { SHOT_COLOUR, shotAt, tailAt, type ShotEffect } from "../../shots";
import { GRAIN, TRAIL, rgbaOf, type Pieces } from "./arc";

/** A shot as a level flies it: `y0` over the level at its start, `rise` more at its end (cells; none: level). */
export type Rising = ShotEffect & { y0?: number; rise?: number };

export const SHOT_HEIGHT = 0.7; // a shot flies this high over the floor
export const SHOT_TRAIL = 6; // the trail's specks
export const TRAIL_SIZE = 2 / GRAIN; // each this wide
const TRAIL_ALPHA = 0.7; // the first's alpha (the flat streak's), the last's a seventh of it

/** Where trail speck `i` (1 to SHOT_TRAIL, from the head back) of shot `e` is `t` ms into its flight (x, z), null
 * before it leaves or once it landed. */
export function trailAt(e: ShotEffect, t: number, i: number): [number, number] | null {
  const head = shotAt(e, t);
  const tail = tailAt(e, t);
  if (!head || !tail) return null;
  const k = i / SHOT_TRAIL;
  return [head[0] + (tail[0] - head[0]) * k, head[1] + (tail[1] - head[1]) * k];
}

/** How far shot `e`'s line is over its level `t` ms into its flight at speck `i` (0: its head): SHOT_HEIGHT, and on the
 * way to another level its share of `rise` (map-3d-levels: from `y0`, by `rise` at its end). */
export function shotHeight(e: Rising, t: number, i = 0): number {
  const [y0, rise] = [e.y0 ?? 0, e.rise ?? 0];
  if (!rise) return SHOT_HEIGHT + y0;
  const at = i ? trailAt(e, t, i) : shotAt(e, t);
  const len = Math.hypot(e.to[0] - e.from[0], e.to[1] - e.from[1]);
  const done = e.ms > 0 ? t / e.ms : 1;
  const k = at && len ? Math.hypot(at[0] - e.from[0] - 0.5, at[1] - e.from[1] - 0.5) / len : done;
  return SHOT_HEIGHT + y0 + rise * Math.min(1, k);
}

/** The trail of shot `e` `t` ms into its flight into `out`: its specks from the head back. */
export function writeTrail(e: ShotEffect, t: number, out: Pieces): void {
  const [r, g, b] = rgbaOf(e.colour || SHOT_COLOUR);
  for (let i = 1; i <= SHOT_TRAIL; i++) {
    const at = trailAt(e, t, i);
    if (!at) return;
    out.push(TRAIL, at[0], shotHeight(e, t, i), at[1], TRAIL_SIZE, TRAIL_SIZE, TRAIL_SIZE, r, g, b, TRAIL_ALPHA * (1 - i / (SHOT_TRAIL + 1)));
  }
}
