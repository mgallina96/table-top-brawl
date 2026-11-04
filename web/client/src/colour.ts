// Colours as Textual works them out (textual.color, 8.2): the theme's variables (theme.json, generated from
// textual-dark), a colour composed over the background beneath it, `auto` as the contrast rule picks it, `dim` as
// Textual's ANSI filter blends it. The client composes what the server's renderer composed: each element knows the
// opaque background beneath it (its ink), so a translucent colour, a tint, a dim span or an `auto` colour comes out
// as Textual draws it.
import VARIABLES from "./theme.json";

export const THEME: Record<string, string> = VARIABLES;
export const DIM_FACTOR = 0.66; // textual.constants.DIM_FACTOR

/** An RGB colour with its alpha (0..1); `auto`: the contrast colour of what it is put on, at `a`. */
export interface Colour {
  r: number;
  g: number;
  b: number;
  a: number;
  auto?: boolean;
}

export const WHITE: Colour = { r: 255, g: 255, b: 255, a: 1 };
export const BLACK: Colour = { r: 0, g: 0, b: 0, a: 1 };
export const TRANSPARENT: Colour = { r: 0, g: 0, b: 0, a: 0 };

function hexColour(text: string): Colour | null {
  const m = /^#([0-9a-f]{3,8})$/i.exec(text);
  if (!m) return null;
  let h = m[1];
  if (h.length === 3 || h.length === 4) h = [...h].map((c) => c + c).join("");
  if (h.length !== 6 && h.length !== 8) return null;
  const n = (i: number) => parseInt(h.slice(i, i + 2), 16);
  return { r: n(0), g: n(2), b: n(4), a: h.length === 8 ? n(6) / 255 : 1 };
}

const NAMED: Record<string, string> = {
  white: "#ffffff",
  black: "#000000",
  red: "#ff0000",
  green: "#008000",
  blue: "#0000ff",
  yellow: "#ffff00",
  transparent: "#00000000",
};

/** A colour's text as Textual's CSS reads it: `#rgb[a]`, `#rrggbb[aa]`, `$variable`, `auto`, each with an alpha
 * `N%` after it (multiplying the colour's own); null for `initial`, `none` or what isn't a colour. */
export function parse(text: string | undefined | null, depth = 0): Colour | null {
  if (!text || depth > 4) return null;
  const parts = text.trim().split(/\s+/);
  let alpha = 1;
  if (parts.length > 1 && /^\d+(\.\d+)?%$/.test(parts[parts.length - 1])) {
    alpha = parseFloat(parts.pop()!) / 100;
  }
  const word = parts.join(" ");
  let c: Colour | null = null;
  if (word === "auto") c = { ...WHITE, auto: true };
  else if (word.startsWith("$")) c = parse(THEME[word.slice(1)], depth + 1);
  else if (word.startsWith("#")) c = hexColour(word);
  else if (word in NAMED) c = hexColour(NAMED[word]);
  if (!c) return null;
  return { ...c, a: c.a * alpha };
}

function channel(x: number): number {
  return Math.max(0, Math.min(255, Math.trunc(x)));
}

/** `fore` laid over the opaque `back` (Textual's `back + fore`: a blend by fore's alpha, opaque). An `auto` colour
 * is the contrast text of `back` first. */
export function over(back: Colour, fore: Colour): Colour {
  const f = fore.auto ? contrast(back, fore.a) : fore;
  const t = f.a;
  return {
    r: channel(back.r + (f.r - back.r) * t),
    g: channel(back.g + (f.g - back.g) * t),
    b: channel(back.b + (f.b - back.b) * t),
    a: 1,
  };
}

/** Textual's brightness: perceived, 0..1. */
export function brightness(c: Colour): number {
  return (299 * c.r + 587 * c.g + 114 * c.b) / 1000 / 255;
}

/** The contrast text of `back` (Color.get_contrast_text()): white on a dark colour, black on a light one, at `a`. */
export function contrast(back: Colour, a = 0.95): Colour {
  return { ...(brightness(back) < 0.5 ? WHITE : BLACK), a };
}

/** A dim colour: `fore` blended toward `back` by DIM_FACTOR, truncated as Textual's filter truncates. */
export function dim(back: Colour, fore: Colour): Colour {
  return {
    r: Math.trunc(back.r + (fore.r - back.r) * DIM_FACTOR),
    g: Math.trunc(back.g + (fore.g - back.g) * DIM_FACTOR),
    b: Math.trunc(back.b + (fore.b - back.b) * DIM_FACTOR),
    a: 1,
  };
}

const hex2 = (n: number) => Math.round(n).toString(16).padStart(2, "0");

/** `#rrggbb` (opaque) or `#rrggbbaa`. */
export function hex(c: Colour): string {
  const base = `#${hex2(c.r)}${hex2(c.g)}${hex2(c.b)}`;
  return c.a >= 1 ? base : base + hex2(c.a * 255);
}

/** A text style's flags (`bold reverse`, `b`, `$button-focus-text-style`, `none`). */
export interface TextStyle {
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  strike?: boolean;
  reverse?: boolean;
  dim?: boolean;
}

export function textStyle(text: string | undefined, depth = 0): TextStyle | null {
  if (text === undefined || depth > 4) return null;
  const t = text.trim();
  if (t.startsWith("$")) return textStyle(THEME[t.slice(1)], depth + 1);
  const out: TextStyle = {};
  for (const w of t.split(/\s+/)) {
    if (w === "bold" || w === "b") out.bold = true;
    else if (w === "italic" || w === "i") out.italic = true;
    else if (w === "underline" || w === "u") out.underline = true;
    else if (w === "strike" || w === "s") out.strike = true;
    else if (w === "reverse" || w === "r") out.reverse = true;
    else if (w === "dim" || w === "d") out.dim = true;
  }
  return out;
}
