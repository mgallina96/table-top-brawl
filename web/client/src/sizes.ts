// Sizes from the browser (design D7): the content size in cells of every component that reports its size, of
// every option list, tree and log (their page) and of every map, measured by a ResizeObserver and sent as one
// `sizes` message per frame, each id only when its size changed.
import { metrics, send } from "./net";

const watched = new Map<Element, string>();
const last = new Map<string, string>();
let pending: Record<string, [number, number]> = {};
let scheduled = false;

/** The content size of `el` in cells (its scrollbar left out, a hair under a whole cell still counting). */
export function cellsOf(el: HTMLElement): [number, number] {
  // the box's own fractional size less its scrollbar (clientWidth and clientHeight are whole pixels: a line of
  // 19.69 px would come out a hair short of twelve)
  const r = el.getBoundingClientRect();
  const w = r.width - (el.offsetWidth - el.clientWidth);
  const h = r.height - (el.offsetHeight - el.clientHeight);
  const fit = (px: number, cell: number) => Math.max(0, Math.floor(px / cell + 0.02));
  return [fit(w, metrics.cw), fit(h, metrics.lh)];
}

function flush(): void {
  scheduled = false;
  const out = pending;
  pending = {};
  const changed: Record<string, [number, number]> = {};
  for (const [id, wh] of Object.entries(out)) {
    const key = wh.join("x");
    if (last.get(id) === key) continue;
    last.set(id, key);
    changed[id] = wh;
  }
  if (Object.keys(changed).length) send({ type: "sizes", sizes: changed });
}

function noted(el: HTMLElement): void {
  const id = watched.get(el);
  if (id === undefined) return;
  pending[id] = cellsOf(el);
  if (!scheduled) {
    scheduled = true;
    requestAnimationFrame(flush);
  }
}

const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver((entries) => {
  for (const e of entries) noted(e.target as HTMLElement);
});

/** Measure `el` as component `id`'s content (until the returned function is called). */
export function measure(id: string, el: HTMLElement): () => void {
  watched.set(el, id);
  last.delete(id);
  observer?.observe(el);
  noted(el);
  return () => {
    observer?.unobserve(el);
    watched.delete(el);
  };
}

/** Every size sent again on the next frame (a new view: the server's presenter may be new). */
export function remeasure(): void {
  last.clear();
  for (const el of watched.keys()) noted(el as HTMLElement);
}
