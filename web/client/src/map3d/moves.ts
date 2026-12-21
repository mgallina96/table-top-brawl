// The cards' motion in the 3D view (map-3d-motion), with no three.js: where each card is at a time of a motion, from
// the `play`'s frames. A frame's ops set the map's `living` where a fighter moved (the host's moving_living()); a
// card whose cell changes in frame k slides from its cell before to the new one over frame k's ms, from the frame's
// start, rising HOP of a cell at the middle of the step (no hop past HOP_MOST cells: a push, a throw). A frame with
// `strike` ([actor, col, row]) moves the actor's card LUNGE of a cell toward that cell and back over the frame; a
// frame's `flash` ([col, row, colour, share]) tints the cards on those cells for the frame.
//
// Times are the motion's own (ms of its frames, Player.motionTime()); null: no motion plays, every card at its cell
// as the node has it (a motion ended early has painted every frame, so the node holds the last frame's places).
import type { LivingEntry } from "../lying";
import type { PlayFrame } from "../protocol";

export const HOP = 0.14; // cells a card rises at the middle of a step
export const HOP_MOST = 2; // a step longer than this many cells (a push, a throw) slides with no hop
export const LUNGE = 0.25; // cells the striker's card moves toward the cell it strikes, and back

export type Xz = [number, number]; // a card's cell: column (x) and row (z), in the node's cells

/** A card's move in one frame: from one cell to the next, over the frame. */
export interface Step {
  from: Xz;
  to: Xz;
  start: number; // the frame's start (motion ms)
  ms: number;
}

/** A strike: the actor's card moves toward `at` and back over the frame. */
export interface Strike {
  key: string;
  at: Xz;
  start: number;
  ms: number;
}

/** A frame's flash on the cards: [col, row, colour, share] of each flashed cell a fighter stands on. */
export interface Flash {
  start: number;
  ms: number;
  cells: [number, number, string, number][];
}

/** A motion's cards: each card's steps (by key), the strikes, the flashes, and the frames' total. */
export interface CardMotion {
  steps: Map<string, Step[]>;
  strikes: Strike[];
  flashes: Flash[];
  total: number;
}

/** A frame's extra fields for the 3D view (the host's strikes_of()). */
interface Struck {
  strike?: [string, number, number];
  flash?: [number, number, string, number][];
}

/** The cards' motion of map `id`'s frames; `before`: the `living` the node had when the motion started. */
export function motionOf(id: string, frames: PlayFrame[], before: LivingEntry[]): CardMotion {
  const at = new Map<string, Xz>();
  for (const [c, r, key] of before) if (key !== undefined) at.set(key, [c, r]);
  const out: CardMotion = { steps: new Map(), strikes: [], flashes: [], total: 0 };
  let start = 0;
  for (const frame of frames) {
    for (const op of frame.ops ?? []) {
      if (op.op !== "set" || op.id !== id) continue;
      const living = (op.f as { living?: LivingEntry[] }).living;
      if (!living) continue;
      for (const [c, r, key] of living) {
        if (key === undefined) continue;
        const was = at.get(key);
        if (was && (was[0] !== c || was[1] !== r)) {
          const steps = out.steps.get(key) ?? [];
          steps.push({ from: was, to: [c, r], start, ms: frame.ms });
          out.steps.set(key, steps);
        }
        at.set(key, [c, r]);
      }
    }
    const extra = frame as PlayFrame & Struck;
    if (extra.strike) out.strikes.push({ key: extra.strike[0], at: [extra.strike[1], extra.strike[2]], start, ms: frame.ms });
    if (extra.flash?.length) out.flashes.push({ start, ms: frame.ms, cells: extra.flash });
    start += frame.ms;
  }
  out.total = start;
  return out;
}

const share = (start: number, ms: number, t: number) => (ms > 0 ? Math.min(1, Math.max(0, (t - start) / ms)) : 1);

/** Where card `key` is at motion time `t` (null: no motion): its cell (x, z, fractional) and its height off the
 * floor (the hop). `rest`: its cell as the node has it now. */
export function placeAt(m: CardMotion | null, key: string, rest: Xz, t: number | null): { x: number; z: number; y: number } {
  const steps = m && t !== null ? m.steps.get(key) : undefined;
  if (!steps?.length || t === null) return { x: rest[0], z: rest[1], y: 0 };
  if (t < steps[0].start) return { x: steps[0].from[0], z: steps[0].from[1], y: 0 };
  let s = steps[0];
  for (const step of steps) if (step.start <= t) s = step;
  const u = share(s.start, s.ms, t);
  const far = Math.max(Math.abs(s.to[0] - s.from[0]), Math.abs(s.to[1] - s.from[1]));
  return {
    x: s.from[0] + (s.to[0] - s.from[0]) * u,
    z: s.from[1] + (s.to[1] - s.from[1]) * u,
    y: far > 0 && far <= HOP_MOST ? HOP * Math.sin(Math.PI * u) : 0,
  };
}

/** The striker's offset (cells, x and z) at motion time `t`: LUNGE of a cell toward the struck cell's centre at the
 * frame's middle, nothing before or after it. `centre`: the card's centre (cells). */
export function lungeAt(m: CardMotion | null, key: string, centre: Xz, t: number | null): Xz {
  if (!m || t === null) return [0, 0];
  const s = m.strikes.find((x) => x.key === key && x.start <= t && t < x.start + x.ms);
  if (!s) return [0, 0];
  const [dx, dz] = [s.at[0] + 0.5 - centre[0], s.at[1] + 0.5 - centre[1]];
  const len = Math.hypot(dx, dz);
  if (!len) return [0, 0];
  const k = LUNGE * Math.sin(Math.PI * share(s.start, s.ms, t));
  return [(dx / len) * k, (dz / len) * k];
}

/** The flash on a card covering `cells` at motion time `t`: its colour and share, or null. */
export function flashAt(m: CardMotion | null, cells: Xz[], t: number | null): [string, number] | null {
  if (!m || t === null) return null;
  const f = m.flashes.find((x) => x.start <= t && t < x.start + x.ms);
  if (!f) return null;
  const hit = f.cells.find(([c, r]) => cells.some(([x, z]) => x === c && z === r));
  return hit ? [hit[2], hit[3]] : null;
}

/** A shot's place at `t` ms of its flight (its `from` and `to` cells, `ms` long): over the line between the two cells'
 * centres, `height` cells above the floor; null before it leaves or once it landed. */
export function shotPlace(from: Xz, to: Xz, ms: number, t: number, height: number): [number, number, number] | null {
  if (t < 0 || t > ms) return null;
  const k = ms > 0 ? t / ms : 1;
  return [from[0] + 0.5 + (to[0] - from[0]) * k, height, from[1] + 0.5 + (to[1] - from[1]) * k];
}
