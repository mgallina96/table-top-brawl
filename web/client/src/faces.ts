// A face on a fighter's card (fighter-faces): FACE_SIDE pixels a side from the portrait's file, a black rim, and the
// wounds of the card, drawn here in flat tones. The file says what each pixel is (`parts`), and every effect asks: blood
// runs round the eyes and beside the nose, drips off the jaw and goes on darker down the neck; hair soaks it up along its
// locks, hides wounds under it, singes and burns away; a lens cracks. An ink is laid with the pixel's light beside its
// own part's (`light`), so the nose and the lids show through char and bruises alike, and scaled by the skin's depth.
//
// Each wound has a share it starts at and is full GROWN later. Each, and each run of blood from it, has a generator of
// its own, seeded by the fighter and its name, and a run's length only says where it stops: so a larger share keeps every
// pixel a smaller one marked. One generator for all would move every run as the share grows.
//
// A face may have looks (`looks`), patches on its neutral pixels; withLook() lays one. Where the wounds are goes by the neutral
// face, whatever the look, so none of them moves when it changes.
import { lookOf, paletteOf, type StainLook } from "./bloodied";
import { MATERIALS, type RGB } from "./gore";
import { rng } from "./ground";

export const FACE_SIDE = 56;
const N = FACE_SIDE;
const ALL = N * N;
const GROWN = 0.35; // a cut's or a hole's share from its start to its fullest
const HIDDEN = 6; // an eye with fewer of bareSkin()'s places free is under the hair
const APART = 17; // the eyes' distance that the lengths here are for: `u` is this face's to it
export const RIM: RGB = [5, 4, 4];

/** How a face looks besides neutral (portraits.LOOKS). */
export type Look = "limp" | "shock" | "wince" | "spent" | "scream" | "fierce";

/** What a look changes of a face: its place, and "." where the face's own pixel stays (`closed`: the look's own). */
export interface Patch {
  x: number;
  y: number;
  rows: string[];
  parts: string[];
  closed: string[];
}

/** A portrait's face (portraits.py): its palette, its pixels, what each is, those that change when the eyes close,
 * where its features are, and its looks. */
export interface Face {
  palette: string[];
  rows: string[];
  parts: string[];
  closed: string[];
  points: Record<"left_eye" | "right_eye" | "nose" | "mouth" | "chin", [number, number]>;
  looks?: Partial<Record<Look, Patch>>;
}

/** What the face shows, each look's share of the max HP (wounds.py). */
export type Wounds = Partial<Record<"blunt" | "slashing" | "piercing" | "burnt" | "acid" | "poison", number>>;

const DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz";
const [SKIN, NECK, HAIR, EYE, LIP, GLASS, CLOTH, MOUTH] = ["s", "n", "h", "e", "l", "g", "c", "m"];

type Mask = Uint8Array;
type Point = readonly [number, number];
interface Dice {
  next(): number; // from 0 to 1
  between(a: number, b: number): number;
  normal(spread: number): number;
}

const clip = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const step = (t: number, a: number, b: number) => clip((t - a) / (b - a), 0, 1);
const lum = (r: number, g: number, b: number) => 0.3 * r + 0.59 * g + 0.11 * b;
const times = (c: RGB, k: number): RGB => [c[0] * k, c[1] * k, c[2] * k];
const mixed = (a: RGB, b: RGB, k: number): RGB => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
const hex = (c: string): RGB => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)) as RGB;
const where = (test: (i: number) => boolean): Mask => {
  const out = new Uint8Array(ALL);
  for (let i = 0; i < ALL; i++) if (test(i)) out[i] = 1;
  return out;
};

/** A generator seeded by `text`, far from that of a text one letter away. */
function dice(text: string): Dice {
  let seed = 2166136261;
  for (const ch of text) seed = Math.imul(seed ^ ch.codePointAt(0)!, 16777619);
  seed = Math.imul(seed ^ (seed >>> 15), 2246822519);
  const next = rng((seed ^ (seed >>> 13)) | 0);
  return {
    next,
    between: (a, b) => a + (b - a) * next(),
    normal: (spread) => spread * Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next()),
  };
}

function median(values: number[]): number {
  values.sort((a, b) => a - b);
  const m = values.length >> 1;
  return values.length % 2 ? values[m] : (values[m - 1] + values[m]) / 2;
}

/** `a` blurred across the face. */
function blurred(a: Float64Array, spread: number): Float64Array {
  const reach = Math.round(4 * spread);
  const kernel = Array.from({ length: 2 * reach + 1 }, (_, k) => Math.exp(-((k - reach) ** 2) / (2 * spread ** 2)));
  const sum = kernel.reduce((x, y) => x + y, 0);
  const mirror = (k: number) => (k < 0 ? -k - 1 : k >= N ? 2 * N - 1 - k : k);
  const pass = (from: Float64Array, at: (line: number, k: number) => number) => {
    const out = new Float64Array(ALL);
    for (let line = 0; line < N; line++)
      for (let k = 0; k < N; k++) {
        let v = 0;
        for (let d = -reach; d <= reach; d++) v += kernel[d + reach] * from[at(line, mirror(k + d))];
        out[at(line, k)] = v / sum;
      }
    return out;
  };
  return pass(pass(a, (y, x) => y * N + x), (x, y) => y * N + x);
}

/** What is within a pixel of `m`, corners too. */
function grown(m: Mask): Mask {
  const out = new Uint8Array(ALL);
  for (let i = 0; i < ALL; i++) {
    if (!m[i]) continue;
    const x = i % N;
    const y = (i - x) / N;
    for (let b = Math.max(0, y - 1); b <= Math.min(N - 1, y + 1); b++) for (let a = Math.max(0, x - 1); a <= Math.min(N - 1, x + 1); a++) out[b * N + a] = 1;
  }
  return out;
}

/** What is a pixel or more inside `m`, its four sides in it; the picture's border is outside. */
const shrunk = (m: Mask): Mask =>
  where((i) => !!(m[i] && i % N && i % N < N - 1 && m[i - 1] && m[i + 1] && i >= N && i < ALL - N && m[i - N] && m[i + N]));

/** How far each pixel of `on` is from the nearest off it, up to `most`. */
function depths(on: Mask, most: number): Float64Array {
  const r = Math.ceil(most);
  const out = new Float64Array(ALL).fill(most * most);
  for (let i = 0; i < ALL; i++) {
    if (on[i]) continue;
    const x = i % N;
    const y = (i - x) / N;
    if (!shore(on, x, y)) {
      out[i] = 0;
      continue;
    }
    for (let b = Math.max(0, y - r); b <= Math.min(N - 1, y + r); b++)
      for (let a = Math.max(0, x - r); a <= Math.min(N - 1, x + r); a++) {
        const far = (a - x) ** 2 + (b - y) ** 2;
        if (far < out[b * N + a]) out[b * N + a] = far;
      }
  }
  return out.map(Math.sqrt);
}

/** Whether the pixel at (x, y) has one of `m` at a side: the nearest pixel off a shape always has. */
const shore = (m: Mask, x: number, y: number) => !!((x && m[y * N + x - 1]) || (x < N - 1 && m[y * N + x + 1]) || (y && m[(y - 1) * N + x]) || (y < N - 1 && m[(y + 1) * N + x]));

/** The pixels of `m` joined, side by side, to one of `from`'s. */
function joined(m: Mask, from: Mask): Mask {
  const out = where((i) => !!(m[i] && from[i]));
  const todo = [...out.keys()].filter((i) => out[i]);
  for (let i = todo.pop(); i !== undefined; i = todo.pop())
    for (const j of [i % N ? i - 1 : -1, i % N < N - 1 ? i + 1 : -1, i - N, i + N])
      if (j >= 0 && j < ALL && m[j] && !out[j]) {
        out[j] = 1;
        todo.push(j);
      }
  return out;
}

/** The inks of a blood: what runs (`mid`), where it catches the light, its clots, and the raw edge of a wound. */
interface Blood {
  dark: RGB;
  mid: RGB;
  lit: RGB;
  raw: RGB;
  ink: RGB;
}

/** The inks of `look`'s blood, from its palette on the map's cards (bloodied.ts). */
function bloodOf(look: StainLook): Blood {
  const ink = (paletteOf(look).ink.match(/\d+/g) ?? [0, 0, 0]).map(Number) as RGB;
  const plain = look.mat === "blood" && !look.colour;
  const light = (k: number) => times(ink, k).map((v) => Math.min(255, v)) as RGB;
  return { dark: times(ink, 0.52), mid: times(ink, 0.92), lit: light(1.34), raw: plain ? [190, 82, 78] : mixed(ink, MATERIALS.ash[0], 0.35), ink };
}

/** How blood spreads in hair: the steps to the pixels round one, and how long each is. */
const SPREAD = [[0, 1, 0.75], [0, -1, 1.1], [-1, 0, 1.5], [1, 0, 1.5], [-1, 1, 1.15], [1, 1, 1.15], [-1, -1, 1.5], [1, -1, 1.5]];

/** The look drawn in the place of one the face lacks; none: the neutral face. */
const INSTEAD: Partial<Record<Look, Look>> = { shock: "limp", scream: "wince" };
const SHUT: readonly string[] = ["limp", "wince"]; // the looks whose eyes are closed

/** The face with `look` laid on it, the look it came to ("": the neutral one) and whether its eyes are closed with the
 * modelled lids: those of a face with no `limp`. */
export function withLook(face: Face, look: Look | ""): { face: Face; look: Look | ""; lids: boolean } {
  let at = look;
  while (at && !face.looks?.[at]) {
    if (at === "limp") return { face, look: "", lids: true };
    at = INSTEAD[at] ?? "";
  }
  const patch = at && face.looks?.[at];
  if (!patch) return { face, look: "", lids: false };
  const laid = (on: string[], over: string[]) => {
    const out = [...on];
    over.forEach((row, k) => {
      const under = out[patch.y + k];
      const end = patch.x + row.length;
      out[patch.y + k] = under.slice(0, patch.x) + [...row].map((c, i) => (c === "." ? under[patch.x + i] : c)).join("") + under.slice(end);
    });
    return out;
  };
  const bare = face.closed.map((row) => ".".repeat(row.length));
  return { face: { ...face, rows: laid(face.rows, patch.rows), parts: laid(face.parts, patch.parts), closed: laid(bare, patch.closed) }, look: at, lids: false };
}

/** One face being painted: what is where on it, and the inks laid so far. */
class Painting {
  readonly parts: string; // each pixel's part, "." for none
  readonly calm: string; // ... on the neutral face, for where a wound goes: it stays there from look to look
  readonly on: Mask;
  readonly rgb = new Float64Array(3 * ALL);
  readonly shut: RGB[]; // the pixels with the eyes closed
  readonly light = new Float64Array(ALL).fill(1); // each pixel's beside its own part's
  readonly bare = new Float64Array(ALL); // each pixel's before any ink
  readonly lid = new Uint8Array(ALL); // where a closed eye is drawn over an open one
  readonly noise: Float64Array; // smooth, from 0 to 1
  readonly fine: Float64Array; // each pixel its own
  readonly wet = new Uint8Array(ALL); // blood that runs: 1, or 2 where it gathers
  readonly soak = new Float64Array(ALL); // blood in hair and cloth
  readonly later: [Mask, RGB, number, number][] = []; // the open wounds, over the runs
  readonly u: number;
  readonly s: number; // the side the black eye is on: -1 the picture's left
  readonly eye: Point;
  readonly other: Point;
  readonly wide: number;
  readonly high: number;
  readonly middle: number; // between the eyes
  depth = 1; // how light the skin is, up to 1

  /** `face`: with its look laid on it, which is `look`; `neutral`: without; `lids`: with the eyes closed. */
  constructor(
    readonly face: Face,
    readonly look: Look | "",
    neutral: Face,
    readonly who: string,
    readonly blood: Blood,
    lids: boolean,
    swollen: boolean,
  ) {
    const pal = face.palette.map(hex);
    const digit = (row: string) => [...row].map((c) => pal[DIGITS.indexOf(c.toLowerCase())]);
    const open = face.rows.flatMap(digit);
    this.parts = face.parts.join("");
    this.on = where((i) => this.parts[i] !== ".");
    this.shut = face.closed.flatMap(digit).map((c, i) => c ?? open[i]);
    const [left, right] = [face.points.left_eye, face.points.right_eye];
    const apart = right[0] - left[0];
    this.u = apart / APART;
    this.wide = 0.27 * apart;
    this.high = 0.125 * apart;
    this.middle = (left[0] + right[0]) / 2;
    this.calm = neutral.parts.join("");
    const seen = [left, right].map((at) => this.bareSkin(at));
    this.s = seen[0] + 1 < seen[1] ? 1 : seen[1] + 1 < seen[0] ? -1 : dice(`${who}side`).next() < 0.5 ? -1 : 1; // the worst where no hair hides it
    [this.eye, this.other] = this.s < 0 ? [left, right] : [right, left];
    const lone = look === "shock" && Math.min(...seen) < HIDDEN; // the one eye left to stare with swells, but not shut
    for (let i = 0; i < ALL; i++) {
      const [x, y] = [i % N, (i / N) | 0];
      const closed = lids || (swollen && !lone && Math.abs(x + 0.5 - this.eye[0]) < this.wide * 1.4 && Math.abs(y + 0.5 - this.eye[1]) < this.high * 3);
      const c = (closed ? this.shut[i] : open[i]) ?? [0, 0, 0];
      if (closed) this.lid[i] = 1;
      this.rgb.set(c, 3 * i);
      this.bare[i] = lum(...(c as RGB));
    }
    for (const group of [SKIN + LIP + EYE, MOUTH, NECK, HAIR, CLOTH, GLASS]) {
      const own = [...this.parts].flatMap((p, i) => (group.includes(p) ? [i] : []));
      if (!own.length) continue;
      const usual = Math.max(30, median(own.map((i) => this.bare[i])));
      for (const i of own) this.light[i] = clip(this.bare[i] / usual, 0.35, 1.45);
    }
    const skin = [...this.parts].flatMap((p, i) => (p === SKIN ? [this.bare[i]] : []));
    if (skin.length) this.depth = clip(median(skin) / 165, 0.42, 1);
    const [smooth, grain] = [dice(`${who}n`), dice(`${who}f`)];
    const noise = blurred(Float64Array.from({ length: ALL }, smooth.next), 1.3);
    const [least, most] = [Math.min(...noise), Math.max(...noise)];
    this.noise = noise.map((v) => (v - least) / (most - least));
    this.fine = Float64Array.from({ length: ALL }, grain.next);
  }

  dice(name: string): Dice {
    return dice(this.who + name);
  }

  /** The part at a place ("." off the face). */
  at(x: number, y: number, parts = this.parts): string {
    const [j, i] = [Math.trunc(x), Math.trunc(y)];
    return x >= 0 && x < N && y >= 0 && y < N ? parts[i * N + j] : ".";
  }

  /** The pixels of those parts. */
  of(parts: string): Mask {
    return where((i) => parts.includes(this.parts[i]));
  }

  /** How much of the cheek and the eye at `at` no hair covers. */
  bareSkin(at: Point): number {
    let n = 0;
    for (const dx of [-3, 0, 3]) for (const dy of [-1, 1, 3]) if ((EYE + SKIN).includes(this.at(clip(at[0] + dx, 0, N - 1), clip(at[1] + dy, 0, N - 1), this.calm))) n++;
    return n;
  }

  /** An ink as it is on this skin: darker on a darker one, or a bruise would glow. */
  tone(c: RGB, depth = this.depth): RGB {
    return c.map((v, k) => v * depth + [26, 4, 10][k] * (1 - depth)) as RGB;
  }

  /** Lay `c` at the share `a` over the pixels of `m`, each in its own light (`deep`: how strongly). */
  ink(m: Mask | ((i: number) => boolean), c: RGB, a: number, deep = 1): void {
    const there = typeof m === "function" ? m : (i: number) => !!m[i];
    for (let i = 0; i < ALL; i++) {
      if (!this.on[i] || !there(i)) continue;
      const k = this.light[i] ** deep;
      for (let q = 0; q < 3; q++) this.rgb[3 * i + q] = this.rgb[3 * i + q] * (1 - a) + clip(c[q] * k, 0, 255) * a;
    }
  }

  /** How far pixel `i` is from `c`, squared, 1 on the ellipse of those radii, its edge as uneven as `rough`. */
  far(i: number, c: Point, rx: number, ry: number, rough = 0.5): number {
    return (((i % N) + 0.5 - c[0]) / rx) ** 2 + ((((i / N) | 0) + 0.5 - c[1]) / ry) ** 2 + (this.noise[i] - 0.5) * rough;
  }

  /** `rows` rows of blood down from (x, y): round the eyes, beside the nose, in along the jaw, off it onto the neck. */
  flow(name: string, x: number, y: number, rows: number, thick: number, bead = true): void {
    const r = this.dice(`run${name}`);
    const { nose } = this.face.points;
    const onFace = (p: string) => p === SKIN || p === LIP || p === EYE || p === MOUTH; // into a mouth, and on from its lip
    const { u, wet } = this;
    let [was, left, row] = ["", rows, 0];
    while (left > 0 && y >= 0 && y < N && x >= 0 && x < N) {
      for (let k = 0; k < N && this.at(x, y) === EYE; k++) x += this.outOf(x); // round an eye, never over it
      const [i, j] = [Math.trunc(y), Math.trunc(x)];
      const part = this.at(x, y);
      if (part === ".") return;
      if (onFace(was) && part === NECK) {
        // the jaw: it gathers, falls, and goes on in the shade
        for (let q = Math.max(0, Math.trunc(x - 0.9)); q <= Math.trunc(x + 0.9); q++) if (i && (SKIN + LIP).includes(this.at(q, i - 1))) wet[(i - 1) * N + q] = 2;
        x += Math.sign(this.middle - x) * 0.8;
        y += 1.5;
        left = Math.min(left * 0.6, 7);
        thick *= 0.8;
        was = NECK;
        continue;
      }
      if ((part === HAIR || part === GLASS) && was && was !== HAIR) return; // under the hair, behind the frame
      if (part === CLOTH) {
        for (let b = Math.max(0, i - 1); b < Math.min(N, i + 2); b++) for (let a = Math.max(0, j - 1); a < Math.min(N, j + 2); a++) this.soak[b * N + a] += 0.5;
        return;
      }
      was = part;
      const two = thick > 1.25 && row < rows * 0.65 && (Math.trunc(i / 3) + j) % 5;
      for (let q = j; q <= (two ? j + 1 : j); q++) {
        const p = q < N ? this.parts[i * N + q] : ".";
        if (p !== EYE && p !== MOUTH && (p === part || (onFace(p) && onFace(part)))) wet[i * N + q] ||= 1;
      }
      let dx = r.normal(0.24);
      if (onFace(part)) {
        for (const e of [this.eye, this.other]) {
          const near = ((x - e[0]) / (this.wide * 1.25)) ** 2 + ((y - e[1]) / (this.high * 2)) ** 2;
          if (near < 1.15 && y < e[1] + this.high) dx += 0.75 * (Math.sign(x - e[0]) || 1);
        }
        if (y > this.eye[1] && y < nose[1] + 1 && Math.abs(x - nose[0]) < 3.1 * u) dx += 0.5 * (Math.sign(x - nose[0]) || 1);
        if (y > nose[1] + 1 && Math.abs(x - this.middle) > 6 * u) dx += 0.022 * (this.middle - x);
      }
      x += dx;
      y += 1;
      left -= 1;
      row += 1;
    }
    if (!bead || rows <= 3) return;
    const [i, j] = [Math.trunc(Math.min(y, N - 1)), Math.trunc(clip(x, 0, N - 1))];
    for (let b = Math.max(0, i - 1); b <= i; b++) for (let a = Math.max(0, j - 1); a < Math.min(N, j + 2); a++) if (wet[b * N + a]) wet[b * N + a] = 2; // a bead, where the run is
  }

  /** Which way is out of the eye at column `x`. */
  outOf(x: number): number {
    const e = Math.abs(x - this.eye[0]) < Math.abs(x - this.other[0]) ? this.eye : this.other;
    return Math.sign(x - e[0]) || 1;
  }

  /** Blood in the hair, `reach` far from where it opens at the brow nearest `c`: the parting, or the top of the hairline.
   *
   * It spreads along the locks: a step to a hair as light as the last is short, one across to another lock is long, one
   * down shorter than one up. A pixel's way there is always the same, so the more blood, the more of them. Returns where
   * it opens, for a run down the brow. */
  drench(c: Point, reach: number): Point {
    const { u, parts, bare } = this;
    const open: [number, number][] = [];
    for (let i = 0; i + N < ALL; i++) {
      const [x, y] = [(i % N) + 0.5, ((i / N) | 0) + 0.5];
      if (parts[i] === HAIR && parts[i + N] === SKIN && y < this.eye[1] - 4 * u) open.push([y + 0.35 * Math.abs(x - c[0]), i]);
    }
    if (!open.length) return c;
    const from = open.reduce((a, b) => (b[0] < a[0] ? b : a))[1];
    const locks = this.dice("locks");
    const rough = Float64Array.from({ length: N }, locks.next); // a lock that soaks it up, one that doesn't
    const way = new Float64Array(ALL).fill(Infinity);
    way[from] = 0;
    const next = new Set([from]);
    while (next.size) {
      let i = -1;
      for (const j of next) if (i < 0 || way[j] < way[i]) i = j;
      next.delete(i);
      if (way[i] > reach) break;
      this.soak[i] = Math.max(this.soak[i], 1);
      const [x, y] = [i % N, (i / N) | 0];
      for (const [dx, dy, far] of SPREAD) {
        const [a, b] = [x + dx, y + dy];
        const j = b * N + a;
        if (a < 0 || a >= N || b < 0 || b >= N || parts[j] !== HAIR) continue;
        const across = Math.abs(bare[j] - bare[i]) / Math.max(40, bare[i]);
        const to = way[i] + (far * (0.5 + 1.1 * rough[a] + 0.5 * this.fine[j]) * (1 + 5 * across)) / u;
        if (to < way[j]) {
          way[j] = to;
          next.add(j);
        }
      }
    }
    return [(from % N) + 0.5, ((from / N) | 0) + 0.5];
  }

  /** A cut along the curve `a`, `b`, `c`, open by the share `open` from its middle: on the face's skin only, its edge raw,
   * a dark line in it, thin at its ends. Each drip has its place on the whole cut and starts once it is that open. */
  cut(name: string, [a, b, c]: readonly [Point, Point, Point], width: number, drips: number, length: number, open: number): void {
    const h = this.dice(name);
    const along = Array.from({ length: 90 }, (_, k): Point => {
      const t = k / 89;
      const w = [(1 - t) ** 2, 2 * t * (1 - t), t * t];
      return [w[0] * a[0] + w[1] * b[0] + w[2] * c[0], w[0] * a[1] + w[1] * b[1] + w[2] * c[1]];
    });
    const flesh = (q: Point) => (SKIN + LIP).includes(this.at(...q));
    for (let k = 0; k < drips; k++) {
      const place = (k + 0.5) / drips + h.between(-0.1, 0.1);
      const [far, big] = [h.between(0.35, 1), h.next() < 0.35];
      const q = along[Math.trunc(place * 89)];
      if (Math.abs(place - 0.5) < open / 2 && flesh(q)) this.flow(name + k, q[0], q[1] + 1, length * far, big ? 1.5 : 0.9);
    }
    const line = along.slice(Math.trunc(45 - 45 * open), Math.trunc(45 + 45 * open) + 1);
    const drawn = line.map((q, k) => ({ q, thin: 1 - Math.abs((2 * k) / line.length - 1) ** 4 * 0.55 })).filter(({ q }) => flesh(q));
    if (drawn.length < 8) return;
    const skin = this.of(SKIN + LIP);
    const far = new Float64Array(ALL).fill(N); // how far each pixel is from the cut, further at its thin ends
    for (let i = 0; i < ALL; i++) {
      if (!skin[i]) continue;
      const [x, y] = [(i % N) + 0.5, ((i / N) | 0) + 0.5];
      for (const { q, thin } of drawn) far[i] = Math.min(far[i], Math.hypot(x - q[0], y - q[1]) / thin);
    }
    const layers: [number, RGB, number][] = [
      [width + 0.7, this.tone(this.blood.raw), 0.6],
      [width + 0.25, this.blood.lit, 0.95],
      [Math.max(0.45, width * 0.55), times(this.blood.dark, 0.7), 1],
    ];
    for (const [reach, ink, share] of layers) this.later.push([where((i) => far[i] < reach), ink, share, 0.5]);
  }
}

/** Poison, under everything: paler, greener skin, dark sockets and lips, veins under the skin. */
function poison(p: Painting, t: number): void {
  const { u, middle } = p;
  const { mouth } = p.face.points;
  const top = p.eye[1];
  // a closed eye of a look is skin; modelled lids stay as they are
  const lids = where((i) => p.parts[i] === EYE && !!p.face.looks && (SHUT.includes(p.look) || !!p.lid[i]));
  const usual = (parts: string) => median([...p.parts].flatMap((c, i) => (parts.includes(c) ? [p.bare[i]] : [])));
  for (const [parts, c] of [[SKIN + LIP, [186, 196, 160]], [NECK, [128, 138, 112]]] as [string, RGB][]) {
    const m = p.of(parts);
    if (parts.includes(SKIN)) for (let i = 0; i < ALL; i++) m[i] ||= lids[i];
    if (m.some((v) => v)) p.ink(m, times(c, clip(usual(parts) / 175, 0.45, 1)), 0.62 * t);
  }
  const skin = p.of(SKIN).map((v, i) => v || lids[i]);
  for (const e of [p.eye, p.other]) {
    const socket = (i: number) => p.far(i, [e[0], e[1] + 0.8 * u], 6.3 * u, 4.2 * u, 0.35);
    p.ink((i) => !!skin[i] && socket(i) < 1.15, [118, 84, 122], 0.42 * t);
    p.ink((i) => !!skin[i] && socket(i) < 0.6, [84, 50, 92], 0.55 * t);
  }
  p.ink((i) => p.parts[i] === EYE && !lids[i] && p.bare[i] > 95, [206, 150, 110], 0.6 * t);
  p.ink(p.of(LIP), [92, 72, 128], 0.8 * t);
  const face = p.of(SKIN + LIP + EYE);
  const off = grown(where((i) => !face[i]));
  const flesh = p.of(SKIN + NECK);
  const veins = new Uint8Array(ALL);
  const vein = (r: Dice, x: number, y: number, way: number, n: number, forks = 0): void => {
    let a = way;
    for (let k = 0; k < Math.trunc(n); k++) {
      const i = Math.trunc(y) * N + Math.trunc(x);
      if (x < 0 || x >= N || y < 0 || y >= N || !flesh[i]) return;
      veins[i] = 1;
      a += r.normal(0.28) + 0.25 * (way - a);
      x += Math.cos(a) * 0.95;
      y += Math.sin(a) * 0.95;
      if (forks < 2 && r.next() < 0.075) vein(r, x, y, a + (r.next() < 0.5 ? -1 : 1) * r.between(0.5, 0.9), n * 0.45, forks + 1);
    }
  };
  const edgeAt = (y: number, side: number): number | null => {
    const row = Array.from({ length: N }, (_, x) => x).filter((x) => p.at(x, y) === SKIN);
    return row.length ? (side < 0 ? row[0] + 1.5 : row[row.length - 1] - 0.5) : null;
  };
  const [up, apart] = [-Math.PI / 2, u * APART];
  for (const side of [-1, 1]) {
    const go = (name: string, x: number, y: number, a: number, n: number) => vein(p.dice(`vein${side}${name}`), x, y, a, n * t);
    for (const [far, a, n] of [[0.35, -1.45, 20], [0.7, -1.75, 26]]) go(`neck${far}`, middle + side * far * apart * 0.62, N - 1.5, up + side * (a - up) * 0.35, n);
    const jaw = edgeAt(mouth[1], side);
    if (jaw !== null) {
      go("jaw", jaw, mouth[1] + 1, up - side * 0.55, 15);
      go("cheek", jaw, mouth[1] - 2, up - side * 0.95, 11);
    }
    const temple = edgeAt(top - 4 * u, side);
    if (temple !== null) go("temple", temple, top - 5 * u, -up - side * (-up - 0.5), 9);
  }
  const about = grown(veins);
  p.ink((i) => !!about[i] && !veins[i] && !!flesh[i] && !off[i], p.tone([146, 138, 146]), 0.16 * t);
  p.ink(veins, p.tone([104, 76, 124]), 0.34 + 0.26 * t);
}

/** Blows: bruises on the cheekbone, the jaw and the brow, a black eye that swells shut, a bloody nose, a split lip. */
function blunt(p: Painting, t: number): void {
  const { s, u, eye, other, middle } = p;
  const { nose, mouth, chin } = p.face.points;
  const top = eye[1];
  const flesh = p.of(SKIN + EYE);
  const spot = (m: (i: number) => boolean, c: RGB, a: number, deep: number) => p.ink((i) => !!flesh[i] && m(i), p.tone(c), a, deep);
  const bruise = (c: Point, rx: number, ry: number, k: number, tilt = 0) => {
    if (k <= 0) return;
    const [cos, sin, size] = [Math.cos(tilt), Math.sin(tilt), 0.5 + 0.5 * k];
    const far = (i: number) => {
      const [dx, dy] = [(i % N) + 0.5 - c[0], ((i / N) | 0) + 0.5 - c[1]];
      return ((dx * cos + dy * sin) / (rx * size)) ** 2 + ((dy * cos - dx * sin) / (ry * size)) ** 2 + (p.noise[i] - 0.5) * 0.7;
    };
    for (const [most, ink, a] of [[1.1, [206, 128, 112], 0.45], [0.75, [176, 84, 98], 0.6], [0.4, [126, 52, 92], 0.62 * k + 0.1], [0.14, [84, 36, 76], 0.65 * k]] as [number, RGB, number][])
      spot((i) => far(i) < most, ink, a, 1.15);
  };
  bruise([other[0] - s * u, other[1] + 7 * u], 6.2 * u, 4 * u, step(t, 0.05, 0.45), -s * 0.45);
  bruise([mouth[0] - s * 6.5 * u, mouth[1] + 2 * u], 4.6 * u, 3 * u, step(t, 0.5, 0.95), s * 0.7);
  bruise([middle + s * 3 * u, top - 8.5 * u], 4.6 * u, 3 * u, step(t, 0.42, 0.9));
  let k = step(t, 0.22, 0.7);
  if (k) {
    // the eye: the socket's ring, darkest in the fold under it; the brow's bone stays clear
    const ring = (i: number) => p.far(i, [eye[0], top + 1.2 * u], 6.6 * u, 4.9 * u, 0.4);
    const under = (i: number) => ((i / N) | 0) + 0.5 > top - 3.3 * u;
    for (const [most, ink, a] of [[1.15, [190, 104, 104], 0.5], [0.85, [142, 62, 98], 0.62], [0.5, [98, 40, 86], 0.6]] as [number, RGB, number][])
      spot((i) => under(i) && ring(i) < most, ink, a * k, 1.1);
    const near = (e: Point, i: number) => Math.abs((i % N) - e[0]) < 8 * u;
    const stare = (i: number) => p.look === "shock" && !p.lid[i] && p.parts[i] === EYE && p.bare[i] > 110 && near(eye, i);
    for (let i = 0; i < ALL; i++) if (stare(i)) for (let q = 0; q < 3; q++) p.rgb[3 * i + q] = p.bare[i] * [0.92, 0.72, 0.72][q]; // a blank eye shows through it
    p.ink((i) => !!flesh[i] && !stare(i) && p.far(i, [eye[0], top + 3 * u], 5 * u, 1.3 * u, 0) < 1, [62, 24, 58], 0.6 * k);
    const white = (i: number) => p.parts[i] === EYE && p.bare[i] > 90;
    if (!p.face.looks) p.ink(white, [190, 60, 54], 0.7 * k);
    else if (!SHUT.includes(p.look)) {
      const blank = p.look === "shock"; // its whites are all there is to tell it by
      p.ink((i) => white(i) && near(eye, i), [190, 60, 54], (blank ? 0.2 : 0.7) * k);
      p.ink((i) => white(i) && near(other, i), [226, 120, 112], (blank ? 0.1 : 0.3) * k);
    }
    if (swollen(t) && p.look !== "shock") spot((i) => p.far(i, [eye[0] - 1, top - 0.9 * u], 3 * u, u, 0) < 1, [168, 96, 120], 0.5, 1);
  }
  k = step(t, 0.3, 0.6);
  if (k) spot((i) => p.far(i, [nose[0], nose[1] - 2.2 * u], 2.3 * u, 3 * u, 0.2) < 1, [196, 70, 66], 0.5 * k, 1);
  k = step(t, 0.12, 0.55);
  if (k) p.flow("nose", nose[0] - s * 1.5 * u, nose[1] + 1.2 * u, 2 + (chin[1] - nose[1] + 4) * k, 0.9 + 0.8 * k);
  k = step(t, 0.4, 0.85);
  if (k) p.flow("nose2", nose[0] + s * 1.5 * u, nose[1] + 1.2 * u, 2 + (chin[1] - nose[1]) * k, 0.9 + 0.4 * k);
  k = step(t, 0.28, 0.7);
  if (k) {
    const split = mouth[0] + s * 2.6 * u;
    p.ink((i) => p.parts[i] === LIP && Math.hypot((i % N) + 0.5 - split, ((i / N) | 0) + 0.5 - mouth[1]) < 3.4 * u, [150, 40, 48], 0.6);
    const lip = where((i) => (LIP + SKIN).includes(p.parts[i]) && Math.abs((i % N) + 0.5 - split) < 0.75 && Math.abs(((i / N) | 0) + 0.5 - mouth[1]) < (0.9 + k) * u);
    p.later.push([lip, p.blood.dark, 1, 0.5]);
    p.flow("lip", split + s * 0.6 * u, mouth[1] + 1.5 * u, (chin[1] - mouth[1] + 7) * k, 1 + 0.5 * k);
  }
  k = step(t, 0.35, 0.8);
  if (k) p.ink(p.of(MOUTH), [74, 8, 14], 0.6 * k, 1.1); // the teeth too
  k = step(t, 0.6, 1);
  if (!k) return;
  p.drench([middle - s * 3 * u, top], 1 + 13 * k);
  for (const [x, rows] of [[5.5, 16], [2.5, 30], [-1.5, 9]]) p.flow(`scalp${x}`, middle - s * x * u, top - 10 * u, rows * k, 1);
}

const swollen = (t: number) => step(t, 0.5, 0.8) > 0.3;

/** A blade: cuts on the cheek, over the eye, at the mouth, across the nose and on the brow; the scalp bleeds last. */
function slashing(p: Painting, t: number): void {
  const { s, u, eye, other, middle } = p;
  const { nose, mouth } = p.face.points;
  const top = eye[1];
  const cuts: [number, [Point, Point, Point], number][] = [
    [0.05, [[other[0] - s * 3.5 * u, other[1] + 5 * u], [other[0], other[1] + 8.5 * u], [other[0] + s * 4 * u, other[1] + 9.5 * u]], 2],
    [0.25, [[eye[0] - s * 3 * u, top - 8 * u], [eye[0] + s * 1.5 * u, top - 5 * u], [eye[0] + s * 3.5 * u, top - 1.5 * u]], 3],
    [0.42, [[mouth[0] + s * 8 * u, mouth[1] - 5 * u], [mouth[0] + s * 5 * u, mouth[1] - u], [mouth[0] + s * 3.2 * u, mouth[1] + 4.5 * u]], 2],
    [0.58, [[nose[0] - s * 3.5 * u, nose[1] - 5 * u], [nose[0], nose[1] - 4 * u], [nose[0] + s * 4 * u, nose[1] - 2 * u]], 2],
    [0.72, [[middle - s * 7 * u, top - 9 * u], [middle - s * 2 * u, top - 11 * u], [middle + s * 2 * u, top - 8.5 * u]], 4],
  ];
  for (const [from, curve, drips] of cuts) {
    const k = step(t, from, from + GROWN);
    if (k) p.cut(`cut${from}`, curve, 0.55 + 0.55 * k, drips, 3 + 24 * k, 0.5 + 0.5 * k);
  }
  const k = step(t, 0.62, 1);
  if (!k) return;
  const from = p.drench([middle - s * 3 * u, top], 1 + 13 * k);
  p.flow("seep", from[0], from[1] + 1, 2 + 16 * k, 1);
}

/** A point: holes in the cheek, the brow, by the mouth, under the eye and in the nose, each with one run. */
function piercing(p: Painting, t: number): void {
  const { s, u, eye, other, middle } = p;
  const { nose, mouth } = p.face.points;
  const skin = p.of(SKIN + LIP);
  const holes: [number, Point][] = [
    [0.05, [other[0] - s * 0.5 * u, other[1] + 8 * u]],
    [0.28, [middle + s * 2.5 * u, eye[1] - 8 * u]],
    [0.48, [mouth[0] + s * 6 * u, mouth[1] + 1.5 * u]],
    [0.64, [eye[0] + s * 1.5 * u, eye[1] + 7 * u]],
    [0.78, [nose[0] - s * 0.3 * u, nose[1] - 6 * u]],
  ];
  for (const [from, c] of holes) {
    const k = step(t, from, from + GROWN);
    if (!k || !(SKIN + LIP).includes(p.at(...c))) continue;
    p.flow(`hole${from}`, c[0], c[1] + 1, 4 + 26 * k, 1 + 0.9 * k);
    for (const [reach, ink, a] of [[1.9 + k, p.tone(p.blood.raw), 0.55], [1.25 + 0.75 * k, p.blood.lit, 0.95], [0.75 + 0.6 * k, times(p.blood.dark, 0.3), 1]] as [number, RGB, number][]) {
      const m = where((i) => !!skin[i] && Math.hypot((i % N) + 0.5 - c[0], ((i / N) | 0) + 0.5 - c[1]) * (1 + 0.25 * (p.noise[i] - 0.5)) < reach * u);
      p.later.push([m, ink, a, 0.4]);
    }
  }
}

/** Fire, from one side of the face: skin blisters, chars and cracks; hair turns to ash and is eaten from its edge. */
function burnt(p: Painting, t: number): void {
  const { s, u, fine, noise } = p;
  const { nose } = p.face.points;
  const face = p.of(SKIN + LIP + EYE + MOUTH);
  const row = Array.from({ length: N }, (_, x) => x).filter((x) => face[Math.trunc(nose[1]) * N + x]);
  const side = row.length ? (s > 0 ? row[0] : row[row.length - 1]) : p.middle;
  const from: Point = [side + s * 1.5 * u, nose[1] - u];
  const far = Float64Array.from({ length: ALL }, (_, i) => Math.sqrt(p.far(i, from, 19 * u, 25 * u, 0)) + (noise[i] - 0.5) * 0.42);
  for (const [z, k] of [[face, 1], [p.of(NECK), 0.82]] as [Mask, number][]) {
    const g = far.map((v) => v / (0.25 + 0.95 * t) / k);
    const spot = (m: (i: number) => boolean, c: RGB, a: number, deep: number) => p.ink((i) => !!z[i] && m(i), c, a, deep);
    spot((i) => g[i] < 1.3, p.tone([206, 128, 110]), 0.45, 1.3);
    spot((i) => g[i] < 1.02, p.tone([176, 80, 66]), 0.6, 1.45);
    spot((i) => g[i] < 0.82 && noise[i] > 0.38, p.tone([132, 48, 38]), 0.66, 1.4);
    const char = where((i) => !!z[i] && ((g[i] < 0.66 && noise[i] < 0.62) || g[i] < 0.34));
    const about = grown(char);
    p.ink(char, [82, 56, 48], 0.84, 1.6);
    p.ink(shrunk(char), [50, 38, 36], 0.6, 1.5);
    spot((i) => !!about[i] && !char[i] && fine[i] > 0.5, [150, 40, 28], 0.7, 0.8);
    p.ink((i) => !!char[i] && fine[i] > 0.93, [206, 88, 40], 0.85, 0.3);
    spot((i) => g[i] > 0.7 && g[i] < 1 && fine[i] > 0.93, p.tone([238, 190, 152]), 0.7, 0.6);
  }
  const hair = p.of(HAIR);
  const g = far.map((v) => v / (0.3 + 0.95 * t));
  const ash = Array.from({ length: N }, p.dice("ash").next);
  p.ink((i) => !!hair[i] && g[i] < 1.1, [96, 76, 64], 0.5 + 0.2 * t, 1.5);
  p.ink((i) => !!hair[i] && g[i] < 0.75 && ash[i % N] > 0.3, [56, 46, 42], 0.72, 1.6);
  p.ink((i) => !!hair[i] && g[i] < 0.9 && fine[i] > 0.95, [150, 140, 130], 0.5, 1);
  const frizz = blurred(Float64Array.from({ length: ALL }, p.dice("frizz").next), 1.7);
  const most = 1 + 5.5 * t;
  const deep = depths(p.on, 2 * most);
  const gone = where((i) => !!hair[i] && g[i] < 1 && deep[i] < most * clip(0.95 + 9 * (frizz[i] - 0.5), 0, 2));
  const nosed = Math.trunc(nose[1]) * N + Math.trunc(nose[0]);
  const left = joined(where((i) => !!p.on[i] && !gone[i]), where((i) => i === nosed)); // no tuft hangs in the air
  for (let i = 0; i < ALL; i++) if (hair[i] && !left[i]) p.on[i] = 0;
  const rim = grown(gone);
  p.ink((i) => !!hair[i] && !!rim[i] && fine[i] > 0.72, [214, 98, 38], 0.9, 0.2);
}

/** Acid, on the cheek that the hair leaves freer: it runs as blood does and eats the skin; hair only dulls and thins. */
function acid(p: Painting, t: number): void {
  const { s, u, eye, other, fine, noise } = p;
  const room = (q: Point) => {
    let n = 0;
    for (let i = 0; i < ALL; i++) if (p.calm[i] === SKIN && Math.hypot((i % N) + 0.5 - q[0], ((i / N) | 0) + 0.5 - q[1] - 6 * u) < 6 * u) n++;
    return n;
  };
  const free = room(eye) > 1.25 * room(other) || p.bareSkin(eye) > p.bareSkin(other) + 1;
  const [at, o] = free ? [eye, 1] : [other, -1];
  const c: Point = [at[0] + o * s * 1.5 * u, at[1] + 5 * u];
  const tone = (ink: RGB) => times(ink, Math.max(p.depth, 0.68));
  const size = [(4 + 5.5 * t) * u, (3 + 5.5 * t) * u];
  const blood = p.wet.slice();
  p.wet.fill(0);
  [0, -0.45, 0.5, -0.9, 0.95, -0.2, 0.25].forEach((q, n) => {
    const r = p.dice(`acid${n}`);
    const [far, big] = [r.between(0.35, 1.1), r.next() < 0.5];
    if (Math.abs(q) * 7 < 3 + 4.5 * t) p.flow(`acid${n}`, c[0] + q * 7 * u, c[1] + 2 * u, (5 + 24 * t) * far, big ? 2 : 1, false);
  });
  const run = p.wet.slice();
  p.wet.set(blood);
  const flesh = p.of(SKIN + LIP + EYE + NECK);
  const pool = where((i) => p.far(i, c, size[0], size[1], 1.5) < 1);
  const eaten = where((i) => !!flesh[i] && !!(pool[i] || run[i]) && (t >= 0.5 || p.parts[i] !== EYE));
  const about = grown(eaten);
  const near = where((i) => !!about[i] && !eaten[i] && !!flesh[i]);
  const inner = shrunk(eaten);
  p.ink(near, tone([222, 150, 120]), 0.5, 1.1);
  p.ink(eaten, tone([206, 112, 84]), 0.75, 1.5);
  p.ink((i) => !!eaten[i] && noise[i] > 0.42, tone([172, 58, 48]), 0.72, 1.45);
  p.ink((i) => !!inner[i] && noise[i] > 0.58, [112, 26, 28], 0.75, 1.2);
  p.ink((i) => !!eaten[i] && !!run[i] && !pool[i], tone([196, 176, 92]), 0.5, 1.1);
  p.ink((i) => (!!eaten[i] && noise[i] < 0.36) || (!!near[i] && fine[i] > 0.72), tone([206, 200, 112]), 0.62, 1.1);
  p.ink((i) => !!eaten[i] && fine[i] > 0.955, [236, 240, 186], 0.8, 0.2);
  p.ink((i) => p.parts[i] === EYE && !!eaten[i], [214, 206, 170], 0.6, 0.7);
  const wisps = Array.from({ length: N }, p.dice("thin").next);
  const matted = where((i) => p.parts[i] === HAIR && p.far(i, c, (5 + 7 * t) * u, (6 + 7 * t) * u, 2.2) < 1);
  p.ink(matted, [128, 122, 62], 0.26, 1.2);
  p.ink((i) => !!matted[i] && wisps[i % N] > 0.72, [150, 96, 70], 0.4, 1);
}

/** The blood laid down: soaked in, run, and the open wounds over it. */
function bleed(p: Painting): void {
  const { blood, soak, wet, light } = p;
  const sheen = Array.from({ length: N }, p.dice("sheen").next);
  const hair = where((i) => p.parts[i] === HAIR && soak[i] > 0.5);
  p.ink(hair, times(blood.ink, 0.61), 0.86, 1.1);
  p.ink((i) => !!hair[i] && light[i] > 1.02 && sheen[i % N] > 0.7, blood.ink, 0.6, 0.8);
  p.ink((i) => !!hair[i] && light[i] < 0.85, times(blood.ink, 0.31), 0.5, 1);
  p.ink((i) => p.parts[i] === CLOTH && soak[i] > 0.2, times(blood.ink, 0.94), 0.75, 1);
  const run = where((i) => !!wet[i] && (SKIN + LIP).includes(p.parts[i]));
  p.ink(run, blood.mid, 0.93, 0.8);
  p.ink((i) => !!run[i] && i % N > 0 && !!run[i - 1] && (i % N === N - 1 || !run[i + 1]), blood.lit, 0.75, 0.4); // the lit side of a wide one
  p.ink((i) => !!run[i] && wet[i] === 2, blood.dark, 0.95, 0.4);
  p.ink((i) => !!wet[i] && p.parts[i] === NECK, times(blood.mid, 0.72), 0.9, 0.55);
  for (const [m, c, a, deep] of p.later) p.ink(m, c, a, deep);
}

/** The lens over the black eye, cracked. */
function crack(p: Painting, t: number): void {
  const r = p.dice("lens");
  const [x, y] = [p.eye[0] + p.s * 0.8 * p.u, p.eye[1] + 0.5 * p.u];
  const turn = r.next();
  const line = new Uint8Array(ALL);
  for (const a of [0.3, 2.5, 4.4])
    for (let q = 0.5; q < 4.2 * p.u * step(t, 0.2, 0.6); q += 0.5) {
      const [cx, cy] = [x + Math.cos(a + turn) * q, y + Math.sin(a + turn) * q * 0.8];
      if ((SKIN + EYE).includes(p.at(cx, cy))) line[Math.trunc(cy) * N + Math.trunc(cx)] = 1;
    }
  for (let i = 0; i < ALL; i++) if (line[i]) for (let k = 0; k < 3; k++) p.rgb[3 * i + k] = 0.5 * p.rgb[3 * i + k] + 0.5 * [226, 236, 240][k];
}

/** The dead: the skin goes grey, the lips with it; the hair and the cloth only lose their light. */
function pale(p: Painting): void {
  for (let i = 0; i < ALL; i++) {
    const flesh = (SKIN + LIP + EYE + NECK + MOUTH).includes(p.parts[i]);
    const [keep, dim, tint] = flesh ? [0.38, 0.8, [0.97, 1, 1.02]] : [0.75, 0.72, [1, 1, 1]];
    const grey = lum(p.rgb[3 * i], p.rgb[3 * i + 1], p.rgb[3 * i + 2]);
    for (let k = 0; k < 3; k++) p.rgb[3 * i + k] = (keep * p.rgb[3 * i + k] + (1 - keep) * grey) * dim * tint[k];
  }
}

/** The face of fighter `who` as RGBA pixels, FACE_SIDE a side: their `wounds` in the blood that `blood` names (a wire
 * entry's material and colour: lookOf()), dead or not, in that `look` (the dead's, without one: the eyes closed), and its
 * rim. The same arguments always give the same pixels. */
export function paintFace(face: Face, who: string, wounds: Wounds = {}, blood = "", dead = false, look: Look | "" = ""): Uint8ClampedArray<ArrayBuffer> {
  const share = (look: keyof Wounds) => clip(wounds[look] ?? 0, 0, 1);
  const shown = withLook(face, look || (dead ? "limp" : ""));
  const p = new Painting(shown.face, shown.look, face, who, bloodOf(lookOf(blood)), shown.lids, swollen(share("blunt")));
  const harms: [keyof Wounds, (p: Painting, t: number) => void][] = [["poison", poison], ["blunt", blunt], ["slashing", slashing], ["piercing", piercing], ["burnt", burnt], ["acid", acid]];
  for (const [harm, draw] of harms) if (share(harm)) draw(p, share(harm));
  bleed(p);
  if (p.parts.includes(GLASS) && share("blunt") > 0.35) crack(p, share("blunt"));
  if (dead) pale(p);
  const out = new Uint8ClampedArray(4 * ALL);
  const rim = grown(p.on);
  for (let i = 0; i < ALL; i++) if (p.on[i] || rim[i]) out.set([...(p.on[i] ? p.rgb.subarray(3 * i, 3 * i + 3) : RIM), 255], 4 * i);
  return out;
}

const KEPT = 64; // the faces kept painted
const painted = new Map<string, Uint8ClampedArray<ArrayBuffer>>();

/** What the picture of a card's face depends on: it is painted again only when this changes. */
export function faceKey(name: string, who: string, wounds: Wounds | undefined, blood: string | undefined, dead: boolean, look: Look | "" = ""): string {
  return JSON.stringify([name, who, Object.entries(wounds ?? {}).sort(), blood ?? "", dead, look]);
}

/** Put a card's face on its canvas; `key` is faceKey()'s, and one painted before is drawn from the cache. */
export function drawFace(canvas: HTMLCanvasElement, key: string, face: Face, who: string, wounds?: Wounds, blood?: string, dead = false, look: Look | "" = ""): void {
  const known = key + face.palette.join("");
  const pixels = painted.get(known) ?? paintFace(face, who, wounds, blood, dead, look);
  painted.delete(known);
  painted.set(known, pixels);
  if (painted.size > KEPT) painted.delete(painted.keys().next().value!);
  canvas.getContext("2d")?.putImageData(new ImageData(pixels, N, N), 0, 0);
}

export const FLINCH = 900; // how long a flinch shows, in milliseconds: a hit's flash is too short to read a face

/** The flinch of one card: its look for FLINCH when a new one comes, then the card's own.
 *
 * What the card had when it was first seen is no news, and so is the same one again. */
export class Flinch {
  private seen: string;
  private look: Look | "" = "";
  private until = -Infinity;

  constructor(flinch: string | undefined) {
    this.seen = flinch ?? "";
  }

  /** What to show at `now` (milliseconds) of a card with this `flinch` and this `look`, and for how long (0: till it changes). */
  shown(flinch: string | undefined, look: Look | "", now: number): { look: Look | ""; left: number } {
    if ((flinch ?? "") !== this.seen) {
      this.seen = flinch ?? "";
      if (flinch) [this.look, this.until] = [flinch.split(":")[0] as Look, now + FLINCH];
    }
    if (look === "limp" || look === "shock") this.until = -Infinity; // nobody winces as they go down
    return now < this.until ? { look: this.look, left: this.until - now } : { look, left: 0 };
  }
}
