// A choice's open list: under its value, kept on the screen (Textual's `constrain: none inside`), in the top layer.
import { describe, expect, it } from "vitest";
import { placeUnder, toTopLayer } from "../src/overlay";

const value = { left: 40, top: 100, width: 300, bottom: 120 };

describe("placeUnder", () => {
  it("puts the list right under the value, as wide", () => {
    expect(placeUnder(value, 200, 900)).toEqual({ left: 40, top: 120, width: 300 });
  });

  it("moves a list near the bottom up just enough to stay on the screen", () => {
    const low = { ...value, top: 800, bottom: 820 };
    expect(placeUnder(low, 200, 900).top).toBe(700);
  });

  it("never above the screen's top", () => {
    expect(placeUnder(value, 2000, 900).top).toBe(0);
  });
});

describe("toTopLayer", () => {
  it("shows a list not open yet as a popover, once", () => {
    let shown = 0;
    let open = false;
    const el = {
      showPopover: () => {
        shown++;
        open = true;
      },
      matches: (q: string) => q === ":popover-open" && open,
    };
    toTopLayer(el as unknown as HTMLElement);
    toTopLayer(el as unknown as HTMLElement);
    expect(shown).toBe(1);
  });

  it("leaves an element where the browser has no popovers", () => {
    expect(() => toTopLayer({} as HTMLElement)).not.toThrow();
  });

  it("keeps going when the browser refuses", () => {
    const el = {
      showPopover: () => {
        throw new Error("InvalidStateError");
      },
      matches: () => false,
    };
    expect(() => toTopLayer(el as unknown as HTMLElement)).not.toThrow();
  });
});
