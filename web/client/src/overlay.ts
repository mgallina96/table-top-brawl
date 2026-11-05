// A choice's open list (Select.svelte): where it goes on the screen, and putting it in the browser's top layer.
//
// Every component's content element is `position: relative; z-index: 1`, a stacking context of its own, so a list
// inside one, however high its z-index, was painted under every later sibling (the form's next rows drew over its
// options and took their clicks). In the top layer (a manual popover) it is over everything, as Textual's
// `overlay: screen`, while staying where it is in the DOM: the page's clicks, keys and CSS variables still reach it.

/** A rectangle in viewport pixels. */
export type Rect = { left: number; top: number; width: number; bottom: number };

/**
 * The list's place under the current value `anchor`, `height` pixels tall, in a viewport `viewport` pixels high:
 * Textual's `constrain: none inside` (moved up just enough to stay on the screen, never above its top).
 */
export function placeUnder(anchor: Rect, height: number, viewport: number): { left: number; top: number; width: number } {
  const top = Math.max(0, Math.min(anchor.bottom, viewport - height));
  return { left: anchor.left, top, width: anchor.width };
}

/** The list put in the top layer (a manual popover); nothing where the browser has no popovers. */
export function toTopLayer(el: HTMLElement): void {
  if (typeof el.showPopover !== "function") return;
  try {
    if (!el.matches(":popover-open")) el.showPopover();
  } catch {
    // not connected yet, or no popover support: it stays where CSS puts it
  }
}
