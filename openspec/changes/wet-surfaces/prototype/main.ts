// Prototype: shallow wet surfaces (a meltwater puddle, a spill of cooking oil) drawn over the floor, the floor's
// glyphs showing through, and what a stain does when it lands on one. Run:
//   web/client/node_modules/.bin/vite --config openspec/changes/wet-surfaces/prototype/vite.config.mjs
// The surface is rastered at the mosaic's half samples (32 a cell) over the wet cells' box: a body (the film: its
// tint, deeper inside, a darker wet edge) composited at the film's opacity, and highlights (glints, the lamp's
// rippling reflection) over it. The body's alpha and colour are worked out once per edge setting (the oil's rainbow
// drifts, so its colour every step); the highlights every step (8 a second).
import { drawInked, mosaicOfImage, type Inked } from "../../../../web/client/src/mosaic";
import type { GroundMark, MarkStyle } from "../../../../web/client/src/ground";
import { COLS, LAMP, ROWS, at, blocks, cellsOf, fbm, hash, opts, sstep, vnoise, wet, wetAt, type Wet } from "./field";
import { WetMarks, type Treat } from "./stains";

const CELL = 18; // css px a map cell at zoom 1
const STEP_MS = 125; // the surface's step
const S = 32; // half samples a cell
type RGB = [number, number, number];

const TILESETS = {
  dark: {
    floor: { glyphs: ["· ", "  ", "  ", " ."], fg: "#46505a", bg: "#15181b", checker: "#1a1e22" },
    wall: { glyph: "██", fg: "#a0645a", bg: "#3a221e" },
    shelf: { glyph: "╫╫", fg: "#b4b8be", bg: "#2c3036" },
    counter: { glyph: "▤▤", fg: "#d09a5c", bg: "#3b2814" },
    lamp: { glyph: "‡ ", fg: "#ffd27a", bg: "#2c3036" },
    puddle: { glyph: "~ ", fg: "#5a8ab0" },
    water: { edge: "#1e3a52", deep: "#2e6088", glint: "#e6f4ff", lamp: "#fff1cc" },
    oil: { edge: "#4a3a14", deep: "#20160a", glint: "#fff0c0", lamp: "#fff1cc" },
    glow: "rgba(255, 220, 150, 0.10)",
  },
  light: {
    floor: { glyphs: ["· ", "  ", "  ", " ."], fg: "#aab0b6", bg: "#f6f7f8", checker: "#eef0f2" },
    wall: { glyph: "██", fg: "#8a3a2a", bg: "#e8cfc8" },
    shelf: { glyph: "╫╫", fg: "#3e444c", bg: "#cfd3d8" },
    counter: { glyph: "▤▤", fg: "#7a4a16", bg: "#ead6bc" },
    lamp: { glyph: "‡ ", fg: "#a07a10", bg: "#cfd3d8" },
    puddle: { glyph: "~ ", fg: "#2a6a9a" },
    water: { edge: "#3a6a90", deep: "#5a90b8", glint: "#ffffff", lamp: "#ffffff" },
    oil: { edge: "#8a6a20", deep: "#5a4210", glint: "#fffbe8", lamp: "#ffffff" },
    glow: "rgba(255, 230, 170, 0.12)",
  },
};
const STYLE: MarkStyle = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const val = (id: string) => ($(id) as HTMLSelectElement).value;
const nowCv = $<HTMLCanvasElement>("now");
const liveCv = $<HTMLCanvasElement>("live");
const dpr = () => window.devicePixelRatio || 1;
let px = 1;
let ts = TILESETS.dark;

const now = new WetMarks(false, STYLE, "dark");
const live = new WetMarks(true, STYLE, "dark");

// ---------------------------------------------------------------- colours
const rgbOf = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB;
const mix = (x: RGB, y: RGB, k: number): RGB => x.map((v, i) => v + (y[i] - v) * k) as RGB;
/** A thin film's colour at phase `p` (oil on a floor): magenta, gold, green, blue, round again. */
function film(p: number): RGB {
  const stops: RGB[] = [rgbOf("#b0408a"), rgbOf("#c8a030"), rgbOf("#40a060"), rgbOf("#3060b8")];
  const t = (((p % 1) + 1) % 1) * stops.length;
  const i = Math.floor(t);
  return mix(stops[i], stops[(i + 1) % stops.length], t - i);
}

// ---------------------------------------------------------------- the surface's samples (once per edge setting)
interface Surface {
  box: [number, number, number, number]; // cells: x0, y0, x1, y1 (inclusive)
  W: number;
  H: number;
  kind: Uint8Array; // 0 dry, 1 water, 2 oil
  m: Float32Array; // the soft mask
  depth: Float32Array;
  rim: Float32Array; // the wet edge
  n0: Float32Array; // a still noise (the oil's bands)
}
let surface: Surface | null = null;
function makeSurface(): Surface {
  const cells = [...cellsOf("water"), ...cellsOf("oil")];
  const box: Surface["box"] = [
    Math.min(...cells.map((c) => c[0])) - 1,
    Math.min(...cells.map((c) => c[1])) - 1,
    Math.max(...cells.map((c) => c[0])) + 1,
    Math.max(...cells.map((c) => c[1])) + 1,
  ];
  const [W, H] = [(box[2] - box[0] + 1) * S, (box[3] - box[1] + 1) * S];
  const s: Surface = { box, W, H, kind: new Uint8Array(W * H), m: new Float32Array(W * H), depth: new Float32Array(W * H), rim: new Float32Array(W * H), n0: new Float32Array(W * H) };
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      const [cx, cy] = [box[0] + (x + 0.5) / S, box[1] + (y + 0.5) / S];
      if (blocks(Math.floor(cx), Math.floor(cy))) continue;
      const p = wet(cx, cy);
      if (!p.kind) continue;
      const i = y * W + x;
      s.kind[i] = p.kind === "water" ? 1 : 2;
      s.m[i] = p.m;
      s.depth[i] = sstep(0.5, 0.95, p.f);
      s.rim[i] = 1 - sstep(0.5, 0.6, p.f);
      s.n0[i] = fbm(cx * 0.32, cy * 0.32, 53, 2);
    }
  return s;
}

// ---------------------------------------------------------------- a step of the surface
interface Step {
  body: Inked[];
  bodySmooth: ImageData;
  lights: Inked[];
  lightsSmooth: ImageData;
}
let bodyCache: { key: string; marks: Inked[]; smooth: ImageData } | null = null;
let rasterMs = 0;

function step(t: number): Step {
  const s = (surface ??= makeSurface());
  const t0 = performance.now();
  const look = val("look");
  const oil = val("oil");
  const key = `${oil}|${opts.ragged}|${val("tileset")}`;
  const drift = oil === "rainbow";
  const { W, H } = s;
  // the body: alpha the film's (deeper inside, the wet edge stronger), colour the liquid's
  let body = bodyCache?.key === key && !drift ? bodyCache : null;
  if (!body) {
    const rgba = new Uint8ClampedArray(W * H * 4);
    const [we, wd] = [rgbOf(ts.water.edge), rgbOf(ts.water.deep)];
    const [oe, od] = [rgbOf(ts.oil.edge), rgbOf(ts.oil.deep)];
    for (let i = 0; i < W * H; i++) {
      const k = s.kind[i];
      if (!k) continue;
      const d = s.depth[i];
      let c: RGB;
      let a = s.m[i] * (0.6 + 0.4 * d) + 0.35 * s.rim[i] * s.m[i];
      if (k === 1) c = mix(we, wd, d);
      else if (oil === "rainbow") {
        c = mix(mix(oe, od, d), film(s.n0[i] * 1.6 + t * 0.00003 + d * 0.25), 0.3 * d);
        a = s.m[i] * (0.5 + 0.4 * d) + 0.3 * s.rim[i] * s.m[i];
      } else c = mix(oe, od, d);
      rgba.set([c[0], c[1], c[2], Math.min(1, a) * 255], i * 4);
    }
    body = { key, marks: mosaicOfImage({ width: W, height: H, data: rgba }, 1, true), smooth: new ImageData(rgba, W, H) };
    bodyCache = body;
  }
  // the highlights: glints drifting, the lamp's reflection rippling outward from under it
  const rgba = new Uint8ClampedArray(W * H * 4);
  const glints = look === "glints" || look === "all";
  const sheen = look === "sheen" || look === "all";
  const ts_ = t / 1000;
  if (glints || sheen)
    for (let y = 0; y < H; y += 1)
      for (let x = 0; x < W; x += 1) {
        const i = y * W + x;
        const k = s.kind[i];
        if (!k || s.m[i] < 0.5) continue;
        const [cx, cy] = [s.box[0] + (x + 0.5) / S, s.box[1] + (y + 0.5) / S];
        let a = 0;
        let c = rgbOf(k === 1 ? ts.water.glint : ts.oil.glint);
        if (glints) a = Math.max(a, sstep(0.88, 0.97, vnoise(cx * 3.4 + ts_ * 0.18, cy * 3.4 - ts_ * 0.07, k === 1 ? 71 : 73)) * 0.45 * (0.4 + 0.6 * s.depth[i]));
        if (sheen) {
          const dl = Math.hypot(cx - LAMP[0], (cy - LAMP[1]) * 1.15);
          const lobe = Math.exp(-((dl / 3.6) ** 2));
          const wob = 1.4 * vnoise(cx * 1.6, cy * 1.6 + ts_ * 0.25, 5);
          const ripple = 0.5 + 0.5 * Math.sin(dl * 3.4 - ts_ * 1.7 + wob);
          const r = 0.46 * lobe * sstep(0.72, 0.98, ripple) * (k === 1 ? 1 : 0.7); // under a half: braille, never blocks
          if (r > a) [a, c] = [r, rgbOf(k === 1 ? ts.water.lamp : ts.oil.lamp)];
        }
        if (a < 0.05) continue;
        rgba.set([c[0], c[1], c[2], Math.min(1, a) * 255], i * 4);
      }
  const lights = mosaicOfImage({ width: W, height: H, data: rgba }, 1, true);
  rasterMs = performance.now() - t0;
  return { body: body.marks, bodySmooth: body.smooth, lights, lightsSmooth: new ImageData(rgba, W, H) };
}

// ---------------------------------------------------------------- painting
const scratch = document.createElement("canvas");
function layer(w: number, h: number): CanvasRenderingContext2D {
  if (scratch.width !== w || scratch.height !== h) [scratch.width, scratch.height] = [w, h];
  const g = scratch.getContext("2d")!;
  g.clearRect(0, 0, w, h);
  return g;
}
const smoothCv = document.createElement("canvas");
function smooth(img: ImageData): HTMLCanvasElement {
  [smoothCv.width, smoothCv.height] = [img.width, img.height];
  smoothCv.getContext("2d")!.putImageData(img, 0, 0);
  return smoothCv;
}

function floor(g: CanvasRenderingContext2D, puddleGlyph: boolean): void {
  g.textBaseline = "middle";
  g.textAlign = "center";
  g.font = `${Math.round(px * 0.62)}px ui-monospace, Consolas, monospace`;
  for (let r = 0; r < ROWS; r++)
    for (let c = 0; c < COLS; c++) {
      const ch = at(c, r);
      const tile = ch === "#" ? ts.wall : ch === "H" ? ts.shelf : ch === "K" ? ts.counter : ch === "L" ? ts.lamp : null;
      const bg = tile ? tile.bg : (c + r) % 2 ? ts.floor.checker : ts.floor.bg;
      g.fillStyle = bg;
      g.fillRect(c * px, r * px, px, px);
      let glyph = tile ? tile.glyph : ts.floor.glyphs[Math.floor(hash(c, r, 3) * 4)];
      let fg = tile ? tile.fg : ts.floor.fg;
      if (puddleGlyph && wetAt(c, r)) [glyph, fg] = [ts.puddle.glyph, ts.puddle.fg];
      g.fillStyle = fg;
      for (let k = 0; k < 2; k++) if (glyph[k] !== " ") g.fillText(glyph[k], c * px + px * (0.25 + 0.5 * k), r * px + px * 0.52);
    }
  // the hanging light's glow (the real map's light pass, roughly)
  const [lx, ly] = [LAMP[0] * px, LAMP[1] * px];
  const grad = g.createRadialGradient(lx, ly, 0, lx, ly, px * 6);
  grad.addColorStop(0, ts.glow);
  grad.addColorStop(1, "rgba(0,0,0,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, COLS * px, ROWS * px);
}

function paint(clock: number): void {
  const st = step(clock);
  const rect = (c: number, r: number): [number, number, number, number] => [c * px, r * px, (c + 1) * px, (r + 1) * px];
  // now: the puddle tile's glyph, the marks as on the floor
  const n = nowCv.getContext("2d")!;
  floor(n, true);
  now.draw(n, clock, px);
  // live: the floor, the stains (treated on the puddles), the film, the highlights
  const g = liveCv.getContext("2d")!;
  floor(g, false);
  const t0 = performance.now();
  live.draw(g, clock, px);
  const marksMs = performance.now() - t0;
  const s = surface!;
  const [ox, oy, bw, bh] = [s.box[0] * px, s.box[1] * px, (s.box[2] - s.box[0] + 1) * px, (s.box[3] - s.box[1] + 1) * px];
  const filmA = Number(val("opacity"));
  const smoothOn = val("render") === "smooth";
  const l = layer(liveCv.width, liveCv.height);
  if (smoothOn) {
    l.imageSmoothingEnabled = true;
    l.drawImage(smooth(st.bodySmooth), ox, oy, bw, bh);
  } else drawInked(l, st.body, s.box[0], s.box[1], rect, 1);
  g.globalAlpha = filmA;
  g.drawImage(scratch, 0, 0);
  g.globalAlpha = 1;
  if (smoothOn) {
    g.imageSmoothingEnabled = true;
    g.globalAlpha = 0.9;
    g.drawImage(smooth(st.lightsSmooth), ox, oy, bw, bh);
    g.globalAlpha = 1;
  } else drawInked(g, st.lights, s.box[0], s.box[1], rect, 1.4);
  $("stats").textContent = [
    `surface step ${rasterMs.toFixed(1)} ms (JS, ${(s.W * s.H).toLocaleString()} samples, ${st.body.length} body + ${st.lights.length} light characters)`,
    `marks paint ${marksMs.toFixed(1)} ms, of which the treatments ${live.treatMs.toFixed(1)} ms`,
  ].join("\n");
}

function resize(): void {
  const zoom = Number(val("zoom"));
  px = Math.round(CELL * zoom * dpr());
  for (const cv of [nowCv, liveCv]) {
    [cv.width, cv.height] = [COLS * px, ROWS * px];
    cv.style.width = `${(COLS * px) / dpr()}px`;
    cv.style.height = `${(ROWS * px) / dpr()}px`;
  }
}

function rebuild(): void {
  ts = TILESETS[val("tileset") as "dark" | "light"];
  opts.ragged = val("edge") === "ragged";
  for (const w of [now, live]) w.tileset = val("tileset") as "dark" | "light";
  surface = null;
  bodyCache = null;
  resize();
  dirty = true;
}

// ---------------------------------------------------------------- the clock
let clock = 0;
let prev = performance.now();
let lastStep = -Infinity;
let dirty = true;
function tick(t: number): void {
  clock += (t - prev) * Number(val("speed"));
  prev = t;
  const moving = val("look") !== "film" || val("oil") === "rainbow";
  if ((dirty || (moving && clock - lastStep >= STEP_MS) || live.busy(clock) || now.busy(clock)) && document.visibilityState !== "hidden") {
    lastStep = clock;
    dirty = false;
    paint(clock);
  }
  requestAnimationFrame(tick);
}

// ---------------------------------------------------------------- the marks' scenes
const rnd = () => Math.floor(Math.random() * 1e9);
const M = (c: number, r: number, kind: string, dx = 0, dy = 0, oc = -1, or = -1): GroundMark => [c, r, kind, rnd(), dx, dy, oc, or, 1];
const treats = () => ({ water: val("treatWater") as Treat, oil: val("treatOil") as Treat });
function add(list: GroundMark[]): void {
  now.add(list, clock, treats());
  live.add(list, clock, treats());
  dirty = true;
}
function scene(name: string): void {
  if (name === "clear") {
    now.clear();
    live.clear();
    dirty = true;
    return;
  }
  const list: GroundMark[] = [];
  if (name === "water") list.push(M(6, 5, "pool"), M(7, 5, "spray", 1, 0), M(5, 4, "drip", -1, 0), M(7, 4, "blood"));
  else if (name === "oil") list.push(M(11, 4, "pool"), M(12, 5, "spray", 0, 1), M(13, 6, "drip", 1, 0), M(10, 5, "blood"));
  else if (name === "edge") list.push(M(9, 6, "pool"), M(9, 6, "spray", -1, 0), M(9, 7, "drip", -1, 0));
  else if (name === "fire") {
    const [oc, or] = [12, 8];
    for (let dy = 1; dy <= 4; dy++) for (let dx = -dy + 1; dx <= dy - 1; dx++) if (!blocks(oc + dx, or - dy)) list.push(M(oc + dx, or - dy, "scorch", 0, 0, oc, or));
  } else if (name === "floor") list.push(M(4, 9, "spray", 1, 0), M(3, 10, "pool"), M(5, 10, "drip", 1, 0));
  add(list);
}
for (const b of document.querySelectorAll<HTMLButtonElement>("button[data-scene]")) b.addEventListener("click", () => scene(b.dataset.scene!));
for (const cv of [nowCv, liveCv])
  cv.addEventListener("click", (ev) => {
    const [c, r] = [Math.floor((ev.offsetX * dpr()) / px), Math.floor((ev.offsetY * dpr()) / px)];
    if (blocks(c, r)) return;
    const [dx, dy] = [[1, 0], [-1, 0], [0, 1], [0, -1]][Math.floor(Math.random() * 4)];
    add([M(c, r, "pool"), M(c, r, "spray", dx, dy), M(c, r, "drip", dx, dy)]);
  });
for (const id of ["tileset", "zoom", "edge"]) $(id).addEventListener("change", rebuild);
for (const id of ["look", "render", "oil", "opacity"]) $(id).addEventListener("change", () => (dirty = true));

rebuild();
requestAnimationFrame(tick);
(window as unknown as { __wet: unknown }).__wet = {
  scene,
  at: (ms: number) => ((clock = ms), (dirty = true)),
  shot: (which = "live") => (which === "live" ? liveCv : nowCv).toDataURL("image/png"),
  paint: () => paint(clock),
};
