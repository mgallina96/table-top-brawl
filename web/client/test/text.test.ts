// The spans into a pane's lines: splitting, fitting, borders and titles as Textual draws them, the line backgrounds.
import { describe, expect, it } from "vitest";
import type { Pane, Style } from "../src/protocol";
import { css, fit, lineBackground, paneLines, splitLines, width } from "../src/text";

const A: Style = { fg: "#e0e0e0", bg: "#121212" };
const B: Style = { fg: "#ff9e3d", bg: "#121212", b: 1 };
const text = (line: [string, Style][]) => line.map(([t]) => t).join("");

describe("spans", () => {
  it("split at newlines, keeping each span's style", () => {
    expect(splitLines([["ab\ncd", A], ["e", B]])).toEqual([[["ab", A]], [["cd", A], ["e", B]]]);
    expect(splitLines([["\n", A]])).toEqual([[], []]);
  });

  it("are cut or padded to a width in cells", () => {
    expect(fit([["abc", A], ["def", B]], 4, A)).toEqual([["abc", A], ["d", B]]);
    expect(text(fit([["ab", A]], 5, A))).toBe("ab   ");
    expect(width("▶Ai")).toBe(3);
  });

  it("give a span its colour and font, the background only when asked", () => {
    expect(css(B)).toBe("color:#ff9e3d;background:#121212;font-weight:700");
    expect(css(B, false)).toBe("color:#ff9e3d;font-weight:700");
  });

  it("paint a line's backgrounds as one gradient in cells", () => {
    const lit: Style = { fg: "#e0e0e0", bg: "#1f3a5c" };
    expect(lineBackground([["ab", A], ["c", A]])).toBe("background:#121212");
    expect(lineBackground([["ab", A], ["cd", lit], ["e", lit]])).toBe(
      "background:linear-gradient(to right, #121212 0ch 2ch, #1f3a5c 2ch 5ch)",
    );
  });
});

describe("a pane", () => {
  const pane: Pane = {
    box: [0, 1, 20, 5],
    border: "#004578",
    bg: "#121212",
    title: "Fighters (F)",
    pad: [0, 0, 0, 1],
    gutter: 1,
    spans: [["line one\nline two\nline three\nline four", A]],
  };

  it("has a round border with its title on the top edge, as Textual draws it", () => {
    const lines = paneLines(pane).map(text);
    expect(lines).toHaveLength(5);
    expect(lines[0]).toBe("╭─ Fighters (F) ───╮");
    expect(lines[4]).toBe("╰" + "─".repeat(18) + "╯");
    expect(lines.every((l) => width(l) === 20)).toBe(true);
  });

  it("holds its content inside the border, the padding and the scrollbar gutter, cut to the rows it has", () => {
    const lines = paneLines(pane).map(text);
    expect(lines[1]).toBe("│ line one         │");
    expect(lines.slice(1, 4).map((l) => l.trim().slice(1, -1).trim())).toEqual(["line one", "line two", "line three"]);
  });

  it("cuts a title too long for the border", () => {
    expect(text(paneLines({ ...pane, box: [0, 0, 10, 3] })[0])).toBe("╭─ Fight…╮");
  });

  it("without a border is its lines as they come, cut and padded to the box", () => {
    const lines = paneLines({ box: [0, 0, 6, 2], spans: [["header line", A]] }).map(text);
    expect(lines).toEqual(["header", "      "]);
  });
});
