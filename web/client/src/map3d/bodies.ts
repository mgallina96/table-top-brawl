// The picture of a fallen body (map-3d-ragdoll): the fall's pose (ragdoll.ts) drawn on a canvas, over the black rim and
// with the fighter's soil, as cards.ts draws the standing portrait. scene.ts places the canvas.
//
// The mosaic is made again for each pose, never turned: turning its pixels tears them. The portrait's parts are kept at
// twice the detail; a pixel of the mosaic takes four samples through the parts' inverse turns, is ink when two of them
// are on a part, and takes the commonest colour, so every pixel is one of the palette's. One sample is one pixel of the
// canvas (PORTRAIT_PX is 2).
//
// A garment (garments.ts) has no one turn: it is drawn a triangle of its net at a time, each with an inverse of its own.
// So a sample is on a facet, a piece with the inverse it was read through, and what follows a place of the body (the
// stains) works on parts and garments alike. The thighs a skirt covers aren't drawn: beside it a few of their pixels
// showed for a moment.
// So is the torso while its spine is bent (spine.ts), over a net of its own: a straight one is read as any part.
//
// The gore goes with the parts: the card's own painter (bloodied.ts) stains the starting pose, at the card's own size and
// seeded by the fighter, and each stained pixel is put on the part it covers (a rim's pixel on the part it rims). From
// then on a pose shows the stain where the part is: nothing slides, and what an arm hid at the start stays clean.
//
// Torn clothes (torn-clothes) are pieces with other ink (tears.ts, wornCut()): a hole in a part shows what is under it as its own
// ink, one in what hangs (HOLE) shows what is drawn behind it, or the garment's dark inside. A portrait with layers keeps the
// thighs under its skirt, and drops them only once the skirt is drawn, but for what its holes show.
//
// A fall that ends face down is drawn through the way the body turns over (Fall.way()): from edge on, its back's pieces.
//
// What a kill took off (dismemberment) has pictures of its own, each on a small canvas that follows its piece over the
// body's grid, and the body's is drawn without it; the raw ends are stains as the rest (wounds.ts), the blood on the
// floor a picture more (bleeding.ts).
import { BLOOD, stained, type Stain, type StainLook } from "../bloodied";
import type { MakeCanvas } from "../ground";
import { BORDER_PX, bodyRows, PORTRAIT_PX, portraitMosaic, portraitSide, RIM_PX, type Portrait } from "./cards";
import { soilCard } from "./cardsoil";
import { darkerOf, numbersOf } from "./inks";
import type { Garment, Grid, Net } from "./garments";
import { Bleeding, placeOf, type Spot } from "./bleeding";
import { airOf, chances, faceDown, Fall, firstOf, FLOOR, HALF, partsOff, type Back, type FallEntry, type Loose, type LostEntry, type Pose, type Affine } from "./ragdoll";
import { unbent, type Bent } from "./spine";
import { BELT, HOLE, type Clothes } from "./tears";
import type { Twitch } from "./twitch";
import { OUT, poolShades, wounded, type Slash } from "./wounds";

/** The mosaic a body is drawn on, for a figure FLOOR pixels tall (a taller one's grows with it), and the place on it of the figure's foot: room for the
 * farthest a heavy blow throws a hand (230 x 190 cut some off). */
const [WIDE, TALL, FOOT_X, FOOT_Y] = [290, 210, 145, 154];
const TRUNK_NET = [12, 6] as const; // the net a bent torso is drawn over, in rows and columns: with a garment's it is too coarse to curve
const FARTHER = 72; // ... and this much more on every side for one struck again where a first fall left them
/** The parts from the back to the front: the arms before the torso, or a hand peeks out from under the waist. The
 * garments go behind the legs or after the torso. */
const LEGS = ["left_lower_leg", "left_upper_leg", "right_lower_leg", "right_upper_leg"];
const ARMS = ["left_lower_arm", "left_upper_arm", "right_lower_arm", "right_upper_arm"];
const ABOVE = [...ARMS, "head"];
export { darkerOf };
export const PIXEL = PORTRAIT_PX;
const RIM = RIM_PX / PIXEL; // the rim and the border, in the mosaic's pixels
const EDGE = RIM + BORDER_PX / PIXEL;
const HID = 0.6; // a skirt hides at most this share of an upper leg,
const HIDDEN = 2 / 3; // ... and this share of what lies above its hem: the rest may show as it swings

/** What a piece is to the ones beside it: a leg (or what hangs behind the legs), what is before the torso and the legs,
 * and the rest of the body. */
type Layer = "leg" | "garment" | "body";

/** A piece read for drawing, a part or a garment: its place, its size, its palette numbers (-1: nothing). */
export interface Piece {
  name: string; // the part's ("": a garment)
  garment: number; // the garment's number (-1: a part)
  arm: boolean;
  hair?: boolean; // what hangs from the head down the back: named as the head, it comes off with it
  layer: Layer;
  x: number;
  y: number;
  w: number;
  h: number;
  px: Int8Array;
  veiled?: [from: number, to: number]; // its rows a skirt hides, unless they are seen through a hole (a portrait with layers)
  inside?: Int8Array; // a torn garment's own ink, whole: a hole with nothing behind it is that, dark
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
  bled: Map<string, Bleeding>; // ... and what they bled
  back: Cut | null; // the same seen from behind, in the front's own places (real-backs; null: the portrait has none)
}

const cuts = new WeakMap<Portrait, Cut>();

/** A portrait's Cut (null: it has no parts). */
export function cutOf(portrait: Portrait | undefined): Cut | null {
  if (!portrait?.parts) return null;
  let cut = cuts.get(portrait);
  if (cut) return cut;
  const size = bodyRows(portrait) / FLOOR;
  const colours = portrait.palette.length;
  const garments = portrait.parts.garments ?? [];
  const layered = !!portrait.parts.layers;
  const belt = Math.min(...garments.filter((g) => g.closed).map((g) => g.y)) + BELT;
  const part = (name: string, from: Back["pieces"] = portrait.parts!.pieces): Piece => {
    const arm = name.endsWith("arm");
    const p: Piece = { name, garment: -1, arm, layer: LEGS.includes(name) ? "leg" : "body", ...read(from[name], colours) };
    if (name.endsWith("upper_leg")) {
      const rows = hidden(p, garments);
      if (layered && rows > 0) p.veiled = [0, rows];
      else p.px.fill(-1, 0, rows * p.w);
    }
    if (layered && name === "torso" && belt < p.y + p.h) p.veiled = [Math.max(0, belt - p.y), p.h];
    return p;
  };
  const worn = (behind: boolean) =>
    garments.flatMap((g, i): Piece[] => (!!g.behind === behind ? [{ name: "", garment: i, arm: false, layer: behind ? "leg" : "garment", ...read(g, colours) }] : []));
  const pieces = [...worn(true), ...LEGS.map((n) => part(n)), part("torso"), ...worn(false), ...ABOVE.map((n) => part(n))];
  const inks = portrait.palette.map((c) => parseInt(c.slice(1), 16));
  const [w, h, ox, oy] = [WIDE, TALL, FOOT_X, FOOT_Y].map((v) => Math.round(v * size));
  cut = { portrait, pieces, scale: portrait.parts.scale, size, w, h, ox, oy, inks, darker: darkerOf(inks), falls: new Map(), bled: new Map(), back: null };
  const { back } = portrait.parts;
  if (back) cut.back = { ...cut, pieces: behind(back, (name) => part(name, back.pieces), colours), falls: new Map(), bled: new Map() };
  cuts.set(portrait, cut);
  return cut;
}

/** The Cut of a body in its clothes as they are now (null: whole): the same falls, other pictures. */
export function wornCut(cut: Cut, clothes: Clothes | null): Cut {
  if (!clothes) return cut;
  const { inks, own } = clothes;
  const side = (of: Cut, s: 0 | 1): Cut => ({
    ...of,
    inks,
    darker: own.darker,
    pieces: of.pieces.map((p): Piece => {
      const px = p.hair || (s === 0 && p.garment >= 0 && p.layer === "leg") ? null : clothes.shown(s, p.name, p.garment);
      return px ? { ...p, px, inside: p.garment < 0 ? undefined : p.px } : p;
    }),
  });
  return { ...side(cut, 0), back: cut.back && side(cut.back, 1) };
}

/** What a skirt hides, as it is drawn: the samples of the veiled rows under it, dropped once the skirt is drawn over them. */
export class Veil {
  private readonly on: Uint8Array | null;

  constructor(
    { pieces }: Cut,
    private readonly digit: Int8Array,
    private readonly facet: Int16Array,
  ) {
    this.on = pieces.some((p) => p.veiled) ? new Uint8Array(digit.length) : null;
  }

  /** The ink of a sample `q` whose piece's pixel (`at`, on the row `v`) is `ink`: through a hole what is there already (-1), or the
   * garment's dark inside. */
  ink(p: Piece, q: number, at: number, v: number, ink: number, darker: number[]): number {
    if (ink === HOLE) {
      if (this.on) this.on[q] = 0;
      if (this.digit[q] >= 0 || !p.inside || p.inside[at] < 0) return -1;
      return darker[darker[darker[p.inside[at]]]];
    }
    if (ink >= 0 && this.on) this.on[q] = p.veiled && v >= p.veiled[0] && v < p.veiled[1] ? 1 : 0;
    return ink;
  }

  /** The skirt is drawn: what it hides and doesn't cover goes. */
  drop(): void {
    if (this.on) for (let q = 0; q < this.on.length; q++) if (this.on[q]) this.digit[q] = this.facet[q] = -1;
    this.on?.fill(0);
  }
}

function read({ x, y, rows }: { x: number; y: number; rows: string[] }, colours: number): Pick<Piece, "x" | "y" | "w" | "h" | "px"> {
  return { x, y, w: rows[0].length, h: rows.length, px: numbersOf(rows, colours) };
}

/** The pieces of a back in the order they are seen: the arms under the torso, every garment over the legs (what hung behind
 * them too, a coat's outside), the hair over all. */
function behind(back: Back, part: (name: string) => Piece, colours: number): Piece[] {
  const garments = (back.garments ?? []).map((g, i): Piece => ({ name: "", garment: i, arm: false, layer: "garment", ...read(g, colours) }));
  const hair: Piece[] = back.hair ? [{ name: "head", garment: -1, arm: false, hair: true, layer: "body", ...read(back.hair, colours) }] : [];
  return [...[...ARMS, ...LEGS, "torso"].map(part), ...garments, part("head"), ...hair];
}

/** How many of an upper leg's rows a skirt hides. */
function hidden(leg: { y: number; h: number }, garments: Garment[]): number {
  const over = garments.filter((g) => g.closed).map((g) => (g.y + g.rows.length - leg.y) / leg.h);
  return Math.round(leg.h * Math.min(HID, Math.max(0, ...over) * HIDDEN));
}

/** The same Cut on a mosaic with more room round it. */
function roomier(cut: Cut): Cut {
  const more = Math.round(FARTHER * cut.size);
  return { ...cut, w: cut.w + 2 * more, h: cut.h + 2 * more, ox: cut.ox + more, oy: cut.oy + more };
}

/** The fall of `entry` at `t` seconds, `lost` cut from it, worked on from where it was last asked for (Infinity: at rest). */
export function fallAt(cut: Cut, entry: FallEntry, t: number, lost: LostEntry | null = null): Fall {
  const key = `${entry.join()}|${lost?.join() ?? ""}`;
  let fall = cut.falls.get(key);
  // from the start again for a time before it: the same death seen twice (an undo, the replay)
  if (!fall || fall.t > t + STEP_ROUND) cut.falls.set(key, (fall = new Fall(cut.portrait.parts!, bodyRows(cut.portrait), entry, lost)));
  return fall.at(t);
}
/** The blood of that fall at `t` seconds, as fallAt(): the fall is worked on with it. */
export function bledAt(cut: Cut, entry: FallEntry, t: number, lost: LostEntry): Bleeding {
  const key = `${entry.join()}|${lost.join()}`;
  let bled = cut.bled.get(key);
  const [air, landed] = [airOf(entry), Math.max(0, t - airOf(entry))]; // nothing bleeds on the way down: it is the landing's floor
  if (!bled || bled.t > landed + STEP_ROUND) cut.bled.set(key, (bled = new Bleeding(entry)));
  return bled.at(landed, (then) => fallAt(cut, entry, air + then, lost));
}
/** That fall by itself, from its start. */
export const fallOf = (cut: Cut, entry: FallEntry, lost: LostEntry | null): Fall => new Fall(cut.portrait.parts!, bodyRows(cut.portrait), entry, lost);
const STEP_ROUND = 1 / 200; // a fall asked for at t stands up to a step past it

/** Where a pose shows a piece, the whole of a part or a triangle of a garment: the piece's number, and the way from a
 * place on the samples' grid to one in the piece's pixels, [a, b, c, d, e, f]: (a x + b y + c, d x + e y + f). */
export interface Facet {
  piece: number;
  back: Affine;
}

/** A pose on the mosaic's grid: `ink`, the palette's number by mosaic pixel (-1: nothing), `on`, the facet each
 * sample is on (-1: none; a mosaic pixel's four are scale x scale), and `box`, the mosaic pixels the body and its border
 * are within: [left, top, right, bottom]. A frame has a few ms: everything below looks at the box alone. */
export interface Drawn {
  ink: Int8Array;
  on: Int16Array;
  facets: Facet[];
  box: Box;
}
export type Box = [number, number, number, number];

/** `way`, from the fall's plane to the card's, on the samples' grid. */
function wayOnGrid(cut: Cut, [a, b, c, d, e, f]: Affine): Affine {
  const k = cut.size * cut.scale;
  const [ox, oy] = [cut.ox * cut.scale, cut.oy * cut.scale - FLOOR * k]; // the plane's zero
  return [a, b, ox + c * k - a * ox - b * oy, d, e, oy + f * k - d * ox - e * oy];
}

/** `first`, then `then`. */
function through([a, b, c, d, e, f]: Affine, [A, B, C, D, E, F]: Affine): Affine {
  return [A * a + B * d, A * b + B * e, A * c + B * f + C, D * a + E * d, D * b + E * e, D * c + E * f + F];
}

/** The way back. */
function inverse([a, b, c, d, e, f]: Affine): Affine {
  const area = a * e - b * d;
  return [e / area, -b / area, (b * f - c * e) / area, -d / area, a / area, (c * d - a * f) / area];
}

/** The way from the samples' grid into part `p`. */
function partBack(cut: Cut, p: Piece, pose: Pose): Affine {
  const [c, s, x, y, rx, ry] = pose[p.name];
  const k = cut.size * cut.scale;
  const [ox, oy] = [cut.ox * cut.scale + x * k, cut.oy * cut.scale + (y - FLOOR) * k];
  return [c, s, rx * k - p.x - c * ox - s * oy, -s, c, ry * k - p.y + s * ox - c * oy];
}

/** The place of a sample (its column and row) in the piece of a facet, in the piece's pixels, not whole. */
function within([a, b, c, d, e, f]: Affine, X: number, Y: number): [number, number] {
  const [x, y] = [X + 0.5, Y + 0.5];
  return [a * x + b * y + c, d * x + e * y + f];
}

/** Where a net's point is on the samples' grid. */
function onGrid(cut: Cut, q: { x: number; y: number }): [number, number] {
  const k = cut.size * cut.scale;
  return [cut.ox * cut.scale + q.x * k, cut.oy * cut.scale + (q.y - FLOOR) * k];
}

/** The net a bent torso `p` is drawn over: `place` says where each place of the T-pose is. */
function trunkNet(cut: Cut, p: Piece, place: NonNullable<Bent["torso"]>): Grid {
  const k = cut.size * cut.scale;
  const [rows, cols] = TRUNK_NET;
  const points: Grid["points"] = [];
  for (let i = 0; i <= rows; i++)
    for (let j = 0; j <= cols; j++) {
      const [x, y] = place((p.x + (p.w * j) / cols) / k, (p.y + (p.h * i) / rows) / k);
      points.push({ x, y });
    }
  return { points, rows, cols };
}

/** A net's triangles: two to each of its patches, each its corners on the samples' grid and the way back into the
 * piece's pixels; one with no area has none (null). */
function triangles(cut: Cut, p: Piece, net: Grid, way: Affine | null): ({ corners: [number, number][]; back: Affine } | null)[] {
  const out: ({ corners: [number, number][]; back: Affine } | null)[] = [];
  const { rows, cols } = net;
  const at = net.points.map((q) => {
    const [x, y] = onGrid(cut, q);
    return way ? ([way[0] * x + way[1] * y + way[2], way[3] * x + way[4] * y + way[5]] as [number, number]) : ([x, y] as [number, number]);
  });
  for (let i = 0; i < rows; i++)
    for (let j = 0; j < cols; j++)
      for (const half of [0, 1]) {
        // the first from the patch's top left corner, the second from its bottom right one
        const [r, c, way] = half ? [i + 1, j + 1, -1] : [i, j, 1];
        const [o, across, down] = [at[r * (cols + 1) + c], at[r * (cols + 1) + c + way], at[(r + way) * (cols + 1) + c]];
        const [bx, by, dx, dy] = [across[0] - o[0], across[1] - o[1], down[0] - o[0], down[1] - o[1]];
        const area = bx * dy - by * dx;
        if (Math.abs(area) < 1e-6) {
          out.push(null);
          continue;
        }
        const [u, v] = [(way * p.w) / cols / area, (way * p.h) / rows / area]; // a patch's sides in the piece's pixels
        out.push({
          corners: [o, across, down],
          back: [
            u * dy, -u * dx, (p.w * c) / cols - u * (dy * o[0] - dx * o[1]),
            -v * by, v * bx, (p.h * r) / rows + v * (by * o[0] - bx * o[1]),
          ],
        });
      }
  return out;
}

/** The sample a place in a garment (in its pixels) falls on, as outOf(): through the triangle it is in, or the nearest
 * one's when it is outside. */
function outOfNet(cut: Cut, p: Piece, net: Grid): (u: number, v: number) => [number, number] {
  const { rows, cols } = net;
  const at = net.points.map((q) => onGrid(cut, q));
  return (u, v) => {
    const [x, y] = [(u / p.w) * cols, (v / p.h) * rows];
    const [j, i] = [Math.min(cols - 1, Math.max(0, Math.floor(x))), Math.min(rows - 1, Math.max(0, Math.floor(y)))];
    const [r, c, way] = x - j + (y - i) > 1 ? [i + 1, j + 1, -1] : [i, j, 1];
    const [o, across, down] = [at[r * (cols + 1) + c], at[r * (cols + 1) + c + way], at[(r + way) * (cols + 1) + c]];
    const [s, t] = [(x - c) * way, (y - r) * way];
    return [o[0] + s * (across[0] - o[0]) + t * (down[0] - o[0]), o[1] + s * (across[1] - o[1]) + t * (down[1] - o[1])];
  };
}

/** The sample a place in part `p` (in its pixels) falls on: within()'s way back, as [column, row], not whole. */
function outOf(cut: Cut, p: Piece, pose: Pose): (u: number, v: number) => [number, number] {
  const [c, s, x, y, rx, ry] = pose[p.name];
  const k = cut.size * cut.scale;
  const [ox, oy] = [cut.ox * cut.scale + x * k, cut.oy * cut.scale + (y - FLOOR) * k];
  return (u, v) => {
    const [a, b] = [u + p.x - rx * k, v + p.y - ry * k];
    return [c * a - s * b + ox, s * a + c * b + oy];
  };
}

/** The number of the last garment over the legs (-1: none). */
export const lastGarment = (pieces: Piece[]): number => pieces.reduce((n, p, i) => (p.layer === "garment" ? i : n), -1);

/** The mosaic of a pose, with the garments' `nets` (a fall's, at the pose's time); `torso`: where a bent one's places are;
 * `over`: the way the body turns over (Fall.way(); null: it doesn't). */
export function drawn(cut: Cut, pose: Pose, nets: Net[] = [], torso: Bent["torso"] = null, over: Affine | null = null): Drawn {
  const way = over && wayOnGrid(cut, over);
  const undo = way && inverse(way);
  const { w, h, scale, pieces } = cut;
  const [W, H] = [w * scale, h * scale];
  const digit = new Int8Array(W * H).fill(-1);
  const on = new Int16Array(W * H).fill(-1);
  const facets: Facet[] = [];
  const all = [W, H, 0, 0];
  // the samples within these corners: a box, counted in `all`
  const around = (corners: [number, number][]): Box => {
    const [xs, ys] = [corners.map((q) => q[0]), corners.map((q) => q[1])];
    const [x0, x1] = [Math.max(0, Math.floor(Math.min(...xs))), Math.min(W, Math.ceil(Math.max(...xs)))];
    const [y0, y1] = [Math.max(0, Math.floor(Math.min(...ys))), Math.min(H, Math.ceil(Math.max(...ys)))];
    [all[0], all[1], all[2], all[3]] = [Math.min(all[0], x0), Math.min(all[1], y0), Math.max(all[2], x1), Math.max(all[3], y1)];
    return [x0, y0, x1, y1];
  };
  const veil = new Veil(cut, digit, on);
  const last = lastGarment(pieces);
  pieces.forEach((p, i) => {
    if (i === last + 1) veil.drop();
    const curved = p.name === "torso" && torso;
    if (p.garment >= 0 || curved) {
      const net = curved ? trunkNet(cut, p, curved) : nets[p.garment];
      for (const t of net ? triangles(cut, p, net, way) : []) {
        if (!t) continue;
        const [x0, y0, x1, y1] = around(t.corners);
        const [a, b, c, d, e, f] = t.back;
        const [[ox, oy], across, down] = t.corners;
        const [bx, by, dx, dy] = [across[0] - ox, across[1] - oy, down[0] - ox, down[1] - oy];
        const area = bx * dy - by * dx;
        for (let Y = y0; Y < y1; Y++)
          for (let X = x0; X < x1; X++) {
            const [x, y] = [X + 0.5, Y + 0.5];
            const s1 = ((x - ox) * dy - (y - oy) * dx) / area;
            const s2 = ((y - oy) * bx - (x - ox) * by) / area;
            if (s1 < -1e-6 || s2 < -1e-6 || s1 + s2 > 1 + 1e-6) continue; // a hair wide: no gap between two triangles
            const u = Math.min(p.w - 1, Math.max(0, Math.floor(a * x + b * y + c)));
            const v = Math.min(p.h - 1, Math.max(0, Math.floor(d * x + e * y + f)));
            const ink = veil.ink(p, Y * W + X, v * p.w + u, v, p.px[v * p.w + u], cut.darker);
            if (ink < 0) continue;
            digit[Y * W + X] = ink;
            on[Y * W + X] = facets.length;
          }
        facets.push({ piece: i, back: t.back });
      }
      return;
    }
    const flat = outOf(cut, p, pose);
    const out = (u: number, v: number): [number, number] => {
      const [x, y] = flat(u, v);
      return way ? [way[0] * x + way[1] * y + way[2], way[3] * x + way[4] * y + way[5]] : [x, y];
    };
    const [x0, y0, x1, y1] = around([out(0, 0), out(p.w, 0), out(0, p.h), out(p.w, p.h)]);
    const own = partBack(cut, p, pose);
    const back = undo ? through(undo, own) : own;
    // within(), a step at a time
    const [du, , , dv] = back;
    for (let Y = y0; Y < y1; Y++) {
      let [u, v] = within(back, x0, Y);
      for (let X = x0; X < x1; X++, u += du, v += dv) {
        if (u < 0 || v < 0 || u >= p.w || v >= p.h) continue;
        const d = veil.ink(p, Y * W + X, (v | 0) * p.w + (u | 0), v | 0, p.px[(v | 0) * p.w + (u | 0)], cut.darker);
        if (d < 0) continue;
        digit[Y * W + X] = d;
        on[Y * W + X] = facets.length;
      }
    }
    facets.push({ piece: i, back });
  });
  return mosaic(cut, digit, on, facets, all, nets.length > 0);
}

/** The mosaic of what was read on the samples' grid: `digit`, each sample's palette number, `on`, the facet it is on, within
 * `all` (samples); `worn`: a garment hangs over the legs. */
export function mosaic(cut: Cut, digit: Int8Array, on: Int16Array, facets: Facet[], all: number[], worn: boolean): Drawn {
  const { w, h, scale, pieces } = cut;
  const W = w * scale;
  const box: Box = [
    Math.max(0, Math.floor(all[0] / scale) - EDGE), Math.max(0, Math.floor(all[1] / scale) - EDGE),
    Math.min(w, Math.ceil(all[2] / scale) + EDGE), Math.min(h, Math.ceil(all[3] / scale) + EDGE),
  ];
  const ink = new Int8Array(w * h).fill(-1);
  const arm = new Uint8Array(w * h);
  const garment = new Uint8Array(w * h); // before the legs
  const leg = new Uint8Array(w * h); // nothing but legs
  const votes = new Uint8Array(cut.inks.length);
  for (let y = box[1]; y < box[3]; y++)
    for (let x = box[0]; x < box[2]; x++) {
      let hits = 0;
      let arms = 0;
      let cloth = 0;
      let bodies = 0;
      let best = -1;
      for (let k = 0; k < scale * scale; k++) {
        const i = (y * scale + ((k / scale) | 0)) * W + x * scale + (k % scale);
        const d = digit[i];
        if (d < 0) continue;
        if (!hits++) votes.fill(0);
        const p = pieces[facets[on[i]].piece];
        if (p.arm) arms++;
        if (p.layer === "garment") cloth++;
        else if (p.layer === "body") bodies++;
        votes[d]++;
        if (best < 0 || votes[d] > votes[best]) best = d;
      }
      if (hits >= 2) ink[y * w + x] = best;
      if (arms >= 2) arm[y * w + x] = 1;
      if (hits >= 2 && cloth >= 2) garment[y * w + x] = 1;
      else if (hits >= 2 && !bodies) leg[y * w + x] = 1;
    }
  // a garment's edge over a leg: a pixel of shadow beside it
  if (worn)
    for (let y = Math.max(1, box[1]); y < Math.min(h - 1, box[3]); y++)
      for (let x = Math.max(1, box[0]); x < Math.min(w - 1, box[2]); x++) {
        const i = y * w + x;
        if (leg[i] && (garment[i - 1] || garment[i + 1] || garment[i - w] || garment[i + w])) ink[i] = cut.darker[ink[i]];
      }
  // an arm over the body: a pixel of shadow beside it, or skin on skin is one shape
  for (let y = Math.max(1, box[1]); y < Math.min(h - 1, box[3]); y++)
    for (let x = Math.max(1, box[0]); x < Math.min(w - 1, box[2]); x++) {
      const i = y * w + x;
      if (ink[i] >= 0 && !arm[i] && (arm[i - 1] || arm[i + 1] || arm[i - w] || arm[i + w])) ink[i] = cut.darker[ink[i]];
    }
  return { ink, on, facets, box };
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

/** The facet each drawn pixel belongs to: its sample's, else (the rim, an edge) the nearest's. The pixels, and theirs. */
function owners(cut: Cut, on: Int16Array, pixels: Int32Array): [number[], Int16Array] {
  const W = cut.w * PIXEL;
  const near = [-1, 1, -W, W, -W - 1, -W + 1, W - 1, W + 1];
  const own = new Int16Array(on.length).fill(-1);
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

/** Where a sample (its number on the grid) of a facet is in the stains of the facet's piece, or -1 outside them. */
function spot(cut: Cut, { piece, back }: Facet, i: number): number {
  const W = cut.w * PIXEL;
  const [u, v] = within(back, i % W, Math.floor(i / W));
  return stainAt(cut.pieces[piece], Math.floor(u), Math.floor(v));
}

/** The number of a piece's pixel in its stains, or -1 outside them. */
function stainAt(p: Piece, u: number, v: number): number {
  const [x, y, w] = [u + OUT, v + OUT, p.w + 2 * OUT];
  return x < 0 || y < 0 || x >= w || y >= p.h + 2 * OUT ? -1 : y * w + x;
}

/** The stains of each piece: `stain` painted by the card's painter on the figure standing, as on a card of that portrait
 * (`key`: the fighter), and each stained pixel put on the piece it is on. What a garment hides at the start stays clean.
 * `entry`: the fall whose garments they are (a skirt's width is its own). */
export function stainsOf(cut: Cut, key: string, stain: Stain, make: MakeCanvas, entry: FallEntry = [1, "normal", 0, [0, 0], true, [3, 3, 3, 3]]): Stains {
  // one downed, then killed, keeps the stains and the garments of the first fall; the figure stands, whatever it fell from
  const [side, force, seed, push, , room] = firstOf(entry);
  const parts = cut.portrait.parts!;
  const fall = new Fall(parts, bodyRows(cut.portrait), [faceDown(parts, entry) ? -side : side, force, seed, push, true, room], null, false); // its garments mirrored as that fall's, itself as the card has it
  const pose = fall.pose();
  const d = drawn(cut, pose, fall.nets);
  const clean = pixelsOf(cut, d);
  const soiled = painted(cut, clean, key, stain, make);
  const [all, own] = owners(cut, d.on, clean);
  const [W, H] = [cut.w * PIXEL, cut.h * PIXEL];
  const stains = cut.pieces.map((p) => new Int32Array((p.w + 2 * OUT) * (p.h + 2 * OUT)));
  // each piece's pixel looks for its own on the picture (none is missed), then each of the picture's puts its colour
  cut.pieces.forEach((p, i) => {
    const out = p.garment < 0 ? outOf(cut, p, pose) : outOfNet(cut, p, fall.nets[p.garment]);
    for (let v = -OUT; v < p.h + OUT; v++)
      for (let u = -OUT; u < p.w + OUT; u++) {
        const [X, Y] = out(u + 0.5, v + 0.5).map(Math.floor);
        if (X < 0 || Y < 0 || X >= W || Y >= H) continue;
        const f = own[Y * W + X];
        if (f >= 0 && d.facets[f].piece === i) stains[i][stainAt(p, u, v)] = soiled[Y * W + X];
      }
  });
  for (const i of all) {
    const facet = d.facets[own[i]];
    const to = spot(cut, facet, i);
    if (to >= 0) stains[facet.piece][to] = soiled[i];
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
  soilCard(g, side, side, key, stain, portraitMosaic(cut.portrait, Math.abs(x0) % PIXEL, Math.abs(y0) % PIXEL));
  const after = g.getImageData(0, 0, side, side).data;
  const out = new Int32Array(clean.length);
  each((at, i) => {
    if (clean[i] && [0, 1, 2].some((k) => after[at + k] !== before[at + k])) out[i] = ((after[at] << 16) | (after[at + 1] << 8) | after[at + 2]) + 1;
  });
  return out;
}

/** The stains over a pose's pixels, each where its piece is. */
export function soil(cut: Cut, pixels: Int32Array, d: Drawn, stains: Stains): void {
  const [all, own] = owners(cut, d.on, pixels);
  for (const i of all) {
    const facet = d.facets[own[i]];
    const from = spot(cut, facet, i);
    if (from >= 0 && stains[facet.piece][from]) pixels[i] = stains[facet.piece][from];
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

/** What of a body's pose its pictures and the hand take. */
export type Shown = ReturnType<typeof unbent> & Partial<Pick<Bent, "along">>;

/** One picture of a body: the whole of what lies there, or a piece that came off it. */
export class Picture {
  readonly canvas: HTMLCanvasElement;
  readonly border: HTMLCanvasElement | null;
  lift = 0; // a piece's height over the body's plane, in the canvas's pixels
  over: Spot = [0, 0, 0]; // ... and where its middle is over the map

  constructor(
    readonly cut: Cut, // its pieces alone, on its own canvas
    readonly stains: Stains | null,
    make: MakeCanvas,
    bordered: boolean,
    readonly loose: Loose | null = null, // the piece it is (null: the body)
    readonly stainsBehind: Stains | null = null, // its back's (`cut.back`)
  ) {
    const [w, h] = [cut.w * PIXEL, cut.h * PIXEL];
    this.canvas = make(w, h);
    this.border = bordered ? make(w + 2 * BORDER_PX, h + 2 * BORDER_PX) : null;
  }

  /** The figure's foot on the canvas, in its pixels from the left and from the bottom: where the canvas is, as it follows
   * a piece. */
  get foot(): [number, number] {
    return [this.cut.ox * PIXEL, (this.cut.h - this.cut.oy) * PIXEL];
  }

  /** The fall now, drawn as its pose is bent, from the side it shows. */
  paint(fall: Fall, { pose, nets, points, torso }: Shown): void {
    const { cut, loose } = this;
    const behind = fall.shows < 0 ? cut.back : null;
    if (loose) {
      const middle = [0, 1].map((i) => loose.keys.reduce((s, k) => s + (i ? points[k].y : points[k].x), 0) / loose.keys.length);
      const [x, y] = fall.place(middle[0], middle[1], loose);
      cut.ox = Math.round(cut.w / 2 - x * cut.size);
      cut.oy = Math.round(cut.h / 2 - (y - FLOOR) * cut.size);
      this.lift = fall.lift(loose) * cut.size * PIXEL;
      this.over = placeOf(fall, x, y, fall.lift(loose));
    }
    if (behind) [behind.ox, behind.oy] = [cut.ox, cut.oy];
    const side = behind ?? cut;
    paintOn(side, drawn(side, pose, nets, torso, fall.way(loose)), behind ? this.stainsBehind : this.stains, this.canvas, this.border);
  }
}

/** A pose on its canvas, soiled by `stains`, and its outline on `border`'s (as wide, or so much wider on each side). */
export function paintOn(cut: Cut, d: Drawn, stains: Stains | null, canvas: HTMLCanvasElement, border: HTMLCanvasElement | null): void {
  const pixels = pixelsOf(cut, d);
  if (stains) soil(cut, pixels, d, stains);
  const [W, box] = [cut.w * PIXEL, d.box.map((v) => v * PIXEL) as Box];
  fill(canvas, box, (x, y) => pixels[y * W + x]);
  if (!border) return;
  const wide = border.width / PIXEL;
  const pad = (wide - cut.w) / 2; // the border's mosaic: this many more on each side, the box's own room for it
  const shape = grown(d, cut.w, cut.h, EDGE, pad);
  fill(border, [box[0], box[1], box[2] + 2 * pad * PIXEL, box[3] + 2 * pad * PIXEL], (x, y) => (shape[Math.floor(y / PIXEL) * wide + Math.floor(x / PIXEL)] ? 0x1000000 : 0));
}

/** Half the side of a canvas that holds a piece however it turns, in the mosaic's pixels: its farthest pixel from its
 * middle in the T-pose, its limbs out straight (half a body's middle moves with its arms: a fifth more). */
function reachOf(cut: Cut, pieces: Piece[], loose: Loose, rest: Fall["rest"]): number {
  const middle = [0, 1].map((i) => loose.keys.reduce((s, k) => s + rest[k][i], 0) / loose.keys.length);
  const k = cut.size * cut.scale;
  let far = 0;
  for (const p of pieces)
    for (let i = 0; i < p.px.length; i++)
      if (p.px[i] >= 0) far = Math.max(far, Math.hypot(((i % p.w) + p.x) / k - middle[0], (Math.floor(i / p.w) + p.y) / k - middle[1]));
  return Math.ceil(far * cut.size * (loose.root === HALF ? 1.2 : 1)) + EDGE + 2;
}

/** A fighter's body, from the start of its fall to its rest: its picture, and its border for the side overlay; with what
 * a kill took off it, the pieces' and the blood's on the floor. */
export class Body extends Picture {
  still = false; // the picture is the pose at rest, and nothing bleeds any more: nothing more to draw
  landed = true; // it is on the floor it ends on, or falls about there (false: in the air between two levels)
  limp = true; // the body itself still moves, or a piece of it, whatever bleeds
  tip = 0; // how far the card has tipped (0: at its lean, 1: flat)
  pitch = 0; // how far the card is tipped up from flat in the air (Fall.pitch)
  carry = 0; // how far the fall has carried the card's foot south, in the canvas's pixels
  readonly pieces: Picture[];
  bled: Bleeding | null = null;
  shown: Shown | null = null; // the pose its picture shows
  readonly shades: number[]; // the blood's colours, 0xRRGGBB
  private drawnAt = -1; // the fall's time the picture shows

  readonly whole: Cut;

  constructor(
    cut: Cut,
    readonly entry: FallEntry,
    key: string,
    stain: Stain | null,
    make: MakeCanvas,
    bordered: boolean,
    readonly lost: LostEntry | null = null,
    look: StainLook = BLOOD,
    readonly own: Twitch | null = null, // what it does by itself (map-3d-ragdoll; null: nothing)
  ) {
    const whole = entry[6] ? roomier(cut) : cut;
    const off = partsOff(whole.portrait.parts!, lost);
    const soiled = stain && stained(stain) ? stainsOf(whole, key, stain, make, entry) : null;
    const { loose, rest } = off.length ? new Fall(whole.portrait.parts!, bodyRows(whole.portrait), entry, lost) : { loose: [], rest: {} };
    const slashes = new Map<string, Slash>(); // each cut is one, seen from its two sides
    const side = (cut: Cut, soiled: Stains | null) => {
      const clean = () => cut.pieces.map((p) => new Int32Array((p.w + 2 * OUT) * (p.h + 2 * OUT)));
      const now = off.length ? wounded(cut, soiled ?? clean(), off, lost![0], look, entry[2], rest, slashes) : { pieces: cut.pieces, stains: soiled };
      return (own: (name: string) => boolean): [Piece[], Stains | null] => {
        const kept = now.pieces.map((p, i) => ({ p, i })).filter(({ p }) => own(p.name));
        return [kept.map(({ p }) => p), now.stains && kept.map(({ i }) => now.stains![i])];
      };
    };
    const some = side(whole, soiled);
    const back = whole.back;
    const others = back && side(back, soiled && stainsOf(back, `${key} behind`, stain!, make, entry));
    /** The Cut of the pieces it `own`s on a canvas so big, with its back's; their stains; the back's. */
    const picked = (own: (name: string) => boolean, size: (its: Piece[]) => Partial<Cut> = () => ({})): [Cut, Stains | null, Stains | null] => {
      const [its, theirs] = some(own);
      const [seen, soil] = others?.(own) ?? [[], null];
      const cut = { ...whole, pieces: its, ...size(its) };
      if (back) cut.back = { ...cut, pieces: seen, back: null };
      return [cut, theirs, soil];
    };
    const [left, stains, stainsBehind] = picked((name) => !loose.some((l) => l.parts.includes(name)));
    super(left, stains, make, bordered, null, stainsBehind);
    this.whole = whole;
    this.pieces = loose.map((l) => {
      const [its, theirs, seen] = picked((name) => l.parts.includes(name), (parts) => {
        const across = 2 * reachOf(whole, parts, l, rest);
        return { w: across, h: across };
      });
      return new Picture(its, theirs, make, bordered, l, seen);
    });
    this.shades = poolShades(look);
  }

  /** The parts with a stain of `blood` on them (map-3d-smears); a garment's is on those it covers. */
  bloodied(key: string, blood: Stain, make: MakeCanvas): Set<string> {
    const stains = stainsOf(this.whole, key, blood, make, this.entry);
    return new Set(this.whole.pieces.flatMap((p, i) => (!stains[i].some((v) => v) ? [] : p.garment < 0 ? [p.name] : ["torso", "left_upper_leg", "right_upper_leg"])));
  }

  /** One of the fall's units, in the canvas's pixels. */
  get unit(): number {
    return this.whole.size * PIXEL;
  }

  /** Killed lying: how far over the picture's foot the middle of the card they lay on is, in the canvas's pixels; null:
   * killed standing. */
  get lay(): number | null {
    return this.entry[4] ? null : (FLOOR / 2) * this.unit;
  }

  /** The pose at `t` seconds of the fall (Infinity: at rest) drawn, with its pieces and its blood; whether anything
   * changed. `now`: the page's clock (ms), which its own movements go by once it lies. */
  draw(t: number, now = 0): boolean {
    const { whole, entry, lost } = this;
    const bled = this.pieces.length > 0 && this.bleed(Math.max(0, t));
    const fall = fallAt(whole, entry, Math.max(0, t), lost);
    const was = this.still;
    this.landed = fall.since >= 0;
    this.limp = !fall.still;
    this.still = fall.still && (this.bled?.done ?? true);
    if (fall.t === this.drawnAt) return bled || this.still !== was;
    this.drawnAt = fall.t;
    this.tip = fall.tip;
    this.pitch = fall.pitch;
    this.carry = fall.carry * this.unit;
    this.shown = this.own?.pose(fall, now) ?? unbent(fall);
    for (const picture of [this, ...this.pieces]) picture.paint(fall, this.shown);
    return true;
  }

  /** At rest: the picture its own movements have it in at `now`, drawn. The pieces that came off lie still. */
  stir(now: number): void {
    const { whole, entry, lost, own } = this;
    const fall = fallAt(whole, entry, Infinity, lost);
    this.shown = own!.pose(fall, now);
    own!.pictures++;
    this.paint(fall, this.shown);
  }

  /** The blood at `t` seconds worked out; whether it went on. */
  private bleed(t: number): boolean {
    const was = this.bled?.t;
    this.bled = bledAt(this.whole, this.entry, t, this.lost!);
    return this.bled.t !== was;
  }
}
