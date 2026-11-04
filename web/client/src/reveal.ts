// Scrolling a scroll container (only that one) so a child is in view, as Textual's scroll_to_widget() does: the
// least move that shows it (`center`: centred when it was out of view; `top`: at the top).
export function reveal(scroller: HTMLElement, el: HTMLElement, how: "nearest" | "center" | "top" = "nearest"): void {
  const s = scroller.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  const top = r.top - s.top + scroller.scrollTop;
  const bottom = top + r.height;
  const view = scroller.clientHeight;
  let next = scroller.scrollTop;
  if (how === "top") next = top;
  else if (top < scroller.scrollTop || bottom > scroller.scrollTop + view) {
    if (how === "center") next = top - (view - r.height) / 2;
    else next = top < scroller.scrollTop ? top : bottom - view;
  }
  next = Math.max(0, Math.min(next, scroller.scrollHeight - view));
  if (Math.abs(next - scroller.scrollTop) >= 1) scroller.scrollTop = next;
}

/** The nearest ancestor of `el` (itself excluded) that scrolls vertically, or null. */
export function scrollerOf(el: HTMLElement): HTMLElement | null {
  let p = el.parentElement;
  while (p) {
    const oy = getComputedStyle(p).overflowY;
    if ((oy === "auto" || oy === "scroll") && p.scrollHeight > p.clientHeight) return p;
    p = p.parentElement;
  }
  return null;
}
