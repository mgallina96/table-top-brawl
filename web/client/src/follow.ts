// The camera's part in a motion (follow-camera), with no DOM: what it keeps in view at each moment, the beat it takes
// to get there before the first frame, and the wait for the bodies a turn threw. The host says what matters at each
// frame (`focus`: a box round the actor, the target and the cells struck); view.ts turns a box into a window, and
// kit/Map.svelte drives both with the player's frames.
import type { FireEffect } from "./fire";
import type { PlayFrame } from "./protocol";
import type { Rect } from "./view";

export const LEAD_MS = 450; // the camera's beat before a turn it has to move for (at motion speed 1)
export const AHEAD_MS = 250; // it is on its way to where they will be this much later: a walk outruns its glide
export const REST_MS = 700; // how long a body lies still before the fight goes on
export const FALL_MOST_MS = 5000; // ... which it does by then, however long one falls (under the host's FALL_SLACK)
export const RELEASE_MS = 700; // a motion over and nobody else to look at: back to the player's own window after this

/** The box round some boxes (null: none). */
export function around(boxes: (Rect | null | undefined)[]): Rect | null {
  const some = boxes.filter((b): b is Rect => !!b);
  if (!some.length) return null;
  const [x0, y0] = [Math.min(...some.map((b) => b[0])), Math.min(...some.map((b) => b[1]))];
  const [x1, y1] = [Math.max(...some.map((b) => b[0] + b[2])), Math.max(...some.map((b) => b[1] + b[3]))];
  return [x0, y0, x1 - x0, y1 - y0];
}

/** What the camera keeps in view at `t` ms of a motion whose frames last `ms`: the frame's box and those soon after. */
export function focusAt(focus: (Rect | null)[], ms: number[], t: number): Rect | null {
  let start = 0;
  return around(
    focus.filter((_, i) => {
      const from = start;
      start += ms[i];
      return (start > t || i === focus.length - 1) && from <= t + AHEAD_MS;
    }),
  );
}

/** A motion with the camera's beat before it: a frame that changes nothing, every effect that much later. */
export function withLead(frames: PlayFrame[], effects: FireEffect[], ms: number): [PlayFrame[], FireEffect[]] {
  return [[{ ms, cells: [] }, ...frames], effects.map((e) => ({ ...e, at: (e.at ?? 0) + ms }))];
}

/** Whether a motion waits past its last frame: while a body falls, then REST_MS, FALL_MOST_MS at the most. */
export class FallWait {
  private from: number | null = null;
  private still: number | null = null;
  private fell = false;

  constructor(private falling: () => boolean) {}

  waits(now: number): boolean {
    this.from ??= now;
    if (now - this.from >= FALL_MOST_MS) return false;
    if (this.falling()) {
      [this.fell, this.still] = [true, null];
      return true;
    }
    if (!this.fell) return false; // none of them where the scene shows it
    this.still ??= now;
    return now - this.still < REST_MS;
  }
}
