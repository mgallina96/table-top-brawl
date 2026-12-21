// The fighters in the 3D view (web-map-3d): each a card standing at their feet, facing the camera and leaning back
// LEAN degrees, in their side's colour, with a ring at their feet and a name tag above; a lying fighter or a body
// lies flat, turned to the side they fell to. A fighter with an icon is the icon's mosaic (icons.ts, the flat map's
// figure) over their footprint; every other fighter is one built-in person shape (PERSON), PERSON_CELLS tall, the
// same for everyone. Built from the node's fields the flat map already has: `living`, `lying` and `figures`.
import { drawMarks, mosaicOf, type FigureEntry, type IconShape } from "../icons";
import type { MakeCanvas } from "../ground";
import type { LivingEntry, LyingEntry } from "../lying";
import type { Cell } from "../protocol";

export const LEAN = 20; // degrees a standing card leans back from upright (upright it looks squashed from up here)
export const PERSON_CELLS = 1.45; // a person's card: this many cells tall and wide
export const PERSON_SIZE = 3; // the person shape's mosaic is drawn over this many cells a side (two: too coarse)
export const BODY_COLOUR = "#9e9e9e"; // a body whose cell names no colour
export const RIM_PX = 4; // the mosaic's rim, in the card canvas's pixels

/** The person shape: every fighter with no icon, in their side's colour. */
export const PERSON: IconShape[] = [
  ["body", "path", { d: "M38 58 L34 97 L46 97 L50 68 L54 97 L66 97 L62 58 Z" }],
  ["body", "path", { d: "M30 29 Q30 25 36 25 L64 25 Q70 25 70 29 L63 60 L37 60 Z" }],
  ["body", "path", { d: "M31 25 L21 43 L24 60 L31 59 L29 45 L38 34 Z M69 25 L79 43 L76 60 L69 59 L71 45 L62 34 Z" }],
  ["body", "circle", { cx: 50, cy: 11, r: 10 }],
  ["cut", "path", { d: "M39 22 L61 22 L61 24 L39 24 Z" }],
  ["shade", "path", { d: "M37 55 L63 55 L63 61 L37 61 Z" }],
  ["shade", "path", { d: "M50 25 L70 25 L63 60 L50 60 Z M50 62 L64 62 L66 97 L54 97 Z" }],
];

/** A fighter as the scene draws them. */
export interface Card {
  key: string;
  cell: [number, number]; // the cell a click on the card sends: their footprint's top-left (their label's)
  size: number; // their footprint's cells a side
  w: number; // the card's width and height, in cells
  h: number;
  colour: string;
  label: string;
  icon: string | null;
  lying: boolean;
  side: number; // the side a lying card falls to: 1 to the right, -1 to the left
  tag: boolean; // a name tag over them (a body has none)
}

/** The cards of a node's fighters: the living (standing, or lying when `lying` has them), then the bodies (in
 * `lying`, not living). A fighter in `figures` is their icon over their footprint; the others the person shape.
 * `cells` (the node's cells) give a body its label and colour. */
export function cardsOf(living: LivingEntry[], lying: LyingEntry[], figures: FigureEntry[], cells: Cell[][]): Card[] {
  const figs = new Map(figures.map((f) => [f[3], f]));
  const down = new Map(lying.map((e) => [e[2], e]));
  const out: Card[] = [];
  const card = (key: string, col: number, row: number, colour: string, label: string, alive: boolean): Card => {
    const fig = figs.get(key);
    const size = fig ? fig[2] : 1;
    const span = fig ? size : PERSON_CELLS;
    const fell = down.get(key);
    return {
      key,
      cell: fig ? [fig[0], fig[1]] : [col, row],
      size,
      w: span,
      h: span,
      colour,
      label,
      icon: fig ? fig[4] : null,
      lying: !!fell,
      side: fell ? fell[3] || 1 : 1,
      tag: alive,
    };
  };
  const alive = new Set<string>();
  for (const [col, row, key, , , colour, label] of living) {
    if (key === undefined) continue;
    alive.add(key);
    out.push(card(key, col, row, colour || figs.get(key)?.[5] || BODY_COLOUR, label ?? cells[row]?.[col]?.[0]?.trim() ?? "", true));
  }
  for (const [col, row, key] of lying) {
    if (alive.has(key)) continue;
    const at = cells[row]?.[col];
    out.push(card(key, col, row, figs.get(key)?.[5] || at?.[1] || BODY_COLOUR, at?.[0]?.trim() ?? "", false));
  }
  return out;
}

/** A card's picture: the icon's mosaic (`icons`' shapes) or the person shape, rimmed in black, in its colour. */
export function cardCanvas(c: Card, icons: Record<string, IconShape[]>, make: MakeCanvas): HTMLCanvasElement {
  const shapes = (c.icon && icons[c.icon]) || PERSON;
  const size = c.icon && icons[c.icon] ? c.size : PERSON_SIZE;
  const [cw, lh] = c.icon ? [12, 24] : [8, 16]; // a character of the mosaic, in the canvas's pixels
  const m = mosaicOf(shapes, size, 0, make);
  const canvas = make(m.cols * cw, m.lines * lh);
  const g = canvas.getContext("2d")!;
  drawMarks(g, m.marks, 0, 0, cw, lh, null, c.icon ? RIM_PX + 1 : RIM_PX);
  drawMarks(g, m.marks, 0, 0, cw, lh, c.colour, 0);
  return canvas;
}

/** A name tag: the label on a dark rounded box edged in the side's colour. */
export function tagCanvas(label: string, colour: string, make: MakeCanvas): HTMLCanvasElement {
  const canvas = make(96, 56);
  const g = canvas.getContext("2d")!;
  g.fillStyle = "#0b0d0fd9";
  g.beginPath();
  g.roundRect?.(2, 2, 92, 52, 10);
  if (!g.roundRect) g.rect(2, 2, 92, 52);
  g.fill();
  g.strokeStyle = colour;
  g.fillStyle = colour;
  g.lineWidth = 3;
  g.stroke();
  g.font = "700 36px 'Fira Code', monospace";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText(label, 48, 30);
  return canvas;
}

/** Whether a card's picture has ink at (`u`, `v`) (0..1 across, 0..1 up; a click there is the card's). */
export function inkAt(canvas: HTMLCanvasElement, u: number, v: number): boolean {
  if (u < 0 || u > 1 || v < 0 || v > 1) return false;
  const x = Math.min(canvas.width - 1, Math.floor(u * canvas.width));
  const y = Math.min(canvas.height - 1, Math.floor((1 - v) * canvas.height));
  const g = canvas.getContext("2d");
  if (!g) return false;
  return g.getImageData(x, y, 1, 1).data[3] > 16;
}

/** A callout as the 3D view draws it (map-3d-motion): a run of TOP cells in a row of the node's cells. */
export interface Callout {
  col: number; // its first cell
  row: number;
  cells: number; // how many cells it spans
  text: string;
  fg: string;
  bg: string;
}

/** The callouts in a grid's rows: each run of cells flagged `top` (grid.ts's TOP) in a row, its glyphs trimmed. */
export function calloutsOf(rows: (Cell | null | undefined)[][], top: number): Callout[] {
  const out: Callout[] = [];
  rows.forEach((row, r) => {
    let run: Cell[] = [];
    let first = 0;
    const flush = () => {
      const text = run.map((c) => c[0]).join("").trim();
      if (text) {
        const ink = run.find((c) => c[0].trim()) ?? run[0];
        out.push({ col: first, row: r, cells: run.length, text, fg: ink[1], bg: ink[2] });
      }
      run = [];
    };
    for (let c = 0; c <= row.length; c++) {
      const cell = row[c];
      if (cell && cell[3] & top) {
        if (!run.length) first = c;
        run.push(cell);
      } else if (run.length) flush();
    }
  });
  return out;
}

/** A callout's tag: its text in its colours on a box edged in its ink. */
export function calloutCanvas(c: Callout, make: MakeCanvas): HTMLCanvasElement {
  const w = Math.max(64, 28 * c.text.length + 24);
  const canvas = make(w, 56);
  const g = canvas.getContext("2d")!;
  g.fillStyle = c.bg || "#0b0d0f";
  g.fillRect(0, 0, w, 56);
  g.strokeStyle = c.fg;
  g.lineWidth = 3;
  g.strokeRect(1.5, 1.5, w - 3, 53);
  g.fillStyle = c.fg;
  g.font = "700 36px 'Fira Code', monospace";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText(c.text, w / 2, 30);
  return canvas;
}
