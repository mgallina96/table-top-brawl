// The 3D view's text (web-map-3d): the fighters' name tags and the callouts, as elements of the page laid over its
// canvas, placed each display frame at their anchor's place on screen. Drawn in the scene they were pictures of text
// shrunk six or seven times, unreadable however they were filtered; as the page's text they are as sharp as the rest
// of the screen, in its font. No three.js here: the scene gives each label its place in CSS pixels.

export const LABEL_PX = 12; // a label's font size (CSS pixels); the side overlay's tags are SIDE_TAG times that

/** A label: its key (a card's, or a callout's place), its text, what it is and its colours. */
export interface Label {
  key: string;
  text: string;
  kind: "tag" | "callout";
  fg: string; // the text and the edge
  bg: string; // the box
  scale: number; // of LABEL_PX
}

const BOX = "#0b0d0fd9"; // a name tag's box (the scene's background, nearly opaque)

/** The look of `l` as an element's inline style (its place set apart, by place()). */
export function labelStyle(l: Label): string {
  const size = Math.round(LABEL_PX * l.scale);
  const box = l.kind === "tag" ? `background: ${BOX}; border-radius: 3px` : `background: ${l.bg || BOX}`;
  return [
    "position: absolute",
    "left: 0",
    "top: 0",
    "white-space: pre",
    "pointer-events: none",
    `font: 700 ${size}px/1.15 "Fira Code", monospace`,
    "padding: 0 3px",
    `color: ${l.fg}`,
    `border: 1px solid ${l.fg}`,
    box,
  ].join("; ");
}

/** A label's box on the canvas: its left, top, width and height. */
export type Box = [number, number, number, number];

/** `box` raised until it overlaps none of `taken`. */
export function raised(box: Box, taken: Box[]): Box {
  const [x, , w, h] = box;
  let y = box[1];
  for (;;) {
    const hit = taken.find(([tx, ty, tw, th]) => x < tx + tw && tx < x + w && y < ty + th && ty < y + h);
    if (!hit) return [x, y, w, h];
    y = hit[1] - h - 1;
  }
}

/** The labels on an element laid over the 3D canvas: set() what they are, place() each one where it shows. */
export class Labels {
  private els = new Map<string, HTMLDivElement>();
  private looks = new Map<string, string>();
  private sizes = new Map<string, [number, number]>(); // each label's box, measured once it shows

  constructor(private readonly root: HTMLElement | null) {}

  /** The labels now: new ones made, gone ones removed, changed ones restyled. */
  set(list: Label[]): void {
    const keep = new Set(list.map((l) => l.key));
    for (const [key, el] of this.els)
      if (!keep.has(key)) {
        el.remove();
        this.els.delete(key);
        this.looks.delete(key);
        this.sizes.delete(key);
      }
    if (!this.root) return;
    for (const l of list) {
      let el = this.els.get(l.key);
      if (!el) {
        el = document.createElement("div");
        el.style.display = "none"; // until placed
        this.root.appendChild(el);
        this.els.set(l.key, el);
      }
      const look = `${l.kind}|${l.text}|${labelStyle(l)}`;
      if (this.looks.get(l.key) !== look) {
        this.looks.set(l.key, look);
        this.sizes.delete(l.key);
        const shown = el.style.display;
        const moved = el.style.transform;
        el.setAttribute("style", labelStyle(l));
        el.style.display = shown;
        el.style.transform = moved;
        el.className = `map3d-${l.kind}`;
        el.dataset.key = l.key;
        el.textContent = l.text;
      }
    }
  }

  /** Each label at its anchor on the canvas (CSS pixels, `size` its own): a name tag centred on it, a callout standing
   * on it, raised clear of the tags and the callouts before it (fighters side by side) and kept inside the canvas. Null:
   * hidden. Corners on whole pixels (a half pixel blurs the text). */
  place(places: [string, [number, number] | null][], [w]: [number, number]): void {
    const taken: Box[] = [];
    // the callouts after the tags, the nearest (lowest on the canvas) first: the farther ones are raised
    const order = [...places].sort((a, b) => Number(this.call(a[0])) - Number(this.call(b[0])) || (this.call(a[0]) ? (b[1]?.[1] ?? 0) - (a[1]?.[1] ?? 0) : 0));
    for (const [key, at] of order) {
      const el = this.els.get(key);
      if (!el) continue;
      el.style.display = at ? "" : "none";
      if (!at) continue;
      let size = this.sizes.get(key);
      if (!size) {
        size = [el.offsetWidth, el.offsetHeight];
        this.sizes.set(key, size);
      }
      let box: Box = [Math.round(at[0] - size[0] / 2), Math.round(at[1] - size[1] / 2), ...size];
      if (this.call(key)) {
        const x = Math.max(0, Math.min(w - size[0], box[0]));
        box = raised([x, Math.round(at[1] - size[1]), ...size], taken);
        box[1] = Math.max(0, box[1]);
      }
      taken.push(box);
      el.style.transform = `translate(${box[0]}px, ${box[1]}px)`;
    }
  }

  private call(key: string): boolean {
    return this.els.get(key)?.className === "map3d-callout";
  }

  /** Every label gone. */
  clear(): void {
    this.set([]);
  }
}
