// A map's motion played on the client (`play`): its frames painted on the display's frames, then the cells after the
// last. The client ends the motion (animation-pace): once the last frame's `ms` ran out it calls `onPlayed`, and the
// map sends `played`; the server ends the motion then (its own timer is only a fallback for a silent tab).
//
// Every frame is painted, at most one per display frame: the first at the first display frame, each next one at the
// first display frame once the one before has shown for its `ms`, counted from when it was painted. A display frame
// that comes late delays the frames after it; it never paints two at once (no catch-up). The after-cells once the
// last frame's `ms` ran out.
// `finish()` (a key, a message touching the map's cells, a new view) paints what was left at once, in order, then
// the after-cells: the grid ends as the server holds it. A frame's `ops` (other components changed with it: the
// roster's flash) are applied in the same paint as its cells.
// The motion's effects (flames, gore bursts, shots) run on the player's effect clock (`clock()`): the wall clock,
// stopped while a frame waits past its `ms` for a late display frame, and running `speed` times as fast while a motion
// plays (the motion speed: the effects' own durations scaled as the frames'), so an effect never runs ahead of the
// frames. They start at the first frame's paint, each at its `at` (`onEffects`, on that clock); a key cutting the
// motion short drops them (`onDrop`), while its natural end (within CUT_SLACK_MS) lets them die down.
import type { FireEffect } from "./fire";
import type { CellPatch, Op, PlayFrame } from "./protocol";

export const CUT_SLACK_MS = 150; // a finish this close to the frames' end is their natural end, not a key's cut

export type Schedule = (fn: (now: number) => void) => void;

/** A stretch of the effect clock: from `wall` (ms on the wall clock) it reads `at`, running at `rate` for `cap` ms. */
type Segment = { wall: number; at: number; rate: number; cap: number };

export class Player {
  private frames: PlayFrame[] = [];
  private after: CellPatch[] = [];
  private next = 0; // the frame to paint next (frames.length: the after-cells next)
  private dueAt = 0; // when the next frame is due: the frame before's paint plus its ms
  private running = false;
  private effects: FireEffect[] = [];
  private speed = 1; // the motion speed the frames were made at (the effects' durations scaled by it)
  private total = 0; // the frames' ms
  private seg: Segment = { wall: 0, at: 0, rate: 1, cap: Infinity };
  private startedAt = 0; // the effect clock at the first frame's paint

  constructor(
    private paint: (cells: CellPatch[]) => void,
    private schedule: Schedule = (fn) => requestAnimationFrame(fn),
    private onFrame: (now: number) => void = () => {},
    private apply: (ops: Op[]) => void = () => {},
    private onEffects: (effects: FireEffect[], start: number) => void = () => {},
    private onDrop: () => void = () => {},
    private wall: () => number = () => performance.now(),
    private onPlayed: () => void = () => {},
  ) {}

  /** Whether frames are still to be painted. */
  get playing(): boolean {
    return this.running;
  }

  /** The effect clock at `now` (wall ms): what the motion's effects run on (ms, `speed` times as fast in a motion). */
  clock(now: number): number {
    const { wall, at, rate, cap } = this.seg;
    return at + rate * Math.min(Math.max(now - wall, 0), cap);
  }

  /** The motion's own time at `now` (ms of its frames): the frames painted before the current one, plus the time
   *  since it was painted, capped at its `ms` while the next waits. */
  motionTime(now: number): number {
    return (this.clock(now) - this.startedAt) / this.speed;
  }

  /** Play `frames`, then paint `after`, with `effects` from the first frame (a motion still running is finished
   *  first). `speed`: the motion speed they were made at. */
  play(frames: PlayFrame[], after: CellPatch[], effects: FireEffect[] = [], speed = 1): void {
    this.finish();
    this.frames = frames;
    this.after = after;
    this.speed = speed > 0 && Number.isFinite(speed) ? speed : 1;
    // the effects' times on the effect clock: in a motion it runs `speed` times as fast as the frames' ms
    const k = this.speed;
    this.effects = effects.map((e) => {
      const ms = (e as { ms?: unknown }).ms;
      return { ...e, at: (e.at ?? 0) * k, ...(typeof ms === "number" ? { ms: ms * k } : {}) } as FireEffect;
    });
    this.total = frames.reduce((sum, f) => sum + f.ms, 0);
    this.next = 0;
    this.dueAt = -Infinity;
    this.running = true;
    this.schedule((now) => this.tick(now));
  }

  /** Paint what was left at once (the frames in order, then the after-cells). */
  finish(): void {
    if (!this.running) return;
    this.running = false;
    const now = this.wall();
    if (this.next > 0 && this.motionTime(now) < this.total - CUT_SLACK_MS) this.onDrop(); // a key cut it short
    this.effects = [];
    // every frame painted, the last one only waiting out its ms: the motion's natural end, reached a little early
    if (this.next >= this.frames.length && this.next > 0) this.onFrame(performance.now());
    if (this.next > 0) this.anchor(now, 1, Infinity);
    for (; this.next < this.frames.length; this.next++) this.show(this.frames[this.next]);
    this.paint(this.after);
    this.frames = [];
    this.after = [];
  }

  /** A new stretch of the effect clock from `now`, continuing it. */
  private anchor(now: number, rate: number, cap: number): void {
    this.seg = { wall: now, at: this.clock(now), rate, cap };
  }

  private show(frame: PlayFrame): void {
    this.paint(frame.cells);
    if (frame.ops?.length) this.apply(frame.ops);
  }

  private tick(now: number): void {
    if (!this.running) return;
    if (this.next < this.frames.length && (this.next === 0 || now >= this.dueAt)) {
      // one frame a display frame: the next one is due its ms from now, however late this display frame came
      const frame = this.frames[this.next];
      this.anchor(now, this.speed, frame.ms);
      if (this.next === 0) {
        this.startedAt = this.seg.at;
        if (this.effects.length) this.onEffects(this.effects, this.startedAt);
      }
      this.show(frame);
      this.dueAt = now + frame.ms;
      this.next++;
      this.onFrame(now);
    } else if (this.next >= this.frames.length && now >= this.dueAt) {
      // the last frame has shown for its ms: the motion played to its end
      this.running = false;
      if (this.next > 0) this.anchor(now, 1, Infinity);
      this.paint(this.after);
      this.frames = [];
      this.after = [];
      this.effects = [];
      this.onFrame(now);
      this.onPlayed();
      return;
    }
    this.schedule((t) => this.tick(t));
  }
}
