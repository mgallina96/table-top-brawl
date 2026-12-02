// The frame-time readout (`?perf` in the page's address): what a motion costs on this machine, to decide where the
// time goes before optimising it. Off by default, and then free: measure() only calls its function.
//
// An episode starts with a map's `play` and ends TAIL_MS after the last frame of work it set off (the motion's
// end, flames dying down, fresh marks' first steps), so the work right after a turn counts too. During it a display
// frame clock records every gap between two frames (60 Hz: ~16.7 ms; a gap over BUDGET_MS is a dropped frame), the
// time each named piece of work took (its total, its worst single run, how many runs), and the browser's long tasks
// (over 50 ms, where PerformanceObserver supports them), and the motion's pace (steady-motion): its frames painted
// more than half a display frame past their due time, its stalls, its cuts by reason. Its summary goes to the overlay (the last few, newest on
// top; a click copies them all as JSON), to the console, and to window.__fights.perf.

export const BUDGET_MS = 20; // a gap longer than this between two display frames: at least one frame dropped
export const TAIL_MS = 1500; // an episode keeps recording this long after the motion's end
export const KEEP = 12; // the episodes kept (and copied)
const SHOWN = 4; // the episodes the overlay lists

export interface Work {
  total: number; // ms
  max: number; // ms, the worst single run
  n: number; // runs
}

export interface Episode {
  label: string;
  ms: number; // from the play to the end of the tail
  frames: number; // display frames
  dropped: number; // gaps over BUDGET_MS
  worst: number[]; // the longest gaps, ms
  median: number; // the median gap, ms
  work: Record<string, Work>;
  longTasks: number[]; // their durations, ms
  late: number; // motion frames painted more than half a display frame past their due time
  stalls: number; // display-frame gaps over the player's STALL_MS while a motion played
  cuts: string[]; // the reasons of the motions ended early
}

/** The motion's pace in an episode: what notePace() counted. */
export interface Pace {
  late: number;
  stalls: number;
  cuts: string[];
}


/** Whether the readout is on: `?perf` (or `&perf`) in the page's address (setPerf() for the tests). */
export let perfOn: boolean = typeof location !== "undefined" && /[?&]perf(=|&|$)/.test(location.search);
let frame: (fn: (t: number) => void) => void = (fn) => requestAnimationFrame(fn);
let clock: () => number = () => performance.now();

/** Turn the readout on or off, on `schedule`'s display frames and `now`'s clock (the tests'). */
export function setPerf(on: boolean, schedule = frame, now = clock): void {
  perfOn = on;
  frame = schedule;
  clock = now;
}

interface Live {
  label: string;
  start: number;
  until: number; // ms: the episode ends at the first display frame past this
  last: number;
  gaps: number[];
  work: Record<string, Work>;
  longTasks: number[];
  pace: Pace;
}

let live: Live | null = null;
const history: Episode[] = [];
let overlay: HTMLElement | null = null;
let observer: PerformanceObserver | null = null;

/** Run `fn`, timed as `name` while an episode records (else just run it). */
export function measure<T>(name: string, fn: () => T): T {
  if (!live) return fn();
  const t = clock();
  try {
    return fn();
  } finally {
    add(name, clock() - t);
  }
}

/** Count `ms` of work as `name` in the episode recording (none: nothing). */
export function add(name: string, ms: number): void {
  if (!live) return;
  const w = (live.work[name] ??= { total: 0, max: 0, n: 0 });
  w.total += ms;
  w.max = Math.max(w.max, ms);
  w.n++;
}

/** A map started playing a motion of `ms` (its frames' sum): an episode starts (or the one recording goes on). */
export function motionStarted(label: string, ms: number): void {
  if (!perfOn) return;
  const now = clock();
  if (live) {
    live.until = Math.max(live.until, now + ms + TAIL_MS);
    live.label += ` + ${label}`;
    return;
  }
  live = { label, start: now, until: now + ms + TAIL_MS, last: now, gaps: [], work: {}, longTasks: [], pace: { late: 0, stalls: 0, cuts: [] } };
  watchLongTasks();
  const tick = (t: number) => {
    if (!live) return;
    live.gaps.push(t - live.last);
    live.last = t;
    if (t < live.until) frame(tick);
    else finish(t);
  };
  frame(tick);
}

/** The motion's pace in the episode recording (none: nothing): a late frame, a stall, or a cut (`cut <reason>`). */
export function notePace(kind: string): void {
  if (!live) return;
  if (kind === "late") live.pace.late++;
  else if (kind === "stall") live.pace.stalls++;
  else if (kind.startsWith("cut ")) live.pace.cuts.push(kind.slice(4));
}

/** Something animating on past the motion (flames, a fresh mark): the episode keeps recording until `ms` from now. */
export function busyFor(ms: number): void {
  if (live) live.until = Math.max(live.until, clock() + ms);
}

function watchLongTasks(): void {
  if (observer || typeof PerformanceObserver === "undefined") return;
  try {
    observer = new PerformanceObserver((list) => {
      for (const e of list.getEntries()) live?.longTasks.push(Math.round(e.duration));
    });
    observer.observe({ type: "longtask", buffered: false });
  } catch {
    observer = null; // not supported here: no long tasks counted
  }
}

/** The episode's summary from its gaps and work. */
export function summarise(
  label: string,
  ms: number,
  gaps: number[],
  work: Record<string, Work>,
  longTasks: number[],
  pace: Pace = { late: 0, stalls: 0, cuts: [] },
): Episode {
  const sorted = [...gaps].sort((a, b) => a - b);
  const median = sorted.length ? sorted[Math.floor(sorted.length / 2)] : 0;
  const round = (v: number) => Math.round(v * 10) / 10;
  return {
    label,
    ms: Math.round(ms),
    frames: gaps.length,
    dropped: gaps.filter((g) => g > BUDGET_MS).length,
    worst: sorted.slice(-5).reverse().map(round),
    median: round(median),
    work: Object.fromEntries(Object.entries(work).map(([k, w]) => [k, { total: round(w.total), max: round(w.max), n: w.n }])),
    longTasks,
    late: pace.late,
    stalls: pace.stalls,
    cuts: [...pace.cuts],
  };
}

/** The episodes recorded, newest first. */
export function episodes(): Episode[] {
  return history;
}

function finish(now: number): void {
  if (!live) return;
  const ep = summarise(live.label, now - live.start, live.gaps, live.work, live.longTasks, live.pace);
  live = null;
  history.unshift(ep);
  history.length = Math.min(history.length, KEEP);
  if (typeof window !== "undefined" && window.__fights) window.__fights.perf = history;
  console.info("perf", ep.label, ep);
  show();
}

/** One episode as the overlay's lines. */
export function lines(ep: Episode): string[] {
  const work = Object.entries(ep.work)
    .sort((a, b) => b[1].total - a[1].total)
    .map(([k, w]) => `  ${k.padEnd(9)} ${w.total.toFixed(1).padStart(6)} ms  worst ${w.max.toFixed(1).padStart(5)}  ×${w.n}`);
  const long = ep.longTasks.length ? `  long tasks: ${ep.longTasks.join(", ")} ms` : "  long tasks: none";
  const cuts = ep.cuts?.length ? ep.cuts.join(", ") : "none";
  return [
    `${ep.label} · ${ep.ms} ms`,
    `  pace: ${ep.late ?? 0} late (> half a frame), ${ep.stalls ?? 0} stalls, cuts: ${cuts}`,
    `  ${ep.frames} frames, ${ep.dropped} dropped (> ${BUDGET_MS} ms), median ${ep.median} ms, worst ${ep.worst.join(" ")}`,
    ...work,
    long,
  ];
}

function show(): void {
  if (typeof document === "undefined") return;
  if (!overlay) {
    overlay = document.createElement("pre");
    overlay.title = "click: copy the episodes as JSON";
    overlay.style.cssText =
      "position:fixed;right:8px;bottom:8px;z-index:100000;margin:0;padding:6px 8px;max-width:60ch;max-height:60vh;" +
      "overflow:auto;font:11px/1.35 ui-monospace,Menlo,monospace;color:#e8e8e8;background:rgba(10,10,10,.85);" +
      "border:1px solid #444;border-radius:4px;cursor:copy;white-space:pre";
    overlay.addEventListener("click", () => {
      void navigator.clipboard?.writeText(JSON.stringify(history, null, 1)).then(() => {
        if (overlay) overlay.style.borderColor = "#6c6";
        setTimeout(() => overlay && (overlay.style.borderColor = "#444"), 600);
      });
    });
    document.body.appendChild(overlay);
  }
  overlay.textContent = history.slice(0, SHOWN).flatMap(lines).join("\n");
}
