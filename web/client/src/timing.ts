// The timing hooks the benchmark reads (tests/bench_ui.py): stamps on window.__fights, all in performance.now() ms.
//
// - firstPaint: the map's first paint (performance.now() counts from the navigation's start);
// - keys: key to next paint, one sample per key whose answer was drawn (keydown stamp to just after the next paint:
//   requestAnimationFrame, then a zero timeout);
// - keyFrames: the same keys to the start of that frame (the requestAnimationFrame callback, before it is painted);
// - resizes: a resize to the full relayout drawn;
// - views / patches: how many of each arrived;
// - frames: a motion's frames painted, as the intervals between two (the first of a motion starts none);
// - arrivals: the ground marks the maps started animating (Ground.update(): fresh, never drawn by their node);
// - late: per painted motion frame, its paint time minus its due time on the motion timeline (player.ts), ms;
// - stalls: each display-frame gap over STALL_MS while a motion played, ms;
// - cuts: each motion ended before its natural end, with its reason and the frames' ms left (steady-motion).
import type { CutReason } from "./player";
import { notePace } from "./perf";

export interface Timings {
  firstPaint: number | null;
  keys: number[];
  keyFrames: number[];
  resizes: number[];
  views: number;
  patches: number;
  entry: number | null;
  frames: number[];
  arrivals: number;
  late: number[];
  stalls: number[];
  cuts: { reason: CutReason; left: number }[];
  perf?: unknown[]; // perf.ts's episodes, with `?perf` in the address
}

declare global {
  interface Window {
    __fights: Timings;
  }
}

export const timings: Timings = {
  firstPaint: null,
  keys: [],
  keyFrames: [],
  resizes: [],
  views: 0,
  patches: 0,
  entry: null,
  frames: [],
  arrivals: 0,
  late: [],
  stalls: [],
  cuts: [],
};

let lastFrame: number | null = null;

/** A motion's frame was painted at `now` (requestAnimationFrame's time): its interval from the one before. */
export function framePainted(now: number): void {
  if (lastFrame !== null && now - lastFrame < 1000) timings.frames.push(now - lastFrame);
  lastFrame = now;
}
window.__fights = timings;

/** A motion's frame was painted `ms` after its due time on the timeline (`half`: half the display's interval). */
export function frameLate(ms: number, half: number): void {
  timings.late.push(Math.round(ms * 10) / 10);
  if (ms > half) notePace("late");
}

/** A display frame came `gap` ms after the one before while a motion played (over STALL_MS: the motion paused). */
export function stalled(gap: number): void {
  timings.stalls.push(Math.round(gap));
  notePace("stall");
}

/** A motion ended early for `reason`, with `left` ms of its frames left. */
export function motionCut(reason: CutReason, left: number): void {
  timings.cuts.push({ reason, left });
  notePace(`cut ${reason}`);
}

let pendingKey: number | null = null;
let pendingResize: number | null = null;

/** A key was sent: its answer's paint closes the sample. */
export function keySent(): void {
  pendingKey = performance.now();
}

/** A key the page answers itself: the next paint closes the sample. */
export function keyAnswered(): void {
  const at = performance.now();
  afterPaint(
    () => timings.keys.push(performance.now() - at),
    () => timings.keyFrames.push(performance.now() - at),
  );
}

/** A resize was sent: the next view's paint closes the sample. */
export function resizeSent(): void {
  pendingResize = performance.now();
}

/** Call `frame` at the start of the frame that shows what was just drawn, `fn` once it has been painted. */
function afterPaint(fn: () => void, frame: () => void = () => {}): void {
  requestAnimationFrame(() => {
    frame();
    setTimeout(fn, 0);
  });
}

/** A message was drawn (`kind`): the pending sample of that kind is closed at the next paint. */
export function drawn(kind: "view" | "patch"): void {
  if (kind === "view") timings.views++;
  else timings.patches++;
  const key = kind === "patch" ? pendingKey : null;
  const resize = kind === "view" ? pendingResize : null;
  if (kind === "patch") pendingKey = null;
  else pendingResize = null;
  const first = timings.firstPaint === null;
  afterPaint(
    () => {
      const now = performance.now();
      if (first && timings.firstPaint === null) timings.firstPaint = now;
      if (key !== null) timings.keys.push(now - key);
      if (resize !== null) timings.resizes.push(now - resize);
    },
    () => {
      if (key !== null) timings.keyFrames.push(performance.now() - key);
    },
  );
}
