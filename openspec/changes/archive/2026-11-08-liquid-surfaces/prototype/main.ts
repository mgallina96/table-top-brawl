// Prototype: water and lava as looping mosaic characters (the marks' and flames' look, mosaic.ts). Each liquid's
// frames are rastered ONCE (a seamless loop: two drifting noise fields cross-faded over the loop), turned into
// characters by the client's own mosaicOfImage(), and built into one Path2D per ink and alpha; a step of the loop
// only fills the liquid cells' backgrounds and those paths. Run:
//   web/client/node_modules/.bin/vite --config openspec/changes/liquid-surfaces/prototype/vite.config.mjs
import { mosaicOfImage, type Inked } from "../../../../web/client/src/mosaic";
import { ACROSS, DOWN, SW, SH, DOT_R, shaded } from "../../../../web/client/src/icons";
import { YOUNG_FRAME_MS, type GroundMark } from "../../../../web/client/src/ground";
import { LiquidMarks } from "./marks";

const MAP = [
  "####################",
  "#......~~~~~.......#",
  "#.....~~~~~~~~.....#",
  "#....~~~~a~~~~~..A.#",
  "#.....~~~~~~~~.....#",
  "#.......~~~~~......#",
  "#..................#",
  "#...LL.......Z.....#",
  "#..LLLLL...........#",
  "#.....LLLL.....LL..#",
  "####################",
];
const ROWS = MAP.length;
const COLS = MAP[0].length;
const CELL = 18; // css px a map cell at zoom 1
const at = (c: number, r: number) => (r >= 0 && r < ROWS && c >= 0 && c < COLS ? MAP[r][c] : "#");
const kindAt = (c: number, r: number): "water" | "lava" | null => {
  const k = at(c, r);
  return k === "~" || k === "a" ? "water" : k === "L" ? "lava" : null;
};
type Kind = "water" | "lava";

// the dark tileset's looks
const FLOOR = "#15181b";
const FLOOR_ALT = "#1a1e22";
const WALL = ["#9aa0a8", "#2c3036"];
const TILE = { water: { glyph: "≈≈", fg: "#5ab0e0", bg: "#10263a" }, lava: { glyph: "^^", fg: "#ff7a2a", bg: "#3d1d10" } };

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const nowCv = $<HTMLCanvasElement>("now");
const liveCv = $<HTMLCanvasElement>("live");
const opt = (id: string) => $<HTMLSelectElement | HTMLInputElement>(id);
const val = (id: string) => (opt(id) as HTMLSelectElement).value;
const on = (id: string) => (opt(id) as HTMLInputElement).checked;

// ---------------------------------------------------------------- noise
function hash(ix: number, iy: number, seed: number): number {
  let h = Math.imul(ix, 374761393) ^ Math.imul(iy, 668265263) ^ Math.imul(seed, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
const fade = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);
function vnoise(x: number, y: number, seed: number): number {
  const [ix, iy] = [Math.floor(x), Math.floor(y)];
  const [fx, fy] = [fade(x - ix), fade(y - iy)];
  const a = hash(ix, iy, seed);
  const b = hash(ix + 1, iy, seed);
  const c = hash(ix, iy + 1, seed);
  const d = hash(ix + 1, iy + 1, seed);
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}
const fbm = (x: number, y: number, seed: number) =>
  0.6 * vnoise(x, y, seed) + 0.3 * vnoise(x * 2.03, y * 2.03, seed + 7) + 0.1 * vnoise(x * 4.1, y * 4.1, seed + 13);
/** A field drifting by (vx, vy) cells a loop, seamless at t = 0 / 1: the field at t and at t - 1 cross-faded. */
function looped(x: number, y: number, t: number, vx: number, vy: number, s: number, seed: number): number {
  const A = (u: number) => fbm((x - vx * u) / s, (y - vy * u) / s, seed);
  const v = (1 - t) * A(t) + t * A(t - 1);
  return 0.5 + (v - 0.5) / Math.sqrt((1 - t) ** 2 + t ** 2); // the cross-fade's contrast dip made up
}
const sstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
const frac = (x: number) => x - Math.floor(x);
const rgb = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const mix = (a: number[], b: number[], k: number) => a.map((v, i) => v + (b[i] - v) * k);

// ---------------------------------------------------------------- the looks
type Sample = [number[], number]; // ink, alpha
const C = {
  ripple: rgb("#3a76a3"),
  crest: rgb("#7fb3d6"),
  sheen: rgb("#3b82b8"),
  foam: rgb("#e8f6ff"),
  crustHot: rgb("#6a200a"),
  crustCold: rgb("#1c0904"),
  veinLo: rgb("#ff5a14"),
  veinHi: rgb("#ffe08a"),
  bubble: rgb("#ffd27a"),
};
const BG = {
  water: "#10263a",
  lava: { crust: "#d0400c", flow: "#3a0e06", both: "#2a0a04", glyphs: "#3d1d10" } as Record<string, string>,
};

/** The water's tunables (the sliders); the defaults are the look picked so far. */
const WP = {
  tone: 0.2, // the ripples' colour: 0 the water's own background, 1 the ripple colour
  highlight: 1, // how far the brightest crests go toward the crest colour
  strength: 0.46, // the ripples' ink (over 0.5 they turn into blocks)
  density: 7, // ripple lines across the field
  width: 0.4, // a line's thickness
  gaps: 0.25, // where the ripples fade out (higher: more calm patches)
  size: 1, // the field's scale
  drift: 1, // how fast the water moves
  foam: 1, // the shore foam's ink
  foamWidth: 0.16, // how far from the bank it reaches, in cells
};
const SLIDERS: [keyof typeof WP, string, number, number, number][] = [
  ["tone", "ripple colour (toward the water)", 0, 1, 0.05],
  ["highlight", "crest highlight", 0, 1, 0.05],
  ["strength", "ripple ink", 0.1, 0.6, 0.02],
  ["density", "ripple lines", 2, 14, 0.5],
  ["width", "line thickness", 0.15, 0.8, 0.05],
  ["gaps", "calm patches", 0, 0.6, 0.05],
  ["size", "field size", 0.4, 2.5, 0.1],
  ["drift", "drift speed", 0, 3, 0.1],
  ["foam", "foam ink", 0, 1, 0.05],
  ["foamWidth", "foam reach", 0.04, 0.4, 0.02],
];
const WATER_BG = rgb("#10263a");

function waterAt(x: number, y: number, t: number, shore: number, look: string, foam: boolean): Sample {
  const [v, z] = [WP.drift, WP.size];
  const w1 = looped(x, y, t, 1.0 * v, 0.35 * v, 1.6 * z, 1);
  const w2 = looped(x, y, t, -0.6 * v, 0.7 * v, 1.1 * z, 2);
  const w = 0.6 * w1 + 0.4 * w2;
  let ink = C.ripple;
  let a = 0;
  if (look === "sheen" || look === "both") {
    const sh = looped(x, y, t, 0.7, 0.25, 0.8, 4);
    a = sstep(0.55, 0.75, sh) * 0.42; // light shade blocks, never solid
    ink = C.sheen;
  }
  if (look === "crests" || look === "both") {
    const d = Math.abs(frac(w * WP.density) - 0.5) * 2;
    const k = (1 - sstep(0.05, Math.max(0.06, WP.width), d)) * sstep(WP.gaps, WP.gaps + 0.4, w2);
    const line = k * WP.strength; // braille while under 0.5, never a block
    const lit = mix(C.ripple, C.crest, k * 0.46 * WP.highlight);
    if (line > a) [a, ink] = [line, mix(WATER_BG, lit, WP.tone)];
  }
  if (foam && shore < WP.foamWidth) {
    const n = looped(x, y, t, 0.4 * WP.drift, -0.3 * WP.drift, 0.45 * WP.size, 3);
    const f = (1 - sstep(0.02, WP.foamWidth, shore)) * sstep(0.45, 0.7, n) * 0.46 * WP.foam;
    if (f > a) [a, ink] = [f, C.foam];
  }
  return [ink, a];
}

interface Bubble {
  x: number;
  y: number;
  p: number;
}
function lavaAt(x: number, y: number, t: number, look: string, bubbles: Bubble[]): Sample {
  let ink = C.crustCold;
  let a = 0;
  if (look === "crust" || look === "both") {
    const c = looped(x, y, t, 0.3, 0.12, 1.4, 5);
    const d = Math.abs(frac(c * 2.5) - 0.5) * 2; // 0 on a crack's line
    const crack = 1 - sstep(0.12, 0.3, d);
    if (look === "both") {
      // dark plates, the cracks between them glowing (their own ink, not the background)
      [a, ink] = crack > 0.5 ? [0.55 + 0.4 * crack, mix(C.veinLo, C.veinHi, crack)] : [0.9, C.crustCold];
    } else [a, ink] = [(1 - crack) * 0.95, d < 0.45 ? C.crustHot : C.crustCold];
  }
  if (look === "flow") {
    const v = looped(x, y, t, 0.45, 0.2, 1.8, 6);
    const d = Math.abs(frac(v * 4) - 0.5) * 2;
    const vein = 1 - sstep(0, 0.4, d);
    if (vein > a) [a, ink] = [vein * 0.95, mix(C.veinLo, C.veinHi, vein)];
  }
  for (const b of bubbles) {
    const age = frac(t - b.p);
    const LIFE = 0.4;
    if (age > LIFE) continue;
    const k = age / LIFE;
    const rad = 0.06 + 0.2 * k;
    const dist = Math.hypot(x - b.x, y - b.y);
    if (k < 0.8 ? dist < rad : Math.abs(dist - rad * 1.2) < 0.04) {
      const s = k < 0.8 ? 0.7 + 0.3 * (dist / rad) : 0.8;
      [a, ink] = [s, mix(C.veinLo, C.bubble, s)];
    }
  }
  return [ink, a];
}

// ---------------------------------------------------------------- the loop's frames, rastered once
interface Batch {
  ink: string;
  alpha: number;
  marks: Inked[];
  path?: Path2D;
}
interface Loop {
  kind: Kind;
  c0: number;
  r0: number;
  frames: Batch[][]; // per frame: its batches (one path each)
  ms: number; // the raster's cost
  chars: number; // characters a frame, on average
}
const cellsOf = (kind: Kind) => {
  const out: [number, number][] = [];
  for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) if (kindAt(c, r) === kind && at(c, r) !== "a") out.push([c, r]);
  return out;
};
function shoreDist(c: number, r: number, kind: Kind, x: number, y: number): number {
  let best = 9;
  for (let dr = -1; dr <= 1; dr++)
    for (let dc = -1; dc <= 1; dc++) {
      if (!(dc || dr) || kindAt(c + dc, r + dr) === kind) continue;
      const [nc, nr] = [c + dc, r + dr];
      const dx = Math.max(nc - x, 0, x - (nc + 1));
      const dy = Math.max(nr - y, 0, y - (nr + 1));
      best = Math.min(best, Math.hypot(dx, dy));
    }
  return best;
}

function buildLoop(kind: Kind, look: string, frames: number, half: boolean, foam: boolean, bubbles: boolean): Loop {
  const t0 = performance.now();
  const cells = cellsOf(kind);
  const c0 = Math.min(...cells.map((x) => x[0]));
  const r0 = Math.min(...cells.map((x) => x[1]));
  const c1 = Math.max(...cells.map((x) => x[0])) + 1;
  const r1 = Math.max(...cells.map((x) => x[1])) + 1;
  const [sx, sy] = half ? [(ACROSS * SW) / 2, (DOWN * SH) / 2] : [ACROSS * SW, DOWN * SH];
  const [W, H] = [(c1 - c0) * sx, (r1 - r0) * sy];
  const bub: Bubble[] = [];
  if (kind === "lava" && bubbles)
    for (const [c, r] of cells)
      for (let i = 0; i < 1; i++)
        if (hash(c, r * 3 + i, 41) < 0.35)
          bub.push({ x: c + 0.25 + 0.5 * hash(c, r + i, 42), y: r + 0.25 + 0.5 * hash(c + i, r, 43), p: hash(c, r, 44 + i) });
  const out: Batch[][] = [];
  let chars = 0;
  for (let f = 0; f < frames; f++) {
    const t = f / frames;
    const data = new Uint8ClampedArray(W * H * 4);
    for (const [c, r] of cells) {
      const near = bub.filter((b) => Math.abs(b.x - c - 0.5) < 1 && Math.abs(b.y - r - 0.5) < 1);
      for (let j = 0; j < sy; j++)
        for (let i = 0; i < sx; i++) {
          const [x, y] = [c + (i + 0.5) / sx, r + (j + 0.5) / sy];
          const [ink, a] =
            kind === "water" ? waterAt(x, y, t, foam ? shoreDist(c, r, kind, x, y) : 9, look, foam) : lavaAt(x, y, t, look, near);
          const k = (((r - r0) * sy + j) * W + (c - c0) * sx + i) * 4;
          data[k] = ink[0];
          data[k + 1] = ink[1];
          data[k + 2] = ink[2];
          data[k + 3] = a * 255;
        }
    }
    const marks = mosaicOfImage({ width: W, height: H, data }, 1, half);
    chars += marks.length;
    // drawInked()'s batching, kept: one path per ink and alpha (the inks quantized, so the batches stay few)
    const batches = new Map<string, Batch>();
    for (const m of marks) {
      const q = rgb(m.ink).map((v) => Math.round(v / 24) * 24);
      const ink = shaded(`#${q.map((v) => Math.min(255, v).toString(16).padStart(2, "0")).join("")}`, m.tone);
      const alpha = m.quads ? m.level : Math.min(1, 1.7 * m.level); // the dots brighter than the marks': a ripple is faint ink
      const key = `${ink}|${alpha}`;
      let b = batches.get(key);
      if (!b) batches.set(key, (b = { ink, alpha, marks: [] }));
      b.marks.push(m);
    }
    out.push([...batches.values()]);
  }
  return { kind, c0, r0, frames: out, ms: performance.now() - t0, chars: chars / frames };
}

/** The batches' paths at `px` device pixels a cell (drawInked()'s geometry). */
function buildPaths(loop: Loop, px: number): number {
  const t0 = performance.now();
  const cw = px / ACROSS;
  const lh = px / DOWN;
  for (const frame of loop.frames)
    for (const b of frame) {
      const p = new Path2D();
      for (const m of b.marks) {
        const [lc, lr] = [Math.floor(m.col / ACROSS), Math.floor(m.row / DOWN)];
        const [x0, y0] = [(loop.c0 + lc) * px, (loop.r0 + lr) * px];
        const [mx, my] = [x0 + (m.col - lc * ACROSS) * cw, y0 + (m.row - lr * DOWN) * lh];
        if (m.quads) {
          m.quads.forEach((q, i) => {
            if (!q) return;
            const [qx, qy] = [mx + ((i % 2) * cw) / 2, my + ((i >> 1) * lh) / 2];
            const [bx, by] = [Math.round(qx), Math.round(qy)];
            p.rect(bx, by, Math.round(qx + cw / 2) - bx, Math.round(qy + lh / 2) - by);
          });
        } else if (m.dots) {
          const dr = Math.min(cw / 2, lh / 4) * DOT_R;
          m.dots.forEach((q, k) => {
            if (!q) return;
            const [cx, cy] = [mx + (((k % 2) + 0.5) * cw) / 2, my + (((k >> 1) + 0.5) * lh) / 4];
            p.moveTo(cx + dr, cy);
            p.arc(cx, cy, dr, 0, 2 * Math.PI);
          });
        }
      }
      b.path = p;
    }
  return performance.now() - t0;
}

// ---------------------------------------------------------------- painting
let px = 0;
const dpr = () => window.devicePixelRatio || 1;
function size(): void {
  px = Math.round(CELL * Number(val("zoom")) * dpr());
  for (const c of [nowCv, liveCv]) {
    c.width = COLS * px;
    c.height = ROWS * px;
    c.style.width = `${(COLS * px) / dpr()}px`;
    c.style.height = `${(ROWS * px) / dpr()}px`;
  }
}
function text(g: CanvasRenderingContext2D, c: number, r: number, s: string, fg: string, bold = false): void {
  g.font = `${bold ? "bold " : ""}${Math.round(px * 0.72)}px ui-monospace, Menlo, monospace`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillStyle = fg;
  const chars = [...s];
  chars.forEach((ch, i) => g.fillText(ch, (c + (i + 0.5) / chars.length) * px, (r + 0.55) * px));
}
const lavaCells = cellsOf("lava");
const baseCv = document.createElement("canvas"); // the live map's floor, walls and light (no labels, no liquid)
function labels(g: CanvasRenderingContext2D): void {
  for (let r = 0; r < ROWS; r++)
    for (let c = 0; c < COLS; c++) {
      const k = at(c, r);
      if (k !== "a" && k !== "A" && k !== "Z") continue;
      if (k === "a") {
        g.fillStyle = "#10263a"; // a fighter's own background over the marks (SOLID)
        g.fillRect(c * px, r * px, px, px);
      }
      text(g, c, r, k === "Z" ? "ZR" : "AG", "#e8c66a", true);
    }
}
function base(g: CanvasRenderingContext2D, live: boolean): void {
  for (let r = 0; r < ROWS; r++)
    for (let c = 0; c < COLS; c++) {
      const k = at(c, r);
      if (k === "#") {
        g.fillStyle = WALL[1];
        g.fillRect(c * px, r * px, px, px);
        text(g, c, r, "██", WALL[0]);
        continue;
      }
      if (kindAt(c, r) && k !== "a") {
        if (!live) {
          const t = TILE[kindAt(c, r)!];
          g.fillStyle = t.bg;
          g.fillRect(c * px, r * px, px, px);
          text(g, c, r, t.glyph, t.fg);
        }
        continue;
      }
      g.fillStyle = (c + r) % 2 ? FLOOR : FLOOR_ALT;
      g.fillRect(c * px, r * px, px, px);
      const d = Math.min(...lavaCells.map(([lc, lr]) => Math.hypot(lc - c, lr - r)));
      if (d < 3) {
        g.fillStyle = `rgba(255,90,31,${0.16 * (1 - d / 3)})`; // the lava's light, as the map's light layer gives it
        g.fillRect(c * px, r * px, px, px);
      }
      if (k === "." && (c * 7 + r * 3) % 4 === 0) text(g, c, r, "· ", "#46505a");
    }
  if (!live) labels(g);
}

let loops: Loop[] = [];
let lastFrame = -1;
let steps = 0;
let stepMs = 0;
let pathMs = 0;
const looks = () => ({ water: val("water"), lava: val("lava") });

function rebuild(only?: Kind): void {
  size();
  const F = Number(val("frames"));
  const half = val("res") === "half";
  const l = looks();
  const kinds = (["water", "lava"] as Kind[]).filter((k) => l[k] !== "glyphs");
  const kept = only ? loops.filter((x) => x.kind !== only && kinds.includes(x.kind)) : [];
  const made = kinds
    .filter((k) => !kept.some((x) => x.kind === k))
    .map((k) => buildLoop(k, l[k], F, half, on("foam"), on("bubbles")));
  pathMs = made.reduce((s, x) => s + buildPaths(x, px), 0);
  loops = [...kept, ...made];
  base(nowCv.getContext("2d")!, false);
  [baseCv.width, baseCv.height] = [liveCv.width, liveCv.height];
  base(baseCv.getContext("2d")!, true);
  lastFrame = -1;
  steps = 0;
  stepMs = 0;
}

const glyphWater = ["  ", "~ ", " ∼", "≈ ", "≈≈", "≋≈"];
const glyphLava = ["░ ", "▒░", "▒▒", "≈▒", "▓▒"];
const liquidCells = [...cellsOf("water"), ...cellsOf("lava")];
const marks = new LiquidMarks(kindAt, COLS, ROWS);
let marksMs = 0;
function paintFrame(f: number, F: number): void {
  const g = liveCv.getContext("2d")!;
  g.drawImage(baseCv, 0, 0);
  const l = looks();
  const t = f / F;
  for (const kind of ["water", "lava"] as Kind[]) {
    const bg = kind === "water" ? BG.water : BG.lava[l[kind]];
    g.fillStyle = bg;
    const cells = cellsOf(kind);
    g.beginPath();
    for (const [c, r] of cells) g.rect(c * px, r * px, px, px);
    g.fill();
    if (l[kind] === "glyphs") {
      for (const [c, r] of cells)
        for (let i = 0; i < 2; i++) {
          const x = c + 0.25 + i * 0.5;
          const v = kind === "water" ? looped(x, r + 0.5, t, 1, 0.35, 2.4, 1) : looped(x, r + 0.5, t, 0.3, 0.12, 1.5, 5);
          const set = kind === "water" ? glyphWater : glyphLava;
          const k = Math.max(0, Math.min(set.length - 1, Math.floor(v * set.length)));
          const ink = kind === "water" ? mix(C.ripple, C.crest, v) : mix(C.veinLo, C.veinHi, v);
          g.font = `${Math.round(px * 0.72)}px ui-monospace, Menlo, monospace`;
          g.textAlign = "center";
          g.textBaseline = "middle";
          g.fillStyle = `rgb(${ink.map(Math.round).join(",")})`;
          g.fillText(set[k][i], (c + 0.25 + i * 0.5) * px, (r + 0.55) * px);
        }
      continue;
    }
    const loop = loops.find((x) => x.kind === kind)!;
    for (const b of loop.frames[f]) {
      g.globalAlpha = b.alpha;
      g.fillStyle = b.ink;
      g.fill(b.path!);
    }
    g.globalAlpha = 1;
  }
  const t0 = performance.now();
  marks.draw(g, clock, px, liquidCells);
  marksMs = performance.now() - t0;
  labels(g);
}

let clock = 0;
let lastMarks = -Infinity;
let dirty = false;
let prev = performance.now();
function tick(now: number): void {
  const speed = Number(val("speed"));
  clock += (now - prev) * speed;
  prev = now;
  const F = Number(val("frames"));
  const loopMs = Number(val("loop")) * 1000;
  const f = Math.floor(frac(clock / loopMs) * F) % F;
  const marking = marks.busy(clock) && clock - lastMarks >= YOUNG_FRAME_MS;
  if ((f !== lastFrame || marking || dirty) && document.visibilityState !== "hidden") {
    if (marking) lastMarks = clock;
    dirty = false;
    const t0 = performance.now();
    paintFrame(f, F);
    const ms = performance.now() - t0;
    stepMs = steps ? stepMs * 0.9 + ms * 0.1 : ms;
    steps++;
    lastFrame = f;
    const cells = cellsOf("water").length + cellsOf("lava").length;
    $("stats").textContent = [
      `liquid cells ${cells}   steps/s ${((F * 1000) / loopMs).toFixed(1)}   frame ${f + 1}/${F}`,
      ...loops.map(
        (x) =>
          `${x.kind.padEnd(5)} raster once ${x.ms.toFixed(0)} ms   ${Math.round(x.chars)} chars a frame   ${(
            x.frames.reduce((s, fr) => s + fr.length, 0) / F
          ).toFixed(0)} fills a frame`,
      ),
      `paths (per zoom) ${pathMs.toFixed(0)} ms   a step ${stepMs.toFixed(2)} ms (JS side)`,
      `marks: a paint ${marksMs.toFixed(2)} ms, of which the liquid treatments ${marks.rasterMs.toFixed(2)} ms`,
    ].join("\n");
  }
  requestAnimationFrame(tick);
}

for (const id of ["water", "lava", "foam", "bubbles", "frames", "res", "zoom"]) opt(id).addEventListener("change", () => rebuild());

// the water's sliders: the water's loop made again a moment after the last move (it takes a few hundred ms)
const DEFAULTS = { ...WP };
let pending = 0;
const tune = $("tune");
const settings = $("settings");
const showSettings = () => (settings.textContent = JSON.stringify(WP));
for (const [key, name, lo, hi, step] of SLIDERS) {
  const row = document.createElement("label");
  row.className = "slider";
  const out = document.createElement("span");
  const input = Object.assign(document.createElement("input"), { type: "range", min: lo, max: hi, step, value: WP[key] });
  input.dataset.key = key;
  out.textContent = String(WP[key]);
  input.addEventListener("input", () => {
    WP[key] = Number(input.value);
    out.textContent = input.value;
    showSettings();
    clearTimeout(pending);
    pending = window.setTimeout(() => rebuild("water"), 150);
  });
  row.append(`${name} `, input, out);
  tune.append(row);
}
$("reset").addEventListener("click", () => {
  Object.assign(WP, DEFAULTS);
  for (const el of tune.querySelectorAll<HTMLInputElement>("input[type=range]")) {
    el.value = String(WP[el.dataset.key as keyof typeof WP]);
    el.nextElementSibling!.textContent = el.value;
  }
  showSettings();
  rebuild("water");
});
showSettings();
rebuild();
requestAnimationFrame(tick);
(window as unknown as { __liquid: unknown }).__liquid = {
  rebuild,
  WP,
  loops: () => loops,
  paint: (f: number) => paintFrame(f, Number(val("frames"))),
  marks,
  scene: (name: string) => scene(name),
  at: (ms: number) => (clock = ms),
  now: () => clock,
  shot: () => liveCv.toDataURL("image/png"),
};

// ---------------------------------------------------------------- the marks' scenes
const rnd = () => Math.floor(Math.random() * 1e9);
const M = (c: number, r: number, kind: string, dx = 0, dy = 0, oc = -1, or = -1): GroundMark => [c, r, kind, rnd(), dx, dy, oc, or, 1];
function scene(name: string): void {
  const list: GroundMark[] = [];
  if (name === "water") {
    // a hit on AG, who stands in the river
    list.push(M(10, 3, "spray", 1, 0), M(9, 4, "drip", 0, 1), M(8, 3, "pool"), M(10, 2, "blood"));
  } else if (name === "bank") {
    // a spray from the bank into the water, and a drop on land
    list.push(M(4, 3, "spray", 1, 0), M(5, 4, "drip", 1, 0), M(4, 2, "blood"), M(5, 5, "pool"));
  } else if (name === "fire") {
    // a breath from the floor over the river: one area scorch, some cells on land, some on water
    const [oc, or] = [8, 7];
    for (let dy = 1; dy <= 4; dy++) for (let dx = -dy + 1; dx <= dy - 1; dx++) if (at(oc + dx, or - dy) !== "#") list.push(M(oc + dx, or - dy, "scorch", 0, 0, oc, or));
  } else if (name === "bottle") {
    // a fire bottle on the lava's edge
    list.push(M(3, 8, "scorch"), M(2, 8, "singe"), M(4, 7, "singe"), M(2, 7, "scorch"));
  } else if (name === "lava") {
    // blood on the lava, and on the floor beside it
    list.push(M(5, 8, "drip", 0, 1), M(7, 8, "pool"), M(16, 9, "blood"), M(14, 9, "spray", 1, 0), M(8, 7, "blood"));
  } else if (name === "floor") {
    list.push(M(14, 7, "spray", 1, 0), M(13, 8, "pool"), M(12, 7, "drip", -1, 0)); // the control: land only
  } else if (name === "clear") {
    marks.clear();
  }
  if (list.length) marks.add(list, clock);
  dirty = true;
}
for (const b of document.querySelectorAll<HTMLButtonElement>("button[data-scene]")) b.addEventListener("click", () => scene(b.dataset.scene!));
liveCv.addEventListener("click", (ev) => {
  const [c, r] = [Math.floor((ev.offsetX * dpr()) / px), Math.floor((ev.offsetY * dpr()) / px)];
  if (at(c, r) === "#") return;
  const [dx, dy] = [[1, 0], [-1, 0], [0, 1], [0, -1]][Math.floor(Math.random() * 4)];
  marks.add([M(c, r, "pool"), M(c, r, "spray", dx, dy), M(c, r, "drip", dx, dy)], clock);
  dirty = true;
});
