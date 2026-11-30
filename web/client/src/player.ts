// A map's motion played on the client (protocol 1.1 `play`): its frames painted on the display's frames, then the
// cells after the last. The server keeps the clock (its timer ends the turn); only the look depends on this one.
//
// Each frame is due when the frames before it have run their `ms` from the motion's start (the first at once), and is
// painted at the first display frame from then; a display frame that comes late paints every frame already due, in
// order, so the motion keeps the server's pace (it ends the motion on its own clock). The after-cells once the last
// frame's `ms` ran out.
// `finish()` (a message touching the map's cells, a new view) paints what was left at once, in order, then the
// after-cells: the grid ends as the server holds it. A frame's `ops` (other components changed with it: the roster's
// flash) are applied in the same paint as its cells. A motion's effects (web-fire-areas: a fiery area's flames) start
// from the first frame's paint, each at its `at` (`onEffects`); a key cutting the motion short drops them (`onDrop`),
// while the motion's natural end (its patch a little early, within CUT_SLACK_MS) lets them die down.
import type { FireEffect } from "./fire";
import type { CellPatch, Op, PlayFrame } from "./protocol";

export const CUT_SLACK_MS = 150; // a finish this close to the frames' end is their natural end, not a key's cut

export type Schedule = (fn: (now: number) => void) => void;

export class Player {
  private frames: PlayFrame[] = [];
  private after: CellPatch[] = [];
  private next = 0; // the frame to paint next (frames.length: the after-cells next)
  private dueAt = 0; // when the next frame is due: the motion's start plus the ms of every frame before it
  private running = false;
  private effects: FireEffect[] = [];
  private startedAt = 0; // when the first frame was painted

  constructor(
    private paint: (cells: CellPatch[]) => void,
    private schedule: Schedule = (fn) => requestAnimationFrame(fn),
    private onFrame: (now: number) => void = () => {},
    private apply: (ops: Op[]) => void = () => {},
    private onEffects: (effects: FireEffect[], start: number) => void = () => {},
    private onDrop: () => void = () => {},
    private clock: () => number = () => performance.now(),
  ) {}

  /** Whether frames are still to be painted. */
  get playing(): boolean {
    return this.running;
  }

  /** Play `frames`, then paint `after`, with `effects` from the first frame (a motion still running is finished first). */
  play(frames: PlayFrame[], after: CellPatch[], effects: FireEffect[] = []): void {
    this.finish();
    this.frames = frames;
    this.after = after;
    this.effects = effects;
    this.next = 0;
    this.running = true;
    this.schedule((now) => this.tick(now));
  }

  /** Paint what was left at once (the frames in order, then the after-cells). */
  finish(): void {
    if (!this.running) return;
    this.running = false;
    const total = this.frames.reduce((sum, f) => sum + f.ms, 0);
    if (this.next === 0) this.effects = []; // never started: nothing to drop
    else if (this.clock() < this.startedAt + total - CUT_SLACK_MS) this.onDrop(); // a key cut it short
    this.effects = [];
    // every frame painted, the last one only waiting out its ms: the motion's natural end, reached a little early
    // (the server's patch at its end came before this display's clock got there)
    if (this.next >= this.frames.length && this.next > 0) this.onFrame(performance.now());
    for (; this.next < this.frames.length; this.next++) this.show(this.frames[this.next]);
    this.paint(this.after);
    this.frames = [];
    this.after = [];
  }

  private show(frame: PlayFrame): void {
    this.paint(frame.cells);
    if (frame.ops?.length) this.apply(frame.ops);
  }

  private tick(now: number): void {
    if (!this.running) return;
    if (this.next === 0) {
      this.startedAt = now;
      this.dueAt = now;
      if (this.effects.length) this.onEffects(this.effects, now);
    }
    // every frame whose time has come, in order: each is due when the frames before it have run their ms from the
    // motion's start, so a display that can't show each one (a long flight's 30 ms frames on a busy map) keeps the
    // server's pace instead of falling behind and having the rest dropped at once by the server's end of the motion
    let painted = false;
    while (this.next < this.frames.length && now >= this.dueAt) {
      this.show(this.frames[this.next]);
      this.dueAt += this.frames[this.next].ms;
      this.next++;
      painted = true;
    }
    if (this.next >= this.frames.length && now >= this.dueAt) {
      this.running = false;
      this.paint(this.after);
      this.onFrame(now);
      return;
    }
    if (painted) this.onFrame(now);
    this.schedule((t) => this.tick(t));
  }
}
