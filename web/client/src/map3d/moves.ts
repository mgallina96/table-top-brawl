// The cards' motion in the 3D view (map-3d-motion), with no three.js: where each card is at a time of a motion, from
// the `play`'s frames. A frame's ops set the map's `living` where a fighter moved (the host's moving_living()); a
// card whose cell changes in frame k slides from its cell before to the new one over frame k's ms, from the frame's
// start, rising HOP of a cell at the middle of the step (no hop past HOP_MOST cells: a push, a throw). A frame with
// `strike` ([actor, col, row]) moves the actor's card LUNGE of a cell toward that cell and back over the frame; a
// frame's `flash` ([col, row, colour, share]) tints the cards on those cells for the frame.
//
// On a map with levels (map-3d-levels) a place has its level too: a fighter who leaves one level's `living` and comes
// into another's in the same frame slides in height as well (motionOn(), cardAt()). One who ends the turn lying, and whose
// portrait has parts, doesn't slide: from that frame on their body falls on its own time (comingOf(), droppedAt(); map-3d-ragdoll).
//
// Times are the motion's own (ms of its frames, Player.motionTime()); null: no motion plays, every card at its cell
// as the node has it (a motion ended early has painted every frame, so the node holds the last frame's places).
import type { LivingEntry, LyingEntry } from "../lying";
import type { Op, PlayFrame } from "../protocol";
import { AIR_S, DROP, type Drop, type FallEntry, type LostEntry } from "./ragdoll";
import type { TwitchEntry } from "./twitch";

export const HOP = 0.14; // cells a card rises at the middle of a step
export const HOP_MOST = 2; // a step longer than this many cells (a push, a throw) slides with no hop
export const LUNGE = 0.25; // cells the striker's card moves toward the cell it strikes, and back

export type Xz = [number, number]; // a card's cell: column (x) and row (z), in the node's cells

/** A card's place on a map with levels: its cell and its level (0 on a map with one). */
export type Place = [number, number, number];

/** A card's move in one frame: from one cell to the next, over the frame. */
export interface Step {
  from: Xz;
  to: Xz;
  levels: [number, number]; // the level of each
  start: number; // the frame's start (motion ms)
  ms: number;
}

/** A strike: the actor's card moves toward `at` and back over the frame. */
export interface Strike {
  key: string;
  at: Xz;
  z: number; // the level of the cell struck
  start: number;
  ms: number;
}

/** A frame's flash on the cards: [col, row, colour, share] of each flashed cell a fighter stands on. */
export interface Flash {
  start: number;
  ms: number;
  z: number; // the cells' level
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

/** A level as a motion reads it: its node's id (what the frames call it by), its number, the `living` it had when the
 * motion started. A map with one level is one, by the map's id. */
export interface LevelBefore {
  id: string;
  z: number;
  living: LivingEntry[];
}

/** The cards' motion of map `id`'s frames; `before`: the `living` the node had when the motion started. */
export function motionOf(id: string, frames: PlayFrame[], before: LivingEntry[]): CardMotion {
  return motionOn([{ id, z: 0, living: before }], frames);
}

/** The cards' motion of a map's frames on all its levels: a fighter who leaves one level's `living` and comes into
 * another's in the same frame goes from the one place to the other. */
export function motionOn(levels: readonly LevelBefore[], frames: PlayFrame[]): CardMotion {
  const at = new Map<string, Place>();
  const levelOf = new Map(levels.map((l) => [l.id, l.z]));
  for (const { z, living } of levels) for (const [c, r, key] of living) if (key !== undefined) at.set(key, [c, r, z]);
  const out: CardMotion = { steps: new Map(), strikes: [], flashes: [], total: 0 };
  let start = 0;
  for (const frame of frames) {
    for (const op of frame.ops ?? []) {
      const z = op.op === "set" ? levelOf.get(op.id) : undefined;
      if (op.op !== "set" || z === undefined) continue;
      const living = (op.f as { living?: LivingEntry[] }).living;
      if (!living) continue;
      for (const [c, r, key] of living) {
        if (key === undefined) continue;
        const was = at.get(key);
        if (was && (was[0] !== c || was[1] !== r || was[2] !== z)) {
          const steps = out.steps.get(key) ?? [];
          steps.push({ from: [was[0], was[1]], to: [c, r], levels: [was[2], z], start, ms: frame.ms });
          out.steps.set(key, steps);
        }
        at.set(key, [c, r, z]);
      }
    }
    for (const { id, z } of levels) {
      const extra = (frame.levels ? frame.levels[id] : frame) as Struck | undefined;
      if (extra?.strike) out.strikes.push({ key: extra.strike[0], at: [extra.strike[1], extra.strike[2]], z, start, ms: frame.ms });
      if (extra?.flash?.length) out.flashes.push({ start, ms: frame.ms, z, cells: extra.flash });
    }
    start += frame.ms;
  }
  out.total = start;
  return out;
}

const share = (start: number, ms: number, t: number) => (ms > 0 ? Math.min(1, Math.max(0, (t - start) / ms)) : 1);

/** Where a card is: its cell (x, z, fractional), its height off its floor (`y`: the hop) and its place between the
 * levels: `level` (fractional while it goes from one to another), the two it goes between, and the way (0 to 1). */
export interface CardPlace {
  x: number;
  z: number;
  y: number;
  level: number;
  from: Place;
  to: Place;
  way: number;
}

/** Whether a cell of a level is a stair. */
export type StairAt = (at: Place) => boolean;

/** Where card `key` is at motion time `t` (null: no motion). `rest`: its cell as the node has it now, `level` the level.
 * A step to another level has no hop: evenly along a stair (`stair`: either end is one), else a fall, which speeds up
 * as it goes. */
export function cardAt(m: CardMotion | null, key: string, rest: Xz, level: number, t: number | null, stair: StairAt = () => false): CardPlace {
  const still = (p: Place): CardPlace => ({ x: p[0], z: p[1], y: 0, level: p[2], from: p, to: p, way: 1 });
  const steps = m && t !== null ? m.steps.get(key) : undefined;
  if (!steps?.length || t === null) return still([rest[0], rest[1], level]);
  if (t < steps[0].start) return still([...steps[0].from, steps[0].levels[0]]);
  let s = steps[0];
  for (const step of steps) if (step.start <= t) s = step;
  const u = share(s.start, s.ms, t);
  const from: Place = [...s.from, s.levels[0]];
  const to: Place = [...s.to, s.levels[1]];
  const far = Math.max(Math.abs(to[0] - from[0]), Math.abs(to[1] - from[1]));
  const crosses = from[2] !== to[2];
  const down = crosses && !stair(from) && !stair(to) ? u * u : u;
  return {
    x: from[0] + (to[0] - from[0]) * u,
    z: from[1] + (to[1] - from[1]) * u,
    y: !crosses && far > 0 && far <= HOP_MOST ? HOP * Math.sin(Math.PI * u) : 0,
    level: from[2] + (to[2] - from[2]) * down,
    from,
    to,
    way: down,
  };
}

/** Where a body that falls between levels is, `t` seconds after it went over the edge (airOf() and later: landed): it lands on
 * `cell` of `level`. Ever faster down, straight, and across to a cell beside the hole only over the last level: before, the
 * floor beside it is there. */
export function droppedAt([columns, rows, levels]: Drop, [x, z]: Xz, level: number, t: number): CardPlace {
  const way = Math.min(1, (t / AIR_S) ** 2 / levels);
  const left = 1 - Math.max(0, 1 - levels * (1 - way)) ** DROP.cross; // of the way across
  return { x: x + columns * left, z: z + rows * left, y: 0, level: level + levels * (1 - way), from: [x + columns, z + rows, level + levels], to: [x, z, level], way };
}

/** A fall between levels a motion has in it: what the turn's end says of the fighter, known from the start. */
export interface Coming {
  entry: FallEntry;
  lost: LostEntry | null;
  twitch: TwitchEntry | null;
  lying: LyingEntry;
  z: number; // the level it ends on
  step: Step; // the way down in the motion
  on: boolean; // it has begun
}

/** The falls between levels of a motion `m`, by key: of those the turn's end (`rest`, the `play`'s) lays with a `drop` their
 * motion has a step for. */
export function comingOf(m: CardMotion, rest: readonly Op[], levels: readonly LevelBefore[]): Map<string, Coming> {
  const out = new Map<string, Coming>();
  for (const op of rest) {
    const on = op.op === "set" ? levels.find((l) => l.id === op.id) : undefined;
    if (op.op !== "set" || !on) continue;
    const f = op.f as { falls?: Record<string, FallEntry>; lying?: LyingEntry[]; covered?: LyingEntry[]; lost?: Record<string, LostEntry>; twitches?: Record<string, TwitchEntry> };
    for (const [key, entry] of Object.entries(f.falls ?? {})) {
      const step = entry[7] && [...(m.steps.get(key) ?? [])].reverse().find(({ levels: [from, to] }) => to === on.z && from - to === entry[7]![2]);
      const lying = [...(f.lying ?? []), ...(f.covered ?? [])].find((e) => e[2] === key);
      if (step && lying) out.set(key, { entry, lost: f.lost?.[key] ?? null, twitch: f.twitches?.[key] ?? null, lying, z: on.z, step, on: false });
    }
  }
  return out;
}

/** cardAt() on one level: the cell and the hop. */
export function placeAt(m: CardMotion | null, key: string, rest: Xz, t: number | null): { x: number; z: number; y: number } {
  const { x, z, y } = cardAt(m, key, rest, 0, t);
  return { x, z, y };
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

/** The flash on a card covering `cells` of level `level` at motion time `t`: its colour and share, or null. */
export function flashAt(m: CardMotion | null, cells: Xz[], t: number | null, level = 0): [string, number] | null {
  if (!m || t === null) return null;
  const f = m.flashes.find((x) => x.z === level && x.start <= t && t < x.start + x.ms);
  if (!f) return null;
  const hit = f.cells.find(([c, r]) => cells.some(([x, z]) => x === c && z === r));
  return hit ? [hit[2], hit[3]] : null;
}

/** A shot's place at `t` ms of its flight (its `from` and `to` cells, `ms` long): over the line between the two cells'
 * centres, `height` cells above the floor, `rise` more at its end (a flight to another level: straight there); null
 * before it leaves or once it landed. */
export function shotPlace(from: Xz, to: Xz, ms: number, t: number, height: number, rise = 0): [number, number, number] | null {
  if (t < 0 || t > ms) return null;
  const k = ms > 0 ? t / ms : 1;
  return [from[0] + 0.5 + (to[0] - from[0]) * k, height + rise * k, from[1] + 0.5 + (to[1] - from[1]) * k];
}
