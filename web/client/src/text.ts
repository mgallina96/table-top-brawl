// A region's lines as HTML: a span's CSS, a line's backgrounds as one gradient, a line cut into cells.
import type { Line, Style } from "./protocol";

/** The number of cells a string takes (one per code point: the server sends single-width characters). */
export function width(text: string): number {
  return Array.from(text).length;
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

/** A line cut into its cells: each character with its style and its column (for a region painted glyph by glyph). */
export function cells(line: Line): { ch: string; style: Style; x: number }[] {
  const out: { ch: string; style: Style; x: number }[] = [];
  let x = 0;
  for (const [text, style] of line) {
    for (const ch of Array.from(text)) {
      out.push({ ch, style, x });
      x++;
    }
  }
  return out;
}
