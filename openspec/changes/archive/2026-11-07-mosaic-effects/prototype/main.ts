// Prototype (run: web/client/node_modules/.bin/vite --config openspec/changes/archive/2026-11-07-mosaic-effects/prototype/vite.config.mjs): the ground marks and the flames drawn as the creature figures are (a mosaic of block, shade and braille
// characters, 8 across and 4 down a cell), next to today's smooth drawing. Uses the client's own ground.ts, fire.ts
// and icons.ts: the shapes are drawn at the mosaic's raster resolution (8 x 16 samples a character), then each
// character's mark is picked by icons.markOf() from the alpha, and drawn in the mean colour of its samples.
import { Ground, type GroundMark, type MarkStyle, type Place } from "../../../../../web/client/src/ground";
import { FireLayer, FIRE_MS, type FireEffect } from "../../../../../web/client/src/fire";
import { ACROSS, DOWN, SW, SH, markOf, drawMarks, type Mark } from "../../../../../web/client/src/icons";

const COLS = 14;
const ROWS = 8;
const CELL = 18; // css px a map cell at zoom 1 (two 9 px characters by one 18 px line)
const RX = ACROSS * SW; // raster samples a cell
const RY = DOWN * SH;
const FLOOR = "#3a3631";
const FLOOR_ALT = "#36322d";
const STYLE: MarkStyle = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };

const make = (w: number, h: number) => {
  const c = document.createElement("canvas");
  c.width = Math.max(1, w);
  c.height = Math.max(1, h);
  return c;
};
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const smooth = $<HTMLCanvasElement>("smooth");
const smoothFire = $<HTMLCanvasElement>("smoothFire");
const mosaic = $<HTMLCanvasElement>("mosaic");
const mosaicFire = $<HTMLCanvasElement>("mosaicFire");

let zoom = 1.5;
let px = 0; // device px a cell
const dpr = () => window.devicePixelRatio || 1;

// the marks and their clock
const ground = new Ground();
let marks: GroundMark[] = [];
let seed = 1;
const smoothFl = new FireLayer(smoothFire, make, () => {});
const rasterFireCanvas = make(COLS * RX, ROWS * RY);
const rasterFl = new FireLayer(rasterFireCanvas, make, () => {}); // drawn by the loop, at raster resolution
rasterFl.setPlace({ w: RX, h: RY, ox: 0, oy: 0 }, (c, r) => [c * RX, r * RY, (c + 1) * RX, (r + 1) * RY]);

const rUnder = make(COLS * RX, ROWS * RY);
const rOver = make(COLS * RX, ROWS * RY);
const under = make(1, 1);
const over = make(1, 1);

function size(): void {
  px = Math.round(CELL * zoom * dpr());
  for (const c of [smooth, smoothFire, mosaic, mosaicFire, under, over]) {
    c.width = COLS * px;
    c.height = ROWS * px;
    c.style.width = `${(COLS * px) / dpr()}px`;
    c.style.height = `${(ROWS * px) / dpr()}px`;
  }
  smoothFl.setPlace({ w: px, h: px, ox: 0, oy: 0 }, (c, r) => [c * px, r * px, (c + 1) * px, (r + 1) * px]);
  dirty = true;
}

// two fighters, to see how the marks sit under a label
const LABELS: [number, number, string][] = [
  [3, 4, "AG"],
  [12, 5, "ZR"],
];

function floor(g: CanvasRenderingContext2D): void {
  for (let r = 0; r < ROWS; r++)
    for (let c = 0; c < COLS; c++) {
      g.fillStyle = (c + r) % 2 ? FLOOR : FLOOR_ALT;
      g.fillRect(c * px, r * px, px, px);
    }
}

function labels(g: CanvasRenderingContext2D): void {
  g.font = `bold ${Math.round(px * 0.72)}px ui-monospace, Menlo, monospace`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  for (const [c, r, t] of LABELS) {
    g.fillStyle = "#e8c66a";
    g.fillText(t, (c + 0.5) * px, (r + 0.55) * px);
  }
}

// ------------------------------------------------------------------ the mosaic of a colour image

/** The shade a mean alpha draws: full, dark, medium or light shade (the block's alpha), nothing under FAINT. */
const FAINT = 0.07;
let SOLID = 0.5; // every quadrant over this: a shade block
let DITHER = false;
// a 2 x 4 ordered-dither matrix (row by row), spread over 0.08 .. 0.85
const BAYER = [0, 4, 6, 2, 1, 5, 7, 3].map((k) => 0.08 + (k / 7) * 0.77);
let DOT = 0.2; // a braille dot where its box holds this much
const level = (a: number) => (a > 0.8 ? 1 : a > 0.55 ? 0.75 : a > 0.3 ? 0.5 : 0.25);

/** A colour image's character (design question: today's markOf() thresholds coverage at a half, which suits a
 * figure's hard silhouette but turns a soft stain into solid blocks). Here the alpha is the shade: a character whose
 * four quadrants all hold some ink is a shade block of their mean; one with a clean edge (each quadrant inked or
 * empty) a quadrant block; anything ragged braille, a dot where its box holds a quarter of ink. */
function pick(r: { W: number; S: Float32Array; I: Float32Array; M: Float32Array }, col: number, row: number): Mark | null {
  const box = (x0: number, y0: number, w: number, h: number) => {
    let s = 0;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) s += r.S[(row * SH + y0 + y) * r.W + col * SW + x0 + x];
    return s / (w * h);
  };
  const q = [0, 1, 2, 3].map((k) => box((k % 2) * (SW / 2), (k >> 1) * (SH / 2), SW / 2, SH / 2));
  if (Math.max(...q) < FAINT) return null;
  const braille = r.M[(row * SH) * r.W + col * SW] > 0;
  // a solid interior: a shade block of the mean; a clean edge: a quadrant block; anything ragged or faint: braille
  if (!braille && q.every((v) => v > (DITHER ? 0.9 : SOLID))) return { col, row, quads: [true, true, true, true], level: level(q.reduce((a, b) => a + b) / 4), tone: 1 };
  if (!braille && q.every((v) => v > 0.62 || v < FAINT) && q.some((v) => v > 0.62)) {
    const on = q.map((v) => v > 0.62);
    return { col, row, quads: on, level: level(q.filter((_, i) => on[i]).reduce((a, b) => a + b) / on.filter(Boolean).length), tone: 1 };
  }
  const dots: boolean[] = [];
  let [sum, n] = [0, 0];
  for (let j = 0; j < 4; j++)
    for (let i = 0; i < 2; i++) {
      const a = box(i * (SW / 2), j * (SH / 4), SW / 2, SH / 4);
      const cut = DITHER ? BAYER[j * 2 + i] : DOT; // dithered: a dot's own threshold, so the density follows the ink
      dots.push(a > cut);
      if (a > cut) [sum, n] = [sum + a, n + 1];
    }
  return n ? { col, row, dots, level: DITHER ? 1 : level(sum / n), tone: 1 } : null;
}

interface Inked extends Mark {
  ink: string;
}

const hex2 = (v: number) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, "0");

/** An RGBA image's mosaic: S the alpha, I alpha squared (so a mark's tone is about its alpha: faint ink, light shade),
 * each mark's ink the alpha-weighted mean colour of its character. */
function mosaicOfImage(img: ImageData, brailleOnly: boolean): Inked[] {
  const { width: W, height: H, data: d } = img;
  const n = W * H;
  const S = new Float32Array(n);
  const I = new Float32Array(n);
  const M = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const a = d[i * 4 + 3] / 255;
    S[i] = a;
    I[i] = a * a;
    if (brailleOnly) M[i] = 1;
  }
  const r = { W, S, I, M };
  const out: Inked[] = [];
  const [cols, lines] = [W / SW, H / SH];
  for (let row = 0; row < lines; row++)
    for (let col = 0; col < cols; col++) {
      // skip empty characters fast
      let any = 0;
      for (let y = 0; y < SH && !any; y += 2) for (let x = 0; x < SW; x += 2) if (S[(row * SH + y) * W + col * SW + x] > 0.02) { any = 1; break; }
      if (!any) continue;
      const m = pick(r, col, row);
      if (!m) continue;
      let [rr, gg, bb, ww] = [0, 0, 0, 0];
      for (let y = 0; y < SH; y++)
        for (let x = 0; x < SW; x++) {
          const k = ((row * SH + y) * W + col * SW + x) * 4;
          const a = d[k + 3];
          rr += d[k] * a;
          gg += d[k + 1] * a;
          bb += d[k + 2] * a;
          ww += a;
        }
      if (!ww) continue;
      out.push({ ...m, ink: `#${hex2(rr / ww)}${hex2(gg / ww)}${hex2(bb / ww)}` });
    }
  return out;
}

function drawInked(g: CanvasRenderingContext2D, ms: Inked[], keepTone: boolean): void {
  const [cw, lh] = [px / ACROSS, px / DOWN];
  const a0 = g.globalAlpha;
  for (const m of ms) {
    g.globalAlpha = a0 * (m.dots ? m.level : 1); // a block takes its level in drawMarks(), a braille dot here
    drawMarks(g, [keepTone ? m : { ...m, tone: 1 }], 0, 0, cw, lh, m.ink, 0);
    g.globalAlpha = a0;
  }
}

// ------------------------------------------------------------------ the scenes

let vnow = 0; // the prototype's clock (ms), slowed by the speed control
const rnd = () => Math.floor(Math.random() * 1e9);

function add(list: GroundMark[]): void {
  marks = [...marks.map((m) => [...m.slice(0, 8), 0, ...m.slice(9)] as GroundMark), ...list];
  ground.update(marks, STYLE, vnow);
  dirty = true;
}

function blood(): void {
  const [c, r] = [3, 4];
  add([
    [c + 1, r, "spray", rnd(), 1, 0, -1, -1, 1],
    [c + 1, r, "drip", rnd(), 1, 0, -1, -1, 1],
    [c, r + 1, "drip", rnd(), 0, 1, -1, -1, 1],
    [c + 2, r - 1, "blood", rnd(), 0, 0, -1, -1, 1],
    [c + 1, r + 2, "pool", rnd(), 0, 0, -1, -1, 1],
    [c + 5, r + 2, "drip", rnd(), -1, 1, -1, -1, 1, "#2a6a9a"], // a bleeder with their own colour
  ]);
}

function cheb(a: [number, number], b: [number, number]): number {
  return Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]));
}

const later: [number, () => void][] = [];

function fire(effect: FireEffect): void {
  const t0 = vnow;
  smoothFl.start([effect], t0);
  rasterFl.start([effect], t0);
  later.push([t0 + FIRE_MS, () => add(effect.cells.map(([x, y]) => [x, y, "scorch", rnd(), 0, 0, effect.origin[0], effect.origin[1], 1] as GroundMark))]);
}

function cone(): void {
  const origin: [number, number] = [6, 2];
  const cells: [number, number][] = [];
  for (let dx = 1; dx <= 5; dx++) for (let dy = -Math.floor(dx / 2); dy <= Math.floor(dx / 2); dy++) cells.push([origin[0] + dx, origin[1] + dy]);
  fire({ at: 0, kind: "fire", origin, cells: cells.filter(([x, y]) => y >= 0 && y < ROWS && x < COLS), aim: [origin[0] + 5, origin[1]] });
}

function ball(): void {
  const origin: [number, number] = [12, 6];
  const cells: [number, number][] = [];
  for (let y = 0; y < ROWS; y++) for (let x = 0; x < COLS; x++) if (cheb([x, y], origin) <= 2) cells.push([x, y]);
  fire({ at: 0, kind: "fire", origin, cells, aim: null });
}

function bottle(): void {
  add([[1, 1, "scorch", rnd(), 0, 0, -1, -1, 1], [2, 1, "singe", rnd(), 0, 0, -1, -1, 1], [1, 2, "singe", rnd(), 0, 0, -1, -1, 1]]);
}

for (const b of document.querySelectorAll<HTMLButtonElement>("button[data-do]"))
  b.onclick = () => {
    const k = b.dataset.do;
    if (k === "blood") blood();
    else if (k === "cone") cone();
    else if (k === "ball") ball();
    else if (k === "bottle") bottle();
    else if (k === "all") {
      blood();
      cone();
      ball();
      bottle();
    } else if (k === "clear") {
      marks = [];
      ground.update([], STYLE, vnow);
      smoothFl.drop();
      rasterFl.drop();
      dirty = true;
    }
  };
$<HTMLSelectElement>("zoom").onchange = (e) => {
  zoom = Number((e.target as HTMLSelectElement).value);
  size();
};
$<HTMLInputElement>("braille").onchange = () => (dirty = true);
$<HTMLInputElement>("glow").onchange = () => (dirty = true);
$<HTMLInputElement>("dither").onchange = (e) => {
  DITHER = (e.target as HTMLInputElement).checked;
  dirty = true;
};
(window as unknown as { __tune: (solid: number, dot: number) => void }).__tune = (solid: number, dot: number) => {
  [SOLID, DOT] = [solid, dot];
  dirty = true;
};

// ------------------------------------------------------------------ the loop

let dirty = true;
let groundMarks: Inked[] = [];
let overMarks: Inked[] = [];

let last = 0;
function frame(real: number): void {
  const speed = Number($<HTMLSelectElement>("speed").value);
  vnow += last ? (real - last) * speed : 0;
  last = real;
  const now = vnow;
  for (let i = later.length - 1; i >= 0; i--) if (later[i][0] <= now) later.splice(i, 1)[0][1]();
  const brailleOnly = $<HTMLInputElement>("braille").checked;
  const young = ground.young(now);
  if (dirty || young) {
    // smooth: as the map does (the under-image, then the over-image added)
    ground.compose(under, over, { w: px, h: px, ox: 0, oy: 0 } as Place, [], (c, r) => [c * px, r * px, (c + 1) * px, (r + 1) * px], now, make);
    const g = smooth.getContext("2d")!;
    floor(g);
    g.drawImage(under, 0, 0);
    g.globalCompositeOperation = "lighter";
    g.drawImage(over, 0, 0);
    g.globalCompositeOperation = "source-over";
    labels(g);

    // mosaic: the same shapes at raster resolution, full opacity (the layer's opacity is the ink's alpha below)
    ground.style = { ...STYLE, opacity: 1 };
    ground.compose(rUnder, rOver, { w: RX, h: RY, ox: 0, oy: 0 }, [], (c, r) => [c * RX, r * RY, (c + 1) * RX, (r + 1) * RY], now, make);
    ground.style = STYLE;
    const ug = rUnder.getContext("2d", { willReadFrequently: true })!;
    groundMarks = mosaicOfImage(ug.getImageData(0, 0, rUnder.width, rUnder.height), brailleOnly);
    const og = rOver.getContext("2d", { willReadFrequently: true })!;
    overMarks = mosaicOfImage(og.getImageData(0, 0, rOver.width, rOver.height), brailleOnly);
    const m = mosaic.getContext("2d")!;
    floor(m);
    m.globalAlpha = STYLE.opacity;
    drawInked(m, groundMarks, true);
    m.globalAlpha = 1;
    m.globalCompositeOperation = "lighter";
    if ($<HTMLInputElement>("glow").checked) m.drawImage(over, 0, 0); // the light stays light: smooth
    else drawInked(m, overMarks, false);
    m.globalCompositeOperation = "source-over";
    labels(m);
    dirty = false;
  }

  // the flames
  const burning = rasterFl.active(now);
  smoothFl.draw(now);
  const fg = mosaicFire.getContext("2d")!;
  fg.setTransform(1, 0, 0, 1, 0, 0);
  fg.clearRect(0, 0, mosaicFire.width, mosaicFire.height);
  if (burning && rasterFl.draw(now)) {
    if ($<HTMLSelectElement>("firemode").value !== "mosaic") {
      fg.globalAlpha = 0.35;
      fg.filter = `blur(${px * 0.15}px)`;
      fg.drawImage(rasterFireCanvas, 0, 0, mosaicFire.width, mosaicFire.height);
      fg.filter = "none";
      fg.globalAlpha = 1;
    }
    const img = rasterFireCanvas.getContext("2d", { willReadFrequently: true })!.getImageData(0, 0, rasterFireCanvas.width, rasterFireCanvas.height);
    fg.globalCompositeOperation = "lighter";
    drawInked(fg, mosaicOfImage(img, brailleOnly), false);
    fg.globalCompositeOperation = "source-over";
  }
  (window as unknown as { __proto: object }).__proto = { groundMarks: groundMarks.length, overMarks: overMarks.length, burning };
  if (!manual) requestAnimationFrame(frame);
}

// driven by hand (a hidden tab runs no display frames): __step(ms) advances the clock by ms and draws one frame
let manual = false;
(window as unknown as { __step: (ms: number) => void }).__step = (ms: number) => {
  manual = true;
  frame((last || 1) + ms / Math.max(1e-9, Number($<HTMLSelectElement>("speed").value) || 1));
};

size();
requestAnimationFrame(frame);

// __shot(name): both panels, each with its flames screened over it, side by side, saved to shots/<name> by the server
(window as unknown as { __shot: (name: string) => Promise<string> }).__shot = async (name: string) => {
  const gap = 12;
  const out = make(smooth.width * 2 + gap, smooth.height);
  const g = out.getContext("2d")!;
  g.fillStyle = "#111214";
  g.fillRect(0, 0, out.width, out.height);
  for (const [i, base, fl] of [[0, smooth, smoothFire], [1, mosaic, mosaicFire]] as const) {
    const x = i * (smooth.width + gap);
    g.drawImage(base, x, 0);
    g.globalCompositeOperation = "screen";
    g.drawImage(fl, x, 0);
    g.globalCompositeOperation = "source-over";
  }
  const r = await fetch(`/__save?name=${encodeURIComponent(name)}`, { method: "POST", body: out.toDataURL("image/png") });
  return r.text();
};
