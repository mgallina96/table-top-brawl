// Rich text in the DOM: a span's CSS from its own style and the ink it is drawn in (the element's colours and text
// style), composed as Textual composes them: an unset colour is the element's, `dim` blends the foreground 66% of
// the way from the background beneath, `reverse` (the span's or the element's) swaps the two.
import { dim, hex, inkOn, over, parse, type TextStyle } from "./colour";
import type { Line, SpanStyle } from "./protocol";
import type { Ink } from "./style";

/** The CSS of a span with style `st` drawn in `ink` with the element's text style `look`. */
export function spanCss(st: SpanStyle, ink: Ink, look: TextStyle = {}): string {
  let bg = st.bg ? (parse(st.bg) ?? ink.bg) : ink.bg;
  let fg = st.fg ? (parse(st.fg) ?? ink.fg) : ink.fg;
  if (st.bg) bg = over(ink.bg, bg);
  if (st.d || look.dim) fg = dim(bg, fg);
  const reverse = !!st.r !== !!look.reverse;
  if (reverse) [fg, bg] = [bg, fg];
  const out: string[] = [];
  if (fg !== ink.fg || reverse || st.bg) out.push(`color:${inkOn(bg, fg)}`);
  if (st.bg || reverse) out.push(`background-color:${hex(bg)}`);
  if (st.b || look.bold) out.push("font-weight:700");
  if (st.i || look.italic) out.push("font-style:italic");
  const deco = [st.u || look.underline ? "underline" : "", st.s || look.strike ? "line-through" : ""].filter(Boolean);
  if (deco.length) out.push(`text-decoration:${deco.join(" ")}`);
  return out.join(";");
}

/** A text's lines as plain strings. */
export function plain(lines: Line[]): string[] {
  return lines.map((line) => line.map(([t]) => t).join(""));
}

/** The number of cells a string takes (one per code point: the server sends single-width characters). */
export function width(text: string): number {
  return Array.from(text).length;
}

/** What Textual's SuggestFromList(case_sensitive=False) suggests for `value`: the first match, else "". */
export function suggested(value: string, suggestions: string[]): string {
  if (!value) return "";
  const low = value.toLocaleLowerCase();
  return suggestions.find((s) => s.toLocaleLowerCase().startsWith(low)) ?? "";
}

/** A tree's shown lines (Tree._render_line): each node with its guides (their text, and whether they are drawn in
 * the selected style: once a node above was the cursor's) and its depth. */
export interface TreeLine {
  id: string;
  label: Line[];
  guides: [string, boolean][];
  icon: string; // "▼ " open, "▶ " closed, "" a leaf
}

type TreeNodeData = [string, Line[], TreeNodeData[], 0 | 1, 0 | 1];

export function treeLines(nodes: TreeNodeData[], cursor: string | null): TreeLine[] {
  const out: TreeLine[] = [];
  const visit = (list: TreeNodeData[], path: [TreeNodeData, boolean][]) => {
    list.forEach((n, i) => {
      const last = i === list.length - 1;
      const full: [TreeNodeData, boolean][] = [...path, [n, last]];
      let selected = full[0][0][0] === cursor;
      let style = false;
      const guides: [string, boolean][] = [];
      for (const [node, nodeLast] of full.slice(1)) {
        style = style || selected;
        if (node !== n) guides.push([nodeLast ? "    " : "│   ", style]);
        selected = selected || node[0] === cursor;
      }
      if (full.length > 1) guides.push([last ? "└── " : "├── ", style]);
      out.push({ id: n[0], label: n[1], guides, icon: n[4] ? (n[3] ? "▼ " : "▶ ") : "" });
      if (n[3] && n[4]) visit(n[2], full);
    });
  };
  visit(nodes, []);
  return out;
}
