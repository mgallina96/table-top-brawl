// The kit's style subset as CSS, in cell units (design D3): one cell is var(--cell) wide (Fira Code's advance) and
// var(--line) high. A component's rules are its Textual widget's default CSS (DEFAULTS, Textual 8.2 under
// textual-dark), the hosts' (`.pane`, one-cell scrollbars), its own style, and the pseudo-classes in force (focus,
// focus within, a button's variant): rulesOf(). box() turns them into the CSS of the component's element (its
// size, margin, background, the border's cells as padding) and of its content element (its layout, alignment and
// scrolling), with the colours composed as Textual composes them (colour.ts) over the background beneath (the ink).
import { contrast, hex, inkOn, over, parse, textStyle, type Colour, type TextStyle } from "./colour";

export type Rules = Record<string, string>;

// fights.present.style: the hosts' panes and scrollbars (tests/test_web_client.py holds them equal)
export const PANE_STYLE: Rules = { border: "round $secondary", padding: "0 1" };
export const PANE_FOCUS_BORDER = "round $warning";
export const SCROLLBAR_SIZE = 1;

const OPTIONS: Rules = {
  height: "auto",
  "max-height": "100%",
  "overflow-x": "hidden",
  "overflow-y": "auto",
  border: "tall $border-blurred",
  padding: "0 1",
  background: "$surface",
  color: "$foreground",
};

// the default CSS of the widgets the kit's components are (fights.present.layout's table, which held Textual's)
export const DEFAULTS: Record<string, Rules> = {
  screen: { layout: "vertical", "overflow-y": "auto", background: "$background" },
  modal: { layout: "vertical", "overflow-y": "auto", background: "$background 60%" },
  header: { dock: "top", width: "100%", height: "1", background: "$panel", color: "$foreground" },
  footer: { dock: "bottom", height: "1", layout: "horizontal", background: "$footer-background", color: "$footer-foreground" },
  vertical: { width: "1fr", height: "1fr", layout: "vertical" },
  horizontal: { width: "1fr", height: "1fr", layout: "horizontal" },
  scroll: { width: "1fr", height: "1fr", layout: "vertical", "overflow-y": "auto" },
  grid: { width: "1fr", height: "1fr", layout: "grid" },
  static: { height: "auto" },
  fighters: { height: "1fr" },
  button: {
    width: "auto",
    "min-width": "16",
    height: "auto",
    "text-align": "center",
    "content-align": "center middle",
    "border-top": "tall $surface-lighten-1",
    "border-bottom": "tall $surface-darken-1",
    "text-style": "bold",
    color: "$button-foreground",
    background: "$surface",
  },
  options: OPTIONS,
  selection: { ...OPTIONS, "text-wrap": "nowrap" },
  input: { width: "100%", height: "3", padding: "0 2", border: "tall $border-blurred", background: "$surface", color: "$foreground" },
  map: {},
  log: { "overflow-y": "scroll", background: "$surface", color: "$foreground" },
  tree: { background: "$surface", color: "$foreground", "overflow-y": "auto" },
  tabbed: { height: "auto", layout: "vertical" },
  switcher: { height: "auto", layout: "vertical" },
  collapsible: {
    width: "1fr",
    height: "auto",
    layout: "vertical",
    background: "$surface",
    "border-top": "hkey $background",
    padding: "0 0 1 1",
  },
  select: { height: "auto", layout: "vertical", color: "$foreground" },
  checkbox: {
    width: "auto",
    height: "auto",
    border: "tall $border-blurred",
    padding: "0 1",
    background: "$surface",
    "text-wrap": "nowrap",
    "text-overflow": "ellipsis",
  },
  code: { width: "1fr", height: "1fr", border: "tall $border-blurred", padding: "0 1", color: "$foreground", background: "$surface" },
};
// the parts the editor's widgets are composed of
export const PARTS: Record<string, Rules> = {
  ctitle: { width: "auto", height: "auto", padding: "0 1" },
  contents: { width: "100%", height: "auto", layout: "vertical", padding: "1 0 0 3" },
  selcur: { border: "tall $border-blurred", color: "$foreground", background: "$surface", width: "1fr", height: "auto", layout: "horizontal", padding: "0 2" },
  sellabel: { width: "1fr", height: "auto", color: "$foreground 50%" },
  selarrow: { width: "2", height: "1", padding: "0 0 0 1", color: "$foreground 50%" },
  overlay: { ...OPTIONS, "max-height": "12" },
  tabbar: { width: "100%", height: "2" },
};
export const COMPACT_BUTTON: Rules = { "border-top": "none", "border-bottom": "none" };
export const COMPACT_FIELD: Rules = { border: "none", height: "1", padding: "0" };
export const COMPACT_TICK: Rules = { border: "none", padding: "0" };
export const COMPACT_CURRENT: Rules = { border: "none", padding: "0 1 0 0" };
export const TINT = "$foreground 5%"; // a focused widget's background-tint
// a button variant's top and bottom edges and its hovered background (Button.-style-default.-<variant>)
export const BUTTON_VARIANTS: Record<string, [string, string, string]> = {
  primary: ["lighten-3", "darken-3", "darken-2"],
  success: ["lighten-2", "darken-3", "darken-2"],
  warning: ["lighten-2", "darken-3", "darken-2"],
  error: ["lighten-2", "darken-3", "darken-1"],
};

/** A node of the tree as the client holds it (protocol.ts's Node, the fields this module reads). */
export interface Styled {
  k: string;
  id: string;
  style?: Rules;
  cls?: string;
  parts?: Record<string, Rules>;
  fs?: Rules;
  list?: 1;
  scroll?: 1;
  compact?: 1;
  variant?: string;
  invalid?: 1;
  open?: 1;
  c?: Styled[];
}

const KINDS: Record<string, string> = {
  Row: "horizontal",
  Column: "vertical",
  Grid: "grid",
  Static: "static",
  Selector: "static",
  Log: "log",
  Button: "button",
  OptionList: "options",
  SelectionList: "selection",
  Input: "input",
  Select: "select",
  Checkbox: "checkbox",
  Tree: "tree",
  Tabs: "tabbed",
  Switcher: "switcher",
  Collapsible: "collapsible",
  CodeEditor: "code",
  FighterBar: "fighters",
  Header: "header",
  Footer: "footer",
  Map: "map",
};

/** The Textual widget kind of a node (a pane holding one list is that list; `modal`: a dialog's screen). */
export function kindOf(node: Styled, modal = false): string {
  if (node.k === "Root") return modal ? "modal" : "screen";
  if (node.k === "Pane") return node.scroll ? "scroll" : "vertical";
  return KINDS[node.k] ?? "vertical";
}

export function isPane(node: Styled | undefined): boolean {
  return !!node && (node.cls ?? "").split(/\s+/).includes("pane");
}

/** What a node's pseudo-classes read: whether it has the focus, holds it, and the pane it is drawn as. */
export interface State {
  focus: boolean;
  within: boolean;
  pane?: Styled; // the pane a list is drawn as (its border and title are the pane's)
  modal?: boolean;
}

/** A node's rules: its widget's default CSS, the hosts', its own style, the pseudo-classes in force
 * (fights.present.render's effective_rules(): :focus, :focus-within, a button's variant, a field's -invalid). */
export function rulesOf(node: Styled, st: State): Rules {
  const kind = kindOf(node, st.modal);
  const pane = st.pane;
  let rules: Rules = { ...DEFAULTS[kind], "scrollbar-size-vertical": String(SCROLLBAR_SIZE) };
  const own = node.style ?? {};
  if (node.k === "Button") {
    const variant = node.variant ?? "default";
    const v = BUTTON_VARIANTS[variant];
    if (v) {
      rules = {
        ...rules,
        color: "$button-color-foreground",
        background: `$${variant}`,
        "border-top": `tall $${variant}-${v[0]}`,
        "border-bottom": `tall $${variant}-${v[1]}`,
      };
    }
    if (st.focus) rules = { ...rules, "text-style": "$button-focus-text-style", "background-tint": TINT };
    if (node.compact) rules = { ...rules, ...COMPACT_BUTTON };
  }
  if (node.k === "Input" && node.compact) rules = { ...rules, ...COMPACT_FIELD };
  if (node.k === "Checkbox" && node.compact) rules = { ...rules, ...COMPACT_TICK };
  if ((node.k === "Pane" && isPane(node)) || isPane(pane)) rules = { ...rules, ...PANE_STYLE };
  rules = { ...rules, ...own };
  if (["options", "selection", "input"].includes(kind) && st.focus) {
    rules["background-tint"] = TINT;
    if (!isPane(pane) && !("border" in own)) rules.border = "tall $border";
    if (node.k === "Input" && node.compact) rules.border = "none";
  }
  if (node.k === "Input" && node.invalid) {
    if (node.compact) {
      if (!("background-tint" in own)) rules["background-tint"] = "$error 20%";
    } else if (!("border" in own)) {
      rules.border = st.focus ? "tall $error" : "tall $error 60%";
    }
  }
  const asPane = pane ?? (node.k === "Pane" ? node : undefined);
  if (asPane && isPane(asPane) && st.within) rules.border = PANE_FOCUS_BORDER;
  if (asPane?.fs && st.within) rules = { ...rules, ...asPane.fs };
  if (kind === "log" && st.focus) rules["background-tint"] = TINT;
  if (kind === "tree" && st.focus) rules["background-tint"] = TINT;
  if ((kind === "checkbox" || kind === "code") && st.focus) {
    if (kind !== "code") rules["background-tint"] = TINT;
    const compact = node.k === "Checkbox" && node.compact;
    if (!compact && !("border" in own)) rules.border = "tall $border";
  }
  if (kind === "collapsible" && st.within) rules["background-tint"] = TINT;
  if (st.focus && node.fs && node !== asPane) rules = { ...rules, ...node.fs };
  return rules;
}

// ---------------------------------------------------------------------------- sizes

const SCALAR = /^(-?\d+(?:\.\d+)?)(fr|%|w|h|vw|vh)?$/;

export interface Size {
  css: string; // the CSS length ("auto" for auto)
  fr?: number;
  auto?: boolean;
}

/** A size's text (`30`, `1fr`, `50%`, `auto`) on an axis (`w`: cells, `h`: lines). */
export function size(text: string | undefined, axis: "w" | "h"): Size | null {
  if (text === undefined) return null;
  const t = text.trim();
  if (t === "auto") return { css: "auto", auto: true };
  const m = SCALAR.exec(t);
  if (!m) return null;
  const n = parseFloat(m[1]);
  const unit = m[2];
  if (unit === "fr") return { css: "auto", fr: n };
  if (unit === "%") return { css: `${n}%` };
  if (unit === "vw") return { css: `${n}vw` };
  if (unit === "vh") return { css: `${n}vh` };
  return { css: axis === "w" ? cells(n) : lines(n) };
}

export const cells = (n: number) => (n === 0 ? "0" : `calc(${n} * var(--cell))`);
export const lines = (n: number) => (n === 0 ? "0" : `calc(${n} * var(--line))`);

/** A margin's or padding's text (one, two or four numbers) as [top, right, bottom, left]. */
export function spacing(text: string | undefined): [number, number, number, number] {
  if (!text) return [0, 0, 0, 0];
  const n = text.trim().split(/\s+/).map(Number);
  if (n.length === 1) return [n[0], n[0], n[0], n[0]];
  if (n.length === 2) return [n[0], n[1], n[0], n[1]];
  if (n.length === 3) return [n[0], n[1], n[2], n[1]];
  return [n[0], n[1], n[2], n[3]];
}

// ---------------------------------------------------------------------------- borders

export type Edge = { kind: string; colour: Colour } | null;
export interface Edges {
  top: Edge;
  right: Edge;
  bottom: Edge;
  left: Edge;
}
const EDGE_NAMES = ["top", "right", "bottom", "left"] as const;

/** The border of each edge (its kind and colour), from `border` and `border-<edge>` in rule order. */
export function edges(rules: Rules, fg: Colour): Edges {
  const out: Edges = { top: null, right: null, bottom: null, left: null };
  for (const [key, value] of Object.entries(rules)) {
    if (key !== "border" && !EDGE_NAMES.some((e) => key === `border-${e}`)) continue;
    const [kind, ...rest] = value.trim().split(/\s+/);
    const edge: Edge = !kind || kind === "none" || kind === "hidden" ? null : { kind, colour: parse(rest.join(" ")) ?? fg };
    for (const e of key === "border" ? EDGE_NAMES : [key.slice(7) as (typeof EDGE_NAMES)[number]]) out[e] = edge;
  }
  return out;
}

// ---------------------------------------------------------------------------- the box

/** The colours text is drawn in inside an element: the opaque foreground and background. */
export interface Ink {
  fg: Colour;
  bg: Colour;
}

/** Where a node sits: its parent's layout (or the edge it is docked to), its parent's cross alignment, the margin
 * the previous sibling's touches it with (collapsed: only the larger of two counts). */
export interface Parent {
  layout: "vertical" | "horizontal" | "grid" | "dock-top" | "dock-bottom" | "dock-left" | "dock-right";
  cross?: string; // the parent's alignment across its layout (flex-start, center, flex-end)
  collapse?: number; // the previous sibling's margin on the touching side
}

export interface Box {
  outer: string; // the element's CSS: its size and margin, its background, its border's cells and padding
  inner: string; // the content's CSS: layout, alignment, scrolling
  edges: Edges;
  ink: Ink; // what text inside is drawn in
  text: TextStyle; // its text style
  textAlign: string;
  wrap: boolean;
  ellipsis: boolean;
  bg: string; // the element's background, as CSS ("" when it paints none)
  sb: number; // the vertical scrollbar's size in cells
}

const ALIGN: Record<string, string> = {
  left: "flex-start",
  top: "flex-start",
  center: "center",
  middle: "center",
  right: "flex-end",
  bottom: "flex-end",
};

/** The colours of an element over `above`: its background (and tint) composed over the one beneath, its colour. */
export function inkOf(rules: Rules, above: Ink): { ink: Ink; bg: string; translucent: boolean } {
  let bg = above.bg;
  let css = "";
  let translucent = false;
  const b = parse(rules.background);
  if (b) {
    bg = over(above.bg, b);
    css = hex(bg);
    translucent = b.a < 1;
  }
  const tint = parse(rules["background-tint"]);
  if (tint) {
    bg = over(bg, tint);
    css = hex(bg);
  }
  let fg = above.fg;
  const c = parse(rules.color);
  if (c) fg = c.auto ? over(bg, contrast(bg, c.a)) : over(bg, c);
  return { ink: { fg, bg }, bg: css, translucent };
}

/** The CSS of a node with `rules` as a child of `parent`, its colours over `above` (see the module's comment). */
export function box(rules: Rules, parent: Parent, above: Ink, kind = "", grow = false): Box {
  const outer: string[] = [];
  const inner: string[] = [];
  const { ink, bg } = inkOf(rules, above);
  const own = edges(rules, ink.fg);
  outer.push(`color:${inkOn(ink.bg, ink.fg)}`);
  const bgCss = kind === "modal" && bg ? hex(parse(rules.background)!) : bg; // a dialog's backdrop: over what is beneath
  // sizes: the main axis of the parent's layout shares fractions, the cross axis stretches a fraction or no size
  const horizontal = parent.layout === "horizontal" || parent.layout === "dock-left" || parent.layout === "dock-right";
  const grid = parent.layout === "grid";
  for (const axis of ["w", "h"] as const) {
    const name = axis === "w" ? "width" : "height";
    const s = size(rules[name], axis);
    const main = !grid && (axis === "w") === horizontal;
    if (grid) {
      if (s && !s.fr && !s.auto) outer.push(`${name}:${s.css}`);
      else if (s?.auto) outer.push(`${name}:${axis === "w" ? "fit-content" : "auto"}`);
    } else if (main) {
      if (s?.fr !== undefined) outer.push(`flex:${s.fr} 1 0`, `min-${name}:0`);
      else if (s?.auto && grow && axis === "h") outer.push("flex:1 1 auto", `min-${name}:0`); // an fr inside fills
      else if (s?.auto) outer.push("flex:0 0 auto", `${name}:${axis === "w" ? "fit-content" : "auto"}`);
      else if (s) outer.push("flex:0 0 auto", `${name}:${s.css}`);
      else outer.push("flex:1 1 0", `min-${name}:0`);
    } else if (s === null || s.fr !== undefined) {
      outer.push("align-self:stretch");
    } else {
      outer.push(`${name}:${s.auto ? (axis === "w" ? "fit-content" : "auto") : s.css}`);
      if (parent.cross) outer.push(`align-self:${parent.cross}`);
    }
    for (const bound of ["min", "max"]) {
      const m = size(rules[`${bound}-${name}`], axis);
      if (m && !m.fr && !m.auto) outer.push(`${bound}-${name}:${m.css}`);
    }
  }
  const [mt, mr, mb, ml] = spacing(rules.margin);
  const collapse = parent.collapse ?? 0;
  const margin = horizontal
    ? [mt, mr, mb, Math.max(ml, collapse) - collapse]
    : [Math.max(mt, collapse) - collapse, mr, mb, ml];
  if (margin.some((n) => n)) outer.push(`margin:${lines(margin[0])} ${cells(margin[1])} ${lines(margin[2])} ${cells(margin[3])}`);
  const [pt, pr, pb, pl] = spacing(rules.padding);
  const pad = [pt + (own.top ? 1 : 0), pr + (own.right ? 1 : 0), pb + (own.bottom ? 1 : 0), pl + (own.left ? 1 : 0)];
  if (pad.some((n) => n)) outer.push(`padding:${lines(pad[0])} ${cells(pad[1])} ${lines(pad[2])} ${cells(pad[3])}`);
  if (rules.display === "none") outer.push("display:none");
  // the content: its layout, alignment and scrolling
  const layout = rules.layout ?? "vertical";
  const [ah, av] = (rules.align ?? "left top").split(/\s+/);
  if (layout === "grid") {
    const n = Math.max(1, parseInt(rules["grid-size"] ?? "1", 10));
    const cols = (rules["grid-columns"] ?? "1fr").trim().split(/\s+/);
    const tracks = Array.from({ length: n }, (_, i) => track(cols[i % cols.length]));
    inner.push("display:grid", `grid-template-columns:${tracks.join(" ")}`, "grid-auto-rows:auto");
    const [gv, gh] = spacing(rules["grid-gutter"]);
    if (gv || gh) inner.push(`row-gap:${lines(gv)}`, `column-gap:${cells(gh)}`);
  } else {
    inner.push("display:flex", `flex-direction:${layout === "horizontal" ? "row" : "column"}`);
    const mainAlign = ALIGN[layout === "horizontal" ? ah : (av ?? "top")] ?? "flex-start";
    const crossAlign = ALIGN[layout === "horizontal" ? (av ?? "top") : ah] ?? "flex-start";
    if (mainAlign !== "flex-start") inner.push(`justify-content:${mainAlign}`);
    if (crossAlign !== "flex-start") inner.push(`align-items:${crossAlign}`);
  }
  const oy = rules["overflow-y"] ?? "hidden";
  inner.push(`overflow-x:hidden`, `overflow-y:${oy === "scroll" ? "scroll" : oy === "auto" ? "auto" : "hidden"}`);
  const sb = parseInt(rules["scrollbar-size-vertical"] ?? "1", 10);
  if (rules["scrollbar-gutter"] === "stable") inner.push("scrollbar-gutter:stable");
  const [ch, cv] = (rules["content-align"] ?? "left top").split(/\s+/);
  const textAlign = rules["text-align"] ?? (ch === "center" || ch === "right" ? ch : "left");
  if (cv === "middle" || cv === "bottom") inner.push(`--valign:${ALIGN[cv]}`);
  const text = textStyle(rules["text-style"]) ?? {};
  return {
    outer: outer.join(";"),
    inner: inner.join(";") + `;--sb:${sb}`,
    edges: own,
    ink,
    text,
    textAlign,
    wrap: (rules["text-wrap"] ?? "wrap") !== "nowrap",
    ellipsis: rules["text-overflow"] === "ellipsis",
    bg: bgCss,
    sb,
  };
}

function track(t: string): string {
  const s = size(t, "w");
  if (!s) return "1fr";
  if (s.fr !== undefined) return `minmax(0,${s.fr}fr)`;
  if (s.auto) return "auto";
  return s.css;
}

/** Where a node's children sit (their Parent), from the content's rules: the layout and the cross alignment. */
export function childParent(rules: Rules): Parent {
  const layout = (rules.layout ?? "vertical") as "vertical" | "horizontal" | "grid";
  const [ah, av] = (rules.align ?? "left top").split(/\s+/);
  const cross = ALIGN[layout === "horizontal" ? (av ?? "top") : ah] ?? "flex-start";
  return { layout, cross };
}

/** The margins between siblings, collapsed as Textual's layouts collapse them: each child's touching margin is the
 * larger of its own and the one before it, so the child takes only what is over the previous sibling's. */
export function collapses(children: Rules[], layout: string): number[] {
  const out: number[] = [];
  let before = 0;
  for (const r of children) {
    out.push(before);
    const [, mr, mb] = spacing(r.margin);
    before = layout === "horizontal" ? mr : mb;
  }
  return out;
}

/** Whether a node with an `auto` height holds something that shares the height (`fr`), so that, as in Textual, it
 * fills what its parent leaves it rather than its content's height: its own height `fr`, or `auto` and one of its
 * children grows. */
export function grows(node: Styled, kids: (n: Styled) => Styled[], depth = 0): boolean {
  if (depth > 8) return false;
  const kind = node.k === "Pane" && node.list ? "options" : kindOf(node);
  const h = size({ ...DEFAULTS[kind], ...(node.style ?? {}) }.height, "h");
  if ((h === null || h.fr !== undefined) && depth > 0) return true;
  if (depth > 0 && !h?.auto) return false;
  return kids(node).some((c) => grows(c, kids, depth + 1));
}
