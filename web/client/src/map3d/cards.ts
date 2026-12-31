// The fighters in the 3D view (web-map-3d): each a card standing at their feet, facing the camera and leaning back
// LEAN degrees, their label printed on the chest in their side's colour (map-3d-cards), the side's ring and the name
// tag only in the side overlay (scene.ts); a lying fighter or a body lies flat, turned to the side they fell to (a body
// whose portrait has parts goes limp instead: ragdoll.ts, bodies.ts). A
// fighter with a portrait is that picture in its own colours, with no label (fighter-portraits: they are known by
// their looks, and a plate hides a slim body); else one with an icon is the icon's
// mosaic (icons.ts, the flat map's figure) over their footprint; every other fighter is one built-in person shape
// (PERSON), PERSON_CELLS tall, the same for everyone; these two in their side's colour. Built from the node's fields
// the flat map already has (`living`, `lying` and `figures`) and its portraits.
//
// The picture is part of the world (map-3d-cards): the mosaic (a person's 192 px square, about 132 px a cell, finer
// than the floor's text; a portrait's pixels at PORTRAIT_PX each), then the chest label (a dark plate and the label's
// text) and then the fighter's soil (cardsoil.ts, on the mosaic's own pixels) over the rest of its ink. Nothing here
// assumes the picture is one colour: the plate and the stains go over whatever ink is there.
import { figureStains, lookOf, stainKey, type Cover, type Stain, type StainLook } from "../bloodied";
import { ACTOR, SOLID, TOP } from "../grid";
import { drawMarks, mosaicOf, type FigureEntry, type IconShape } from "../icons";
import type { MakeCanvas } from "../ground";
import type { LivingEntry, LyingEntry } from "../lying";
import type { Cell } from "../protocol";
import { soilCard, type Box, type Mosaic } from "./cardsoil";
import { digitOf } from "./inks";
import { clothesOf, type Clothes, type Torn } from "./tears";
import type { TwitchEntry } from "./twitch";
import { Fall, FLOOR, type FallEntry, type LostEntry, type Parts } from "./ragdoll";

export const LEAN = 20; // degrees a standing card leans back from upright (upright it looks squashed from up here)
export const PERSON_CELLS = 1.45; // a person's card: this many cells tall and wide
export const PERSON_SIZE = 3; // the person shape's mosaic is drawn over this many cells a side (two: too coarse)
export const BODY_COLOUR = "#9e9e9e"; // a body whose cell names no colour
export const RIM_PX = 4; // the mosaic's rim, in the card canvas's pixels
export const PLATE = "#16181a"; // the chest label's plate
export const CHEST_W = 0.5; // the plate's width, in cells (a dragon's as a person's)
export const CHEST_H = 0.28; // its height
export const CHEST_TEXT = 0.22; // the label's text: this many cells tall (its em)
export const CHEST_DOWN = 0.4; // the plate's middle: this share of the way down the picture's ink
export const CHEST_FONT = '"Fira Code", monospace'; // the screen's font, bold

export const PORTRAIT_PX = 2; // a portrait's pixel, in the card canvas's (128 rows: 256 px; 96, the first ones: a person's 192)
export const BORDER_PX = 8; // a portrait's border in the side overlay, outside its rim: this wide, in the same pixels

/** A portrait: palette-indexed pixels, a row a string, a digit a pixel (portraits.py: 0 to 9, a to z,
 * then A to Z) and "." for nothing. */
export interface Portrait {
  width: number;
  height: number;
  palette: string[];
  rows: string[];
  raised?: number; // how many of the rows are above the head (an arm held up): they don't count in the fighter's size
  parts?: Parts; // the body in parts (map-3d-ragdoll): how it falls when they are killed
}

/** The person shape: every fighter with no portrait and no icon, in their side's colour. */
export const PERSON: IconShape[] = [
  ["body", "path", { d: "M38 58 L34 97 L46 97 L50 68 L54 97 L66 97 L62 58 Z" }],
  ["body", "path", { d: "M30 29 Q30 25 36 25 L64 25 Q70 25 70 29 L63 60 L37 60 Z" }],
  ["body", "path", { d: "M31 25 L21 43 L24 60 L31 59 L29 45 L38 34 Z M69 25 L79 43 L76 60 L69 59 L71 45 L62 34 Z" }],
  ["body", "circle", { cx: 50, cy: 11, r: 10 }],
  ["cut", "path", { d: "M39 22 L61 22 L61 24 L39 24 Z" }],
  ["shade", "path", { d: "M37 55 L63 55 L63 61 L37 61 Z" }],
  ["shade", "path", { d: "M50 25 L70 25 L63 60 L50 60 Z M50 62 L64 62 L66 97 L54 97 Z" }],
];

/** A fighter as the scene draws them. */
export interface Card {
  key: string;
  cell: [number, number]; // the cell a click on the card sends: their footprint's top-left (their label's)
  size: number; // their footprint's cells a side
  w: number; // the card's width and height, in cells
  h: number;
  colour: string;
  label: string;
  icon: string | null;
  portrait: string | null; // drawn before the icon; the icon then only gives the card its size
  lying: boolean;
  side: number; // the side a lying card falls to: 1 to the right, -1 to the left
  tag: boolean; // a name tag over them in the side overlay (a body has none)
  stain: Stain | null; // their soil on the picture (map-3d-cards: the gore flag on, acting or not), or none
  fall: FallEntry | null; // one who goes limp, dead or downed (map-3d-ragdoll: bodies.ts draws it), or null: the card whole
  twitch: TwitchEntry | null; // how that body moves by itself: no part of its looks, as another state is no other fall
  lost: LostEntry | null; // what came off that body (dismemberment), or nothing
  look: StainLook; // what they bleed
  torn: Torn | null; // what their rips did to their clothes (torn-clothes), or nothing
  actor: boolean; // the acting fighter (their cell flagged ACTOR): marked, soil kept
}

/** A cell of the node's cells by column and row (none outside them). */
export type CellAt = (col: number, row: number) => Cell | null | undefined;

/** What a card's picture depends on (of a rip, not the cell it names): a card with the same looks has the same picture (scene.ts's rebuild key). */
export function looksOf(c: Card): unknown[] {
  // a portrait's body shows neither, and its cell's change with the cursor over it: each made the body and its fall again
  const [colour, label] = c.portrait && !c.tag ? ["", ""] : [c.colour, c.label];
  return [c.key, c.size, c.w, c.h, colour, label, c.icon, c.portrait, c.tag, c.stain ? [stainKey(c.stain), c.stain.cover] : "", c.fall, c.lost && [c.lost, c.look], c.torn && [{ ...c.torn, rips: c.torn.rips.map((r) => r.slice(0, -1)) }, c.look]];
}

/** The cards of a node's fighters: the living (standing, or lying when `lying` has them), then the bodies (in
 * `lying`, not living). A fighter in `figures` is their icon over their footprint (a one-cell
 * humanoid's, in `upright`, as tall as a person); the others the person shape. `portraitOf` names their portraits,
 * `falls` how those with parts fell, `lost` what came off them, `twitches` how they move by themselves.
 * `torn` says what their rips did to their clothes. `cells` (the node's cells) give a body its label and colour, and flag the actor (ACTOR: a living fighter's label
 * cell, or any cell of their figure's footprint). With `gore` on each card carries the fighter's soil
 * (bloodied.ts's figureStains(): the living's, a body's as they died; `light`, the floor's tone), the actor's
 * included (the flat map draws theirs clean, the 3D view doesn't), painted as `cover` has it. */
export function cardsOf(living: LivingEntry[], lying: LyingEntry[], figures: FigureEntry[], cells: Cell[][] | CellAt, gore = false, light = false, upright: string[] = [], portraitOf: Record<string, string> = {}, falls: Record<string, FallEntry> = {}, lost: Record<string, LostEntry> = {}, cover?: Cover, torn: (key: string) => Torn | null = () => null, twitches: Record<string, TwitchEntry> = {}): Card[] {
  const at: CellAt = typeof cells === "function" ? cells : (c, r) => cells[r]?.[c];
  const figs = new Map(figures.map((f) => [f[3], f]));
  const down = new Map(lying.map((e) => [e[2], e]));
  const stains = gore ? figureStains(living, lying, light) : new Map<string, Stain>();
  const looks = new Map(living.map((e) => [e[2], e[4]]));
  const flagged = (c: number, r: number) => !!((at(c, r)?.[3] ?? 0) & ACTOR);
  const out: Card[] = [];
  const card = (key: string, col: number, row: number, colour: string, label: string, alive: boolean): Card => {
    const fig = figs.get(key);
    const size = fig ? fig[2] : 1;
    const span = fig && !upright.includes(key) ? size : PERSON_CELLS;
    const fell = down.get(key);
    const soil = stains.get(key);
    let actor = alive && flagged(col, row);
    for (let i = 0; fig && alive && !actor && i < size * size; i++) actor = flagged(fig[0] + (i % size), fig[1] + Math.floor(i / size));
    return {
      key,
      cell: fig ? [fig[0], fig[1]] : [col, row],
      size,
      w: span,
      h: span,
      colour,
      label,
      icon: fig ? fig[4] : null,
      portrait: portraitOf[key] ?? null,
      lying: !!fell,
      side: fell ? fell[3] || 1 : 1,
      tag: alive,
      stain: soil ? { ...soil, cover } : null,
      fall: (fell && falls[key]) || null,
      twitch: (fell && twitches[key]) || null,
      lost: (!alive && lost[key]) || null,
      look: lookOf(fell?.[5] ?? looks.get(key)),
      torn: portraitOf[key] ? torn(key) : null,
      actor,
    };
  };
  const alive = new Set<string>();
  for (const [col, row, key, , , colour, label] of living) {
    if (key === undefined) continue;
    alive.add(key);
    out.push(card(key, col, row, colour || figs.get(key)?.[5] || BODY_COLOUR, label ?? at(col, row)?.[0]?.trim() ?? "", true));
  }
  for (const [col, row, key, , , , label] of lying) {
    if (alive.has(key)) continue;
    const cell = label === undefined ? at(col, row) : [label, BODY_COLOUR]; // its cell shows who stands on it
    out.push(card(key, col, row, figs.get(key)?.[5] || (cell?.[1] as string) || BODY_COLOUR, cell?.[0]?.trim() ?? "", false));
  }
  return out;
}

/** A portrait's picture, square: PORTRAIT_PX canvas pixels to each of its own, over a black rim that has RIM_PX round
 * the longer side, centred, its last row at the bottom (the rim under it). Each pixel is filled whole, never scaled.
 * `clothes`: as its rips left them, inside the rim it always has (torn-clothes). */
function portraitCanvas(p: Portrait, make: MakeCanvas, clothes: Clothes | null): HTMLCanvasElement {
  const canvas = make(portraitSide(p), portraitSide(p));
  fillPortrait(canvas, p, 0, RIM_PX, () => "#000");
  if (!clothes) fillPortrait(canvas, p, 0, 0, (digit) => p.palette[digitOf(digit, p.palette.length)]);
  else {
    const g = canvas.getContext("2d")!;
    const [x0, y0] = cornerOf(p);
    clothes.standing().forEach((v, i) => {
      if (v < 0) return;
      g.fillStyle = `#${clothes.inks[v].toString(16).padStart(6, "0")}`;
      g.fillRect(x0 + (i % p.width) * PORTRAIT_PX, y0 + Math.floor(i / p.width) * PORTRAIT_PX, PORTRAIT_PX, PORTRAIT_PX);
    });
  }
  return canvas;
}

/** A portrait's border for the side overlay (scene.ts, behind the card): its shape grown by the rim and BORDER_PX, in
 * one ink, on a canvas BORDER_PX wider than its picture on every side. The shader gives it the side's colour. */
export function borderCanvas(p: Portrait, make: MakeCanvas): HTMLCanvasElement {
  const side = portraitSide(p) + 2 * BORDER_PX;
  const canvas = make(side, side);
  fillPortrait(canvas, p, BORDER_PX, RIM_PX + BORDER_PX, () => "#fff");
  return canvas;
}

/** A portrait's rows from the top of the head down: what makes the fighter as tall as another. */
export function bodyRows(p: Portrait): number {
  return p.height - (p.raised ?? 0);
}

/** What is as wide as the card (`Card.w`), in the canvas's pixels: the picture's side without what is above the head. */
export function cardSide(p: Portrait): number {
  return Math.max(p.width, bodyRows(p)) * PORTRAIT_PX + 2 * RIM_PX;
}

/** A side of a portrait's picture, in its canvas's pixels. */
export function portraitSide(p: Portrait): number {
  return Math.max(p.width, p.height) * PORTRAIT_PX + 2 * RIM_PX;
}

const HEAD = 0.075; // the head's middle, down a figure with no joints, and its radii: this share of the height
const STANDING: FallEntry = [1, "normal", 0, [0, 0], true, [3, 3, 3, 3]];

/** Where a portrait's head is on its picture, as an ellipse: between the neck and the top as the figure stands; with
 * no joints, on the middle of the ink where a head is. */
function headOf(p: Portrait): Box {
  const [side, tall] = [portraitSide(p), bodyRows(p) * PORTRAIT_PX];
  if (p.parts) {
    const { neck, top } = new Fall(p.parts, bodyRows(p), STANDING).points;
    const unit = tall / FLOOR;
    const half = (Math.hypot(top.x - neck.x, top.y - neck.y) / 2) * unit;
    return [side / 2 + ((neck.x + top.x) / 2) * unit, side - RIM_PX - (FLOOR - (neck.y + top.y) / 2) * unit, half * 0.75, half];
  }
  const from = p.raised ?? 0;
  const xs = p.rows.slice(from, from + Math.ceil(2 * HEAD * bodyRows(p))).flatMap((row) => [...row].flatMap((c, x) => (c === "." ? [] : [x])));
  xs.sort((a, b) => a - b);
  const x = (xs[xs.length >> 1] ?? p.width / 2) + 0.5 - p.width / 2;
  return [side / 2 + x * PORTRAIT_PX, side - RIM_PX - (1 - HEAD) * tall, HEAD * 0.75 * tall, HEAD * tall];
}

/** A portrait's mosaic for its soil, a corner of a pixel at (`x`, `y`) of the square its picture is on. */
export function portraitMosaic(p: Portrait, x: number, y: number): Mosaic {
  return { px: PORTRAIT_PX, x, y, tall: bodyRows(p) * PORTRAIT_PX, head: headOf(p) };
}

/** Where a portrait's first pixel is on its picture. */
function cornerOf(p: Portrait): [number, number] {
  const side = portraitSide(p);
  return [Math.floor((side - p.width * PORTRAIT_PX) / 2), side - RIM_PX - p.height * PORTRAIT_PX];
}

/** A portrait's pixels on `canvas`, the picture's corner at (`pad`, `pad`), each grown by `grow` and in its `ink`. */
function fillPortrait(canvas: HTMLCanvasElement, p: Portrait, pad: number, grow: number, ink: (digit: string) => string): void {
  const g = canvas.getContext("2d")!;
  const [x0, y0] = cornerOf(p).map((v) => pad + v);
  p.rows.forEach((row, y) =>
    [...row].forEach((digit, x) => {
      if (digit === ".") return;
      g.fillStyle = ink(digit);
      g.fillRect(x0 + x * PORTRAIT_PX - grow, y0 + y * PORTRAIT_PX - grow, PORTRAIT_PX + 2 * grow, PORTRAIT_PX + 2 * grow);
    }),
  );
}

/** A braille dot's square, half a block's quarter, in the canvas's pixels: what a shape's soil is made of. */
const mosaicPx = (c: Card) => (c.icon ? 6 : 4);

/** The icon's mosaic (`shapes`, null: the person shape), rimmed in black, in the card's colour. */
function shapeCanvas(c: Card, shapes: IconShape[] | null, make: MakeCanvas): HTMLCanvasElement {
  const [cw, lh] = [2 * mosaicPx(c), 4 * mosaicPx(c)]; // a character of the mosaic, in the canvas's pixels
  const m = mosaicOf(shapes ?? PERSON, shapes ? c.size : PERSON_SIZE, 0, make);
  const canvas = make(m.cols * cw, m.lines * lh);
  const g = canvas.getContext("2d")!;
  drawMarks(g, m.marks, 0, 0, cw, lh, null, c.icon ? RIM_PX + 1 : RIM_PX);
  drawMarks(g, m.marks, 0, 0, cw, lh, c.colour, 0);
  return canvas;
}

/** A card's picture: the fighter's portrait (`portraits`), else their icon (`icons`' shapes), else the person shape;
 * then its chest label (chestLabel(); none on a portrait) and its soil (`stain`, seeded by the fighter's key) round it,
 * both over the ink only.
 * `clothes`: as their rips left them, worked out already. */
export function cardCanvas(c: Card, icons: Record<string, IconShape[]>, make: MakeCanvas, portraits: Record<string, Portrait> = {}, clothes?: Clothes | null): HTMLCanvasElement {
  const portrait = c.portrait ? portraits[c.portrait] : undefined;
  const shapes = (c.icon && icons[c.icon]) || null;
  const canvas = portrait ? portraitCanvas(portrait, make, clothes === undefined ? clothesOf(portrait, c.torn, c.key, c.look) : clothes) : shapeCanvas(c, shapes, make);
  const g = canvas.getContext("2d")!;
  const { width, height } = canvas;
  const plate = portrait ? null : chestLabel(g, width, height, c);
  if (!c.stain) return canvas;
  // the person's head is where PERSON draws it; an icon's could be anywhere, so none of it is spared
  const head: Box | null = shapes ? null : [0.5 * width, 0.11 * height, 0.1 * width, 0.1 * height];
  soilCard(g, width, height, c.key, c.stain, portrait ? portraitMosaic(portrait, ...cornerOf(portrait)) : { px: mosaicPx(c), x: 0, y: 0, tall: height, head, plate });
  return canvas;
}

/** The box of a picture's ink (alpha over 16): [x0, y0, x1, y1] in its pixels, or null with none. */
export function inkBox(g: CanvasRenderingContext2D, w: number, h: number): [number, number, number, number] | null {
  const data = g.getImageData(0, 0, w, h).data;
  let [x0, y0, x1, y1] = [w, h, -1, -1];
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++)
      if (data[(y * w + x) * 4 + 3] > 16) {
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < y0) y0 = y;
        if (y > y1) y1 = y;
      }
  return x1 < 0 ? null : [x0, y0, x1 + 1, y1 + 1];
}

/** The card's label on its chest (`g` a picture `w` x `h` with its ink drawn): a PLATE CHEST_W x CHEST_H cells, the
 * label bold CHEST_TEXT cells tall in the card's colour on it (narrowed to fit the plate), centred across the ink and
 * CHEST_DOWN of the way down its box; `source-atop`, so nothing lands outside the ink. No label, no plate. Returns the
 * plate's box [x, y, w, h] in the picture's pixels (none drawn: null). */
export function chestLabel(g: CanvasRenderingContext2D, w: number, h: number, c: Card): [number, number, number, number] | null {
  const text = c.label.trim();
  const box = text ? inkBox(g, w, h) : null;
  if (!box) return null;
  const px = w / c.w; // the picture's pixels a cell
  const [pw, ph] = [CHEST_W * px, CHEST_H * px];
  const my = box[1] + CHEST_DOWN * (box[3] - box[1]);
  const mx = (box[0] + box[2]) / 2;
  const plate: [number, number, number, number] = [Math.round(mx - pw / 2), Math.round(my - ph / 2), Math.round(pw), Math.round(ph)];
  g.save();
  g.globalCompositeOperation = "source-atop";
  g.fillStyle = PLATE;
  g.fillRect(...plate);
  const em = CHEST_TEXT * px;
  g.font = `bold ${em.toFixed(1)}px ${CHEST_FONT}`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillStyle = c.colour;
  const wide = g.measureText(text).width;
  const room = pw * 0.9;
  if (wide > room) {
    g.translate(mx, my);
    g.scale(room / wide, 1);
    g.fillText(text, 0, 0);
  } else g.fillText(text, mx, my);
  g.restore();
  return plate;
}

/** Whether a card's picture has ink at (`u`, `v`) (0..1 across, 0..1 up; a click there is the card's). */
export function inkAt(canvas: HTMLCanvasElement, u: number, v: number, miss = 0): boolean {
  if (u < 0 || u > 1 || v < 0 || v > 1) return false;
  const x = Math.min(canvas.width - 1, Math.floor(u * canvas.width));
  const y = Math.min(canvas.height - 1, Math.floor((1 - v) * canvas.height));
  const g = canvas.getContext("2d");
  if (!g) return false;
  const side = 2 * miss + 1;
  const { data } = g.getImageData(x - miss, y - miss, side, side);
  for (let i = 0; i < side * side; i++) if (data[4 * i + 3] > 16 && Math.hypot((i % side) - miss, Math.floor(i / side) - miss) <= miss) return true;
  return false;
}

/** The cells whose fighter casts a shadow: the ones flagged SOLID, and a living fighter's under a callout (its flags
 * are the callout's there). */
export function shadowCells(rows: (Cell | null | undefined)[][], living: LivingEntry[]): [number, number][] {
  const out: [number, number][] = [];
  rows.forEach((row, r) => row.forEach((cell, c) => cell && cell[3] & SOLID && out.push([c, r])));
  for (const [c, r] of living) if ((rows[r]?.[c]?.[3] ?? 0) & TOP) out.push([c, r]);
  return out;
}

