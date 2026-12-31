// What a fighter's hits did to their clothes (torn-clothes): their rips (engine/rips.py), worked out into the pixels each
// garment of their portrait's layers lost and the marks round them, and into the pictures of the card and the body.
//
// Every place is a pixel of the T-pose, the front's on both sides, so the card, the fall and the dragged body show the same
// tears; the card's pixels are brought there along its bones. A rip has an order of its places, from its seed and its HP
// alone, and `tearing` says how many of them give: more of either makes the same hole larger. The numbers were approved by
// eye by the user (openspec: torn-clothes, design.md): port them, don't tune them.
//
// Two limits hold whatever comes in: the innermost layer never tears, and no garment loses more than MOST of a side.
//
// No clock and no Math.random. The shoes' line is here too: under it the first layer is the shoe while that is on, and the
// next layer once it is off, which later rips tear as anywhere else (shoes.ts says when a shoe comes off).
import { BLOOD, type StainLook } from "../bloodied";
import { darkerOf, edgesOf, light, numbersOf, shadesOf } from "./inks";
import { BONES, type Parts } from "./ragdoll";
import { FEET, knocked, type Knock } from "./shoes";

/** A rip as the map node's `rips` has it: the damage type, the HP, the seed, the part of the body, "front" or "back", and the
 * cell they stood on (null: none here). */
export type Rip = [kind: string, hp: number, seed: number, part: string, side: string, cell: [number, number] | null];

/** What a card's clothes are drawn from: its fighter's rips, the settings (`tearing`, `shoes_slip`), whether the marks show
 * (the gore flag), and the shoes that worked loose in the hand (left, right). */
export interface Torn {
  rips: Rip[];
  tearing: number;
  slip: number;
  gore: boolean;
  bare: [boolean, boolean];
}

/** The portrait, as far as the clothes need it (cards.ts's). */
interface Picture {
  width: number;
  height: number;
  palette: string[];
  rows: string[];
  parts?: Parts;
}

export const HOLE = -2; // a hole in what hangs: what is behind it shows
export const MOST = 0.4; // no garment loses more than this share of a side, however much it is hit
export const [TEARING, SLIP] = [2, 1]; // the settings, not sent
const EACH = 34; // the pixels a point of damage tears at `tearing` 1
const SHARE: Record<string, number> = { slashing: 1, piercing: 0.4, blunt: 0.3, fire: 1.5, acid: 1.25 }; // ... each kind's share of that
const DEEPER = 0.4; // the middle of a rip, this share of it, goes through the next garment too
const THROUGH = { from: 5, size: 0.4 }; // a stab of so many HP comes out behind, so large
const GROWS: Record<string, number> = { slashing: 10, blunt: 40 }; // up to so many HP their shape grows with them
const SPAN = 70; // a rip reaches at most this far, in the parts' pixels
const BRUISED = 3; // a fist in the face draws blood from so many HP
const RING = { char: [0.92, 1.35], singe: 0.6, acid: [0.9, 1.15] }; // the marks round a hole, as shares of its pixels
/** What a rip leaves about it (the marks' grid): and the inks the palette has for them after its own. */
const [WET, CHARRED, SINGED, ETCHED, SCUFFED] = [1, 2, 3, 4, 5];
const BLOODS = [0x4d0a0e, 0x74121a, 0x9a2024]; // on dark, on middling and on pale ink
const OTHERS = [0x17120f, 0x2b201a, 0x96aa28, 0x70861e]; // char, soot, and the soil's acid (cardsoil.ts)
const [WRIST_IN, ANKLE_AT] = [6, 238 / 256]; // on the T-pose: the wrists this far in from the hands' ends, the ankles so far down it
const PAD = 2; // empty pixels round the T-pose's grid: a neighbour is never on the other side
const [TRUNK_WIDE, LIMB_WIDE, OFF_ALONG] = [26, 10, 8]; // how far off its bone a rip's place is, from side to side, and along it
const TRUNK_LONG = 1.15; // down the trunk: past the pelvis by so much
/** The stretch of the limb's first bone, and past it, that each part of a limb has. */
const ALONG: Record<string, [number, number]> = { upper: [0, 1], lower: [1, 1.7], hand: [1.7, 1.95] };
const FACE = { wide: 0.5, from: 0.5, to: 0.92 }; // the face, on the head's picture: this share of its width, these of its height
export const BELT = 4; // a skirt's first rows are the body's own too (portraitlayers.py): from there on it hides what is under it
const THICK: Record<string, number> = { torso: 1.9, upper_leg: 1.25 }; // how far from its bone a part still takes the card's pixels
const FOOT = { least: 12, toe: 0.8 }; // a patch of the foot in an open shoe's picture: so many pixels, none so far down it
const HEAD_OFF = 16; // the card's head is looked for this far round its neck on the T-pose's

type Side = 0 | 1;
type Grids = [Uint8Array, Uint8Array]; // by side: 0 the front, 1 the back

export const rng = (seed: number) => (): number => {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};

/** A picture of the T-pose, from one side: a part's, or a garment's that hangs. */
interface Piece {
  side: Side;
  name: string; // the part's
  garment: number; // the garment's number (-1: a part)
  x: number;
  y: number;
  w: number;
  h: number;
  ink: Int8Array[]; // by layer
  cover: Uint8Array[]; // by layer: where its garment is
}

/** The order of a rip's places: `near` of the marks round it, `torn` of what gives, `deep` of what gives in the next garment. */
interface Order {
  near: number[];
  torn: number[];
  deep: number[];
}

/** A portrait's clothes, whole: what is worked out once. */
export class Wardrobe {
  readonly W: number;
  readonly H: number;
  readonly layers: number;
  readonly pieces: Piece[];
  readonly base: number[]; // the palette, 0xRRGGBB
  readonly darker: number[]; // ... with the marks' inks after it
  readonly edge: number[];
  readonly has: [Uint8Array[], Uint8Array[]]; // by side and layer: where its garment is
  readonly sizes: [number[], number[]]; // how many pixels it is
  readonly most: [number[], number[]]; // how many of them may go
  readonly region: Grids; // where there is anything at all
  readonly head: Uint8Array;
  readonly foot: Uint8Array; // what a shoe covers: 1 the left's, 2 the right's
  readonly shoeRow: number; // the T-pose's row they start at (Infinity: none)
  readonly fit: number;
  readonly card: Card;
  private readonly orders = new Map<string, Order>();

  constructor(readonly portrait: Picture) {
    const parts = portrait.parts!;
    const layers = parts.layers!;
    const colours = portrait.palette.length;
    this.layers = layers.length;
    this.base = portrait.palette.map((c) => parseInt(c.slice(1), 16));
    const more = [...BLOODS, ...OTHERS].map((_, i) => colours + i);
    this.darker = [...darkerOf(this.base), ...more];
    this.edge = [...edgesOf(this.base), ...more];
    const read = (rows: string[]) => numbersOf(rows, colours);
    const cloth = (rows: string[] | undefined, size: number) => (rows ? Uint8Array.from(rows.join(""), (c) => Number(c === "1")) : new Uint8Array(size));
    const parted = (name: string, side: Side): Piece => {
      const front = parts.pieces[name];
      const { x, y, rows } = (side && parts.back?.pieces[name]) || front;
      const [w, h] = [rows[0].length, rows.length];
      const [fw, fh] = [front.rows[0].length, front.rows.length];
      const of = side && parts.back ? "back" : "pieces";
      const inks = layers.map((l) => read(l[of]?.[name] ?? rows));
      // what is covered is told of the front's box: a place a little out of it is as the nearest in it
      const cover = layers.map((l) => {
        const on = cloth(l.covers?.pieces[name], fw * fh);
        const [dx, dy] = [x - front.x, y - front.y];
        const near = (v: number, end: number) => Math.min(end - 1, Math.max(0, v));
        return Uint8Array.from({ length: w * h }, (_, i) => on[near(Math.floor(i / w) + dy, fh) * fw + near((i % w) + dx, fw)]);
      });
      return { side, name, garment: -1, x, y, w, h, ink: inks, cover };
    };
    const hung = ({ x, y, rows }: { x: number; y: number; rows: string[] }, i: number, side: Side): Piece => {
      const ink = read(rows);
      return { side, name: "", garment: i, x, y, w: rows[0].length, h: rows.length, ink: [ink], cover: [Uint8Array.from(ink, (v) => Number(v >= 0))] };
    };
    this.pieces = [
      ...([0, 1] as const).flatMap((side) => Object.keys(parts.pieces).map((name) => parted(name, side))),
      // not the inside of what hangs behind the legs: its outside is the back's
      ...(parts.garments ?? []).flatMap((g, i) => (g.behind ? [] : [hung(g, i, 0)])),
      ...(parts.back?.garments ?? []).map((g, i) => hung(g, i, 1)),
    ];
    this.W = Math.max(...this.pieces.map((p) => p.x + p.w)) + 2 * PAD;
    this.H = Math.max(...this.pieces.map((p) => p.y + p.h)) + 2 * PAD;
    const size = this.W * this.H;
    const grids = () => Array.from({ length: this.layers }, () => new Uint8Array(size));
    this.has = [grids(), grids()];
    this.region = [new Uint8Array(size), new Uint8Array(size)];
    this.head = new Uint8Array(size);
    this.foot = new Uint8Array(size);
    this.shoeRow = parts.shoes?.from ?? Infinity;
    this.fit = parts.shoes?.fit ?? 1;
    for (const p of this.pieces)
      for (let i = 0; i < p.w * p.h; i++) {
        if (!p.ink.some((l) => l[i] >= 0)) continue;
        const g = this.of(p, i);
        this.region[p.side][g] = 1;
        p.cover.forEach((c, l) => c[i] && (this.has[p.side][l][g] = 1));
        if (p.name === "head") this.head[g] = 1;
        if (p.name.endsWith("lower_leg") && p.y + Math.floor(i / p.w) >= this.shoeRow) this.foot[g] = p.name.startsWith("left") ? 1 : 2;
      }
    this.sizes = this.has.map((of) => of.map((h) => h.reduce((n, v) => n + v, 0))) as [number[], number[]];
    this.most = this.sizes.map((of) => of.map((n) => Math.floor(n * MOST))) as [number[], number[]];
    this.card = placed(this);
  }

  /** The place on the T-pose of a piece's pixel. */
  of(p: { x: number; y: number; w: number }, i: number): number {
    return (p.y + Math.floor(i / p.w) + PAD) * this.W + p.x + (i % p.w) + PAD;
  }

  /** Where a rip is on the T-pose, inside its part, by its seed. */
  private middle([, , seed, part]: Rip): [number, number] {
    const r = rng(seed);
    const { joints } = this.portrait.parts!;
    const piece = (name: string) => this.pieces.find((p) => p.name === name)!;
    if (part === "head") {
      const { x, y, w, h } = piece("head");
      return [x + w * (0.5 + (r() - 0.5) * FACE.wide), y + h * (FACE.from + (FACE.to - FACE.from) * r())];
    }
    const side = part.startsWith("right") ? "right" : "left";
    if (part.endsWith("foot")) {
      const leg = piece(`${side}_lower_leg`);
      const from = Math.min(this.shoeRow, leg.y + leg.h * 0.9);
      return [joints[`${side}_knee`][0] + (r() - 0.5) * LIMB_WIDE, from + (leg.y + leg.h - from) * r()];
    }
    const arm = part.endsWith("arm") || part.endsWith("hand");
    const [a, b] = (part === "torso" ? ["neck", "pelvis"] : arm ? [`${side}_shoulder`, `${side}_elbow`] : [`${side}_hip`, `${side}_knee`]).map((k) => joints[k]);
    const [from, to] = part === "torso" ? [0, TRUNK_LONG] : ALONG[part.endsWith("hand") ? "hand" : part.includes("lower") ? "lower" : "upper"];
    const t = from + (to - from) * r();
    const wide = part === "torso" ? TRUNK_WIDE : LIMB_WIDE;
    const [across, along] = [(r() - 0.5) * wide, (r() - 0.5) * OFF_ALONG];
    // a T-pose's arms are level: across one is up and down
    const [dx, dy] = arm ? [along, across] : [across, along];
    return [a[0] + (b[0] - a[0]) * t + dx, a[1] + (b[1] - a[1]) * t + dy];
  }

  /** A rip's order on `side`, `part` of its size (the hole a stab leaves behind it is a smaller one, with a seed of its own). */
  order(rip: Rip, side: Side, part: number, seed: number, tearing: number): Order {
    const key = JSON.stringify([rip.slice(0, 4), side, part, seed, tearing]);
    const had = this.orders.get(key);
    if (had) return had;
    const [kind, hp] = rip;
    const at = this.middle(rip);
    const size = (damage: number) => Math.round(damage * EACH * SHARE[kind] * part * tearing);
    // a slit's shape grows with its HP: the smaller ones' places come first, so a rip that grows keeps every hole it had
    const last = Math.min(hp, GROWS[kind] ?? 0);
    const steps = last > 1 ? Array.from({ length: Math.ceil(last) - 1 }, (_, i) => i + 1) : [];
    const [torn, deep] = [new Set<number>(), new Set<number>()];
    let near: number[] = [];
    for (const damage of [...steps, hp]) {
      near = this.near(kind, damage, seed, at, side);
      const n = size(damage);
      for (let i = 0; i < Math.min(n, near.length); i++) torn.add(near[i]);
      for (let i = 0; i < Math.min(Math.round(n * DEEPER), near.length); i++) deep.add(near[i]);
    }
    if (this.orders.size > 400) this.orders.clear();
    const order = { near, torn: [...torn], deep: [...deep] };
    this.orders.set(key, order);
    return order;
  }

  /** The places about a hit by how soon they give, the first the soonest. */
  private near(kind: string, damage: number, seed: number, at: [number, number], side: Side): number[] {
    const { W } = this;
    const region = this.region[side];
    const field = fieldOf(kind, damage, seed, at);
    const out: [number, number][] = [];
    const span = (c: number, end: number): [number, number] => [Math.max(0, Math.floor(c) - SPAN), Math.min(end - 2 * PAD, Math.ceil(c + SPAN))];
    const [[x0, x1], [y0, y1]] = [span(at[0], W), span(at[1], this.H)];
    for (let y = y0; y < y1; y++)
      for (let x = x0; x < x1; x++) {
        const g = (y + PAD) * W + x + PAD;
        if (!region[g]) continue;
        const v = field(x, y);
        if (v < Infinity) out.push([v, g]);
      }
    return out.sort((a, b) => a[0] - b[0]).map(([, g]) => g);
  }
}

/** How soon each place about a hit gives, the first the least (Infinity: never). */
function fieldOf(kind: string, damage: number, seed: number, [cx, cy]: [number, number]): (x: number, y: number) => number {
  const r = rng(seed * 7 + 3);
  const salt = Math.floor(r() * 1e6);
  const spot = (x: number, y: number) => ((Math.imul(x * 374761 + y * 668265 + salt, 1274126177) >>> 8) & 1023) / 1023;
  const noise = (x: number, y: number, s: number) => {
    const [fx, fy] = [x / s, y / s];
    const [ix, iy] = [Math.floor(fx), Math.floor(fy)];
    const [u, v] = [fx - ix, fy - iy];
    const mix = (a: number, b: number, t: number) => a + (b - a) * t * t * (3 - 2 * t);
    return mix(mix(spot(ix, iy), spot(ix + 1, iy), u), mix(spot(ix, iy + 1), spot(ix + 1, iy + 1), u), v);
  };
  if (kind === "slashing" || kind === "blunt") {
    const slit = kind === "slashing";
    const cuts = Array.from({ length: slit ? 1 + (damage >= 8 ? 1 : 0) : 2 }, (_, i) => {
      const a = slit ? (r() < 0.5 ? 1 : -1) * (0.35 + r() * 0.8) : r() * Math.PI;
      const half = slit ? 11 + Math.min(16, damage * 1.6) : 5 + Math.min(GROWS.blunt, damage) * 0.4;
      const [x, y] = slit ? [cx + i * 7, cy + i * 8] : [cx + (r() - 0.5) * 16, cy + (r() - 0.5) * 16];
      return { x, y, c: Math.cos(a), s: Math.sin(a), half };
    });
    return (x, y) => {
      let least = Infinity;
      for (const k of cuts) {
        const along = ((x - k.x) * k.c + (y - k.y) * k.s) / k.half;
        if (Math.abs(along) >= 1) continue;
        const off = -(x - k.x) * k.s + (y - k.y) * k.c + (noise(x, y, 4) - 0.5) * 2.4;
        least = Math.min(least, Math.abs(off) / (1.02 - along * along));
      }
      return least;
    };
  }
  if (kind === "piercing") return (x, y) => Math.hypot((x - cx) * 1.5, y - cy) + noise(x, y, 2) * 2;
  if (kind === "fire") return (x, y) => Math.hypot(x - cx, (y - cy) * 0.85) + noise(x, y, 6) * 13 + noise(x, y, 2) * 3;
  const drops = Array.from({ length: 5 }, () => [cx + (r() - 0.5) * 26, cy + (r() - 0.4) * 24, 0.7 + r() * 0.8]);
  return (x, y) => Math.min(...drops.map(([a, b, k]) => Math.hypot(x - a, y > b ? (y - b) * 0.45 : y - b) / k)) + noise(x, y, 3) * 3; // it runs down
}

const tearing = (rips: Rip[]): Rip[] => rips.filter(([kind, hp]) => SHARE[kind] && hp > 0);

/** What took off each shoe of a fighter in that portrait, the left and the right (null: it is on, or they have none). */
export function knockedOff(portrait: Picture | undefined, of: Torn, key: string): (Knock | null)[] {
  const shoes = portrait?.parts?.layers && portrait.parts.shoes;
  return shoes ? knocked(tearing(of.rips), shoes.fit ?? 1, of.slip, key) : [null, null];
}

const wardrobes = new WeakMap<object, Wardrobe>();

/** A portrait's clothes, whole (null: it has no layers, and nothing on it tears). */
export function wardrobeOf(portrait: Picture | undefined): Wardrobe | null {
  if (!portrait?.parts?.layers) return null;
  let own = wardrobes.get(portrait);
  if (!own) wardrobes.set(portrait, (own = new Wardrobe(portrait)));
  return own;
}

/** One fighter's clothes as their rips left them. */
export class Clothes {
  readonly inks: number[]; // the palette, then their blood, char and acid
  readonly torn: [Uint8Array[], Uint8Array[]]; // by side and garment
  /** The shoes a hit knocked off, by foot (null: it didn't), and the feet with none on now. */
  readonly knocked: (Knock | null)[];
  readonly bare: [boolean, boolean];
  private readonly mark: Grids;
  private readonly shoeMark: Grids; // what rips left on the shoes: it goes with them
  private readonly lost: [number[], number[]];

  constructor(
    readonly own: Wardrobe,
    of: Torn,
    key: string,
    look: StainLook = BLOOD,
  ) {
    const size = own.W * own.H;
    const grid = () => new Uint8Array(size);
    this.inks = [...own.base, ...shadesOf(look, BLOODS), ...OTHERS];
    this.torn = [own.has[0].map(grid), own.has[1].map(grid)];
    this.mark = [grid(), grid()];
    this.shoeMark = [grid(), grid()];
    this.lost = [own.has[0].map(() => 0), own.has[1].map(() => 0)];
    const rips = tearing(of.rips);
    this.knocked = knockedOff(own.portrait, of, key);
    this.bare = FEET.map((_, i) => !!this.knocked[i] || (own.shoeRow < Infinity && of.bare[i])) as [boolean, boolean];
    rips.forEach((rip, n) => {
      const [kind, hp, seed, , side] = rip;
      const s = side === "back" ? 1 : 0;
      const shod = this.knocked.map((k) => !k || k.rip >= n) as [boolean, boolean]; // the one that knocks it off finds it on
      this.rip(rip, s, 1, seed, of, shod);
      if (kind === "piercing" && hp >= THROUGH.from) this.rip(rip, s ? 0 : 1, THROUGH.size, seed + 1, of, shod);
    });
  }

  private rip(rip: Rip, side: Side, part: number, seed: number, { tearing, gore }: Torn, on: [boolean, boolean]): void {
    const { own } = this;
    const [torn, lost, has, most] = [this.torn[side], this.lost[side], own.has[side], own.most[side]];
    const [kind, hp] = rip;
    const order = own.order(rip, side, part, seed, tearing);
    const last = own.layers - 1; // the innermost never tears
    const shod = (g: number) => own.foot[g] > 0 && on[own.foot[g] - 1];
    const tear = (g: number) => {
      if (shod(g)) return; // shoes don't
      for (let l = 0; l < last; l++) {
        if (!has[l][g] || torn[l][g]) continue;
        if (lost[l] < most[l]) [torn[l][g], lost[l]] = [1, lost[l] + 1];
        return;
      }
    };
    order.torn.forEach(tear);
    order.deep.forEach(tear);
    if (gore) this.soil(kind, hp, seed, part, tearing, side, order.near, shod);
  }

  /** What a rip leaves about its hole: as much whatever `tearing` is. */
  private soil(kind: string, hp: number, seed: number, part: number, tearing: number, side: Side, near: number[], shod: (g: number) => boolean): void {
    if (!near.length) return;
    const { own } = this;
    const d = hp * EACH * SHARE[kind] * part;
    const [n, hole] = [Math.round(d * tearing), Math.max(d * tearing, d * 0.4)];
    const put = (g: number, what: number) => ((shod(g) ? this.shoeMark : this.mark)[side][g] = what);
    const over = (from: number, to: number, what: number) => near.slice(Math.round(from), Math.round(to)).forEach((g) => put(g, what));
    const face = own.head[near[0]] > 0;
    if (kind === "slashing" || kind === "piercing") {
      const r = rng(seed + 9);
      const wet = d * (face ? 0.2 : 0.45); // a face is small
      over(0, wet, WET);
      near.slice(Math.round(wet), Math.round(d * 1.1)).forEach((g) => r() < 0.28 && put(g, WET));
      for (let i = 0; i < 2 + hp / 3; i++) {
        let g = near[Math.floor(r() * Math.min(near.length, d * 0.4))]; // it runs down from there
        for (let k = 4 + r() * hp * 2.4; g !== undefined && k > 0 && g + own.W < own.region[side].length; k--) {
          if (own.region[side][g]) put(g, WET);
          g += own.W + (r() < 0.12 ? 1 : r() < 0.12 ? -1 : 0);
        }
      }
    } else if (kind === "fire") {
      over(hole * RING.char[1], hole * RING.char[1] + d * RING.singe, SINGED);
      over(hole * RING.char[0], hole * RING.char[1], CHARRED);
    } else if (kind === "acid") over(n * RING.acid[0], hole * RING.acid[1], ETCHED);
    else {
      over(0, d * 4, SCUFFED);
      if (hp >= BRUISED && face) over(0, d * 0.35, WET);
    }
  }

  /** The share of each garment that is gone on a side. */
  gone(side: Side): number[] {
    return this.own.sizes[side].slice(0, -1).map((all, l) => (all ? this.lost[side][l] / all : 0));
  }

  /** What shows at a place: the ink of the first garment that covers it and isn't torn there, else the innermost's, with its
   * edge and its mark; -1 nothing, HOLE a hole in what hangs. A place with no garment torn is the outermost picture's. */
  private at(side: Side, g: number, ink: (layer: number) => number, cover: (layer: number) => boolean, { hangs = false, first = 0, marks = this.mark[side], open = (l: number) => this.torn[side][l][g] > 0 } = {}): number {
    const { own } = this;
    const torn = this.torn[side];
    const last = own.layers - 1;
    let l = first;
    let through = false;
    for (; l < last && (!cover(l) || open(l)); l++) through ||= cover(l);
    if (hangs && through) return HOLE;
    const v = ink(through ? l : first);
    if (v < 0) return -1;
    const { W } = own;
    const cloth = l < last;
    const near = cloth && (torn[l][g - 1] || torn[l][g + 1] || torn[l][g - W] || torn[l][g + W]);
    return this.marked(near ? own.edge[v] : v, marks[g], g, cloth);
  }

  /** An ink under a rip's mark. */
  private marked(v: number, mark: number, g: number, cloth: boolean): number {
    if (!mark) return v;
    const { own } = this;
    const [blood, char, acid] = [own.base.length, own.base.length + 3, own.base.length + 5];
    const over = light(own.base[v] ?? 0);
    if (mark === WET) return blood + (over < 0.3 ? 0 : over < 0.72 ? 1 : 2);
    if (mark === CHARRED) return cloth ? char + (g % 3 === 0 ? 1 : 0) : (g * 7) % 5 < 2 ? char + 1 : own.darker[own.darker[v]];
    if (mark === SINGED) return (g * 13) % 7 < 3 ? own.edge[v] : own.darker[v];
    if (mark === ETCHED) return (g * 5 + (g >> 7)) % 4 ? acid + (g % 2) : v;
    return (g * 11 + (g >> 6)) % 3 ? own.darker[v] : v;
  }

  /** A part's picture from a side (a garment's by its number), as the clothes are now; null: as it was. */
  shown(side: Side, name: string, garment = -1): Int8Array | null {
    const { own } = this;
    const p = own.pieces.find((q) => q.name === name && q.garment === garment && q.side === side);
    if (!p) return null;
    const { ink } = p;
    const foot = name.endsWith("lower_leg") ? (name.startsWith("left") ? 0 : 1) : -1;
    return Int8Array.from(ink[0], (outer, i) => {
      const g = own.of(p, i);
      if (garment >= 0) return outer < 0 ? -1 : this.at(side, g, () => outer, (l) => l === 0, { hangs: true });
      if (name === "head") return this.at(side, g, () => outer, () => false);
      const covers = (l: number) => p.cover[l][i] > 0;
      if (foot >= 0 && own.foot[g]) {
        if (this.bare[foot as 0 | 1]) return this.at(side, g, (l) => ink[l][i], covers, { first: 1 });
        return outer < 0 ? -1 : this.at(side, g, () => outer, () => false, { marks: this.shoeMark[side] });
      }
      return outer < 0 ? -1 : this.at(side, g, (l) => (ink[l][i] < 0 ? outer : ink[l][i]), covers);
    });
  }

  /** Which of the card's pixels are torn, by garment: one is when any of its four on the T-pose is, but no more of them than
   * MOST of what the garment covers there: the slits are wider on the card than on the cloth. */
  private opened(): Uint8Array[] {
    const { own } = this;
    const { at, foot, ink, cover } = own.card;
    return cover.slice(0, -1).map((on, l) => {
      const out = new Uint8Array(on.length);
      const torn: [number, number][] = [];
      let all = 0;
      on.forEach((v, i) => {
        if (!v || ink[0][i] < 0) return;
        all++;
        const g = at[i];
        if (g < 0 || own.head[g] || (foot[i] && !this.bare[foot[i] - 1])) return;
        const n = fourAt(own, g).filter((q) => this.torn[0][l][q]).length;
        if (n) torn.push([n, i]);
      });
      torn.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
      for (const [, i] of torn.slice(0, Math.floor(all * MOST))) out[i] = 1;
      return out;
    });
  }

  /** The standing card's rows as they are now: a palette number (`inks`') by pixel, -1 nothing. */
  standing(): Int8Array {
    const { own } = this;
    const { at, hung, foot, ink, cover } = own.card;
    const torn = this.opened();
    return Int8Array.from(ink[0], (outer, i) => {
      const g = at[i];
      if (g < 0) return outer;
      const four = fourAt(own, g);
      const covers = (l: number) => cover[l][i] > 0;
      const open = (l: number) => torn[l][i] > 0;
      if (foot[i]) {
        if (!this.bare[foot[i] - 1]) return outer < 0 ? -1 : this.at(0, g, () => outer, () => false, { marks: this.shoeMark[0] });
        return this.at(0, g, (l) => ink[l][i], covers, { first: 1, open });
      }
      if (outer < 0) return -1;
      if (own.head[g]) return this.at(0, four.find((q) => this.mark[0][q]) ?? g, () => outer, () => false);
      const top = torn.findIndex((_, l) => covers(l));
      const place = top < 0 ? g : (four.find((q) => this.torn[0][top][q]) ?? g);
      const v = this.at(0, place, (l) => ink[l][i], covers, { open });
      if (v >= 0) return v;
      return hung[i] ? own.darker[own.darker[own.darker[outer]]] : own.edge[outer]; // through the skirt: its inside
    });
  }

  /** A shoe as it is on its foot, its marks on it: palette numbers by row, from the shoes' line down; an open one's without the
   * foot in it, from its own first row. */
  shoe(foot: number): { w: number; h: number; px: Int8Array } | null {
    const { own } = this;
    const p = own.pieces.find((q) => q.name === `${FEET[foot]}_lower_leg`);
    if (!p || own.shoeRow === Infinity) return null;
    const from = Math.max(0, own.shoeRow - p.y);
    const px = Int8Array.from(p.ink[0], (v, i) => (v < 0 ? -1 : this.marked(v, this.shoeMark[0][own.of(p, i)], own.of(p, i), true)));
    const cut = from * p.w;
    const keep = shoeOnly(p.ink[0].slice(cut), p.ink[1]?.slice(cut) ?? new Int8Array(), p.w);
    const top = Math.max(0, Math.floor(keep.indexOf(1) / p.w));
    return { w: p.w, h: p.h - from - top, px: px.slice(cut).map((v, i) => (keep[i] ? v : -1)).slice(top * p.w) };
  }
}

/** Which pixels of a shoe's picture are the shoe (1): an open one's has the foot in it too, in patches of the inks of the
 * `bare` foot's picture. One that reaches the toe's end is the shoe's own (white over a white sock). With the foot go the
 * scraps it leaves by themselves (a strap round the ankle, a hem). A closed shoe is all of its picture. */
function shoeOnly(ink: Int8Array, bare: Int8Array, w: number): Uint8Array {
  const skin = new Set(bare);
  const keep = Uint8Array.from(ink, (v) => Number(v >= 0));
  const toe = Math.floor((ink.length / w) * FOOT.toe) * w;
  const foot = patches(Uint8Array.from(ink, (v) => Number(v >= 0 && skin.has(v))), w).filter((c) => c.length >= FOOT.least && c.every((i) => i < toe));
  if (!foot.length) return keep;
  for (const i of foot.flat()) keep[i] = 0;
  const shoe = patches(keep, w).reduce((a, b) => (b.length > a.length ? b : a), []);
  keep.fill(0);
  for (const i of shoe) keep[i] = 1;
  return keep;
}

/** The patches of a grid's set pixels that touch side by side. */
function patches(on: Uint8Array, w: number): number[][] {
  const left = Uint8Array.from(on);
  const out: number[][] = [];
  left.forEach((_, first) => {
    if (!left[first]) return;
    left[first] = 0;
    const patch = [first];
    for (const i of patch)
      for (const [j, beside] of [[i - 1, i % w > 0], [i + 1, i % w < w - 1], [i - w, true], [i + w, true]] as [number, boolean][])
        if (beside && left[j]) {
          left[j] = 0;
          patch.push(j);
        }
    out.push(patch);
  });
  return out;
}

/** A place of the T-pose and the three after it: it has two pixels a side to one of the card's. */
const fourAt = (own: Wardrobe, g: number): number[] => [g, g + 1, g + own.W, g + own.W + 1];

/** The standing card's pictures, brought to the T-pose: `at`, the place there of each of its pixels (-1: nowhere); `hung`,
 * whether it is a skirt's; `foot`, whose shoe it is on (0: neither's). */
interface Card {
  ink: Int8Array[]; // by layer
  cover: Uint8Array[];
  at: Int32Array;
  hung: Uint8Array;
  foot: Uint8Array;
}

/** Each of the card's pixels on the T-pose: along the bone it is nearest to; a skirt's by its rows and their width; the
 * head's by where the two pictures of it agree. */
function placed(own: Wardrobe): Card {
  const { portrait, W, H } = own;
  const { width: w, height: h } = portrait;
  const parts = portrait.parts!;
  const layers = parts.layers!;
  const pose = parts.pose!;
  const ink = layers.map((l) => numbersOf(l.rows ?? portrait.rows, portrait.palette.length));
  const cover = layers.map((l) => (l.covers ? Uint8Array.from(l.covers.rows.join(""), (c) => Number(c === "1")) : new Uint8Array(w * h)));
  const piece = (name: string) => own.pieces.find((p) => p.name === name)!;
  const joints: Record<string, [number, number]> = { ...parts.joints };
  for (const side of FEET) {
    const arm = piece(`${side}_lower_arm`);
    const west = joints[`${side}_elbow`][0] < joints[`${side}_shoulder`][0];
    joints[`${side}_wrist`] = [west ? arm.x + WRIST_IN : arm.x + arm.w - WRIST_IN, joints[`${side}_elbow`][1]];
    const leg = piece(`${side}_lower_leg`);
    joints[`${side}_ankle`] = [joints[`${side}_knee`][0], (leg.y + leg.h) * ANKLE_AT];
  }
  const bones = Object.entries(BONES).filter(([name]) => name !== "head").map(([name, { joint, end }]) => {
    const [a, b] = name === "torso" ? ["neck", "pelvis"] : [joint, end];
    const [from, to] = [pose[a], pose[b]];
    const long = Math.max(0.01, Math.hypot(to[0] - from[0], to[1] - from[1]));
    const [tx, ty] = [joints[b][0] - joints[a][0], joints[b][1] - joints[a][1]];
    const there = Math.hypot(tx, ty);
    const thick = THICK[name] ?? (name.endsWith("upper_leg") ? THICK.upper_leg : 1);
    return { name, from, c: (to[0] - from[0]) / long, s: (to[1] - from[1]) / long, long, thick, start: joints[a], tx: tx / there, ty: ty / there, there };
  });
  const at = new Int32Array(w * h).fill(-1);
  const hung = new Uint8Array(w * h);
  const foot = new Uint8Array(w * h);
  const place = (x: number, y: number) => {
    const [ix, iy] = [Math.round(x), Math.round(y)];
    return ix >= 0 && iy >= 0 && ix < W - 2 * PAD - 1 && iy < H - 2 * PAD - 1 ? (iy + PAD) * W + ix + PAD : -1;
  };
  const nearest = (x: number, y: number) => {
    let [best, far, along, off] = [bones[0], Infinity, 0, 0];
    for (const b of bones) {
      const [dx, dy] = [x - b.from[0], y - b.from[1]];
      const [t, o] = [dx * b.c + dy * b.s, dy * b.c - dx * b.s];
      const d = Math.hypot(o, Math.max(0, -t, t - b.long)) / b.thick;
      if (d < far) [best, far, along, off] = [b, d, t, o];
    }
    const t = (along / best.long) * best.there;
    return { bone: best, x: best.start[0] + best.tx * t - best.ty * off * 2, y: best.start[1] + best.ty * t + best.tx * off * 2 };
  };
  const head = headAt(own, ink[0], pose.neck, joints.neck);
  const skirt = own.pieces.find((p) => p.garment >= 0 && !p.side && parts.garments![p.garment].closed);
  const belt = skirt ? pose.neck[1] + ((skirt.y - joints.neck[1]) / (joints.pelvis[1] - joints.neck[1])) * (pose.pelvis[1] - pose.neck[1]) : Infinity;
  const hem = cover[0].lastIndexOf(1) / w;
  for (let y = 0; y < h; y++) {
    const row: number[] = []; // the skirt's
    for (let x = 0; x < w; x++) {
      const i = y * w + x;
      if (ink.every((l) => l[i] < 0)) continue;
      if (y < pose.neck[1]) {
        const g = place(2 * x + head[0], 2 * y + head[1]);
        if (g >= 0 && own.head[g]) at[i] = g;
        if (at[i] >= 0) continue;
      }
      const to = nearest(x + 0.5, y + 0.5);
      if (y >= belt && cover[0][i] && !to.bone.name.endsWith("arm")) {
        row.push(x);
        continue;
      }
      at[i] = place(to.x, to.y);
      if (own.head[at[i]]) at[i] = -1; // a shoulder's, over the T-pose's
      if (!to.bone.name.endsWith("lower_leg") || to.y < own.shoeRow - 1) continue;
      foot[i] = to.bone.name.startsWith("left") ? 1 : 2;
      const leg = piece(to.bone.name); // a foot turned in the picture reaches past the T-pose's
      at[i] = place(Math.min(leg.x + leg.w - 2, Math.max(leg.x, to.x)), Math.min(leg.y + leg.h - 2, Math.max(own.shoeRow, to.y)));
    }
    if (!row.length || !skirt) continue;
    const v = Math.min(skirt.h - 1, Math.floor(((y - belt) / Math.max(1, hem - belt)) * skirt.h));
    const line = Array.from({ length: skirt.w }, (_, u) => u).filter((u) => skirt.ink[0][v * skirt.w + u] >= 0);
    if (!line.length) continue;
    const [a, b] = [row[0], row[row.length - 1]];
    for (const x of row) {
      at[y * w + x] = place(skirt.x + line[0] + ((x - a) / Math.max(1, b - a)) * (line[line.length - 1] - line[0]), skirt.y + v);
      hung[y * w + x] = 1;
    }
  }
  return { ink, cover, at, hung, foot };
}

/** From the card's pixels to the T-pose's, over the neck: what to add to twice the place, where the two heads agree best. */
function headAt(own: Wardrobe, ink: Int8Array, neck: [number, number], there: [number, number]): [number, number] {
  const p = own.pieces.find((q) => q.name === "head")!;
  const w = own.portrait.width;
  const [x0, y0] = [Math.round(there[0] - 2 * neck[0]), Math.round(there[1] - 2 * neck[1])];
  let [best, least] = [[x0, y0] as [number, number], Infinity];
  const pixels = [...ink.slice(0, Math.floor(neck[1]) * w)].flatMap((v, i) => (v < 0 ? [] : [[i % w, Math.floor(i / w), v]]));
  const far = own.base.map((a) => own.base.map((b) => Math.abs(light(a) - light(b)) + Math.abs((a >> 16) - (b >> 16) - (a & 255) + (b & 255)) / 255));
  for (let dy = -HEAD_OFF; dy <= HEAD_OFF; dy++)
    for (let dx = -HEAD_OFF; dx <= HEAD_OFF; dx++) {
      let sum = 0;
      for (const [x, y, v] of pixels) {
        const [u, t] = [2 * x + x0 + dx - p.x, 2 * y + y0 + dy - p.y];
        const to = u < 0 || t < 0 || u >= p.w || t >= p.h ? -1 : p.ink[0][t * p.w + u];
        sum += to < 0 ? 1 : far[v][to];
      }
      if (sum < least) [best, least] = [[x0 + dx, y0 + dy], sum];
    }
  return best;
}

/** The clothes of a card's fighter (null: whole, or their portrait has no layers). */
export function clothesOf(portrait: Picture | undefined, torn: Torn | null, key: string, look: StainLook = BLOOD): Clothes | null {
  if (!torn || (!torn.rips.length && !torn.bare.some((v) => v))) return null;
  const own = wardrobeOf(portrait);
  return own && new Clothes(own, torn, key, look);
}

/** The `torn` test hook's word on a fighter's clothes: the share of each garment gone, the front's then the back's. */
export const goneOf = (c: Clothes): string => ([0, 1] as const).map((s) => c.gone(s).map((v) => v.toFixed(3)).join(",")).join("|");

