// A portrait's palette, read for drawing: its digits, and what a colour's shadow, its torn edge and its blood are among
// the palette's own colours, so a picture in tatters is still a mosaic of them (bodies.ts, tears.ts).
import { paletteOf, type StainLook } from "../bloodied";
import { rgbaOf } from "./vfx/arc";

const DIGITS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
const OLD = 32; // a palette of at most so many colours reads a capital as its small letter (portraits.py: OWN_COLOURS)
const [DARKER, LESS] = [0.86, 0.03]; // a shadow's light (OKLab's), of the colour's: this much of it, less this
const TINT = 8; // how much a colour's tint counts against its light when its darker one is looked for

/** The palette's number of a portrait's digit, in a palette of so many `colours`. */
export const digitOf = (digit: string, colours = OLD): number => DIGITS.indexOf(colours > OLD ? digit : digit.toLowerCase());

/** A portrait's rows as palette numbers, one after the other (-1: nothing). */
export const numbersOf = (rows: string[], colours: number): Int8Array => Int8Array.from(rows.join(""), (d) => (d === "." ? -1 : digitOf(d, colours)));

/** Each colour's darker one: of the palette's colours with less light, the nearest to it in its shadow, the tint much
 * more than the light: a white's is a grey, not the hair's brown that is as dark. */
export function darkerOf(inks: number[]): number[] {
  const lab = inks.map(toLab);
  return lab.map((c, i) => {
    let [best, least] = [i, Infinity];
    lab.forEach((d, k) => {
      if (d[0] >= c[0] - 0.004) return;
      const far = (d[0] - c[0] * DARKER + LESS) ** 2 + (TINT * (d[1] - c[1])) ** 2 + (TINT * (d[2] - c[2])) ** 2;
      if (far < least) [best, least] = [k, far];
    });
    return best;
  });
}

/** A colour (0xRRGGBB) in OKLab, as the importer has them (portraitmaker.to_lab()). */
function toLab(ink: number): [number, number, number] {
  const [r, g, b] = [ink >> 16, (ink >> 8) & 255, ink & 255].map((v) => (v <= 0.04045 * 255 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

/** How light a colour (0xRRGGBB) looks, 0 to 1. */
export const light = (c: number): number => (0.3 * (c >> 16) + 0.59 * ((c >> 8) & 255) + 0.11 * (c & 255)) / 255;

const GREY = 26; // a colour whose channels are this near is a grey: the cloth's threads and its shadow
const DARK = 0.3; // cloth darker than this frays lighter, paler cloth has a shadow

/** The ink of a torn edge on each of a palette's inks: of its greys, a lighter one on dark cloth, a darker one on pale. */
export function edgesOf(inks: number[]): number[] {
  const spread = (c: number) => Math.max(c >> 16, (c >> 8) & 255, c & 255) - Math.min(c >> 16, (c >> 8) & 255, c & 255);
  const greys = inks.map((c, i): [number, number] => [light(c), i]).filter(([, i]) => spread(inks[i]) < GREY).sort((a, b) => a[0] - b[0]);
  if (!greys.length) return inks.map((_, i) => i);
  return inks.map((c, i) => {
    if (light(c) < DARK) return (greys.find(([l]) => l > light(c) + 0.16) ?? [0, i])[1];
    const want = light(c) * 0.66;
    return greys.reduce((a, b) => (Math.abs(b[0] - want) < Math.abs(a[0] - want) ? b : a))[1];
  });
}

const MIDTONE = 0x7a; // the red of the middle shade: the others are shares of it

/** Shades as 0xRRGGBB for that look: the reds given, or the same shares of its own ink. */
export function shadesOf(look: StainLook, reds: number[]): number[] {
  if (look.mat === "blood" && !look.colour) return reds;
  const ink = rgbaOf(paletteOf(look).ink).slice(0, 3);
  return reds.map((red) => ink.reduce((c, v) => (c << 8) | Math.min(255, Math.round((v * 255 * (red >> 16)) / MIDTONE)), 0));
}
