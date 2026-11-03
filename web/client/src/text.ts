// Spans into the lines of a pane, borders and titles as Textual draws them (a round border, the title on the top edge).
import type { Line, Pane, Span, Style } from "./protocol";


/** The number of cells a string takes (one per code point: the panes hold single-width characters). */
export function width(text: string): number {
  return Array.from(text).length;
}

/** The spans split into lines at "\n" (an empty line is an empty list). */
export function splitLines(spans: Span[]): Line[] {
  const lines: Line[] = [[]];
  for (const [text, style] of spans) {
    const parts = text.split("\n");
    parts.forEach((part, i) => {
      if (i > 0) lines.push([]);
      if (part) lines[lines.length - 1].push([part, style]);
    });
  }
  return lines;
}

/** `line` cut or padded (with spaces in `fill`) to exactly `cells` cells. */
export function fit(line: Line, cells: number, fill: Style): Line {
  const out: Line = [];
  let left = Math.max(0, cells);
  for (const [text, style] of line) {
    if (left <= 0) break;
    const chars = Array.from(text);
    const kept = chars.length > left ? chars.slice(0, left).join("") : text;
    out.push([kept, style]);
    left -= Math.min(chars.length, left);
  }
  if (left > 0) out.push([" ".repeat(left), fill]);
  return out;
}

/** The border's top edge: `╭─ Title ───╮`, the title cut to fit (Textual's border title). */
function topEdge(w: number, title: string | undefined, style: Style): Line {
  if (w < 2) return [["╭".slice(0, w), style]];
  const room = w - 3; // the corners and the line before the title
  let label = title ? ` ${title} ` : "";
  if (width(label) > room) label = room > 1 ? Array.from(label).slice(0, room - 1).join("") + "…" : "";
  const rest = Math.max(0, w - 2 - (label ? 1 : 0) - width(label));
  return [[(label ? "╭─" : "╭") + label + "─".repeat(rest) + "╮", style]];
}

/** Every line of a pane, `box[3]` of them, each `box[2]` cells: its border, padding, content and scrollbar gutter. */
export function paneLines(pane: Pane, fallbackBg = "#121212"): Line[] {
  const [, , w, h] = pane.box;
  const bg = pane.bg ?? fallbackBg;
  const fill: Style = { fg: bg, bg };
  const content = splitLines(pane.spans);
  if (!pane.border) {
    return Array.from({ length: h }, (_, i) => fit(content[i] ?? [], w, fill));
  }
  const edge: Style = { fg: pane.border, bg };
  const [pt, pr, pb, pl] = pane.pad ?? [0, 0, 0, 0];
  const gutter = pane.gutter ?? 0;
  const inner = Math.max(0, w - 2);
  const cw = Math.max(0, inner - pl - pr - gutter);
  const rows = Math.max(0, h - 2);
  const lines: Line[] = [];
  if (h >= 1) lines.push(topEdge(w, pane.title, edge));
  for (let i = 0; i < rows; i++) {
    const at = i - pt;
    const body = at >= 0 && i < rows - pb ? (content[at] ?? []) : [];
    const middle: Line = [["│", edge]];
    if (pl) middle.push([" ".repeat(pl), fill]);
    middle.push(...fit(body, cw, fill));
    if (pr + gutter) middle.push([" ".repeat(pr + gutter), fill]);
    middle.push(["│", edge]);
    lines.push(fit(middle, w, fill));
  }
  if (h >= 2) lines.push([["╰" + "─".repeat(inner) + "╯", edge]]);
  return lines;
}

/** The CSS of a span's style (`withBackground` false: its colour and font only, the line paints the background). */
export function css(style: Style, withBackground = true): string {
  let out = `color:${style.fg}`;
  if (withBackground) out += `;background:${style.bg}`;
  if (style.b) out += ";font-weight:700";
  if (style.i) out += ";font-style:italic";
  if (style.u || style.s) out += `;text-decoration:${style.u ? "underline" : ""}${style.s ? " line-through" : ""}`;
  return out;
}

/** A line's backgrounds as one CSS gradient with hard stops, in cells (`ch`): one paint, no seam between spans. */
export function lineBackground(line: Line): string {
  const stops: string[] = [];
  let at = 0;
  let last: string | null = null;
  for (const [text, style] of line) {
    const n = width(text);
    if (!n) continue;
    if (style.bg === last) {
      stops[stops.length - 1] = stops[stops.length - 1].replace(/ [\d.]+ch$/, ` ${at + n}ch`);
    } else {
      stops.push(`${style.bg} ${at}ch ${at + n}ch`);
      last = style.bg;
    }
    at += n;
  }
  if (!stops.length) return "";
  if (stops.length === 1) return `background:${last}`;
  return `background:linear-gradient(to right, ${stops.join(", ")})`;
}
