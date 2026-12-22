// A zoom step on the flat map: the map drawn at its new zoom grows or shrinks from where its cells were, over the look
// it had, which goes the same way (the new window alone would leave the edges bare). Map.svelte's; no DOM in the sums.

export const ZOOM_MS = 160;
const EASE = "cubic-bezier(0.2, 0, 0.2, 1)";

/** Where a map's cells are drawn: its zoom, its window's first cell, the characters and lines before it (at that zoom:
 * the canvas starts there), a cell's width in characters. */
export interface Layout {
  zoom: number;
  win: [number, number];
  offset: [number, number];
  cw: number;
}

/** A scale from the canvas's corner, then a move (px). */
export interface Place {
  k: number;
  x: number;
  y: number;
}

const REST: Place = { k: 1, x: 0, y: 0 };

/** Where the canvas starts, px (`cell`: a character's box at 100%). */
export function corner(l: Layout, cell: [number, number]): [number, number] {
  return [l.offset[0] * cell[0] * l.zoom, l.offset[1] * cell[1] * l.zoom];
}

/** The place that puts the map drawn at `to` over the same cells drawn at `from`, themselves placed at `now` then (a
 * step under way). */
export function placeOver(from: Layout, to: Layout, cell: [number, number], now: Place = REST): Place {
  const [a, b] = [corner(from, cell), corner(to, cell)];
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
  const x = (to.win[0] - from.win[0]) * to.cw * cell[0] * from.zoom;
  const y = (to.win[1] - from.win[1]) * cell[1] * from.zoom;
  const was = through(now, { k: from.zoom / to.zoom, x, y }); // from the old canvas's corner
  return { k: was.k, x: was.x - dx, y: was.y - dy };
}

/** `inner` seen through `outer` (a step begun before the last one ended). */
export function through(outer: Place, inner: Place): Place {
  return { k: outer.k * inner.k, x: outer.x + outer.k * inner.x, y: outer.y + outer.k * inner.y };
}

/** The place that undoes `p`. */
export function undo(p: Place): Place {
  return { k: 1 / p.k, x: -p.x / p.k || 0, y: -p.y / p.k || 0 };
}

const css = (p: Place) => ({ transform: `translate(${p.x}px, ${p.y}px) scale(${p.k})` });

/** The zoom steps of one map: `look`, a picture of the map as the page showed it, under its canvases. */
export class ZoomGlide {
  private look: HTMLCanvasElement | null = null;
  private running: Animation[] = [];

  /** How the canvas `el` is placed at this moment of the step under way. */
  now(el: HTMLElement): Place {
    if (!this.running.length) return REST;
    const m = new DOMMatrix(getComputedStyle(el).transform);
    return { k: m.a, x: m.e, y: m.f };
  }

  /** `canvases` from `start` to rest over `look` (the box's size), which goes along; `corner`: the canvases' in it. */
  start(canvases: HTMLElement[], look: HTMLCanvasElement, start: Place, corner: [number, number]): void {
    this.end();
    this.look = look;
    const timing: KeyframeAnimationOptions = { duration: ZOOM_MS, easing: EASE, fill: "both" };
    look.style.transformOrigin = `${corner[0]}px ${corner[1]}px`;
    this.running = [look.animate([css(REST), css(undo(start))], timing)];
    for (const el of canvases) {
      el.style.transformOrigin = "0 0";
      this.running.push(el.animate([css(start), css(REST)], timing));
    }
    const mine = this.running;
    this.running[0].onfinish = () => {
      if (this.running === mine) this.end();
    };
  }

  /** At rest now. */
  end(): void {
    for (const a of this.running) a.cancel();
    this.running = [];
    this.look?.remove();
    this.look = null;
  }
}
