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

  /** Label `key` centred on (`x`, `y`) CSS pixels of the canvas, its corner on a whole pixel (its text sharp: a
   * half pixel blurs it); null: hidden. */
  place(key: string, at: [number, number] | null): void {
    const el = this.els.get(key);
    if (!el) return;
    if (!at) {
      el.style.display = "none";
      return;
    }
    el.style.display = "";
    let size = this.sizes.get(key);
    if (!size) {
      size = [el.offsetWidth, el.offsetHeight];
      this.sizes.set(key, size);
    }
    el.style.transform = `translate(${Math.round(at[0] - size[0] / 2)}px, ${Math.round(at[1] - size[1] / 2)}px)`;
  }

  /** Every label gone. */
  clear(): void {
    this.set([]);
  }
}
