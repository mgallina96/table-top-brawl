// The move previews as lines (web-path-lines): a map node's `paths` (the move, the move after the action, a throw's
// or shot's line, each from its start cell) drawn on an image of their own, over every glyph and the marks' light.
// Each path is a dark outline then a stroke in its colour through the cells' centres; a move's (and the move after
// the action's) steps get a dot each and its last cell a ring; a few chevrons along it point the way it goes (arrows()). Drawn in the order line, then, move: the move on top.
// No clock: the image is drawn again when the node's `paths` change (they follow the cursor), never animated.

import type { Place } from "./ground";

/** A path's kind: the move, the move after the action, a throw's or shot's line. */
export type PathKind = "move" | "then" | "line";
/** A path on the wire: its kind and its cells in the node's cells, the start first (a line: its two ends). */
export interface PathEntry {
  kind: PathKind;
  cells: [number, number][];
}
/** Each kind's colour (the node's `mark_style.paths`, the terminal's marks' colours). */
export type PathColours = Record<PathKind, string>;

export const ORDER: PathKind[] = ["line", "then", "move"]; // drawn first to last
export const OUTLINE = "rgba(0, 0, 0, 0.6)";
// sizes in cells (a cell's smaller side): the outline's and the line's widths, a step's dot, the destination's ring
export const OUTLINE_W = 0.22;
export const LINE_W = 0.1;
export const DOT_R = 0.11;
export const RING_R = 0.28;
export const RING_W = 0.07;
export const ARROW = 0.13; // a chevron's half size
export const ARROW_EVERY = 3; // a chevron every this many steps of a move (cells of a line)
const EDGE = (OUTLINE_W - LINE_W) / 2; // the outline's rim round a dot and a ring

type Pt = [number, number];

/**
 * Where the chevrons go on a path through `points` (device pixels), each [x, y, dx, dy] (the unit direction there).
 * A stepped path (a move): the middle of every ARROW_EVERY-th step, from the second (off the dots), and one on the
 * middle step when it has one or two. A line: one per ARROW_EVERY cells of its length (`unit`: a cell), evenly spread.
 */
export function arrows(points: Pt[], stepped: boolean, unit: number): [number, number, number, number][] {
  const at = (a: Pt, b: Pt, t: number): [number, number, number, number] => {
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    const len = Math.hypot(dx, dy) || 1;
    return [a[0] + dx * t, a[1] + dy * t, dx / len, dy / len];
  };
  const n = points.length - 1;
  if (n < 1) return [];
  if (!stepped) {
    const count = Math.max(1, Math.floor(Math.hypot(points[n][0] - points[0][0], points[n][1] - points[0][1]) / unit / ARROW_EVERY));
    return Array.from({ length: count }, (_, k) => at(points[0], points[n], (k + 0.5) / count));
  }
  const steps = n <= 2 ? [n - 1] : Array.from({ length: n }, (_, i) => i).filter((i) => i % ARROW_EVERY === 1);
  return steps.map((i) => at(points[i], points[i + 1], 0.5));
}

/**
 * Draw `paths` on `canvas` (cleared first) at `at` (where the node's cells are, in device pixels), each in its kind's
 * colour. A path partly or wholly outside the canvas is clipped by it. Returns whether anything was drawn.
 */
export function drawPaths(canvas: HTMLCanvasElement, at: Place, paths: PathEntry[], colours: PathColours | undefined): boolean {
  const g = canvas.getContext("2d")!;
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, canvas.width, canvas.height);
  if (!colours || !at.w || !at.h) return false;
  const unit = Math.min(at.w, at.h);
  const centre = ([c, r]: [number, number]): [number, number] => [at.ox + (c + 0.5) * at.w, at.oy + (r + 0.5) * at.h];
  const ranked = paths.filter((p) => p.cells.length > 1 && ORDER.includes(p.kind)).sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind));
  g.lineCap = "round";
  g.lineJoin = "round";
  for (const p of ranked) {
    const points = (p.kind === "line" ? [p.cells[0], p.cells[p.cells.length - 1]] : p.cells).map(centre);
    const stepped = p.kind !== "line";
    for (const [ink, grow] of [
      [OUTLINE, EDGE],
      [colours[p.kind], 0],
    ] as const) {
      g.strokeStyle = ink;
      g.fillStyle = ink;
      g.lineWidth = (grow ? OUTLINE_W : LINE_W) * unit;
      g.beginPath();
      points.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
      g.stroke();
      for (const [x, y, dx, dy] of arrows(points, stepped, unit)) {
        const a = ARROW * unit;
        g.beginPath();
        g.moveTo(x - dx * a - dy * a, y - dy * a + dx * a);
        g.lineTo(x + dx * a, y + dy * a);
        g.lineTo(x - dx * a + dy * a, y - dy * a - dx * a);
        g.stroke();
      }
      if (!stepped) continue;
      for (const [x, y] of points.slice(1, -1)) {
        g.beginPath();
        g.arc(x, y, (DOT_R + grow) * unit, 0, 2 * Math.PI);
        g.fill();
      }
      const [x, y] = points[points.length - 1];
      g.lineWidth = (RING_W + 2 * grow) * unit;
      g.beginPath();
      g.arc(x, y, RING_R * unit, 0, 2 * Math.PI);
      g.stroke();
    }
  }
  return ranked.length > 0;
}
