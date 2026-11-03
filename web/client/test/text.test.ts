// A region's lines as HTML: the spans' CSS, the line backgrounds, a line cut into cells.
import { describe, expect, it } from "vitest";
import type { Style } from "../src/protocol";
import { cells, css, lineBackground, width } from "../src/text";

const A: Style = { fg: "#e0e0e0", bg: "#121212" };
const B: Style = { fg: "#ff9e3d", bg: "#121212", b: 1 };

describe("spans", () => {
  it("take a cell per character", () => {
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

  it("are cut into cells for a cell-exact region: each character at its own column, with its style", () => {
    const out = cells([["12", B], ["/20", A]]);
    expect(out.map((c) => [c.ch, c.x, c.style.b ?? 0])).toEqual([
      ["1", 0, 1],
      ["2", 1, 1],
      ["/", 2, 0],
      ["2", 3, 0],
      ["0", 4, 0],
    ]);
  });
});
