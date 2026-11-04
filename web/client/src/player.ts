// A map's motion played on the client (protocol 1.1 `play`): its frames painted on the display's frames, then the
// cells after the last. The server keeps the clock (its timer ends the turn); only the look depends on this one.
//
// A frame is painted at the first display frame after the one before it has been shown for its `ms` (the first at
// once), so a frame is never shorter than the display's; the after-cells once the last frame's `ms` ran out.
// `finish()` (a message touching the map's cells, a new view) paints what was left at once, in order, then the
// after-cells: the grid ends as the server holds it. A frame's `ops` (other components changed with it: the roster's
// flash) are applied in the same paint as its cells.
import type { CellPatch, Op, PlayFrame } from "./protocol";

export type Schedule = (fn: (now: number) => void) => void;

export class Player {
  private frames: PlayFrame[] = [];
  private after: CellPatch[] = [];
  private next = 0; // the frame to paint next (frames.length: the after-cells next)
  private shownAt = 0; // when the frame painted last was shown
  private running = false;

  constructor(
    private paint: (cells: CellPatch[]) => void,
    private schedule: Schedule = (fn) => requestAnimationFrame(fn),
    private onFrame: (now: number) => void = () => {},
    private apply: (ops: Op[]) => void = () => {},
  ) {}

  /** Whether frames are still to be painted. */
  get playing(): boolean {
    return this.running;
  }

  /** Play `frames`, then paint `after` (a motion still running is finished first). */
  play(frames: PlayFrame[], after: CellPatch[]): void {
    this.finish();
    this.frames = frames;
    this.after = after;
    this.next = 0;
    this.running = true;
    this.schedule((now) => this.tick(now));
  }

  /** Paint what was left at once (the frames in order, then the after-cells). */
  finish(): void {
    if (!this.running) return;
    this.running = false;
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
    if (this.next === 0 || now - this.shownAt >= this.frames[this.next - 1].ms) {
      if (this.next < this.frames.length) {
        this.show(this.frames[this.next]);
        this.next++;
        this.shownAt = now;
        this.onFrame(now);
      } else {
        this.running = false;
        this.paint(this.after);
        this.onFrame(now);
        return;
      }
    }
    this.schedule((t) => this.tick(t));
  }
}
