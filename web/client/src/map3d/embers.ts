// The embers over the flames in the 3D view (map-3d-motion), with no three.js: small squares rising from each
// burning cell as the fire's front reaches it, for the cell's burn (FLARE_MS), orange turning red; a standing flame
// (a burning tile) keeps a few rising for as long as it burns. Seeded by the cell, so every viewer sees the same.
import { FLARE_MS, distance, stepOf, type FireEffect } from "../fire";

export const EMBERS = 6; // embers a cell of a fire
export const STANDING_EMBERS = 2; // embers a standing flame keeps rising
export const RISE = 1.6; // cells an ember rises over its life
export const STANDING_LIFE_MS = 1400; // a standing flame's ember's life (it starts again at its end)

/** An ember at a time: its place (x, y up, z; cells) and its heat (1: just out, orange; 0: dying, red). */
export type Ember = [number, number, number, number];

/** A fire burning from `start` (ms on the effect clock). */
export interface Fire {
  effect: FireEffect;
  start: number;
}

/** A number in [0, 1) from a cell and an index (the embers' seed). */
export function seeded(c: number, r: number, i: number): number {
  let h = 2166136261;
  for (const v of [c, r, i]) h = Math.imul(h ^ (v + 7919), 16777619);
  return ((h >>> 0) % 100000) / 100000;
}

/** One ember `t` ms into its life of `life` ms, from cell (c, r), number `i`: null once out. */
function emberOf(c: number, r: number, i: number, t: number, life: number): Ember | null {
  if (t < 0 || t >= life) return null;
  const k = t / life;
  const drift = (seeded(c, r, i * 3 + 2) - 0.5) * 0.5 * k;
  const x = c + 0.2 + 0.6 * seeded(c, r, i * 3) + drift;
  const z = r + 0.2 + 0.6 * seeded(c, r, i * 3 + 1);
  return [x, 0.1 + RISE * k * (0.6 + 0.4 * seeded(c, r, i + 101)), z, 1 - k];
}

/** The embers of `fires` and of the standing flames on `standing` cells at `now` (ms on the effect clock). */
export function embersAt(fires: Fire[], standing: [number, number][], now: number): Ember[] {
  const out: Ember[] = [];
  for (const { effect, start } of fires) {
    const step = stepOf(effect);
    for (const [c, r] of effect.cells) {
      const caught = start + distance(effect.origin, [c, r]) * step;
      for (let i = 0; i < EMBERS; i++) {
        const delay = seeded(c, r, i + 50) * FLARE_MS * 0.4; // each ember leaves at its own moment of the flare
        const e = emberOf(c, r, i, now - caught - delay, FLARE_MS * 0.6);
        if (e) out.push(e);
      }
    }
  }
  for (const [c, r] of standing)
    for (let i = 0; i < STANDING_EMBERS; i++) {
      const phase = seeded(c, r, i + 77) * STANDING_LIFE_MS;
      const t = (((now + phase) % STANDING_LIFE_MS) + STANDING_LIFE_MS) % STANDING_LIFE_MS;
      const e = emberOf(c, r, i, t, STANDING_LIFE_MS);
      if (e) out.push(e);
    }
  return out;
}

/** Whether a fire still sends embers at `now`. */
export function burning(fires: Fire[], now: number): boolean {
  return fires.some(({ effect, start }) => now < start + Math.max(0, ...effect.cells.map((c) => distance(effect.origin, c))) * stepOf(effect) + FLARE_MS);
}
