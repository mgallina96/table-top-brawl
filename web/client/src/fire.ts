// The flames of a fiery area (web-fire-areas): a `play`'s `fire` effects drawn on the effects canvas, over the map's
// and under the fog's. Each cell of an effect starts burning after a delay proportional to its distance from the
// origin (Chebyshev, the area's own metric), so the fire spreads out from the dragon's mouth or the bottle's landing;
// it flares and dies down in FLARE_MS. Its tongues point from the origin toward the aim for a cone or a line, outward
// from the origin for a burst. Everything is clipped to the effect's own cells: no flame behind a wall the area
// stopped at, or behind the dragon. The tongues are a cached soft sprite, stretched and added (`lighter`), seeded from
// the effect so every viewer sees the same fire. The canvas takes no mouse events and is cleared when the flames end.
// Drawn as characters (mosaic-effects): the tongues rastered at the mosaic's resolution every frame, then a mosaic of
// block, shade and braille characters over a faint soft glow (the raster at 35%, blurred), as the ground marks are.
// prefers-reduced-motion is never read: the user wants the effects whatever the system says.
// On the GPU (gpu-mosaic) the same seeded tongues are instanced quads whose placement, heat and flicker are worked out
// in a vertex shader from one clock uniform (GlFlames), on every display frame and a canvas element of their own (a
// canvas that gave out `webgl2` can't give `2d`, and the fallback must be able to take over); FireLayer.draw() asks
// each frame which path it is on.
// Standing flames (standing-flames) are one more entry of the same plan and the same two paths: the cells whose tile
// burns, licking upward in a loop for as long as the map shows them, at STANDING_STEP_MS; no motion waits for them.
import type { CellRect, Glow, MakeCanvas, Place } from "./ground";
import { rng } from "./ground";
import { Gpu, MosaicPass, bind, glsl, maskTexture, type Field } from "./gpu";
import { RX, RY, drawInked, mosaicOfImage, type Inked } from "./mosaic";
import { measure } from "./perf";

/** A `play`'s fire effect: when it starts in the motion (ms), its origin, its cells and its aim (null: a burst). */
export interface FireEffect {
  at: number;
  kind: string;
  origin: [number, number];
  cells: [number, number][];
  aim: [number, number] | null;
  /** How its flames light the map (lighting-config: its action's `light` over the setting's `effects`). */
  light?: { brightness?: number; color?: string; radius?: number };
}

export const FIRE_MS = 900; // the motion's hold for the flames (the server's FIRE_MS): the last cell dies down by then
export const FLARE_MS = 450; // how long one cell burns, flaring then dying down
export const STEP_MS = 70; // the front's delay a cell farther from the origin (shorter on a long area, to fit FIRE_MS)
export const TONGUES = 4; // tongues of flame a cell
export const GLOW_ALPHA = 0.35; // the soft glow under the flames' characters: the raster at this much ...
export const GLOW_BLUR = 0.15; // ... blurred by this much of a cell
export const FIRE_STEP_MS = 40; // the flames are drawn again at most this often: the canvas keeps a step in between
export const STANDING_STEP_MS = 66; // standing flames alone are drawn again at most this often (15 a second)
export const STANDING_PULSE_MS = 260; // a standing flame's slow swell (ms a radian): each cell on a phase of its own
const STANDING_LOW = 0.72; // a standing flame's heat swells between this ...
const STANDING_SWING = 0.28; // ... give or take this: never out, never at a flare's full height for long
const STANDING_KIND = 2; // an instance's `kind` added for a standing flame (0 glow, 1 tongue; the shader's)
const FLARE_RISE = 0.22; // a cell's flare: up to full heat in this much of FLARE_MS ...
const FLARE_FALL = 1.6; // ... then dying down by this power
const SPRITE = 64; // the sprite's side in pixels
/** The tongue's colours from its heart out (a share of its radius, r, g, b, alpha): the 3D view's flame atlas too. */
export const FLAME_STOPS: [number, number, number, number, number][] = [
  [0, 255, 244, 190, 1],
  [0.3, 255, 196, 80, 0.85],
  [0.65, 240, 104, 24, 0.45],
  [1, 200, 40, 8, 0],
];
const TAU = Math.PI * 2;

type G = CanvasRenderingContext2D;

/** Chebyshev distance between two cells. */
export const distance = (a: [number, number], b: [number, number]) => Math.max(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1]));

/** The front's step for `effect` (ms a cell): STEP_MS, less when the farthest cell would burn past FIRE_MS. */
export function stepOf(effect: FireEffect): number {
  const far = Math.max(1, ...effect.cells.map((c) => distance(effect.origin, c)));
  return Math.min(STEP_MS, (FIRE_MS - FLARE_MS) / far);
}

/** How hot a cell is `t` ms after it caught (0 before and after FLARE_MS): a fast flare, then a slow dying down. */
export function heat(t: number): number {
  if (t <= 0 || t >= FLARE_MS) return 0;
  const k = t / FLARE_MS;
  return k < FLARE_RISE ? k / FLARE_RISE : Math.pow(1 - (k - FLARE_RISE) / (1 - FLARE_RISE), FLARE_FALL);
}

/** A cell's heat in `effect`, `t` ms after the effect started. */
export function cellHeat(effect: FireEffect, cell: [number, number], t: number): number {
  return heat(t - distance(effect.origin, cell) * stepOf(effect));
}

/** How hot a standing flame is at `local` (ms on its own clock, its cell's phase taken off). */
export function standingHeat(local: number): number {
  return STANDING_LOW + STANDING_SWING * Math.sin(local / STANDING_PULSE_MS);
}

/** How long `effect` burns (ms from its start): its farthest cell's delay and its flare. */
export function lasts(effect: FireEffect): number {
  return Math.max(0, ...effect.cells.map((c) => distance(effect.origin, c))) * stepOf(effect) + FLARE_MS;
}

/** The effect's seed: its origin and its cells, hashed (the same fire for every viewer). */
function seedOf(effect: FireEffect): number {
  let h = 2166136261;
  for (const v of [effect.origin[0], effect.origin[1], ...effect.cells.flat()]) h = Math.imul(h ^ (v + 7919), 16777619);
  return h >>> 0;
}

/** A tongue of flame in a cell's plan. */
export interface Tongue {
  dx: number; // its base in the cell, from the centre (cells)
  dy: number;
  turn: number; // its angle off the cell's direction
  len: number; // its length at full heat (cells)
  wide: number;
  phase: number; // its flicker
  alpha: number;
}

/** An effect's plan: its tongues per cell, seeded, the same on both paths. */
export interface Burning {
  effect: FireEffect;
  start: number; // ms on the client's clock
  step: number;
  cells: { at: [number, number]; d: number; angle: number; tongues: Tongue[] }[];
  standing?: boolean; // a loop: never dies down, `d` x `step` its cell's phase
}

/** The tongues of `effect`, seeded, each cell's direction from the origin (to the aim for a cone or a line). */
export function plan(effect: FireEffect, start: number): Burning {
  const r = rng(seedOf(effect));
  const [ox, oy] = effect.origin;
  const aimed = effect.aim && (effect.aim[0] !== ox || effect.aim[1] !== oy) ? Math.atan2(effect.aim[1] - oy, effect.aim[0] - ox) : null;
  const cells = effect.cells.map((at) => {
    const away = at[0] === ox && at[1] === oy ? r() * TAU : Math.atan2(at[1] - oy, at[0] - ox);
    const tongues = Array.from({ length: TONGUES }, () => ({
      dx: (r() - 0.5) * 0.6,
      dy: (r() - 0.5) * 0.6,
      turn: (r() - 0.5) * 0.7,
      len: 0.95 + r() * 0.6,
      wide: 0.55 + r() * 0.3,
      phase: r() * TAU,
      alpha: 0.5 + r() * 0.35,
    }));
    return { at, d: distance(effect.origin, at), angle: aimed ?? away, tongues };
  });
  return { effect, start, step: stepOf(effect), cells };
}

/** The standing flames of `cells`: tongues rising from each cell's lower half, seeded from the cells. */
export function planStanding(cells: [number, number][], start: number): Burning {
  const effect: FireEffect = { at: 0, kind: "standing", origin: [0, 0], cells, aim: null };
  const r = rng(seedOf(effect));
  const planned = cells.map((at) => ({
    at,
    d: r() * TAU,
    angle: -Math.PI / 2, // up the screen
    tongues: Array.from({ length: TONGUES }, () => ({
      dx: (r() - 0.5) * 0.8,
      dy: 0.1 + r() * 0.25,
      turn: (r() - 0.5) * 0.4,
      len: 0.7 + r() * 0.5,
      wide: 0.3 + r() * 0.25,
      phase: r() * TAU,
      alpha: 0.25 + r() * 0.25,
    })),
  }));
  return { effect, start, step: STANDING_PULSE_MS, cells: planned, standing: true };
}

const FIELD_LEVELS = 4; // the flames' field: base, 1, 2 (a dot's box) and 3 (the glow's taps)
const INSTANCE_FLOATS = 13;
const MASK_BITS = 31; // an effect's bit in the cell mask: past this many effects at once, two share one

/** The ring of the glow's eight taps of level 3: with the mip's own box and tent, GLOW_BLUR of a cell (samples). */
const GLOW_RING = Math.SQRT2 * Math.sqrt(Math.max(0, (GLOW_BLUR * RX) ** 2 - 16));

const FLAMES_VS = `#version 300 es
precision highp float;
layout(location=0) in vec2 corner;
layout(location=1) in vec2 center;
layout(location=2) in float delay;
layout(location=3) in float kind;
layout(location=4) in float angle;
layout(location=5) in vec2 base0;
layout(location=6) in vec4 shape; // turn, len, wide, phase
layout(location=7) in float talpha;
layout(location=8) in float bit;
uniform float uNow;
uniform vec2 uBox0, uBoxCells;
out vec2 vUv, vWorld;
out float vAlpha;
flat out uint vBit;
float heat(float t) {
  if (t <= 0.0 || t >= ${glsl(FLARE_MS)}) return 0.0;
  float k = t / ${glsl(FLARE_MS)};
  return k < ${glsl(FLARE_RISE)} ? k / ${glsl(FLARE_RISE)} : pow(1.0 - (k - ${glsl(FLARE_RISE)}) / (1.0 - ${glsl(FLARE_RISE)}), ${glsl(FLARE_FALL)});
}
void main() {
  float local = uNow - delay;
  float k = kind > 1.5 ? ${glsl(STANDING_LOW)} + ${glsl(STANDING_SWING)} * sin(local / ${glsl(STANDING_PULSE_MS)}) : heat(local);
  if (k <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  vec2 world;
  float alpha;
  if (mod(kind, 2.0) < 0.5) {
    world = center + corner * 1.7; // the cell's own glow
    alpha = 0.55 * k;
  } else {
    float flicker = sin(local / 45.0 + shape.w);
    float an = angle + shape.x + flicker * 0.12;
    float len = shape.y * (0.45 + 0.55 * k) * (1.0 + flicker * 0.08);
    float wide = shape.z * (0.6 + 0.4 * k);
    vec2 dir = vec2(cos(an), sin(an));
    vec2 m = center + base0 - dir * 0.35 + dir * len * 0.5;
    vec2 p = corner * vec2(len, wide);
    world = m + vec2(p.x * dir.x - p.y * dir.y, p.x * dir.y + p.y * dir.x);
    alpha = min(1.0, talpha * k);
  }
  vUv = corner * 2.0;
  vWorld = world;
  vAlpha = alpha;
  vBit = uint(bit);
  gl_Position = vec4((world - uBox0) / uBoxCells * 2.0 - 1.0, 0.0, 1.0);
}`;

const FLAMES_FS = `#version 300 es
precision highp float;
precision highp int;
precision highp usampler2D;
in vec2 vUv, vWorld;
in float vAlpha;
flat in uint vBit;
uniform usampler2D uMask;
uniform ivec2 uBox0i, uBoxCellsI;
out vec4 color;
vec4 stop(float r) { // tongue()'s sprite, unpremultiplied as a canvas gradient interpolates
  const vec4 s0 = vec4(1.0, 244.0/255.0, 190.0/255.0, 1.0);
  const vec4 s1 = vec4(1.0, 196.0/255.0, 80.0/255.0, 0.85);
  const vec4 s2 = vec4(240.0/255.0, 104.0/255.0, 24.0/255.0, 0.45);
  const vec4 s3 = vec4(200.0/255.0, 40.0/255.0, 8.0/255.0, 0.0);
  if (r < 0.3) return mix(s0, s1, r / 0.3);
  if (r < 0.65) return mix(s1, s2, (r - 0.3) / 0.35);
  return mix(s2, s3, (r - 0.65) / 0.35);
}
void main() {
  float r = length(vUv);
  if (r >= 1.0) discard;
  ivec2 c = ivec2(floor(vWorld)) - uBox0i;
  if (c.x < 0 || c.y < 0 || c.x >= uBoxCellsI.x || c.y >= uBoxCellsI.y) discard;
  if ((texelFetch(uMask, c, 0).r & vBit) == 0u) discard;
  vec4 s = stop(r);
  float a = s.a * vAlpha;
  color = vec4(s.rgb * a, a);
}`;

/** The instance data of `burning`'s tongues, on a clock counted from `base` (ms): a cell's own glow and its tongues. */
export function instances(burning: Burning[], base: number): Float32Array {
  const data: number[] = [];
  burning.forEach((b, e) => {
    const bit = 2 ** (e % MASK_BITS);
    for (const c of b.cells) {
      const [cx, cy] = [c.at[0] + 0.5, c.at[1] + 0.5];
      const delay = b.start - base + c.d * b.step;
      const kind = b.standing ? STANDING_KIND : 0;
      data.push(cx, cy, delay, kind, 0, 0, 0, 0, 0, 0, 0, 0, bit);
      for (const t of c.tongues) data.push(cx, cy, delay, kind + 1, c.angle, t.dx, t.dy, t.turn, t.len, t.wide, t.phase, t.alpha, bit);
    }
  });
  return new Float32Array(data);
}

/** The flames on the GPU: pass 1 (the tongues, instanced, into a field of RX x RY samples a cell, clipped to their
 * effects' cells by an integer mask) and the shared mosaic pass over it, with the glow. */
export class GlFlames {
  private vao: WebGLVertexArrayObject | null;
  private instanceBuffer: WebGLBuffer | null;
  private mask: WebGLTexture | null = null;
  private field: Field | null = null;
  private count = 0;
  private base = 0; // the clock's zero: a float uniform keeps no milliseconds on a page open for hours
  private box: [number, number, number, number] = [0, 0, 1, 1];
  readonly generation: number;
  readonly mosaic: MosaicPass;
  /** The frames drawn, for the tests. */
  frames = 0;
  /** The instance data loaded last, for the tests. */
  loaded: Float32Array = new Float32Array();

  constructor(private gpu: Gpu) {
    this.generation = gpu.generation;
    this.mosaic = new MosaicPass(gpu, GLOW_RING);
    this.mosaic.ready();
    const gl = gpu.context;
    gpu.program("flames", FLAMES_VS, FLAMES_FS, ["uNow", "uBox0", "uBoxCells", "uMask", "uBox0i", "uBoxCellsI"]);
    this.instanceBuffer = gl.createBuffer();
    this.vao = gl.createVertexArray();
    gl.bindVertexArray(this.vao);
    const corners = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, corners);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-0.5, -0.5, 0.5, -0.5, -0.5, 0.5, 0.5, 0.5]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceBuffer);
    for (const [location, size, at] of [
      [1, 2, 0],
      [2, 1, 2],
      [3, 1, 3],
      [4, 1, 4],
      [5, 2, 5],
      [6, 4, 7],
      [7, 1, 11],
      [8, 1, 12],
    ]) {
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, size, gl.FLOAT, false, INSTANCE_FLOATS * 4, at * 4);
      gl.vertexAttribDivisor(location, 1);
    }
    gl.bindVertexArray(null);
  }

  /** `burning`'s tongues into the instance buffer, their cells into the mask, the field sized to their box. */
  load(burning: Burning[]): void {
    const gl = this.gpu.context;
    const all = burning.flatMap((b) => b.effect.cells);
    const c0 = Math.min(...all.map((c) => c[0]));
    const r0 = Math.min(...all.map((c) => c[1]));
    const cols = Math.max(...all.map((c) => c[0])) - c0 + 1;
    const rows = Math.max(...all.map((c) => c[1])) - r0 + 1;
    this.box = [c0, r0, cols, rows];
    const mask = new Uint32Array(cols * rows);
    burning.forEach((b, e) => {
      for (const [x, y] of b.effect.cells) mask[(y - r0) * cols + (x - c0)] |= 2 ** (e % MASK_BITS);
    });
    this.base = Math.min(...burning.map((b) => b.start));
    this.loaded = instances(burning, this.base);
    this.count = this.loaded.length / INSTANCE_FLOATS;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, this.loaded, gl.STATIC_DRAW);
    this.mask = maskTexture(gl, cols, rows, mask, this.mask);
    this.field = this.gpu.field(cols * RX, rows * RY, FIELD_LEVELS);
  }

  /** One frame at `now` (ms on the client's clock), at `place` on the canvas. */
  draw(now: number, place: Place): void {
    const { gpu, field } = this;
    if (!field) return;
    const gl = gpu.context;
    const [c0, r0, cols, rows] = this.box;
    const { program, u } = gpu.program("flames", FLAMES_VS, FLAMES_FS, []);
    gl.bindFramebuffer(gl.FRAMEBUFFER, field.fbo);
    gl.viewport(0, 0, field.w, field.h);
    gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(program);
    gl.uniform1f(u.uNow, now - this.base);
    gl.uniform2f(u.uBox0, c0, r0);
    gl.uniform2f(u.uBoxCells, cols, rows);
    gl.uniform2i(u.uBox0i, c0, r0);
    gl.uniform2i(u.uBoxCellsI, cols, rows);
    bind(gl, 1, this.mask);
    gl.uniform1i(u.uMask, 1);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE); // saturating on RGBA8, as `lighter` does
    gl.bindVertexArray(this.vao);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.count);
    gl.bindVertexArray(null);
    gl.disable(gl.BLEND);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    field.mips();
    gl.viewport(0, 0, gpu.canvas.width, gpu.canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT); // the whole canvas: the box follows the lit effects
    this.mosaic.draw({ field, box: this.box, place, mask: this.mask, glow: GLOW_ALPHA }, gpu.canvas.width, gpu.canvas.height);
    this.frames++;
  }

  /** The canvas emptied. */
  blank(): void {
    const gl = this.gpu.context;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
  }

  /** The field and the box of the characters drawn last (the comparison's). */
  get drawn(): { field: Field | null; box: [number, number, number, number] } {
    return { field: this.field, box: this.box };
  }
}

/** The flames' canvas: the effects playing, drawn on every display frame while one burns, then cleared. */
export class FireLayer {
  private burning: Burning[] = [];
  private standing: Burning | null = null; // the flames of the cells whose tile burns (setStanding())
  private standingKey = "[]";
  private standingDrawn: { plan: Burning; at: number } | null = null; // alone on the canvas: what, and when
  private sprite: HTMLCanvasElement | null = null;
  private raster: HTMLCanvasElement | null = null;
  /** The last frame's characters (the raster's top-left cell and its marks; null: none drawn), for the tests. */
  mosaic: { c0: number; r0: number; marks: Inked[] } | null = null;
  private step: { at: number; lit: number } | null = null; // the step drawn last: when, and how many effects burnt
  private running = false;
  private gpu: Gpu | null; // the GL flames' own canvas element, when the map has one
  private flames: GlFlames | null = null;
  private loaded: Burning[] = []; // what GlFlames holds
  private drewFlat = false; // the 2D canvas holds a step (the path changed under it: emptied)
  private place: Place = { w: 1, h: 1, ox: 0, oy: 0 };
  private rect: CellRect = (c, r) => [c, r, c + 1, r + 1];
  /** Told of each motion's fire effects as they start (the light layer: the flames light the map, light.ts). */
  onBurn: (effects: FireEffect[], t0: number) => void = () => {};
  /** The clock its flames burn on (draw()'s; active(), glows() and setStanding() take the wall clock's), from the wall clock's ms (the motion's player's effect clock, Player.clock()). */
  clock: (now: number) => number = (now) => now;

  constructor(
    private canvas: HTMLCanvasElement,
    private make: MakeCanvas,
    private schedule: (fn: (now: number) => void) => void = (fn) => requestAnimationFrame(fn),
    private glCanvas: HTMLCanvasElement | null = null,
  ) {
    this.gpu = glCanvas ? new Gpu(glCanvas) : null;
  }

  /** The GL flames, when the GPU path can draw now (the first time: the context, made late). */
  private onGpu(): GlFlames | null {
    const { gpu } = this;
    if (!gpu?.can()) return null;
    if (this.flames?.generation !== gpu.generation) {
      this.flames = gpu.attempt(() => new GlFlames(gpu));
      this.loaded = [];
    }
    return this.flames;
  }

  /** The GL flames' canvas shown or hidden, and emptied when hidden (nothing burning there). */
  private showGl(on: boolean): void {
    if (this.glCanvas) this.glCanvas.style.display = on ? "" : "none";
  }

  /** The context given back (the map goes). */
  release(): void {
    this.gpu?.release();
    this.flames = null;
  }

  /** Where the node's cells are on the canvas (its cells' size and corner, each cell's box in device pixels). */
  setPlace(place: Place, rect: CellRect): void {
    this.place = place;
    this.rect = rect;
  }

  /** Burn `effects`, each from `t0 + at` (ms on `clock`), the clock running while one burns. */
  start(effects: FireEffect[], t0: number): void {
    const fires = effects.filter((e) => e.kind === "fire" && e.cells.length);
    if (!fires.length) return;
    this.onBurn(fires, t0);
    this.burning.push(...fires.map((e) => plan(e, t0 + e.at)));
    this.run();
  }

  /** The cells whose tile burns now (none: the map gone), burning from `now` until they change. */
  setStanding(cells: [number, number][], now: number): void {
    const key = JSON.stringify(cells);
    if (key === this.standingKey) return;
    this.standingKey = key;
    this.standing = cells.length ? planStanding(cells, this.clock(now)) : null;
    this.standingDrawn = null;
    this.run();
  }

  /** The clock running, until draw() says that nothing burns. */
  private run(): void {
    if (this.running) return;
    this.running = true;
    const tick = (now: number) => {
      if (!measure("flames", () => this.draw(this.clock(now)))) {
        this.running = false;
        return;
      }
      this.schedule(tick);
    };
    this.schedule(tick);
  }

  /** The flames gone at once (a key cut the motion short): the canvas cleared. */
  drop(): void {
    this.burning = [];
    this.step = null;
    this.standingDrawn = null;
    this.clear();
    if (this.flames && this.gpu?.can()) this.flames.blank();
    this.showGl(false);
    this.loaded = [];
  }

  /** Whether an effect is still to burn or burning at `now`. */
  active(now: number): boolean {
    const t = this.clock(now);
    return this.burning.some((b) => t < b.start + lasts(b.effect));
  }

  /** The burning cells' light at `now`, for the fog over them: their centres, a radius and their heat. */
  glows(now: number): Glow[] {
    const out: Glow[] = [];
    const t = this.clock(now);
    for (const b of this.burning)
      for (const c of b.cells) {
        const h = heat(t - b.start - c.d * b.step);
        if (h > 0.05) out.push([c.at[0] + 0.5, c.at[1] + 0.5, 1.3, 0.5 * h]);
      }
    return out;
  }

  /** The canvas emptied. */
  clear(): void {
    const g = this.canvas.getContext("2d");
    if (!g) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  /** The soft tongue: white-yellow at its heart, orange, then nothing. */
  private tongue(): HTMLCanvasElement {
    if (this.sprite) return this.sprite;
    const c = this.make(SPRITE, SPRITE);
    const g = c.getContext("2d")!;
    const m = SPRITE / 2;
    const gr = g.createRadialGradient(m, m, 0, m, m, m);
    for (const [at, r, gg, b, a] of FLAME_STOPS) gr.addColorStop(at, `rgba(${r},${gg},${b},${a})`);
    g.fillStyle = gr;
    g.fillRect(0, 0, SPRITE, SPRITE);
    this.sprite = c;
    return c;
  }

  /**
   * One frame at `now` (ms): every burning cell's tongues, clipped to its effect's cells, rastered over the burning
   * cells' box at RX x RY samples a cell; then on the canvas, clipped to the burning cells, that raster scaled at
   * GLOW_ALPHA and blurred by GLOW_BLUR of a cell (the soft glow; unblurred where `filter` isn't supported), and its
   * mosaic of characters added. Whether one still burns. A step is drawn at most every FIRE_STEP_MS, unless another
   * effect has caught since: in between the canvas keeps the last one (the raster and its characters cost a dozen
   * milliseconds a step on a dragon's breath, too much for every display frame). On the GPU path a frame is drawn
   * every time, from the same plan and the same clock: losing the context mid-burn goes on on the canvas.
   */
  draw(now: number): boolean {
    this.burning = this.burning.filter((b) => now < b.start + lasts(b.effect));
    if (!this.burning.length && !this.standing) {
      this.clear();
      this.mosaic = null;
      this.step = null;
      this.drewFlat = false;
      if (this.flames && this.gpu?.can()) this.flames.blank();
      this.showGl(false);
      return false;
    }
    if (this.standing && !this.burning.length) {
      const last = this.standingDrawn;
      if (last?.plan === this.standing && now >= last.at && now - last.at < STANDING_STEP_MS) return true;
      this.standingDrawn = { plan: this.standing, at: now };
    } else this.standingDrawn = null;
    const lit = [...this.burning.filter((b) => now > b.start), ...(this.standing ? [this.standing] : [])];
    const flames = this.onGpu();
    if (flames) {
      if (this.drewFlat) {
        this.clear();
        this.drewFlat = false;
      }
      this.mosaic = null;
      this.step = null;
      this.showGl(true);
      if (lit.length !== this.loaded.length || lit.some((b, i) => b !== this.loaded[i])) {
        this.loaded = lit;
        if (lit.length) flames.load(lit);
      }
      if (lit.length) flames.draw(now, this.place);
      else flames.blank();
      return true;
    }
    this.showGl(false);
    if (this.step && now >= this.step.at && now - this.step.at < FIRE_STEP_MS && lit.length === this.step.lit) return true;
    this.step = { at: now, lit: lit.length };
    this.clear();
    this.drewFlat = true;
    this.mosaic = null;
    const g = this.canvas.getContext("2d");
    if (!g) return true;
    const cells = lit.flatMap((b) => b.effect.cells);
    if (!cells.length) return true;
    const box = [Math.min(...cells.map((c) => c[0])), Math.min(...cells.map((c) => c[1])), Math.max(...cells.map((c) => c[0])), Math.max(...cells.map((c) => c[1]))];
    const [W, H] = [(box[2] - box[0] + 1) * RX, (box[3] - box[1] + 1) * RY];
    if (!this.raster || this.raster.width !== W || this.raster.height !== H) this.raster = this.make(W, H);
    const r = this.raster.getContext("2d", { willReadFrequently: true }) as G;
    r.setTransform(1, 0, 0, 1, 0, 0);
    r.clearRect(0, 0, W, H);
    for (const b of lit) this.tongues(r, b, now - b.start, [RX, RY, -box[0] * RX, -box[1] * RY]);
    r.setTransform(1, 0, 0, 1, 0, 0);
    r.globalAlpha = 1;
    r.globalCompositeOperation = "source-over";
    const marks = mosaicOfImage(r.getImageData(0, 0, W, H));
    this.mosaic = { c0: box[0], r0: box[1], marks };
    const { w, h, ox, oy } = this.place;
    g.save();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.beginPath();
    for (const [col, row] of cells) {
      const [x0, y0, x1, y1] = this.rect(col, row);
      g.rect(x0, y0, x1 - x0, y1 - y0);
    }
    g.clip(); // only the area's cells, the glow's blur included
    g.globalAlpha = GLOW_ALPHA;
    const blur = "filter" in g;
    if (blur) g.filter = `blur(${GLOW_BLUR * w}px)`;
    g.drawImage(this.raster, ox + box[0] * w, oy + box[1] * h, (box[2] - box[0] + 1) * w, (box[3] - box[1] + 1) * h);
    if (blur) g.filter = "none";
    g.globalAlpha = 1;
    g.globalCompositeOperation = "lighter";
    drawInked(g, marks, box[0], box[1], this.rect, 1);
    g.restore();
    return true;
  }

  /** `b`'s tongues `t` ms in on `g`, a cell `w` x `h` with the first cell's corner at `ox`, `oy`, clipped to its
   * cells. */
  private tongues(g: G, b: Burning, t: number, [w, h, ox, oy]: [number, number, number, number]): void {
    const sprite = this.tongue();
    g.save();
    g.setTransform(w, 0, 0, h, ox, oy);
    g.beginPath();
    for (const [col, row] of b.effect.cells) g.rect(col, row, 1, 1);
    g.clip(); // only the area's cells: not behind the wall it stopped at, not behind the dragon
    g.globalCompositeOperation = "lighter";
    for (const c of b.cells) {
      const local = t - c.d * b.step;
      const k = b.standing ? standingHeat(local) : heat(local);
      if (k <= 0) continue;
      const cx = c.at[0] + 0.5;
      const cy = c.at[1] + 0.5;
      g.setTransform(w, 0, 0, h, ox, oy); // the cell's own glow under its tongues: the area reads as one sheet
      g.globalAlpha = 0.55 * k;
      g.drawImage(sprite, cx - 0.85, cy - 0.85, 1.7, 1.7);
      for (const tg of c.tongues) {
        const flicker = Math.sin(local / 45 + tg.phase);
        const an = c.angle + tg.turn + flicker * 0.12;
        const len = tg.len * (0.45 + 0.55 * k) * (1 + flicker * 0.08);
        const wide = tg.wide * (0.6 + 0.4 * k);
        // the tongue's base at the cell (back a little toward the origin), its body along the direction
        const bx = cx + tg.dx - Math.cos(an) * 0.35;
        const by = cy + tg.dy - Math.sin(an) * 0.35;
        const mx = bx + (Math.cos(an) * len) / 2;
        const my = by + (Math.sin(an) * len) / 2;
        g.setTransform(w, 0, 0, h, ox, oy);
        g.translate(mx, my);
        g.rotate(an);
        g.scale(len, wide);
        g.globalAlpha = Math.min(1, tg.alpha * k);
        g.drawImage(sprite, -0.5, -0.5, 1, 1);
      }
    }
    g.restore();
  }
}
