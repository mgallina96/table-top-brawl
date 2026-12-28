// The lying labels (web-lying-labels): a map node's `lying` fighters have their label turned on its side, the angle
// on the client's clock. A key (a fighter id) the node has drawn standing tips over when it starts lying (TIP_S); a
// key that leaves `lying` for `living` turns back upright, then is forgotten. A key lying at the node's first draw,
// or coming into the window lying (a pan, another level), is drawn lying at once. Keyed by fighter, not by cell: a
// lying fighter moved to another cell keeps their angle and doesn't fall again.
// prefers-reduced-motion is never read: the user wants the effects whatever the system says.

/** A fighter's soil on the wire (fighter-soil): {look: its share of their max HP}, the looks above 0 only. */
export type SoilShares = Record<string, number>;
/** A lying fighter on the wire: their label's column and row in the node's cells, their key, the side (1: to the
 * right, clockwise; -1: to the left), their soil (fighter-soil) and their material and colour ("oil:#1a4fd0",
 * gore-effects; none: plain blood in the tileset's colour). */
export type LyingEntry = [number, number, string, number, SoilShares?, string?, string?]; // 5th: soil, 6th: material (gore-effects), 7th: the label of one in `covered`
/** A living fighter on the wire: their cell in the node's cells and their key (an old server's has none), their soil
 * (fighter-soil), their material ("" plain blood, gore-effects), their side colour and their label (side-overlay). */
export type LivingEntry = [number, number, string?, SoilShares?, string?, string?, string?];

export const TIP_S = 0.3; // a label tipping over or getting up
export const PEAK = 0.75; // the share of TIP_S the label takes to swing past its rest, before it settles back
export const OVERSHOOT = 0.08; // how far past its rest it swings, a share of the turn
const QUARTER = Math.PI / 2;

/** How far a turn has gone at `t` (a share of TIP_S): accelerating past 1 by OVERSHOOT, then settling back to 1. */
export function tipShare(t: number): number {
  if (t <= 0) return 0;
  if (t >= 1) return 1;
  if (t < PEAK) {
    const u = t / PEAK;
    return (1 + OVERSHOOT) * u * u;
  }
  const u = (t - PEAK) / (1 - PEAK);
  return 1 + OVERSHOOT * (1 - u) * (1 - u);
}

interface Turn {
  col: number;
  row: number;
  from: number; // the angle at the start, in radians (clockwise positive)
  to: number; // the angle at rest
  start: number; // ms on the client's clock; -Infinity: at rest from the start
}

/** The node's lying labels: their angles now, from the `lying` and `living` lists the node had. */
export class Lying {
  private turns = new Map<string, Turn>();
  private standing = new Set<string>(); // the keys the node drew standing, in its cells, at the last update
  private drawn = false;

  /** The node's lists at `now` (ms); `inView(col, row)`: a cell the node draws. Returns the turns started. */
  update(lying: LyingEntry[], living: LivingEntry[], now: number, inView: (col: number, row: number) => boolean): number {
    let started = 0;
    const down = new Map(lying.map((e) => [e[2], e]));
    for (const [key, [col, row, , side]] of down) {
      const to = (side < 0 ? -1 : 1) * QUARTER;
      const had = this.turns.get(key);
      if (had) {
        const at = this.angleOf(had, now);
        const moving = had.to !== to;
        Object.assign(had, { col, row }, moving ? { from: at, to, start: now } : {});
        started += moving ? 1 : 0;
      } else if (this.drawn && this.standing.has(key)) {
        this.turns.set(key, { col, row, from: 0, to, start: now });
        started++;
      } else {
        this.turns.set(key, { col, row, from: to, to, start: -Infinity });
      }
    }
    const up = new Map(living.filter((e) => e[2] !== undefined).map((e) => [e[2]!, e]));
    for (const [key, turn] of this.turns) {
      if (down.has(key)) continue;
      const stood = up.get(key);
      if (!stood || !inView(stood[0], stood[1])) {
        this.turns.delete(key); // out of the window, or no longer drawn: nothing to turn back
        continue;
      }
      if (turn.to !== 0) {
        Object.assign(turn, { col: stood[0], row: stood[1], from: this.angleOf(turn, now), to: 0, start: now });
        started++;
      } else Object.assign(turn, { col: stood[0], row: stood[1] });
    }
    this.standing = new Set([...up].filter(([key, e]) => !down.has(key) && inView(e[0], e[1])).map(([key]) => key));
    this.drawn = true;
    this.forget(now);
    return started;
  }

  /** {"col,row": angle in radians} of the labels not upright at `now` (clockwise positive); `skip`: keys left out
   * (the figures', creature-icons: their cell holds no label to turn). */
  angles(now: number, skip?: Set<string>): Map<string, number> {
    this.forget(now);
    const out = new Map<string, number>();
    for (const [key, t] of this.turns) {
      const a = this.angleOf(t, now);
      if (a !== 0 && !skip?.has(key)) out.set(`${t.col},${t.row}`, a);
    }
    return out;
  }

  /** {key: angle in radians} of the fighters not upright at `now` (a figure turns by its key, creature-icons). */
  keyAngles(now: number): Map<string, number> {
    this.forget(now);
    const out = new Map<string, number>();
    for (const [key, t] of this.turns) {
      const a = this.angleOf(t, now);
      if (a !== 0) out.set(key, a);
    }
    return out;
  }

  /** Whether a label still turns at `now` (the map repaints every display frame while one does). */
  moving(now: number): boolean {
    for (const t of this.turns.values()) if ((now - t.start) / 1000 < TIP_S) return true;
    return false;
  }

  /** The fighters still turning at `now`: their key and their label's cell (a map repaints only those cells). */
  turning(now: number): { key: string; col: number; row: number }[] {
    const out: { key: string; col: number; row: number }[] = [];
    for (const [key, t] of this.turns) if ((now - t.start) / 1000 < TIP_S) out.push({ key, col: t.col, row: t.row });
    return out;
  }

  /** Whether the node has no lying label (nothing to turn). */
  get empty(): boolean {
    return this.turns.size === 0;
  }

  /** A turn's angle at `now`. */
  private angleOf(t: Turn, now: number): number {
    const t1 = (now - t.start) / 1000 / TIP_S;
    return t1 >= 1 ? t.to : t.from + (t.to - t.from) * tipShare(t1);
  }

  /** The labels back upright and at rest: forgotten. */
  private forget(now: number): void {
    for (const [key, t] of this.turns) if (t.to === 0 && (now - t.start) / 1000 >= TIP_S) this.turns.delete(key);
  }
}
