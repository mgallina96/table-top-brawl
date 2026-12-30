// A map's motion played on the client (`play`): its frames painted on the display's frames, then the cells after the
// last. The client ends the motion (animation-pace): once the frames' time ran out it calls `onPlayed`, and the map
// sends `played`; the server ends the motion then (its own timer is only a fallback for a silent tab).
//
// The frames run on a motion timeline (steady-motion). The motion time `t` (ms of the frames) starts at 0 on the
// display frame that paints the first frame, and each display frame moves it by its gap from the one before, at most
// STALL_MS (a hitch pauses the motion, it never jumps). Frame k is painted on the first display frame where
// `t + half >= start[k]` (`start[k]`: the frames' ms before k; `half`: half the display's frame interval, measured), so
// a frame's ms is rounded to the nearest display frame and an on-time frame never moves the ones after it: never time
// a frame from its own paint. At most one frame a display frame: when the display is so far behind that the frame
// after the one painted would be due too, `t` is set back to the painted frame's start (the motion waits for its
// frames; nothing is painted twice in a display frame, nothing catches up). `played` goes out on the first display
// frame where `t + half >= total`, the last frame painted.
//
// The motion's effects (flames, gore bursts, shots, their light) run on the player's effect clock (`clock()`): while a
// motion plays, `startedAt + speed * t` (the motion speed: the effects' own durations scaled as the frames'), `t` read
// for the wall time asked as the next display frame would settle it, so every layer reads the same value in a display
// frame, whichever requestAnimationFrame callback runs first; between motions it runs at 1 from where the last one
// left it. The effects start at the first frame's paint, each at its `at` (`onEffects`, on that clock).
//
// What ends a motion early: `finish(reason)` paints what was left at once, in order, then the after-cells (the grid
// ends as the server holds it). A key or a press of this client's (`"key"`, `"press"`) drops the effects (`onDrop`)
// unless the frames were within CUT_SLACK_MS of their end; any other end (`"view"`, `"stale"`: a new `play`, the map
// gone) also calls `onPlayed`, so the server never waits out its fallback. Every finish of a running motion is a cut
// on record (`pace.cut`). Cells that arrive for the map while it plays wait for the frames' end (`defer()`).
// A frame's `ops` (other components changed with it: the roster's flash) are applied in the same paint as its cells.
import type { FireEffect } from "./fire";
import type { CellPatch, Op, PlayFrame } from "./protocol";

export const CUT_SLACK_MS = 150; // a cut this close to the frames' end lets the effects die down, as their natural end
export const STALL_MS = 50; // a display frame later than this moves the motion by this much, not by the gap
export const DEFAULT_INTERVAL_MS = 1000 / 60; // the display's frame interval before any was measured
export const MIN_INTERVAL_MS = 4; // gaps outside [MIN, STALL_MS] are not the display's interval (a hitch, a double call)
const INTERVAL_SAMPLES = 9; // the recent gaps the interval is the median of

/** Why a motion ended before its natural end. */
export type CutReason = "key" | "press" | "view" | "stale";

/** The pace on record (timing.ts): a frame's lateness, a stall, a cut. */
export interface PaceHooks {
  late?: (ms: number, half: number) => void;
  stall?: (gap: number) => void;
  cut?: (reason: CutReason, left: number) => void;
}

export type Schedule = (fn: (now: number) => void) => void;

export class Player {
  private frames: PlayFrame[] = [];
  private starts: number[] = [0]; // start[k]: the frames' ms before frame k (start[n]: the total)
  private after: CellPatch[] = [];
  private afterOn: Record<string, CellPatch[]> = {}; // ... on a map with levels, by level
  private next = 0; // the frame to paint next (frames.length: the frames all painted)
  private running = false;
  private effects: FireEffect[] = [];
  private speed = 1; // the motion speed the frames were made at (the effects' durations scaled by it)
  private t = 0; // the motion time settled at `seen` (ms of the frames)
  private seen: number | null = null; // the last display frame's time the timeline settled at (null: not started)
  private gaps: number[] = []; // the display's recent frame gaps within [MIN_INTERVAL_MS, STALL_MS]
  private startedAt = 0; // the effect clock at the first frame's paint
  private restAt = 0; // between motions the effect clock reads restAt + (now - restWall)
  private restWall = 0;

  constructor(
    private paint: (cells: CellPatch[], levels?: Record<string, CellPatch[]>) => void,
    private schedule: Schedule = (fn) => requestAnimationFrame(fn),
    private onFrame: (now: number) => void = () => {},
    private apply: (ops: Op[]) => void = () => {},
    private onEffects: (effects: FireEffect[], start: number) => void = () => {},
    private onDrop: () => void = () => {},
    private wall: () => number = () => performance.now(),
    private onPlayed: () => void = () => {},
    private pace: PaceHooks = {},
    /** Whether the motion, its frames all painted and shown, waits a display frame more (a body still falling). */
    private waits: (now: number) => boolean = () => false,
  ) {}

  /** Whether frames are still to be painted (or the last one is still showing). */
  get playing(): boolean {
    return this.running;
  }

  /** The motion's effects, on the effect clock's scale. */
  get effectsNow(): FireEffect[] {
    return this.effects;
  }

  /** Half the display's frame interval: the median of its recent gaps, or 60 Hz's before any. */
  half(): number {
    if (!this.gaps.length) return DEFAULT_INTERVAL_MS / 2;
    const sorted = [...this.gaps].sort((a, b) => a - b);
    return sorted[Math.floor((sorted.length - 1) / 2)] / 2;
  }

  /** The motion time at `now` as the display frame at `now` settles it (pure: nothing is committed). */
  private settle(now: number): number {
    if (this.seen === null) return this.t;
    const gap = Math.max(now - this.seen, 0);
    const t = this.t + Math.min(gap, STALL_MS);
    const k = this.next;
    const half = this.half();
    if (k === 0 || k >= this.frames.length || t + half < this.starts[k]) return t; // no frame due: the time runs on
    // the frame due painted late (more than half a display frame past its start), or its end reached as well (the
    // frame after it due too, or `played` for the last): the display is behind, and the motion waits at the start
    // of the frame this display frame paints, its effects with it
    if (t - this.starts[k] > half || t + half >= this.starts[k + 1]) return Math.max(this.t, this.starts[k]);
    return t;
  }

  /** The timeline moved to the display frame at `now` (once per display frame time). */
  private advance(now: number): void {
    if (this.seen === null) {
      this.seen = now;
      this.t = 0;
      return;
    }
    if (now <= this.seen) return;
    const gap = now - this.seen;
    this.t = this.settle(now); // on the interval measured before this display frame, as a clock read in it saw
    this.seen = now;
    if (gap > STALL_MS) this.pace.stall?.(gap);
    if (gap >= MIN_INTERVAL_MS && gap <= STALL_MS) {
      this.gaps.push(gap);
      if (this.gaps.length > INTERVAL_SAMPLES) this.gaps.shift();
    }
  }

  /** The effect clock at `now` (wall ms): what the motion's effects run on (ms, `speed` times as fast in a motion). */
  clock(now: number): number {
    if (this.running && this.seen !== null) return this.startedAt + this.speed * this.settle(now);
    return this.restAt + (now - this.restWall);
  }

  /** The motion's own time at `now` (ms of its frames, on the timeline; 0 before its first frame). */
  motionTime(now: number): number {
    return this.running ? this.settle(now) : this.t;
  }

  /** Play `frames`, then paint `after`, with `effects` from the first frame (a motion still running is finished
   *  first, as stale). `speed`: the motion speed they were made at. */
  play(frames: PlayFrame[], after: CellPatch[], effects: FireEffect[] = [], speed = 1): void {
    this.finish("stale");
    this.frames = frames;
    this.after = [...after];
    this.afterOn = {};
    this.speed = speed > 0 && Number.isFinite(speed) ? speed : 1;
    // the effects' times on the effect clock: in a motion it runs `speed` times as fast as the frames' ms
    const k = this.speed;
    this.effects = effects.map((e) => {
      const ms = (e as { ms?: unknown }).ms;
      return { ...e, at: (e.at ?? 0) * k, ...(typeof ms === "number" ? { ms: ms * k } : {}) } as FireEffect;
    });
    this.starts = [0];
    for (const f of frames) this.starts.push(this.starts[this.starts.length - 1] + f.ms);
    this.next = 0;
    this.t = 0;
    this.seen = null;
    this.running = true;
    this.schedule((now) => this.tick(now));
  }

  /** Cells for the map (its level `on`) that arrived while it plays: painted after the last frame, in order (at once
   * when idle). */
  defer(cells: CellPatch[], on?: string): void {
    if (!this.running) this.paint(on ? [] : cells, on ? { [on]: cells } : undefined);
    else if (on) (this.afterOn[on] ??= []).push(...cells);
    else this.after.push(...cells);
  }

  /** End the motion now for `reason`: what was left painted at once (the frames in order, then the after-cells). */
  finish(reason: CutReason = "stale"): void {
    if (!this.running) return;
    const now = this.wall();
    const t = this.settle(now);
    const total = this.starts[this.starts.length - 1];
    const left = Math.max(total - t, 0);
    this.rest(now, t);
    this.running = false;
    this.pace.cut?.(reason, Math.round(left));
    const user = reason === "key" || reason === "press";
    if (user && this.next > 0 && left >= CUT_SLACK_MS) this.onDrop(); // this client's input cut it short
    this.effects = [];
    // every frame painted, the last one only showing out its ms: the motion's end, reached a little early
    if (this.next >= this.frames.length && this.next > 0) this.onFrame(now);
    for (; this.next < this.frames.length; this.next++) this.show(this.frames[this.next]);
    this.paint(this.after, this.afterOn);
    this.frames = [];
    this.after = [];
    if (!user) this.onPlayed(); // the server would otherwise wait out its fallback
  }

  /** The effect clock at rest from `now`, continuing where the motion (at motion time `t`) left it. */
  private rest(now: number, t: number): void {
    if (this.seen === null) return; // never started: the rest clock runs on unchanged
    this.restAt = this.startedAt + this.speed * t;
    this.restWall = now;
  }

  private show(frame: PlayFrame): void {
    const levels = frame.levels && Object.fromEntries(Object.entries(frame.levels).map(([id, f]) => [id, f.cells]));
    this.paint(frame.cells, levels);
    if (frame.ops?.length) this.apply(frame.ops);
  }

  private tick(now: number): void {
    if (!this.running) return;
    const prev = { t: this.t, seen: this.seen };
    const half = this.half(); // the display frame's half interval: the one settle() used for it
    if (this.seen === null) this.startedAt = this.clock(now);
    this.advance(now);
    const n = this.frames.length;
    if (this.next < n && (this.next === 0 || this.t + half >= this.starts[this.next])) {
      // the frame due on the timeline: one a display frame, however late this display frame came
      const k = this.next;
      const due = k === 0 || prev.seen === null ? now : prev.seen + (this.starts[k] - prev.t);
      this.pace.late?.(now - due, half);
      if (k === 0 && this.effects.length) this.onEffects(this.effects, this.startedAt);
      this.show(this.frames[k]);
      this.next++;
      this.onFrame(now);
    } else if (this.next >= n && this.t + half >= this.starts[n] && !this.waits(now)) {
      // the last frame has shown for its time: the motion played to its end
      this.rest(now, this.t);
      this.running = false;
      this.paint(this.after, this.afterOn);
      this.frames = [];
      this.after = [];
      this.effects = [];
      this.onFrame(now);
      this.onPlayed();
      return;
    }
    this.schedule((at) => this.tick(at));
  }
}
