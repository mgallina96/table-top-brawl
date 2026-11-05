// The move previews as lines (web-path-lines): a map node's `paths` (the move, the move after the action, a throw's
// or shot's line, each from its start cell) drawn on an image of their own, over every glyph and the marks' light.
// Each path is a dark outline then a stroke in its colour through the cells' centres; a move's (and the move after
// the action's) steps get a dot each and its last cell a ring. Drawn in the order line, then, move: the move on top.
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
const EDGE = (OUTLINE_W - LINE_W) / 2; // the outline's rim round a dot and a ring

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
