// The hand of the grab mode (map-3d-drag): the bodies and the pieces it moved, the one it holds, and the steps that move
// them. Kept by the map (Map.svelte) and lent to each scene it makes, as a scene goes with every switch to the tactical
// view and the bodies must lie where they were left. Nothing here is sent or saved: the page loaded again, a body's `falls`
// entry gone or another, and it lies as its fall left it.
//
// The scene (scene.ts) says what is under the mouse and draws them; the solver is drag.ts. Places are cells of the level a
// body is on, and `unit` of them to one of the body's own units.
import { dot, STEP, sub, type Rag, type Room, type V } from "./drag";
import { Smears, type Bloody } from "./smears";
import type { Shoes } from "./shoes";
import { BONES, HALF, type FallEntry, type LostEntry } from "./ragdoll";

const LATE = 0.034; // the most of a frame's time that is stepped (s): a late one slows the bodies, they never jump
const WALL = 1.1; // the mouse is taken this far in (cells) from the map's edge where a wall stands there ...
const EDGE = 0.1; // ... and this far where none does

/** What a body lies there from: another one, and its place is forgotten. */
export const cause = (entry: FallEntry | undefined, lost: LostEntry | undefined): string | null => (entry ? JSON.stringify([entry, lost ?? null]) : null);

/** A body, or a piece that came off one, that the hand moved. */
export interface Thing {
  key: string; // the fighter's
  piece: number; // its number among what came off (-1: the body)
  id: string; // the two as the `dragged` hook has them: "key", "key/left_lower_arm"
  cause: string;
  z: number; // the level it lies on
  unit: number; // one of its units, in cells
  rag: Rag;
  order: number; // the later taken, the higher
  shoes: Shoes | null; // the shoes on its feet (torn-clothes; null: its portrait has none, or the feet are elsewhere)
  blood: Bloody | null; // what it bleeds and wipes up (map-3d-smears; null: nothing, the gore is off)
}

/** The part of `rag` nearest to a place: for a garment, of those it covers. */
export function nearestPart(rag: Rag, at: V, garment: boolean): string {
  const { p } = rag;
  const trunk: [string, V, V][] = [];
  const place = (k: string): V => [p[k].x, p[k].y, p[k].z];
  if (p.neck && p.waist && !p.pelvis) trunk.push([HALF, place("waist"), place("neck")]);
  if (p.pelvis) trunk.push(["torso", place("pelvis"), place(p.neck ? "neck" : "waist")]);
  const limbs = rag.limbs.filter((name) => !garment || name.endsWith("upper_leg"));
  const all = [...trunk, ...limbs.map((name): [string, V, V] => [name, place(BONES[name].joint), place(BONES[name].end)])];
  let [best, far] = [all[0]?.[0] ?? rag.limbs[0], Infinity];
  for (const [name, a, b] of all) {
    const [ab, ap] = [sub(b, a), sub(at, a)];
    const t = Math.min(1, Math.max(0, dot(ap, ab) / dot(ab, ab)));
    const d = Math.hypot(ap[0] - ab[0] * t, ap[1] - ab[1] * t, ap[2] - ab[2] * t);
    if (d < far) [best, far] = [name, d];
  }
  return best;
}

/** The floor's point under the mouse, on the plane so many cells over the level's floor: [east, south] in cells. */
export type Over = (high: number) => [number, number] | null;

/** What the hand moved, and what it holds. */
export class Hand {
  private readonly things = new Map<string, Thing>();
  /** What the bodies left behind them: read by every view of the map. */
  readonly smears = new Smears();
  held: Thing | null = null;
  lifting = false;
  shed = false; // a shoe came off in the last frame: its fighter's pictures are to be made again
  private off: [number, number] = [0, 0]; // from the mouse's point to the hand's
  private top = 0;
  private owed = 0; // time not stepped yet (s)
  private was: number | null = null; // the last frame's (ms)

  /** What was moved of the fighter `key`. */
  of(key: string): Thing[] {
    return [...this.things.values()].filter((t) => t.key === key);
  }

  get all(): Iterable<Thing> {
    return this.things.values();
  }

  /** The fighter's feet whose shoes the hand shook off, the left and the right. */
  bare(key: string): [boolean, boolean] {
    const all = this.of(key).map((t) => t.shoes?.bare ?? [false, false]);
    return [all.some((b) => b[0]), all.some((b) => b[1])];
  }

  /** How many were taken before `thing`, of those moved: what was taken later is drawn over them. */
  rank(thing: Thing): number {
    return [...this.things.values()].filter((t) => t.order < thing.order).length;
  }

  /** `thing` taken by its part `name` at the place `at` (its own units), the mouse over `over`; `shoe`: the foot it has it
   * by the shoe of (-1: neither's). */
  take(thing: Thing, name: string, at: V, lifting: boolean, over: Over, shoe = -1): void {
    this.release();
    this.things.set(thing.id, thing);
    thing.order = ++this.top;
    thing.rag.take(name, at);
    if (thing.shoes) thing.shoes.by = shoe;
    [this.held, this.lifting] = [thing, lifting];
    const [x, y, z] = thing.rag.hand.map((v) => v * thing.unit);
    const p = over(y);
    this.off = p ? [x - p[0], z - p[1]] : [0, 0];
  }

  /** What is held let go, with the speed it has. */
  release(): void {
    this.held?.rag.release();
    this.held = null;
  }

  /** The places of what no longer lies there from the same fall forgotten: `now`, the cause of the key's fall on its level
   * (null: none), undefined where the level isn't known. Whether any was. */
  forget(now: (key: string, z: number) => string | null | undefined): boolean {
    let gone = false;
    for (const t of [...this.things.values()]) {
      const c = now(t.key, t.z);
      if (c === undefined || c === t.cause) continue;
      this.things.delete(t.id);
      this.smears.forget(t.key, t.z);
      if (this.held === t) this.held = null;
      gone = true;
    }
    return gone;
  }

  /** What stands now on each level, for the bodies there. */
  stands(room: (thing: Thing) => Room | null): void {
    for (const t of this.things.values()) {
      const now = room(t);
      if (now && now !== t.rag.room) t.rag.within(now);
    }
  }

  /** The hand's way to the mouse: where that is on the hand's own height, inside the map. */
  private follow(over: Over): void {
    const t = this.held!;
    t.rag.lifting = this.lifting;
    const p = over(t.rag.hand[1] * t.unit);
    if (!p) return;
    const { room } = t.rag;
    const [x0, z0, x1, z1] = [room.x0, room.z0, room.x0 + room.cols, room.z0 + room.rows];
    const [x, z] = [p[0] + this.off[0], p[1] + this.off[1]];
    const [c, r] = [Math.min(x1 - 1, Math.max(x0, Math.floor(x))), Math.min(z1 - 1, Math.max(z0, Math.floor(z)))];
    const from = (col: number, row: number) => (room.top(col, row) === Infinity ? WALL : EDGE);
    const gx = Math.min(x1 - from(x1 - 1, r), Math.max(x0 + from(x0, r), x));
    const gz = Math.min(z1 - from(c, z1 - 1), Math.max(z0 + from(c, z0), z));
    t.rag.goal = [gx / t.unit, gz / t.unit];
  }

  /** A display frame at `now` (ms): every body that moves stepped on, what it bleeds after it. Whether anything moved. */
  frame(now: number, over: Over): boolean {
    this.owed = Math.min(LATE, this.owed + Math.max(0, now - (this.was ?? now)) / 1000);
    this.was = now;
    const moving = [...this.things.values()].filter((t) => t.rag.awake || t.shoes?.flying);
    this.shed = false;
    const wet = this.smears.live;
    for (; this.owed >= STEP; this.owed -= STEP) {
      if (this.held) this.follow(over);
      for (const t of moving) {
        t.rag.step();
        t.blood?.step();
        if (t.rag.awake && !t.rag.over && t.shoes?.step(t.rag.p, t.unit, STEP, this.held === t)) this.shed = true;
        t.shoes?.fly(t.rag.room, STEP);
      }
      this.smears.step();
    }
    return moving.length > 0 || wet || this.smears.live;
  }

  /** The `dragged` hook: each moved one's middle, in cells over its level's floor, whether it still moves, and the side it
   * shows. */
  hook(): string {
    const at = ({ rag, unit }: Thing) => rag.middle().map((v) => (v * unit).toFixed(3)).join(",");
    return [...this.things.values()].map((t) => `${t.id}:${at(t)},${this.held === t ? "held" : t.rag.awake ? "moving" : "rest"},${t.rag.shows > 0 ? "front" : "back"}`).join(";");
  }
}
