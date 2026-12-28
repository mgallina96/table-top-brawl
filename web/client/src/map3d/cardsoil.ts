// The soil on a card's picture (web-map-3d, "Soiled cards in 3D"), on the picture's own mosaic: whole pixels of it are
// recoloured, each keeping its own lightness, so the folds, the face and the edges under a stain still show. The flat
// map's painter (bloodied.ts) is for a label's glyphs: at a card's size its round blots hid what they were on.
//
// Each look has a field over the figure, the same for the same fighter: how soon every pixel is reached (patches round
// wounds spread over the body, runs down from them, drops). A look covers the pixels reached first, up to its share of
// the ink, so more of it grows the same stains. The face is reached late, by its distance from the head's middle: held
// back above a line, stains ended in a straight edge across the shoulders. The black rim and the chest's plate stay clean.
import { CHAR, EMBER, LIVID, PIT, SICKLY, SINGE, STEPS, paletteOf, type Coat, type Cover, type Stain } from "../bloodied";
import { rng } from "../ground";

type RGB = [number, number, number];
export type Box = [x: number, y: number, w: number, h: number];

/** A picture's mosaic, in its canvas's pixels: `px` a mosaic pixel's side, a corner of one at (`x`, `y`), `tall` the
 * figure's height; `head` the ellipse of the head (its middle and radii), `plate` the label's (stainless). */
export interface Mosaic {
  px: number;
  x: number;
  y: number;
  tall: number;
  head?: Box | null;
  plate?: Box | null;
}

export const COVER: Cover = [0.35, 0.6]; // with no settings sent (an old server)
export const TOGETHER = 1.4; // all the looks together cover this many times the most of one, at most
const [FACE, ROUND] = [1.05, 1.9]; // it is spared whole within this many radii of the head, no more past that many
const WOUNDS = 16;
const DROPS = 90;
const CHIPS = 260; // bone's: drops alone
const ACID: [RGB, RGB] = [[150, 170, 40], [112, 134, 30]];
const GLINT: RGB = [225, 230, 245]; // oil's
const MIDTONE = 0.4; // what is under a stain leaves its ink as it is at this lightness

const rgb = (c: string): RGB => (c[0] === "#" ? [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)) : c.match(/\d+/g)!.slice(0, 3).map(Number)) as RGB;
const [BURNT, SINGED, GLOWING, PURPLE, GREEN, PALE] = [CHAR, SINGE, EMBER, LIVID, SICKLY, PIT].map(rgb);
const lightness = ([r, g, b]: RGB) => (0.3 * r + 0.59 * g + 0.11 * b) / 255;

/** The chances of `key`'s stains of one look. */
function chances(key: string, coat: Coat): () => number {
  let seed = 7;
  for (const ch of `${key}:${coat.soil}`) seed = (seed * 31 + ch.charCodeAt(0)) | 0;
  return rng(seed);
}

/** The mosaic's pixels read off the picture: `w` x `h` of them, each one's colour (null: nothing to stain there: no
 * ink, the black rim, the plate) and the numbers of the ones with a colour. */
interface Ink {
  w: number;
  h: number;
  base: (RGB | null)[];
  all: number[];
}

/** Calls `fn` with the offset in `d` of each inked pixel of the canvas that mosaic pixel (`x`, `y`) has. */
function within(d: Uint8ClampedArray, width: number, m: Mosaic, x: number, y: number, fn: (at: number) => void): void {
  const [x0, y0] = [(m.x % m.px) + x * m.px, (m.y % m.px) + y * m.px];
  for (let v = 0; v < m.px; v++)
    for (let u = 0; u < m.px; u++) {
      const at = 4 * ((y0 + v) * width + x0 + u);
      if (d[at + 3] > 127 && d[at] + d[at + 1] + d[at + 2] > 5) fn(at); // the rim is pure black
    }
}

function inkOf(d: Uint8ClampedArray, width: number, height: number, m: Mosaic): Ink {
  const [ox, oy] = [m.x % m.px, m.y % m.px];
  const [w, h] = [Math.floor((width - ox) / m.px), Math.floor((height - oy) / m.px)];
  const base: (RGB | null)[] = [];
  const all: number[] = [];
  const plated = (x: number, y: number) => {
    if (!m.plate) return false;
    const [px, py, pw, ph] = m.plate;
    return ox + (x + 1) * m.px > px && ox + x * m.px < px + pw && oy + (y + 1) * m.px > py && oy + y * m.px < py + ph;
  };
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const sum: RGB = [0, 0, 0];
      let n = 0;
      if (!plated(x, y))
        within(d, width, m, x, y, (at) => {
          n++;
          for (let k = 0; k < 3; k++) sum[k] += d[at + k];
        });
      const inked = n >= m.px * m.px * 0.3; // a braille dot is less than its square
      if (inked) all.push(y * w + x);
      base.push(inked ? (sum.map((v) => v / n) as RGB) : null);
    }
  return { w, h, base, all };
}

/** What a look's stains are like: with patches or drops alone, how many runs a wound has at most, all ways or down. */
function habit(coat: Coat, mat: string): { patches: boolean; runs: number; down: boolean; drops: number } {
  if (coat.soil === "poison") return { patches: true, runs: 3, down: false, drops: DROPS };
  if (coat.soil === "acid") return { patches: true, runs: 1, down: true, drops: DROPS };
  if (coat.soil === "burnt" || mat === "ash") return { patches: true, runs: 0, down: true, drops: DROPS };
  return mat === "bone" ? { patches: false, runs: 0, down: true, drops: CHIPS } : { patches: true, runs: 3, down: true, drops: DROPS };
}

/** The field of a look: when each pixel is reached (Infinity: never), and which ones by a run or a drop. */
function fieldOf(ink: Ink, m: Mosaic, coat: Coat, mat: string, late: number, r: () => number): { when: Float32Array; wet: Uint8Array } {
  const { w, h, base, all } = ink;
  const unit = m.tall / 96 / m.px; // a 96th of the figure, in mosaic pixels
  const when = new Float32Array(w * h).fill(Infinity);
  const wet = new Uint8Array(w * h);
  const [hx, hy, rx, ry] = m.head ? [(m.head[0] - (m.x % m.px)) / m.px, (m.head[1] - (m.y % m.px)) / m.px, m.head[2] / m.px, m.head[3] / m.px] : [0, 0, 0, 0];
  const spared = (x: number, y: number) => {
    if (!rx) return 0;
    const u = Math.min(1, Math.max(0, (ROUND - Math.hypot((x + 0.5 - hx) / rx, (y + 0.5 - hy) / ry)) / (ROUND - FACE)));
    return late * u * u * (3 - 2 * u);
  };
  const reach = (fx: number, fy: number, t: number, run: boolean): boolean => {
    const [x, y] = [Math.floor(fx), Math.floor(fy)];
    const i = y * w + x;
    if (x < 0 || x >= w || y < 0 || y >= h || !base[i]) return false;
    const at = t + spared(x, y) * (run ? 0.5 : 1);
    if (at < when[i]) [when[i], wet[i]] = [at, run ? 1 : 0];
    return true;
  };
  const any = () => all[Math.floor(r() * all.length)];
  const { patches, runs, down, drops } = habit(coat, mat);
  const wounds: [number, number][] = [];
  for (let n = 0; patches && n < WOUNDS; n++) {
    // of a few places the farthest from the wounds before it, the upper body first: they spread, not pile up
    let [place, best] = [all[0], -Infinity];
    for (let k = 0; k < 7; k++) {
      const i = any();
      const [x, y] = [i % w, Math.floor(i / w)];
      const far = Math.min(40 * unit, ...wounds.map(([a, b]) => Math.hypot(a - x, b - y)));
      const score = far - Math.max(0, y - 0.18 * h) * (y > h / 2 ? 0.45 : 0.18);
      if (score > best) [place, best] = [i, score];
    }
    const [cx, cy] = [(place % w) + 0.5, Math.floor(place / w) + 0.5];
    wounds.push([cx - 0.5, cy - 0.5]);
    const from = (n / WOUNDS) * 1.3;
    const [sx, sy] = [(3 + 4 * r()) * unit, (4 + 6 * r()) * unit];
    const lobes = Array.from({ length: 6 }, () => 0.65 + 0.7 * r()); // its radius all round, in six ways
    for (let y = Math.max(0, Math.floor(cy - 3 * sy)); y < Math.min(h, cy + 3 * sy); y++)
      for (let x = Math.max(0, Math.floor(cx - 3 * sx)); x < Math.min(w, cx + 3 * sx); x++) {
        const [dx, dy] = [(x + 0.5 - cx) / sx, (y + 0.5 - cy) / sy];
        const a = ((Math.atan2(dy, dx) / Math.PI + 1) * 3) % 6;
        const [l0, l1] = [lobes[Math.floor(a)], lobes[(Math.floor(a) + 1) % 6]];
        reach(x, y, from + (Math.hypot(dx, dy) / (l0 + (l1 - l0) * (a % 1))) * 0.6 + r() * r() * 0.3, false); // a broken edge
      }
    for (let k = 0, count = Math.ceil(r() * runs); k < count; k++) {
      let [x, y] = [cx + (r() - 0.5) * 1.4 * sx, cy];
      const long = (8 + 26 * r() * r()) * unit;
      const way = r() * 2 * Math.PI;
      const [vx, vy] = down ? [0, 1] : [Math.cos(way), Math.sin(way)];
      for (let t = 0; t < long; t++) {
        if (r() < 0.12) x += r() < 0.5 ? -1 : 1;
        [x, y] = [x + vx, y + vy];
        if (!reach(x, y, from + 0.12 + (t / long) * 0.75, true)) break;
      }
    }
  }
  for (let k = 0; k < drops; k++) {
    const i = any();
    const [x, y, t] = [i % w, Math.floor(i / w), 0.15 + r() * 1.6];
    reach(x, y, t, true);
    if (r() < 0.45) reach(x + 1, y, t + 0.02, true);
    if (r() < 0.45) reach(x, y + 1, t + 0.02, true);
  }
  return { when, wet };
}

/** A stained pixel's ink and how much of it there is: `deep` how long ago it was reached (1: first, 0: last). */
function tone(coat: Coat, stain: Stain, [main, dark]: RGB[], deep: number, wet: boolean, r: () => number): [RGB, number] {
  if (coat.soil === "burnt") return deep < 0.3 ? (r() < 0.1 ? [GLOWING, 1] : [SINGED, 0.8]) : [BURNT, 0.86];
  if (coat.soil === "acid") return deep > 0.3 && r() < 0.09 ? [PALE, 0.95] : [deep > 0.62 ? dark : main, 0.7];
  if (coat.soil === "poison") return [wet || deep < 0.22 ? GREEN : PURPLE, 0.78];
  if (stain.look.mat === "oil" && r() < 0.03) return [GLINT, 0.8];
  return [deep > 0.62 ? dark : main, wet ? 0.94 : deep > 0.62 ? 0.88 : deep > 0.25 ? 0.86 : 0.78];
}

/** Soil the picture on `g` (`width` x `height`, its mosaic `m`) with `stain`, always alike for the same `key`. */
export function soilCard(g: CanvasRenderingContext2D, width: number, height: number, key: string, stain: Stain, m: Mosaic): void {
  const coats = stain.coats.filter((c) => c.level > 0);
  if (!coats.length) return;
  const [most, late] = stain.cover ?? COVER;
  if (!(most > 0)) return;
  const image = g.getImageData(0, 0, width, height);
  const ink = inkOf(image.data, width, height, m);
  if (!ink.all.length) return;
  const now = ink.base.slice();
  const shares = coats.map((c) => most * Math.min(1, c.level / STEPS) ** 0.8);
  const fit = Math.min(1, Math.min(1, most * TOGETHER) / shares.reduce((a, b) => a + b));
  coats.forEach((coat, c) => {
    const r = chances(key, coat);
    const { when, wet } = fieldOf(ink, m, coat, coat.soil === "blood" ? stain.look.mat : "", late, r);
    const reached = ink.all.filter((i) => when[i] < Infinity).sort((a, b) => when[a] - when[b]);
    const n = Math.min(reached.length, Math.round(ink.all.length * shares[c] * fit));
    const p = paletteOf(stain.look);
    const inks = coat.soil === "acid" ? ACID : [rgb(p.ink), rgb(p.dark)];
    for (let k = 0; k < n; k++) {
      const i = reached[k];
      const under = ink.base[i]!;
      const [colour, much] = tone(coat, stain, inks, 1 - k / n, wet[i] === 1, r);
      const over = lightness(under) - MIDTONE;
      const shade = 1 + over * (over < 0 ? 1.3 : 0.55); // a light fold's stain is lighter than a dark one's
      now[i] = under.map((v, j) => v + (Math.min(255, colour[j] * shade) - v) * much) as RGB;
    }
  });
  for (const i of ink.all)
    if (now[i] !== ink.base[i])
      within(image.data, width, m, i % ink.w, Math.floor(i / ink.w), (at) => {
        for (let k = 0; k < 3; k++) image.data[at + k] = Math.round(now[i]![k]);
      });
  g.putImageData(image, 0, 0);
}
