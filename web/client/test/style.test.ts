// The style subset as CSS (style.ts, design D3): one case per key of the kit's STYLE_KEYS, the colours composed as
// Textual composes them (colour.ts), a dim span over a panel (text.ts), the patch applied to the store's tree.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { dim, hex, inkHex, inkOn, over, parse, perceivable, setContrast } from "../src/colour";
import { box, childParent, collapses, edges, PANE_FOCUS_BORDER, PANE_STYLE, rulesOf, SCROLLBAR_SIZE, size } from "../src/style";
import { spanCss, suggested, treeLines } from "../src/text";

const INK = { fg: parse("$foreground")!, bg: parse("$background")! };
const COLUMN = { layout: "vertical" as const };
const ROW = { layout: "horizontal" as const };
const css = (rules: Record<string, string>, parent = COLUMN) => box(rules, parent, INK);

describe("Cells, fractions and docks (the web-client scenario)", () => {
  it("gives 30 cells, a flex share of 1 in the row's direction, an automatic height, a dock one line high", () => {
    expect(css({ width: "30" }, ROW).outer).toContain("width:calc(30 * var(--cell))");
    expect(css({ width: "1fr" }, ROW).outer).toContain("flex:1 1 0");
    expect(css({ height: "auto" }).outer).toContain("height:auto");
    const docked = box({ dock: "bottom", height: "1" }, { layout: "dock-bottom" }, INK);
    expect(docked.outer).toContain("height:calc(1 * var(--line))");
  });
});

describe("every key of the subset", () => {
  it("width and height: cells, %, auto, fr across", () => {
    expect(css({ height: "5" }).outer).toContain("height:calc(5 * var(--line))");
    expect(css({ width: "50%" }, ROW).outer).toContain("width:50%");
    expect(css({ width: "auto" }, ROW).outer).toContain("width:fit-content");
    expect(css({ width: "1fr" }).outer).toContain("align-self:stretch"); // a fraction across fills
  });
  it("min-width, max-width, min-height, max-height", () => {
    const b = css({ "min-width": "14", "max-width": "90%", "min-height": "3", "max-height": "12" });
    expect(b.outer).toContain("min-width:calc(14 * var(--cell))");
    expect(b.outer).toContain("max-width:90%");
    expect(b.outer).toContain("min-height:calc(3 * var(--line))");
    expect(b.outer).toContain("max-height:calc(12 * var(--line))");
  });
  it("margin, the touching vertical margins collapsed to the larger", () => {
    expect(css({ margin: "1 2" }).outer).toContain("margin:calc(1 * var(--line)) calc(2 * var(--cell))");
    expect(collapses([{ margin: "0 0 2 0" }, { margin: "1 0 0 0" }], "vertical")).toEqual([0, 2]);
    expect(box({ margin: "1 0 0 0" }, { layout: "vertical", collapse: 2 }, INK).outer).not.toContain("margin");
    expect(box({ margin: "3 0 0 0" }, { layout: "vertical", collapse: 2 }, INK).outer).toContain(
      "margin:calc(1 * var(--line)) 0 0 0",
    );
  });
  it("padding, with a border's cell on each side it has", () => {
    expect(css({ padding: "0 1" }).outer).toContain("padding:0 calc(1 * var(--cell)) 0 calc(1 * var(--cell))");
    expect(css({ padding: "0 1", border: "round $primary" }).outer).toContain(
      "padding:calc(1 * var(--line)) calc(2 * var(--cell)) calc(1 * var(--line)) calc(2 * var(--cell))",
    );
  });
  it("layout, align", () => {
    expect(css({ layout: "horizontal" }).inner).toContain("flex-direction:row");
    expect(css({ layout: "vertical", align: "center middle" }).inner).toContain("justify-content:center");
    expect(css({ layout: "vertical", align: "center middle" }).inner).toContain("align-items:center");
    expect(childParent({ align: "right top" }).cross).toBe("flex-end");
  });
  it("layout grid, grid-size, grid-columns, grid-gutter", () => {
    const b = css({ layout: "grid", "grid-size": "3", "grid-columns": "12 1fr 3", "grid-gutter": "0 1" });
    expect(b.inner).toContain("display:grid");
    expect(b.inner).toContain("grid-template-columns:calc(12 * var(--cell)) minmax(0,1fr) calc(3 * var(--cell))");
    expect(b.inner).toContain("column-gap:calc(1 * var(--cell))");
  });
  it("dock: the edge kept by the container", () => {
    expect(rulesOf({ k: "Footer", id: "f" }, { focus: false, within: false }).dock).toBe("bottom");
  });
  it("content-align and text-align", () => {
    expect(css({ "content-align": "center middle" }).textAlign).toBe("center");
    expect(css({ "content-align": "center middle" }).inner).toContain("--valign:center");
    expect(css({ "text-align": "right" }).textAlign).toBe("right");
  });
  it("display none", () => {
    expect(css({ display: "none" }).outer).toContain("display:none");
  });
  it("color, background and background-tint from the theme, composed", () => {
    const b = css({ background: "$panel", color: "$foreground 50%", "background-tint": "$foreground 5%" });
    const panel = parse("$panel")!;
    const tinted = over(panel, parse("$foreground 5%")!);
    expect(b.bg).toBe(hex(tinted));
    expect(hex(b.ink.fg)).toBe(hex(over(tinted, parse("$foreground 50%")!)));
    const auto = css({ background: "$warning", color: "auto 87%" });
    expect(auto.ink.fg.r).toBeLessThan(64); // dark text on the light warning colour (Textual's contrast)
  });
  it("text-style", () => {
    expect(css({ "text-style": "bold reverse" }).text).toEqual({ bold: true, reverse: true });
    expect(css({ "text-style": "$button-focus-text-style" }).text).toEqual({ bold: true, reverse: true });
  });
  it("border and border-top by Textual's kinds, a colour each", () => {
    const e = edges({ border: "round $primary", "border-top": "tall $surface" }, INK.fg);
    expect(e.left?.kind).toBe("round");
    expect(e.top?.kind).toBe("tall");
    expect(hex(e.top!.colour)).toBe(hex(parse("$surface")!));
    expect(edges({ border: "none" }, INK.fg).top).toBeNull();
  });
  it("text-wrap and text-overflow", () => {
    expect(css({ "text-wrap": "nowrap" }).wrap).toBe(false);
    expect(css({ "text-overflow": "ellipsis" }).ellipsis).toBe(true);
  });
  it("scrollbar-size-vertical and scrollbar-gutter", () => {
    expect(css({ "scrollbar-size-vertical": "2" }).sb).toBe(2);
    expect(css({ "scrollbar-gutter": "stable" }).inner).toContain("scrollbar-gutter:stable");
  });
  it("sizes parsed as Textual's scalars", () => {
    expect(size("2fr", "w")).toEqual({ css: "auto", fr: 2 });
    expect(size("auto", "h")).toEqual({ css: "auto", auto: true });
  });
});

describe("the pseudo-classes and the hosts' rules", () => {
  it("a pane's border and its focus border (fights.present.style)", () => {
    expect(PANE_STYLE).toEqual({ border: "round $secondary", padding: "0 1" });
    expect(PANE_FOCUS_BORDER).toBe("round $warning");
    expect(SCROLLBAR_SIZE).toBe(1);
    const pane = { k: "Pane", id: "p", cls: "pane" };
    expect(rulesOf(pane, { focus: false, within: false }).border).toBe("round $secondary");
    expect(rulesOf(pane, { focus: false, within: true }).border).toBe(PANE_FOCUS_BORDER);
  });
  it("a focus style while focused, a button's variant", () => {
    const n = { k: "Static", id: "s", fs: { background: "$primary 40%" } };
    expect(rulesOf(n, { focus: true, within: true }).background).toBe("$primary 40%");
    expect(rulesOf(n, { focus: false, within: false }).background).toBeUndefined();
    expect(rulesOf({ k: "Button", id: "b", variant: "primary" }, { focus: false, within: false }).background).toBe(
      "$primary",
    );
  });
});

describe("Dim on a panel (the web-client scenario)", () => {
  beforeAll(() => setContrast(false)); // Textual's own colours
  afterAll(() => setContrast(true));
  it("a dim span of #e0e0e0 on $panel is #e0e0e0 mixed 66% with the panel", () => {
    const ink = { fg: parse("#e0e0e0")!, bg: parse("$panel")! };
    const want = hex(dim(parse("$panel")!, parse("#e0e0e0")!));
    expect(spanCss({ d: 1 }, ink)).toContain(`color:${want}`);
    expect(want).toBe("#a0a3a6"); // spans.blend() of the two, as the server worked it out
  });
  it("reverse swaps the colours", () => {
    expect(spanCss({ r: 1 }, INK)).toContain(`background-color:${hex(INK.fg)}`);
  });
});

describe("the editor's helpers", () => {
  it("a suggestion, ignoring case", () => {
    expect(suggested("th", ["heroes", "thugs"])).toBe("thugs");
    expect(suggested("", ["heroes"])).toBe("");
  });
  it("a tree's guides and arrows", () => {
    const tree: never[] = [["a", [], [["b", [], [], 0, 0], ["c", [], [], 0, 0]], 1, 1]] as never;
    expect(treeLines(tree, null).map((l) => [l.id, l.guides.map((g) => g[0]).join(""), l.icon])).toEqual([
      ["a", "", "▼ "],
      ["b", "├── ", ""],
      ["c", "└── ", ""],
    ]);
  });
});

describe("Legible as Windows Terminal draws it (adjustIndistinguishableColors: always)", () => {
  const BG = parse("#121212")!;
  it("a colour too close to the background is moved by lightness, as ColorFix::GetPerceivableColor()", () => {
    expect(hex(perceivable(parse("#004578")!, BG))).toBe("#5f9ad4"); // $secondary: the panes' borders
    expect(hex(perceivable(parse("#0178D4")!, BG))).toBe("#3193f1"); // $primary
    expect(hex(perceivable(parse("#625e4c")!, BG))).toBe("#9d9986"); // MONOKAI's bright black
  });
  it("a colour far enough, or the background itself, stays", () => {
    expect(hex(perceivable(parse("#e0e0e0")!, BG))).toBe("#e0e0e0");
    expect(hex(perceivable(parse("#f4005f")!, BG))).toBe("#f4005f");
    expect(hex(perceivable(BG, BG))).toBe("#121212");
  });
  it("inkOn() and inkHex() adjust unless switched off (?contrast=0)", () => {
    expect(inkOn(BG, parse("#004578")!)).toBe("#5f9ad4");
    expect(inkHex("#004578", "#121212")).toBe("#5f9ad4");
    setContrast(false);
    expect(inkOn(BG, parse("#004578")!)).toBe("#004578");
    expect(inkHex("#004578", "#121212")).toBe("#004578");
    setContrast(true);
  });
});
