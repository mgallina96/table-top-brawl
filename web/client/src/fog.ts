// The fog as a drifting layer (web-ground-layers): a canvas over the map's, two pre-blurred tiling textures in the
// fog's colour drifting at their own speeds over a base haze, thinned round the living fighters and lit by a fresh
// burst's glow, moved on the client's own clock (no server messages) and paused while the tab is hidden. It takes no
// mouse events (the map's canvas under it gets them). prefers-reduced-motion is never read: the user wants it moving.
import type { Glow, MakeCanvas, Place } from "./ground";
import { measure } from "./perf";

/** A map node's `fog`: its density (0 to 1] and its colour `#rrggbb`. */
export interface FogData {
  density: number;
  color: string;
}

export const TEXTURE = 256; // a texture's side in pixels
export const SEEDS = [11, 29]; // the two textures' seeds
// each texture: its scale (a cell's pixels over this), its drift in cells a second, its alpha over the density
export const DRIFT: [number, number, number, number][] = [
  [14, 0.35, 0.06, 1.6],
  [24, -0.2, 0.12, 1.2],
];
export const HAZE = 0.16; // the base haze: this times the density
export const CLEAR_R = 2.4; // the thinning round a living fighter: its radius in cells
export const CLEAR = [0.5, 0.3]; // how much it takes away at the centre and half way out

function rng(seed: number): () => number {
  let s = seed | 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const rgba = (hex: string, a: number) => {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) || 0);
  return `rgba(${r},${g},${b},${a})`;
};

/** A tiling texture of soft blobs in `color` (each blob drawn at its eight neighbours' places too, so it tiles). */
export function fogTexture(seed: number, color: string, make: MakeCanvas): HTMLCanvasElement {
  const s = TEXTURE;
  const c = make(s, s);
  const g = c.getContext("2d")!;
  const r = rng(seed);
  for (let i = 0; i < 80; i++) {
    const x = r() * s;
    const y = r() * s;
    const rad = 18 + r() * 60;
    const al = 0.04 + r() * 0.12;
    for (const ox of [-s, 0, s])
      for (const oy of [-s, 0, s]) {
        const gr = g.createRadialGradient(x + ox, y + oy, 0, x + ox, y + oy, rad);
        gr.addColorStop(0, rgba(color, al));
        gr.addColorStop(1, rgba(color, 0));
        g.fillStyle = gr;
        g.fillRect(x + ox - rad, y + oy - rad, rad * 2, rad * 2);
      }
  }
  return c;
}

/** What the fog covers: the node's cells on the canvas (Place) and how many there are. */
export interface FogArea extends Place {
  cols: number;
  rows: number;
}

export type Schedule = (fn: (now: number) => void) => void;

/** The fog's canvas: what it shows, drawn on every display frame while there is fog and the tab is shown. */
export class FogLayer {
  private fog: FogData | null = null;
  private living: [number, number][] = [];
  private area: FogArea | null = null;
  private textures: { key: string; pats: (CanvasPattern | null)[] } | null = null;
  private running = false;
  glows: (now: number) => Glow[] = () => [];

  constructor(
    private canvas: HTMLCanvasElement,
    private make: MakeCanvas,
    private schedule: Schedule = (fn) => requestAnimationFrame(fn),
    private hidden: () => boolean = () => typeof document !== "undefined" && document.visibilityState === "hidden",
  ) {}

  /** Show `fog` (null: none, the canvas cleared) over `area`, thinned round `living`; the clock runs while fog. */
  set(fog: FogData | null, living: [number, number][], area: FogArea | null): void {
    this.fog = fog;
    this.living = living;
    this.area = area;
    if (!fog || !area) {
      this.clear();
      return;
    }
    this.draw(performance.now());
    this.start();
  }

  /** The canvas emptied. */
  clear(): void {
    const g = this.canvas.getContext("2d");
    if (!g) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  /** The display frames' clock, while there is fog (a hidden tab draws nothing until it shows again). */
  start(): void {
    if (this.running) return;
    this.running = true;
    const tick = (now: number) => {
      if (!this.fog || !this.area) {
        this.running = false;
        return;
      }
      if (!this.hidden()) measure("fog", () => this.draw(now));
      this.schedule(tick);
    };
    this.schedule(tick);
  }

  /** Stop the clock (the map went). */
  stop(): void {
    this.fog = null;
    this.running = false;
  }

  private patterns(g: CanvasRenderingContext2D, color: string): (CanvasPattern | null)[] {
    if (this.textures?.key !== color) {
      this.textures = { key: color, pats: SEEDS.map((s) => g.createPattern(fogTexture(s, color, this.make), "repeat")) };
    }
    return this.textures.pats;
  }

  /** One frame at `now` (ms): the haze, the two textures where they have drifted to, the glows, the thinning. */
  draw(now: number): void {
    const g = this.canvas.getContext("2d");
    if (!g) return;
    this.clear();
    const fog = this.fog;
    const a = this.area;
    if (!fog || !a) return;
    const t = now / 1000;
    const d = Math.max(0, Math.min(1, fog.density));
    const [w, h] = [a.cols * a.w, a.rows * a.h];
    g.save();
    g.beginPath();
    g.rect(a.ox, a.oy, w, h); // the node's cells only, not the pane round a small map
    g.clip();
    g.fillStyle = rgba(fog.color, HAZE * d);
    g.fillRect(a.ox, a.oy, w, h);
    const cell = a.w;
    this.patterns(g, fog.color).forEach((pat, i) => {
      if (!pat) return;
      const [per, vx, vy, k] = DRIFT[i];
      const scale = cell / per;
      const s = TEXTURE * scale;
      const wrap = (v: number) => ((v % s) + s) % s;
      g.save();
      g.globalAlpha = Math.min(1, d * k);
      g.translate(a.ox + wrap(t * cell * vx) - s, a.oy + wrap(t * cell * vy) - s);
      g.scale(scale, scale);
      g.fillStyle = pat;
      g.fillRect(0, 0, (w + 2 * s) / scale, (h + 2 * s) / scale);
      g.restore();
    });
    g.globalCompositeOperation = "lighter";
    for (const [cx, cy, radius, strength] of this.glows(now)) {
      const [x, y, r] = [a.ox + cx * a.w, a.oy + cy * a.h, radius * a.w];
      const gr = g.createRadialGradient(x, y, 0, x, y, r);
      gr.addColorStop(0, `rgba(255,140,50,${0.55 * strength})`);
      gr.addColorStop(1, "rgba(255,100,30,0)");
      g.fillStyle = gr;
      g.fillRect(x - r, y - r, 2 * r, 2 * r);
    }
    g.globalCompositeOperation = "destination-out";
    for (const [col, row] of this.living) {
      const [x, y, r] = [a.ox + (col + 0.5) * a.w, a.oy + (row + 0.5) * a.h, CLEAR_R * a.w];
      const gr = g.createRadialGradient(x, y, 0, x, y, r);
      gr.addColorStop(0, `rgba(0,0,0,${CLEAR[0]})`);
      gr.addColorStop(0.5, `rgba(0,0,0,${CLEAR[1]})`);
      gr.addColorStop(1, "rgba(0,0,0,0)");
      g.fillStyle = gr;
      g.fillRect(x - r, y - r, 2 * r, 2 * r);
    }
    g.globalCompositeOperation = "source-over";
    g.restore();
  }
}
