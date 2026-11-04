// reveal(): the least scroll that shows a child, or only a span of it (a long roster's actor rows).
import { describe, expect, it } from "vitest";
import { reveal } from "../src/reveal";

/** A scroller 100px tall over 1000px of content, and a child 600px tall starting 50px into it. */
function setup(scrollTop = 0) {
  const scroller = {
    scrollTop,
    clientHeight: 100,
    scrollHeight: 1000,
    getBoundingClientRect: () => ({ top: 0, height: 100 }),
  };
  const el = { getBoundingClientRect: () => ({ top: 50 - scroller.scrollTop, height: 600 }) };
  return { scroller, el };
}

describe("reveal", () => {
  it("brings a span of the child into view, the least move", () => {
    const { scroller, el } = setup();
    reveal(scroller as unknown as HTMLElement, el as unknown as HTMLElement, "nearest", [400, 40]);
    expect(scroller.scrollTop).toBe(50 + 400 + 40 - 100); // its bottom at the view's bottom
  });

  it("leaves it alone when the span shows already", () => {
    const { scroller, el } = setup(400);
    reveal(scroller as unknown as HTMLElement, el as unknown as HTMLElement, "nearest", [400, 40]);
    expect(scroller.scrollTop).toBe(400);
  });

  it("scrolls up to a span above the view", () => {
    const { scroller, el } = setup(700);
    reveal(scroller as unknown as HTMLElement, el as unknown as HTMLElement, "nearest", [100, 40]);
    expect(scroller.scrollTop).toBe(150);
  });
});
