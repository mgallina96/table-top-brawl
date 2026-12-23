// The flights of a motion (web-shot-lines): a `play`'s `shot` effects, a shot's or a throw's glyph flying along the
// straight line between the centres of its two cells (the line the move preview draws), not from cell to cell as the
// terminal shows it. Drawn on a canvas of their own over the map's, each from its `at` in the motion for its `ms`
// (the server's frame of the whole flight), a short fading streak behind it; gone when it lands. A key cutting the
// motion short drops them (drop()), as the flames.

/** A `play`'s flight: when it starts in the motion (ms), the cells it flies between, how long, what flies, its colour. */
export interface ShotEffect {
  at: number;
  kind: string;
  from: [number, number];
  to: [number, number];
  ms: number;
  glyph: string;
  colour: string;
  level?: string; // a map with levels: the level's node its cells are in ...
  to_level?: number; // ... and the level it ends on when that is another: `to` is in that one's cells (map-3d-levels)
}

/** Where the cells are: a cell's size and the first cell's corner, in device pixels (MapCanvas.place()). */
export type Place = { w: number; h: number; ox: number; oy: number };

export const SHOT_COLOUR = "#ffe08a"; // the server's SHOT_GLYPH colour, for a flight that names none
export const STREAK = 1.2; // cells of the fading streak behind what flies
export const STREAK_W = 0.12; // its width, in cells

type Pt = [number, number];
type Flight = { effect: ShotEffect; start: number };

/** Where a flight is `t` ms after it started, in cells (the centres' line), or null before it starts or once landed. */
export function shotAt(e: ShotEffect, t: number): Pt | null {
  if (t < 0 || t > e.ms) return null;
  const k = e.ms > 0 ? t / e.ms : 1;
  return [e.from[0] + 0.5 + (e.to[0] - e.from[0]) * k, e.from[1] + 0.5 + (e.to[1] - e.from[1]) * k];
}

/** The streak's tail `t` ms in: STREAK cells behind the head along the line, never behind where it left from. */
export function tailAt(e: ShotEffect, t: number): Pt | null {
  const head = shotAt(e, t);
  if (!head) return null;
  const [dx, dy] = [e.to[0] - e.from[0], e.to[1] - e.from[1]];
  const len = Math.hypot(dx, dy);
  if (!len) return head;
  const back = Math.min(STREAK, Math.hypot(head[0] - e.from[0] - 0.5, head[1] - e.from[1] - 0.5));
  return [head[0] - (dx / len) * back, head[1] - (dy / len) * back];
}

/** The flights on their canvas, on the client's clock while one flies. */
export class ShotLayer {
  private flying: Flight[] = [];
  private running = false;
  private place: () => Place = () => ({ w: 0, h: 0, ox: 0, oy: 0 });
  private font: () => string = () => "16px monospace";
  /** The clock its effects run on, from the wall clock's ms (the motion's player's effect clock, Player.clock()). */
  clock: (now: number) => number = (now) => now;

  constructor(
    private canvas: HTMLCanvasElement,
    private schedule: (fn: (now: number) => void) => void = (fn) => requestAnimationFrame(fn),
  ) {}

  /** Where the node's cells are on the canvas, and the font the map draws its characters in (device pixels). */
  setPlace(place: () => Place, font: () => string): void {
    this.place = place;
    this.font = font;
  }

  /** Fly the `shot` effects of `effects` (the others are another layer's), each from `t0 + at` (on `clock`). */
  start(effects: ShotEffect[], t0: number): void {
    const mine = effects.filter((e) => e.kind === "shot" && Array.isArray(e.from) && Array.isArray(e.to));
    if (!mine.length) return;
    this.flying.push(...mine.map((effect) => ({ effect, start: t0 + effect.at })));
    if (this.running) return;
    this.running = true;
    const tick = (now: number) => {
      if (!this.draw(this.clock(now))) {
        this.running = false;
        return;
      }
      this.schedule(tick);
    };
    this.schedule(tick);
  }

  /** The flights gone at once (a key cut the motion short). */
  drop(): void {
    this.flying = [];
    this.clear();
  }

  /** The flights still to fly or flying at `now`. */
  active(now: number): Flight[] {
    return this.flying.filter((f) => now <= f.start + f.effect.ms);
  }

  private clear(): void {
    const g = this.canvas.getContext("2d");
    if (!g) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  /** One frame at `now`: every flight in the air; whether one is still to land. */
  draw(now: number): boolean {
    this.flying = this.active(now);
    this.clear();
    const g = this.canvas.getContext("2d");
    if (!g || !this.flying.length) return this.flying.length > 0;
    const at = this.place();
    const px = ([x, y]: Pt): Pt => [at.ox + x * at.w, at.oy + y * at.h];
    for (const f of this.flying) {
      const t = now - f.start;
      const head = shotAt(f.effect, t);
      const tail = tailAt(f.effect, t);
      if (!head || !tail) continue;
      const colour = f.effect.colour || SHOT_COLOUR;
      const [hx, hy] = px(head);
      const [tx, ty] = px(tail);
      const streak = g.createLinearGradient(tx, ty, hx, hy);
      streak.addColorStop(0, "rgba(255, 224, 138, 0)");
      streak.addColorStop(1, colour);
      g.globalAlpha = 0.7;
      g.strokeStyle = streak;
      g.lineCap = "round";
      g.lineWidth = Math.max(1, STREAK_W * Math.min(at.w, at.h));
      g.beginPath();
      g.moveTo(tx, ty);
      g.lineTo(hx, hy);
      g.stroke();
      g.globalAlpha = 1;
      g.font = this.font();
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.shadowColor = colour;
      g.shadowBlur = Math.min(at.w, at.h) * 0.4;
      g.fillStyle = colour;
      g.fillText(f.effect.glyph, hx, hy);
      g.shadowBlur = 0;
    }
    return true;
  }
}
