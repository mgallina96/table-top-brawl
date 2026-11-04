// A border as Textual's kinds draw it, in CSS: each takes one cell on each side it is on (its element's padding
// holds that cell), its line drawn where the box characters draw it. A line kind (`round`, `solid`, `heavy`,
// `double`, ...) is a line through the middle of the edge's cells, `round` with rounded corners; a block kind is the
// part of the cell its block character fills: `tall` an eighth at the top and the bottom and a quarter-cell bar on
// each side (the widget's background stopping three quarters into the side cells), `thick` whole cells at the sides
// and half lines at the top and bottom, `outer` half cells, `hkey` an eighth at the top and the bottom, `vkey` an
// eighth at each side; `blank` takes its cells and draws nothing.
import { hex, inkOn, over, type Colour } from "./colour";
import type { Edge, Edges } from "./style";

const LINE_KINDS: Record<string, [string, number]> = {
  round: ["solid", 1],
  solid: ["solid", 1],
  ascii: ["solid", 1],
  panel: ["solid", 1],
  wide: ["solid", 1],
  dashed: ["dashed", 1],
  heavy: ["solid", 2],
  double: ["double", 3],
};
const THIN = "calc(var(--line) / 16)"; // a box drawing line's weight in Fira Code

/** The pieces of a border (each an absolutely placed element's CSS), and whether the element paints its own
 * background (a `tall` side leaves the outer three quarters of its cells to the parent's). */
export interface Drawn {
  pieces: string[];
  paintsBackground: boolean;
  background: string; // the background piece's CSS when the element doesn't paint its own
}

const half = (unit: string) => `calc(var(${unit}) / 2)`;

function colourOf(e: Edge, bg: Colour): string {
  return e ? inkOn(bg, over(bg, e.colour)) : "transparent";
}

/** The pieces drawing `edges` on a box whose opaque background is `bg` (its CSS: `bgCss`). */
export function drawBorder(edges: Edges, bg: Colour, bgCss: string): Drawn {
  const pieces: string[] = [];
  const sides = [edges.top, edges.right, edges.bottom, edges.left];
  const lineKind = sides.find((e) => e && e.kind in LINE_KINDS);
  if (lineKind) {
    // one box with the line kinds' edges, inset half a cell on each edge that has one
    const [style, weight] = LINE_KINDS[lineKind.kind];
    const w = weight === 1 ? THIN : `calc(${THIN} * ${weight})`;
    const css: string[] = [];
    const at = (e: Edge, unit: string) => (e && e.kind in LINE_KINDS ? `calc(var(${unit}) / 2 - ${w} / 2)` : "0");
    css.push(`top:${at(edges.top, "--line")}`, `bottom:${at(edges.bottom, "--line")}`);
    css.push(`left:${at(edges.left, "--cell")}`, `right:${at(edges.right, "--cell")}`);
    for (const [name, e] of [["top", edges.top], ["right", edges.right], ["bottom", edges.bottom], ["left", edges.left]] as const) {
      if (e && e.kind in LINE_KINDS) css.push(`border-${name}:${w} ${style} ${colourOf(e, bg)}`);
    }
    if (lineKind.kind === "round" && sides.every((e) => e?.kind === "round")) css.push("border-radius:calc(var(--cell) * 0.6)");
    pieces.push(css.join(";"));
  }
  let paintsBackground = true;
  let background = "";
  const tallSides = edges.left?.kind === "tall" || edges.right?.kind === "tall";
  if (tallSides) {
    paintsBackground = false;
    const l = edges.left?.kind === "tall" ? "calc(var(--cell) * 0.75)" : "0";
    const r = edges.right?.kind === "tall" ? "calc(var(--cell) * 0.75)" : "0";
    background = `top:0;bottom:0;left:${l};right:${r};background-color:${bgCss}`;
  }
  const bar = (css: string, e: Edge) => pieces.push(`${css};background-color:${colourOf(e, bg)}`);
  const inset = (e: Edge, kind: string) => (e?.kind === kind ? "calc(var(--cell) * 0.75)" : "0");
  for (const [name, e] of [["top", edges.top], ["bottom", edges.bottom]] as const) {
    if (!e) continue;
    const across = `left:${inset(edges.left, "tall")};right:${inset(edges.right, "tall")}`;
    if (e.kind === "tall" || e.kind === "hkey") bar(`${name}:0;${across};height:calc(var(--line) / 8)`, e);
    else if (e.kind === "thick" || e.kind === "outer" || e.kind === "inner") bar(`${name}:0;left:0;right:0;height:${half("--line")}`, e);
  }
  for (const [name, e] of [["left", edges.left], ["right", edges.right]] as const) {
    if (!e) continue;
    if (e.kind === "tall") bar(`${name}:calc(var(--cell) * 0.75);top:0;bottom:0;width:calc(var(--cell) / 4)`, e);
    else if (e.kind === "thick") bar(`${name}:0;top:0;bottom:0;width:var(--cell)`, e);
    else if (e.kind === "outer" || e.kind === "inner") bar(`${name}:0;top:0;bottom:0;width:${half("--cell")}`, e);
    else if (e.kind === "vkey") bar(`${name}:0;top:0;bottom:0;width:calc(var(--cell) / 8)`, e);
  }
  return { pieces, paintsBackground, background };
}

/** The title's CSS in the top edge (one cell in from the corner, after a line character) and the subtitle's in the
 * bottom edge (as far from the right): the border's colour on the box's background. */
export function titleCss(edges: Edges, bg: Colour, bgCss: string, where: "top" | "bottom"): string {
  const e = where === "top" ? edges.top : edges.bottom;
  const start = (where === "top" ? edges.left : edges.right) ? 2 : 1;
  const corners = (edges.left ? 1 : 0) + (edges.right ? 1 : 0);
  const side = where === "top" ? "left" : "right";
  return [
    `${where}:0`,
    `${side}:calc(${start} * var(--cell))`,
    `max-width:calc(100% - ${start + corners + 1} * var(--cell))`,
    `color:${colourOf(e, bg)}`,
    `background-color:${bgCss || hex(bg)}`,
  ].join(";");
}
