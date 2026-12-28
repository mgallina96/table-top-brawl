// What the dragged bodies laid (map3d/smears.ts) as a layer of its own, kept between its drawings: only the cells that changed are
// drawn again. The flat map's floor and low tops in the mosaic's characters, the 3D floor's low tops in the tones of its
// blood (its floor's are read beside the marks: onepool.ts). One state behind both, so a switch of view moves nothing.
import type { Box, CellRect, MakeCanvas } from "./ground";
import type { LevelSmears, Smeared } from "./map3d/smears";
import { drawInked, mosaicOfImage, RX } from "./mosaic";
import { blitCells, POOL_PX, tonedSmear } from "./onepool";

const HALF = RX / 2; // the mosaic's samples across a cell, at half
// a smear on the flat map: how opaque a pixel of it is by how much lies there, and how much darker the thick of it: the
// prototype's, scaled so that a full one is in the ink the marks' pools have here
const [THIN, THICK, MOST] = [0.3, 0.75, 0.95];
const [PALE, DARK] = [1.5, 0.5];
type G = CanvasRenderingContext2D;

/** Where and how a layer is drawn: the map canvas's size and cells, the marks' opacity, the round (the blood's age). */
export interface SmearPlace {
  w: number;
  h: number;
  where: string;
  rect: CellRect;
  opacity: number;
  round: number;
  make: MakeCanvas;
}

/** A pixel's blood that isn't the marks' own: a smear, or what of the pools was pushed there. */
function loose(at: Smeared, i: number): [number, Float32Array] {
  return at.pushed[i] > at.much[i] ? [at.pushed[i], at.by] : [at.much[i], at.ink];
}

export class SmearLayer {
  image: HTMLCanvasElement | null = null;
  /** The cells the last drawing changed. */
  changed: Box[] = [];
  /** The cells that hold some ("col,row"). */
  readonly cells = new Set<string>();
  drawn = 0; // how many cells were drawn so far (for the tests)
  private of: LevelSmears | null = null;
  private key = "";
  private rev = 0;
  private small: G | null = null;

  /** `what`: the floor's smears, or the tops'; `flat`: in characters. */
  constructor(
    private readonly what: "floor" | "tops",
    private readonly flat: boolean,
  ) {}

  /** The layer as `smears` has it now; null: nothing is on it. */
  draw(smears: LevelSmears | null, p: SmearPlace): HTMLCanvasElement | null {
    const key = `${p.where}|${p.w}x${p.h}|${p.opacity}|${p.round}`;
    this.changed = [];
    if (smears !== this.of || key !== this.key) {
      this.changed = [...this.cells].map((k) => k.split(",").map(Number)).map(([c, r]): Box => [c, r, c, r]);
      [this.of, this.key, this.rev, this.image] = [smears, key, 0, null];
      this.cells.clear();
    }
    if (!smears) return null;
    for (const [c, r] of smears.changed(this.rev, this.what)) {
      const at = this.what === "tops" ? smears.on(c, r) : smears.floor([c, r, c, r]);
      const some = !!at && (this.what === "tops" || at.much.some((v) => v > 0) || at.pushed.some((v) => v > 0));
      const cell = `${c},${r}`;
      if (!some && !this.cells.has(cell)) continue;
      this.changed.push([c, r, c, r]);
      this.image ??= p.make(p.w, p.h);
      const g = this.image.getContext("2d")!;
      const [x, y, x1, y1] = p.rect(c, r);
      g.clearRect(x, y, x1 - x, y1 - y);
      this.cells.delete(cell);
      if (!some) continue;
      this.cells.add(cell);
      this.drawn++;
      if (this.flat) this.characters(g, at!, c, r, p);
      else this.pixels(g, at!, c, r, p);
    }
    this.rev = smears.rev;
    return this.cells.size ? this.image : null;
  }

  private scratch(p: SmearPlace): G {
    return (this.small ??= p.make(POOL_PX, POOL_PX).getContext("2d")!);
  }

  private pixels(g: G, at: Smeared, c: number, r: number, p: SmearPlace): void {
    const s = this.scratch(p);
    s.putImageData(tonedSmear(s, at, POOL_PX, POOL_PX, c * POOL_PX, r * POOL_PX, p.opacity), 0, 0);
    blitCells(g, s.canvas, c, r, [c, r, c, r], p.rect, false);
  }

  private characters(g: G, at: Smeared, c: number, r: number, p: SmearPlace): void {
    const from = new Float32Array(4 * POOL_PX * POOL_PX); // each pixel's ink times its opacity, and that
    for (let i = 0; i < POOL_PX * POOL_PX; i++) {
      const [much, ink] = loose(at, i);
      if (!much) continue;
      const a = Math.min(MOST, THIN + THICK * much);
      for (let k = 0; k < 3; k++) from[4 * i + k] = a * Math.min(255, ink[3 * i + k] * (PALE - DARK * much));
      from[4 * i + 3] = a;
    }
    drawInked(g, mosaicOfImage({ width: HALF, height: HALF, data: doubled(from) } as ImageData, 1, true), c, r, p.rect, p.opacity);
  }
}

/** A cell of a level's pixels (`from`: colours times their opacity) softened as it grows to the mosaic's: a canvas would do it, but reading one
 * back for every cell of a long trail held the first frame of a switch of view for a tenth of a second. */
function doubled(from: Float32Array): Uint8ClampedArray {
  const out = new Uint8ClampedArray(4 * HALF * HALF);
  const last = POOL_PX - 1;
  const [NEAR, FAR] = [0.75, 0.25];
  for (let y = 0; y < HALF; y++)
    for (let x = 0; x < HALF; x++) {
      const [u, v] = [x >> 1, y >> 1];
      const [u2, v2] = [Math.min(last, Math.max(0, u + (x & 1 ? 1 : -1))), Math.min(last, Math.max(0, v + (y & 1 ? 1 : -1)))];
      const [a, b, c, d] = [v * POOL_PX + u, v * POOL_PX + u2, v2 * POOL_PX + u, v2 * POOL_PX + u2].map((i) => 4 * i);
      const mixed = (k: number) => (from[a + k] * NEAR + from[b + k] * FAR) * NEAR + (from[c + k] * NEAR + from[d + k] * FAR) * FAR;
      const alpha = mixed(3);
      if (!alpha) continue;
      const to = 4 * (y * HALF + x);
      for (let k = 0; k < 3; k++) out[to + k] = mixed(k) / alpha;
      out[to + 3] = 255 * alpha;
    }
  return out;
}
