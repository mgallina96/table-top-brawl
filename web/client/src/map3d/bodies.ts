// The picture of a fallen body (map-3d-ragdoll): the fall's pose (ragdoll.ts) drawn on a canvas, over the black rim and
// with the fighter's soil, as cards.ts draws the standing portrait. scene.ts places the canvas.
//
// The mosaic is made again for each pose, never turned: turning its pixels tears them. The portrait's parts are kept at
// twice the detail; a pixel of the mosaic takes four samples through the parts' inverse turns, is ink when two of them
// are on a part, and takes the commonest colour, so every pixel is one of the palette's. One sample is one pixel of the
// canvas (PORTRAIT_PX is 2).
//
// The gore goes with the parts: the card's own painter (bloodied.ts) stains the starting pose, at the card's own size and
// seeded by the fighter, and each stained pixel is put on the part it covers (a rim's pixel on the part it rims). From
// then on a pose shows the stain where the part is: nothing slides, and what an arm hid at the start stays clean.
import { stainGlyph, stained, type Stain } from "../bloodied";
import type { MakeCanvas } from "../ground";
import { BORDER_PX, PORTRAIT_PX, portraitSide, RIM_PX, type Portrait } from "./cards";
import { Fall, FLOOR, type FallEntry, type Pose } from "./ragdoll";

/** The mosaic a body is drawn on, for a figure FLOOR pixels tall, and the place on it of the figure's foot: room for the
 * farthest a heavy blow throws a hand (230 x 190 cut some off). */
const [WIDE, TALL, FOOT_X, FOOT_Y] = [290, 210, 145, 154];
/** The parts from the back to the front: the arms before the torso, or a hand peeks out from under the waist. */
const ORDER = [
  "left_lower_leg", "left_upper_leg", "right_lower_leg", "right_upper_leg", "torso",
  "left_lower_arm", "left_upper_arm", "right_lower_arm", "right_upper_arm", "head",
];
const PIXEL = PORTRAIT_PX;
const RIM = RIM_PX / PIXEL; // the rim and the border, in the mosaic's pixels
const EDGE = RIM + BORDER_PX / PIXEL;
const OUT = RIM_PX + 2; // a part's stains reach this far outside it: the rim's
const SHADE = 0.72; // an arm's shadow: this much of the light
const TINT = 4; // how much a colour's tint counts against its light when its darker one is looked for

/** A piece read for drawing: its place, its size, its palette numbers (-1: nothing). */
interface Piece {
  name: string;
  arm: boolean;
  x: number;
  y: number;
  w: number;
  h: number;
  px: Int8Array;
}

/** Each piece's stains: a colour (0xRRGGBB + 1; 0: clean) by its pixels, OUT more on every side. */
export type Stains = Int32Array[];

/** A portrait's parts read for drawing, with what is worked out from them once: the falls by their inputs. */
export interface Cut {
  portrait: Portrait;
  pieces: Piece[];
  scale: number; // the parts' pixels to one of the mosaic's
  size: number; // the mosaic's pixels to one of the fall's units
  w: number; // the mosaic
  h: number;
  ox: number; // the figure's foot on it
  oy: number;
  inks: number[]; // the palette, 0xRRGGBB
  darker: number[]; // each colour's darker one in the palette
  falls: Map<string, Fall>;
}

const cuts = new WeakMap<Portrait, Cut>();

/** A portrait's Cut (null: it has no parts). */
export function cutOf(portrait: Portrait | undefined): Cut | null {
  if (!portrait?.parts) return null;
  let cut = cuts.get(portrait);
  if (cut) return cut;
  const size = portrait.height / FLOOR;
  const pieces = ORDER.map((name): Piece => {
    const { x, y, rows } = portrait.parts!.pieces[name];
    const px = Int8Array.from(rows.join(""), (d) => (d === "." ? -1 : parseInt(d, 16)));
    return { name, arm: name.endsWith("arm"), x, y, w: rows[0].length, h: rows.length, px };
  });
  const inks = portrait.palette.map((c) => parseInt(c.slice(1), 16));
  const [w, h, ox, oy] = [WIDE, TALL, FOOT_X, FOOT_Y].map((v) => Math.round(v * size));
  cut = { portrait, pieces, scale: portrait.parts.scale, size, w, h, ox, oy, inks, darker: darkerOf(inks), falls: new Map() };
  cuts.set(portrait, cut);
  return cut;
}

/** Each colour's darker one: of the palette's colours with less light, the nearest to it at SHADE of its light. */
export function darkerOf(inks: number[]): number[] {
  const rgb = inks.map((c) => [c >> 16, (c >> 8) & 255, c & 255]);
  const light = ([r, g, b]: number[]) => 0.299 * r + 0.587 * g + 0.114 * b;
  return rgb.map((c, i) => {
    let [best, least] = [i, Infinity];
    rgb.forEach((d, k) => {
      if (light(d) >= light(c) - 1) return;
      const far = (light(d) - light(c) * SHADE) ** 2 + TINT * (d[0] - d[2] - (c[0] - c[2]) * SHADE) ** 2;
      if (far < least) [best, least] = [k, far];
    });
    return best;
  });
}

/** The fall of `entry` at `t` seconds, worked on from where it was last asked for (Infinity: at rest). */
export function fallAt(cut: Cut, entry: FallEntry, t: number): Fall {
  const key = entry.join();
  let fall = cut.falls.get(key);
  // from the start again for a time before it: the same death seen twice (an undo, the replay)
  if (!fall || fall.t > t + STEP_ROUND) cut.falls.set(key, (fall = new Fall(cut.portrait.parts!, cut.portrait.height, entry)));
  return fall.at(t);
}
const STEP_ROUND = 1 / 200; // a fall asked for at t stands up to a step past it

/** A pose on the mosaic's grid: `ink`, the palette's number by mosaic pixel (-1: nothing), `on`, the piece each
 * sample is on (-1: none; a mosaic pixel's four are scale x scale), and `box`, the mosaic pixels the body and its border
 * are within: [left, top, right, bottom]. A frame has a few ms: everything below looks at the box alone. */
export interface Drawn {
  ink: Int8Array;
  on: Int8Array;
  box: Box;
}
type Box = [number, number, number, number];

/** The place of a sample (its column and row) in piece `p`, in the piece's pixels, not whole. */
function within(cut: Cut, p: Piece, pose: Pose, X: number, Y: number): [number, number] {
  const [c, s, x, y, rx, ry] = pose[p.name];
  const k = cut.size * cut.scale;
  const [a, b] = [X + 0.5 - (cut.ox * cut.scale + x * k), Y + 0.5 - (cut.oy * cut.scale + (y - FLOOR) * k)];
  return [c * a + s * b + rx * k - p.x, c * b - s * a + ry * k - p.y];
}

/** The sample a place in piece `p` (in its pixels) falls on: within()'s way back, as [column, row], not whole. */
function outOf(cut: Cut, p: Piece, pose: Pose): (u: number, v: number) => [number, number] {
  const [c, s, x, y, rx, ry] = pose[p.name];
  const k = cut.size * cut.scale;
  const [ox, oy] = [cut.ox * cut.scale + x * k, cut.oy * cut.scale + (y - FLOOR) * k];
  return (u, v) => {
    const [a, b] = [u + p.x - rx * k, v + p.y - ry * k];
    return [c * a - s * b + ox, s * a + c * b + oy];
  };
}

/** The mosaic of a pose. */
export function drawn(cut: Cut, pose: Pose): Drawn {
  const { w, h, scale, pieces } = cut;
  const [W, H] = [w * scale, h * scale];
  const digit = new Int8Array(W * H).fill(-1);
  const on = new Int8Array(W * H).fill(-1);
  const all = [W, H, 0, 0];
  pieces.forEach((p, i) => {
    const out = outOf(cut, p, pose);
    const corners = [out(0, 0), out(p.w, 0), out(0, p.h), out(p.w, p.h)];
    const [xs, ys] = [corners.map((q) => q[0]), corners.map((q) => q[1])];
    const [x0, x1] = [Math.max(0, Math.floor(Math.min(...xs))), Math.min(W, Math.ceil(Math.max(...xs)))];
    const [y0, y1] = [Math.max(0, Math.floor(Math.min(...ys))), Math.min(H, Math.ceil(Math.max(...ys)))];
    [all[0], all[1], all[2], all[3]] = [Math.min(all[0], x0), Math.min(all[1], y0), Math.max(all[2], x1), Math.max(all[3], y1)];
    // within(), a step at a time
    const [c, s] = pose[p.name];
    for (let Y = y0; Y < y1; Y++) {
      let [u, v] = within(cut, p, pose, x0, Y);
      for (let X = x0; X < x1; X++, u += c, v -= s) {
        if (u < 0 || v < 0 || u >= p.w || v >= p.h) continue;
        const d = p.px[(v | 0) * p.w + (u | 0)];
        if (d < 0) continue;
        digit[Y * W + X] = d;
        on[Y * W + X] = i;
      }
    }
  });
  const box: Box = [
    Math.max(0, Math.floor(all[0] / scale) - EDGE), Math.max(0, Math.floor(all[1] / scale) - EDGE),
    Math.min(w, Math.ceil(all[2] / scale) + EDGE), Math.min(h, Math.ceil(all[3] / scale) + EDGE),
  ];
  const ink = new Int8Array(w * h).fill(-1);
  const arm = new Uint8Array(w * h);
  const votes = new Uint8Array(16);
  for (let y = box[1]; y < box[3]; y++)
    for (let x = box[0]; x < box[2]; x++) {
      let hits = 0;
      let arms = 0;
      let best = -1;
      for (let k = 0; k < scale * scale; k++) {
        const i = (y * scale + ((k / scale) | 0)) * W + x * scale + (k % scale);
        const d = digit[i];
        if (d < 0) continue;
        if (!hits++) votes.fill(0);
        if (pieces[on[i]].arm) arms++;
        votes[d]++;
        if (best < 0 || votes[d] > votes[best]) best = d;
      }
      if (hits >= 2) ink[y * w + x] = best;
      if (arms >= 2) arm[y * w + x] = 1;
    }
  // an arm over the body: a pixel of shadow beside it, or skin on skin is one shape
  for (let y = Math.max(1, box[1]); y < Math.min(h - 1, box[3]); y++)
    for (let x = Math.max(1, box[0]); x < Math.min(w - 1, box[2]); x++) {
      const i = y * w + x;
      if (ink[i] >= 0 && !arm[i] && (arm[i - 1] || arm[i + 1] || arm[i - w] || arm[i + w])) ink[i] = cut.darker[ink[i]];
    }
  return { ink, on, box };
}

/** The drawn pixels grown by `by` every way, on a grid `pad` pixels wider on every side. */
function grown({ ink, box }: Drawn, w: number, h: number, by: number, pad: number): Uint8Array {
  const [W, H] = [w + 2 * pad, h + 2 * pad];
  const across = new Uint8Array(W * H);
  const out = new Uint8Array(W * H);
  for (let y = box[1]; y < box[3]; y++)
    for (let x = box[0]; x < box[2]; x++) {
      if (ink[y * w + x] < 0) continue;
      const row = (y + pad) * W;
      across.fill(1, row + Math.max(0, x + pad - by), row + Math.min(W, x + pad + by + 1));
    }
  const [x0, x1] = [Math.max(0, box[0] + pad - by), Math.min(W, box[2] + pad + by)];
  for (let y = box[1] + pad; y < box[3] + pad; y++)
    for (let x = x0; x < x1; x++)
      if (across[y * W + x]) for (let k = Math.max(0, y - by); k <= Math.min(H - 1, y + by); k++) out[k * W + x] = 1;
  return out;
}

/** A pose's pixels, PIXEL to a mosaic's: the palette's colours over the black rim, 0xRRGGBB + 1 (0: nothing). */
export function pixelsOf(cut: Cut, d: Drawn): Int32Array {
  const { w, h, inks } = cut;
  const [ink, box] = [d.ink, d.box];
  const rim = grown(d, w, h, RIM, 0);
  const W = w * PIXEL;
  const out = new Int32Array(W * h * PIXEL);
  for (let y = box[1]; y < box[3]; y++)
    for (let x = box[0]; x < box[2]; x++) {
      const i = y * w + x;
      if (!rim[i]) continue;
      const colour = (ink[i] < 0 ? 0 : inks[ink[i]]) + 1;
      const at = (y * W + x) * PIXEL;
      for (let k = 0; k < PIXEL; k++) out.fill(colour, at + k * W, at + k * W + PIXEL);
    }
  return out;
}

/** The piece each drawn pixel belongs to: its sample's, else (the rim, an edge) the nearest's. The pixels, and theirs. */
function owners(cut: Cut, on: Int8Array, pixels: Int32Array): [number[], Int8Array] {
  const W = cut.w * PIXEL;
  const near = [-1, 1, -W, W, -W - 1, -W + 1, W - 1, W + 1];
  const own = new Int8Array(on.length).fill(-1);
  const all: number[] = [];
  for (let i = 0; i < on.length; i++)
    if (on[i] >= 0 && pixels[i]) {
      own[i] = on[i];
      all.push(i);
    }
  let [from, to] = [0, all.length];
  for (let ring = 0; ring < OUT && from < to; ring++) {
    for (let k = from; k < to; k++)
      for (const step of near) {
        const j = all[k] + step;
        if (!pixels[j] || own[j] >= 0) continue;
        own[j] = own[all[k]];
        all.push(j);
      }
    [from, to] = [to, all.length];
  }
  return [all, own];
}

/** Where a sample (its number on the grid) is in a piece's stains, or -1 outside them. */
function spot(cut: Cut, p: Piece, pose: Pose, i: number): number {
  const W = cut.w * PIXEL;
  const [u, v] = within(cut, p, pose, i % W, Math.floor(i / W));
  return stainAt(p, Math.floor(u), Math.floor(v));
}

/** The number of a piece's pixel in its stains, or -1 outside them. */
function stainAt(p: Piece, u: number, v: number): number {
  const [x, y, w] = [u + OUT, v + OUT, p.w + 2 * OUT];
  return x < 0 || y < 0 || x >= w || y >= p.h + 2 * OUT ? -1 : y * w + x;
}

/** The stains of each piece: `stain` painted by the card's painter on the figure standing, as on a card of that portrait
 * (`key`: the fighter), and each stained pixel put on the piece it is on. */
export function stainsOf(cut: Cut, key: string, stain: Stain, make: MakeCanvas): Stains {
  const pose = new Fall(cut.portrait.parts!, cut.portrait.height, [1, "normal", 0, null]).pose();
  const d = drawn(cut, pose);
  const clean = pixelsOf(cut, d);
  const soiled = painted(cut, clean, key, stain, make);
  const [all, own] = owners(cut, d.on, clean);
  const [W, H] = [cut.w * PIXEL, cut.h * PIXEL];
  const stains = cut.pieces.map((p) => new Int32Array((p.w + 2 * OUT) * (p.h + 2 * OUT)));
  // each piece's pixel looks for its own on the picture (none is missed), then each of the picture's puts its colour
  cut.pieces.forEach((p, i) => {
    const out = outOf(cut, p, pose);
    for (let v = -OUT; v < p.h + OUT; v++)
      for (let u = -OUT; u < p.w + OUT; u++) {
        const [X, Y] = out(u + 0.5, v + 0.5).map(Math.floor);
        if (X >= 0 && Y >= 0 && X < W && Y < H && own[Y * W + X] === i) stains[i][stainAt(p, u, v)] = soiled[Y * W + X];
      }
  });
  for (const i of all) {
    const to = spot(cut, cut.pieces[own[i]], pose, i);
    if (to >= 0) stains[own[i]][to] = soiled[i];
  }
  return stains;
}

/** What the card's painter changes of the standing figure's pixels: the new colours, 0 where it leaves them. */
export function painted(cut: Cut, clean: Int32Array, key: string, stain: Stain, make: MakeCanvas): Int32Array {
  const side = portraitSide(cut.portrait);
  const [w, h] = [cut.w * PIXEL, cut.h * PIXEL];
  // the card's square on the body's canvas: the foot at its middle, the rim's width over its bottom
  const [x0, y0] = [cut.ox * PIXEL - side / 2, cut.oy * PIXEL - (side - RIM_PX)];
  const g = make(side, side).getContext("2d")!;
  const image = g.createImageData(side, side);
  const each = (fn: (card: number, body: number) => void) => {
    for (let y = Math.max(0, -y0); y < Math.min(side, h - y0); y++)
      for (let x = Math.max(0, -x0); x < Math.min(side, w - x0); x++) fn(4 * (y * side + x), (y + y0) * w + x + x0);
  };
  each((to, i) => put(image.data, to, clean[i]));
  g.putImageData(image, 0, 0);
  const before = g.getImageData(0, 0, side, side).data;
  stainGlyph(g, side, side, key, stain);
  const after = g.getImageData(0, 0, side, side).data;
  const out = new Int32Array(clean.length);
  each((at, i) => {
    if (clean[i] && [0, 1, 2].some((k) => after[at + k] !== before[at + k])) out[i] = ((after[at] << 16) | (after[at + 1] << 8) | after[at + 2]) + 1;
  });
  return out;
}

/** The stains over a pose's pixels, each where its piece is. */
export function soil(cut: Cut, pixels: Int32Array, d: Drawn, pose: Pose, stains: Stains): void {
  const [all, own] = owners(cut, d.on, pixels);
  for (const i of all) {
    const from = spot(cut, cut.pieces[own[i]], pose, i);
    if (from >= 0 && stains[own[i]][from]) pixels[i] = stains[own[i]][from];
  }
}

/** A colour (0xRRGGBB + 1; 0: nothing) on an image's bytes. */
function put(data: Uint8ClampedArray, to: number, colour: number): void {
  if (!colour) return;
  const c = colour - 1;
  data[to] = c >> 16;
  data[to + 1] = (c >> 8) & 255;
  data[to + 2] = c & 255;
  data[to + 3] = 255;
}

/** A canvas's pixels all set: `colour` gives put()'s colour of a column and row, asked for inside `box` alone. */
function fill(canvas: HTMLCanvasElement, box: Box, colour: (x: number, y: number) => number): void {
  const g = canvas.getContext("2d")!;
  const image = g.createImageData(canvas.width, canvas.height);
  for (let y = box[1]; y < box[3]; y++) for (let x = box[0]; x < box[2]; x++) put(image.data, 4 * (y * canvas.width + x), colour(x, y));
  g.putImageData(image, 0, 0);
}

/** A fighter's body, from the start of its fall to its rest: its picture, and its border for the side overlay. */
export class Body {
  readonly canvas: HTMLCanvasElement;
  readonly border: HTMLCanvasElement | null;
  still = false; // the picture is the pose at rest: nothing more to draw
  tip = 0; // how far the card has tipped (0: at its lean, 1: flat)
  middle: [number, number] = [0, 0]; // the body's middle from the figure's foot, in the canvas's pixels, y up
  private drawnAt = -1; // the fall's time the picture shows
  private readonly stains: Stains | null;

  constructor(
    readonly cut: Cut,
    readonly entry: FallEntry,
    key: string,
    stain: Stain | null,
    make: MakeCanvas,
    bordered: boolean,
  ) {
    const [w, h] = [cut.w * PIXEL, cut.h * PIXEL];
    this.canvas = make(w, h);
    this.border = bordered ? make(w + 2 * BORDER_PX, h + 2 * BORDER_PX) : null;
    this.stains = stain && stained(stain) ? stainsOf(cut, key, stain, make) : null;
  }

  /** The figure's foot on the canvas, in its pixels from the left and from the bottom. */
  get foot(): [number, number] {
    return [this.cut.ox * PIXEL, (this.cut.h - this.cut.oy) * PIXEL];
  }

  /** The pose at `t` seconds of the fall (Infinity: at rest) drawn; whether the picture changed. */
  draw(t: number): boolean {
    const { cut } = this;
    const fall = fallAt(cut, this.entry, Math.max(0, t));
    if (fall.t === this.drawnAt) return false;
    this.drawnAt = fall.t;
    this.still = fall.still;
    this.tip = fall.tip;
    // one killed lying lies where their card did, and the blow's shove shows
    const [x, y] = fall.flat ? [0, FLOOR / 2] : fall.middle();
    this.middle = [x * cut.size * PIXEL, (FLOOR - y) * cut.size * PIXEL];
    const pose = fall.pose();
    const d = drawn(cut, pose);
    const pixels = pixelsOf(cut, d);
    if (this.stains) soil(cut, pixels, d, pose, this.stains);
    const [W, box] = [cut.w * PIXEL, d.box.map((v) => v * PIXEL) as Box];
    fill(this.canvas, box, (x, y) => pixels[y * W + x]);
    if (this.border) {
      const pad = BORDER_PX / PIXEL; // the border's mosaic: this many more on each side, the box's own room for it
      const wide = cut.w + 2 * pad;
      const shape = grown(d, cut.w, cut.h, EDGE, pad);
      fill(this.border, [box[0], box[1], box[2] + 2 * BORDER_PX, box[3] + 2 * BORDER_PX], (x, y) => (shape[Math.floor(y / PIXEL) * wide + Math.floor(x / PIXEL)] ? 0x1000000 : 0));
    }
    return true;
  }
}
