// The map's light (web-dynamic-lighting): a node's `light` (the server's layers.light_field(): the map's bounds, walls,
// cover, lights, darkness, the rules' lit cells and the light model's numbers) drawn as two canvases over the map, the
// fire effects and the fog, under the guides: a darkness (`multiply`) and a glow (`screen`). Neither takes mouse
// events.
//
// A WebGL2 pass (its own context, made late through Gpu, given back when the map goes) works out the light at SAMPLES
// x SAMPLES samples a cell: every light's falloff (the engine's model, `light.model`) times its visibility, traced
// through the grid exactly as the engine's light.between() does (the two end cells skipped; exactly through a corner, the clearer of its two sides):
// walls stop it, cover lets `cover_pass` through, a living fighter's cell FIGHTER_PASS. A second pass upsamples the
// samples smoothly per device pixel, keeps a wall's own cell dark and writes the two outputs, each copied onto its 2D
// canvas with drawImage in the same task. Lights flicker by kind, stepped STEP_HZ times a second; a fire effect's cells
// light the map as its front reaches them (transient lights, never dropped). On a dark map the eye adapts: the pass
// also writes a meter (log2 of the light, whether the sample is open), read back at most every METER_MS (a readPixels
// costs about 3 ms of CPU), and the exposure moves toward the level that shows the mean at KEY (closing
// down fast, opening up slowly). A map that isn't dark
// is never darkened: its ambient is 1, so its lights only glow.
//
// Renders happen only when their key changes (the place, the fighters' cells, the data, the flicker's step while a
// light flickers, a transient, the exposure while it moves); the clock stops when nothing moves and a set() or a
// poke() starts it again. Without WebGL2 (or with `?gpu=0`) a dark map's cells outside `lit` are shaded at the
// ambient level, and nothing else is drawn. The test hooks are on the darkness canvas's dataset: `mode` (gl, flat or
// off), `renders`, `exposure`, `place` (w,h,ox,oy of a cell, in device pixels).
//
// The look (lighting-config) comes from the data: the node's `light.look` (the setting's lighting.json: the eye, the
// ambient, the glow, the tint) and each fire effect's `light` (its action's brightness, colour and radius). The
// constants below are the shipped values, used only for a node or an effect without them (an older server).
import { FLARE_MS, distance, stepOf, type FireEffect } from "./fire";
import { Gpu, QUAD_VS, bind, glsl, type Program } from "./gpu";
import type { CellRect, Place } from "./ground";
import { measure } from "./perf";

export type LightKind = "fire" | "lava" | "water" | "neon_sign" | "strobe" | "blink" | "steady";
/** A light: its cell (the node's), its radius N, its colour, how it flickers. */
export type LightEntry = [number, number, number, string, LightKind];

/** The engine's light model (fights.engine.light.MODEL). */
export interface LightModel {
  reach: number;
  core: number;
  cover_pass: Record<string, number>;
  lit_level: number;
}

/** The eye (a lighting's `eye`): the mean it shows at `key`, its limits, its time constants opening and closing. */
export interface Eye {
  key: number;
  min: number;
  max: number;
  open_s: number;
  close_s: number;
}

/** The light's look (the setting's lighting, layers.light_field()'s `look`). */
export interface LightLook {
  eye: Eye;
  ambient: number;
  glow: number;
  tint: number;
}

/** How a fire effect's flames light the map (its action's `light` over the setting's `effects`). */
export interface EffectLight {
  brightness: number;
  color: string;
  radius: number;
}

/** A map node's `light`. */
export interface LightData {
  bounds: [number, number, number, number];
  opaque: [number, number][];
  cover: [number, number, number, number][]; // x, y, cover, its object's number (0: none): no self-shadowing
  lights: LightEntry[];
  dark: boolean;
  lit: [number, number][] | null;
  model: LightModel;
  look?: Partial<Omit<LightLook, "eye">> & { eye?: Partial<Eye> };
}

export const SAMPLES = 4; // light samples a cell, each way (upsampled smoothly)
export const AMBIENT_DARK = 0.12; // a dark map's darkness where no light reaches
export const FIGHTER_PASS = 0.5; // how much light a living fighter's cell lets through
export const GAIN = 1.6; // the tone curve: lt = 1 - exp(-level x GAIN x exposure)
export const GLOW = 0.35; // the glow: hue x lt x this
export const TINT = 0.5; // how much the light's hue tints the darkness
export const VIS_CUTOFF = 0.01; // a traced light dimmer than this is none (the engine's VIS_CUTOFF)
export const SOFT = 0.4; // a light is a disc this many cells across its radius, not a point: soft shadow edges
/** The points of a light's disc a sample is traced to (its centre and two rings), in units of SOFT. */
export const SOFT_TAPS: [number, number][] = [
  [0, 0],
  ...[0, 1, 2, 3].map((k): [number, number] => [0.5 * Math.cos((k * Math.PI) / 2 + Math.PI / 4), 0.5 * Math.sin((k * Math.PI) / 2 + Math.PI / 4)]),
  ...[0, 1, 2, 3].map((k): [number, number] => [Math.cos((k * Math.PI) / 2), Math.sin((k * Math.PI) / 2)]),
];
export const STEP_MS = 50; // the flicker's step (20 a second)
export const MAX_LIGHTS = 256; // lights a pass takes (a 2 x MAX_LIGHTS RGBA32F texture), the transients first
export const KEY = 0.6; // the eye: the mean light it adapts to show (after the tone curve)
export const MIN_EXPOSURE = 0.05;
export const MAX_EXPOSURE = 16;
export const ADAPT_S = 0.8; // the eye's time constant opening up (the scene darker than it shows it)
export const CLOSE_S = 0.15; // ... and closing down (a flash, a fire): the eye shuts fast and opens slowly
export const METER_MS = 200; // the meter is read back at most this often
export const SETTLED = 0.01; // the exposure within this share of its target: it has stopped moving
export const FLAME = { r: 2.5, color: "#ff8a30", rise: 60, cells: 40 }; // a fire effect's cells as transient lights
export const FLAME_LIFE = FLARE_MS * 1.5;
/** The shipped look: what a node without `look` is drawn with (the server's settings.DEFAULT_LIGHTING). */
export const DEFAULT_LOOK: LightLook = {
  eye: { key: KEY, min: MIN_EXPOSURE, max: MAX_EXPOSURE, open_s: ADAPT_S, close_s: CLOSE_S },
  ambient: AMBIENT_DARK,
  glow: GLOW,
  tint: TINT,
};
/** The shipped flames' light: what an effect without `light` is drawn with. */
export const DEFAULT_EFFECT_LIGHT: EffectLight = { brightness: 1, color: FLAME.color, radius: FLAME.r };
const LOG_MIN = -20; // the meter's log2 range: from 2^-20 ...
const LOG_SPAN = 28; // ... to 2^8
const MAX_DT_S = 0.5; // the eye moves at most this far in one frame (a tab coming back)

// ------------------------------------------------------------------ the pure parts (vitest)

function hash(n: number): number {
  let t = (n + 0x6d2b79f5) | 0;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

/** Smooth value noise in [-1, 1] at `t`, on a stream `seed`. */
export function noise(seed: number, t: number): number {
  const i = Math.floor(t);
  const f = t - i;
  const u = f * f * (3 - 2 * f);
  const a = hash(seed * 7919 + i);
  const b = hash(seed * 7919 + i + 1);
  return (a + (b - a) * u) * 2 - 1;
}

/** A blinking lamp (ceiling-lights): time cut in slots, one slot of every `every` (a random one) starting a failure
 * at a random moment of it, dark (`dark`) for `min_s` to `min_s + span_s`, most failures ending in one to three short
 * flashes (`flash_s` on, `gap_s` dark) before the lamp holds; on, it hums by `hum`. One failure per `every` slots,
 * rather than odds of one in `every` for each, keeps every lamp's dark share near its mean: no lamp goes a minute
 * without blinking, nor blinks half the time. */
export const BLINK = {
  slot_s: 0.5,
  every: 6,
  min_s: 0.1,
  span_s: 1.1,
  dark: 0.03,
  hum: 0.02,
  stutter: 0.65, // the share of failures that stutter back
  flash_s: 0.07,
  gap_s: 0.08,
};
const BLINK_BACK = Math.ceil((BLINK.min_s + BLINK.span_s) / BLINK.slot_s); // the slots a failure can reach across

/** A draw in [0, 1) for slot `slot` of the lamp `seed`, the `k`th of that slot. */
const blinkDraw = (seed: number, slot: number, k: number) => hash(seed * 104729 + slot * 8 + k + 0x5bd1e995);

/** Whether slot `s` of the lamp `seed` starts a failure: the one slot its run of BLINK.every drew. */
const failing = (seed: number, s: number) => {
  const run = Math.floor(s / BLINK.every);
  return s === run * BLINK.every + Math.floor(blinkDraw(seed, run * BLINK.every, 5) * BLINK.every);
};

/** Whether the blinking lamp `seed` is dark at `t` seconds: inside a failure, and not in one of its flashes. */
export function blinkDark(seed: number, t: number): boolean {
  const now = Math.floor(t / BLINK.slot_s);
  for (let s = now - BLINK_BACK; s <= now; s++) {
    if (!failing(seed, s)) continue;
    const len = BLINK.min_s + blinkDraw(seed, s, 2) * BLINK.span_s;
    const u = t - (s + blinkDraw(seed, s, 1)) * BLINK.slot_s;
    if (u < 0 || u >= len) continue;
    const unit = BLINK.flash_s + BLINK.gap_s;
    const wanted = blinkDraw(seed, s, 3) < BLINK.stutter ? 1 + Math.floor(blinkDraw(seed, s, 4) * 3) : 0;
    const flashes = Math.min(wanted, Math.floor((len - BLINK.min_s / 2) / unit)); // a short failure: fewer
    const tail = len - flashes * unit;
    if (u >= tail && (u - tail) % unit < BLINK.flash_s) continue; // a flash: on, unless another failure is dark
    return true;
  }
  return false;
}

/** A light's intensity and radius change at `t` seconds: fire, lava and water vary their brightness on a smooth
 * noise (fire and lava their reach too), neon buzzes off now and then, a strobe pulses three times a second, a
 * blinking lamp fails at random (blinkDark()), dark for a spell, often stuttering back. */
export function flicker(kind: LightKind, seed: number, t: number): [number, number] {
  let i = 1;
  let dr = 0;
  if (kind === "fire") {
    i = 1 + 0.16 * noise(seed, t * 7) + 0.08 * noise(seed + 1, t * 19);
    dr = 0.35 * noise(seed + 2, t * 5);
  } else if (kind === "lava") {
    i = 1 + 0.12 * noise(seed, t * 0.9);
    dr = 0.25 * noise(seed + 2, t * 0.6);
  } else if (kind === "water") {
    i = 1 + 0.07 * noise(seed, t * 0.5);
  } else if (kind === "neon_sign") {
    const buzz = noise(seed, t * 2.3);
    i = buzz > 0.82 ? 1 - 0.6 * (0.5 + 0.5 * noise(seed + 5, t * 40)) : 1 + 0.03 * noise(seed + 1, t * 30);
  } else if (kind === "strobe") {
    i = 1 + (Math.sin(t * Math.PI * 2 * 3) > 0.6 ? 0.5 : -0.4);
  } else if (kind === "blink") {
    i = blinkDark(seed, t) ? BLINK.dark : 1 + BLINK.hum * noise(seed + 3, t * 3);
  }
  return [Math.max(0, i), dr];
}

/** A light flickers (its kind isn't steady). */
export const flickers = (kind: LightKind) => kind !== "steady";

/** A transient light: a fire effect's cell, lit when the fire front reaches it. */
export interface Transient {
  x: number;
  y: number;
  r: number;
  color: [number, number, number];
  start: number; // ms
  rise: number;
  life: number;
  peak: number;
}

/** A node's look with every key filled: what it sends over DEFAULT_LOOK. */
export function lookOf(data: Pick<LightData, "look"> | null | undefined): LightLook {
  const look = data?.look;
  if (!look) return DEFAULT_LOOK;
  return { ...DEFAULT_LOOK, ...look, eye: { ...DEFAULT_LOOK.eye, ...look.eye } };
}

/** `#rrggbb` as three numbers in [0, 1]. */
export function rgb(hex: string): [number, number, number] {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((k) => (parseInt(h.slice(k, k + 2), 16) || 0) / 255) as [number, number, number];
}

/** A fire effect's cells (at most FLAME.cells, evenly picked) as transient lights, each flaring when fire.ts lights
 * it: `t0 + at` plus its distance from the origin times the front's step. Their radius, colour and brightness are
 * `light`'s (default: the effect's own `light`; each missing key the shipped one): each peaks at
 * min(1.2, 3/sqrt(n)) x brightness, and its curve is stretched sqrt(brightness) times (its `r` is radius x
 * sqrt(brightness), so it reaches LIGHT_REACH x that and its core is LIGHT_CORE x that, at least 0.5), as an
 * inverse-square light that much brighter would carry. Brightness 1 is the shipped look exactly. */
export function transientsOf(e: FireEffect, t0: number, light: Partial<EffectLight> | undefined = e.light): Transient[] {
  if (e.kind !== "fire" || !e.cells.length) return [];
  const L = { ...DEFAULT_EFFECT_LIGHT, ...light };
  const step = stepOf(e);
  const every = Math.ceil(e.cells.length / FLAME.cells);
  const cells = e.cells.length > FLAME.cells ? e.cells.filter((_, i) => i % every === 0) : e.cells;
  const peak = Math.min(1.2, 3 / Math.sqrt(cells.length)) * L.brightness;
  const color = rgb(L.color);
  return cells.map((c) => ({
    x: c[0] + 0.5,
    y: c[1] + 0.5,
    r: L.radius * Math.sqrt(L.brightness),
    color,
    start: t0 + (e.at ?? 0) + distance(e.origin, c) * step,
    rise: FLAME.rise,
    life: FLAME_LIFE,
    peak,
  }));
}

/** A transient's intensity at `now`: a linear rise to its peak, then a quadratic fall to 0 at its life's end. */
export function envelope(tr: Transient, now: number): number {
  const t = now - tr.start;
  if (t < 0 || t > tr.life) return 0;
  if (t < tr.rise) return tr.peak * (t / tr.rise);
  const k = (t - tr.rise) / (tr.life - tr.rise);
  return tr.peak * (1 - k) * (1 - k);
}

/** The exposure that shows a mean light level `mean` at the eye's `key` after the tone curve, within its `min` and
 * `max`. */
export function exposureTarget(mean: number, eye: Eye = DEFAULT_LOOK.eye): number {
  return Math.min(eye.max, Math.max(eye.min, -Math.log(1 - eye.key) / (GAIN * Math.max(mean, 1e-4))));
}

/** The exposure `dt` seconds on, moving from `exposure` toward `target`: with the eye's time constant `open_s`
 * opening up, `close_s` closing down. */
export function adapt(exposure: number, target: number, dt: number, eye: Eye = DEFAULT_LOOK.eye): number {
  const tau = target < exposure ? eye.close_s : eye.open_s;
  return exposure + (target - exposure) * (1 - Math.exp(-Math.min(dt, MAX_DT_S) / tau));
}

/** A light level as the meter stores it (a byte; 0: none). */
export function meterByte(level: number): number {
  if (level <= 0) return 0;
  return Math.round(255 * Math.min(1, Math.max(1 / 255, (Math.log2(level) - LOG_MIN) / LOG_SPAN)));
}

/** The light level a meter byte stands for (0: none). */
export function meterLevel(byte: number): number {
  return byte ? Math.pow(2, (byte / 255) * LOG_SPAN + LOG_MIN) : 0;
}

/** The mean light over a meter's open samples (RGBA bytes: r the level, g 255 when open; 0 with none open). */
export function meterMean(buf: Uint8Array): number {
  let sum = 0;
  let open = 0;
  for (let i = 0; i < buf.length; i += 4) {
    if (!buf[i + 1]) continue;
    open++;
    sum += meterLevel(buf[i]);
  }
  return open ? sum / open : 0;
}

// ------------------------------------------------------------------ the GL passes

const COMMON = `
precision highp float;
precision highp int;
uniform sampler2D uGrid; // r opaque, g a living fighter, b how much the cell's cover blocks, a its cover object
uniform highp sampler2D uLights; // 2 x ${MAX_LIGHTS}: (x, y, radius, intensity), (r, g, b, -)
uniform sampler2D uLightTex;
uniform ivec2 uGridSize, uGridOrigin, uCells;
uniform vec4 uPlace, uMap;
uniform float uCanvasH, uAmbient, uExposure, uReach, uCore, uGlow, uTint;
uniform int uN;

vec4 cellAt(ivec2 c) {
  ivec2 t = c - uGridOrigin;
  if (t.x < 0 || t.y < 0 || t.x >= uGridSize.x || t.y >= uGridSize.y) return vec4(1.0, 0.0, 0.0, 0.0);
  return texelFetch(uGrid, t, 0);
}

// how much of a light the cell lets through: 0 a wall, a living fighter's and a cover cell part of it; a cover cell
// of object \`own\` (the traced point's own, 0: none) all of it: an object (a row of freezers) doesn't shade itself
float passAt(ivec2 c, float own) {
  vec4 g = cellAt(c);
  if (g.r > 0.5) return 0.0;
  float cover = own > 0.0 && abs(g.a - own) < 0.5 / 255.0 ? 0.0 : g.b;
  return (1.0 - g.g * ${glsl(1 - FIGHTER_PASS)}) * (1.0 - cover);
}

// the light reaching p from l through the grid (light.between()'s traversal: exactly through a corner, the clearer
// of its two sides counts, then the diagonal cell): 0 past a wall
float trace(vec2 p, vec2 l) {
  ivec2 c = ivec2(floor(p));
  ivec2 end = ivec2(floor(l));
  vec2 d = l - p;
  ivec2 st = ivec2(sign(d));
  vec2 inv = 1.0 / max(abs(d), vec2(1e-6));
  vec2 tMax = vec2(st.x > 0 ? (float(c.x) + 1.0 - p.x) : (p.x - float(c.x)), st.y > 0 ? (float(c.y) + 1.0 - p.y) : (p.y - float(c.y))) * inv;
  if (st.x == 0) tMax.x = 1e9;
  if (st.y == 0) tMax.y = 1e9;
  float own = cellAt(c).a;
  float vis = 1.0;
  for (int i = 0; i < 400; i++) {
    if (c == end) break;
    if (st.x != 0 && st.y != 0 && abs(tMax.x - tMax.y) < 1e-5) {
      ivec2 a = c + ivec2(st.x, 0);
      ivec2 b = c + ivec2(0, st.y);
      if (a != end && b != end) vis *= max(passAt(a, own), passAt(b, own));
      c += st;
      tMax += inv;
    } else if (tMax.x < tMax.y) { c.x += st.x; tMax.x += inv.x; } else { c.y += st.y; tMax.y += inv.y; }
    if (c == end) break;
    vis *= passAt(c, own);
    if (vis < ${glsl(VIS_CUTOFF)}) return 0.0;
  }
  return vis;
}

// the light reaching p from a light at l as a disc of radius SOFT (its centre and two rings of points), so a
// shadow's edge is a penumbra a few samples wide, not a hard step at the samples' spacing (jagged along a diagonal)
const vec2 TAPS[${SOFT_TAPS.length}] = vec2[](${SOFT_TAPS.map(([x, y]) => `vec2(${glsl(x * SOFT)}, ${glsl(y * SOFT)})`).join(", ")});
float softTrace(vec2 p, vec2 l) {
  float v = 0.0;
  for (int k = 0; k < ${SOFT_TAPS.length}; k++) v += trace(p, l + TAPS[k]);
  return v / ${glsl(SOFT_TAPS.length)};
}

// the light at p: its hue and its level (before the tone curve)
vec4 lightAt(vec2 p) {
  float lum = 0.0;
  vec3 col = vec3(0.0);
  for (int i = 0; i < ${MAX_LIGHTS}; i++) {
    if (i >= uN) break;
    vec4 L = texelFetch(uLights, ivec2(0, i), 0);
    vec3 C = texelFetch(uLights, ivec2(1, i), 0).rgb;
    float d = length(p - L.xy);
    float R = L.z * uReach;
    if (d >= R) continue;
    float q = d / R;
    float c = max(L.z * uCore, 0.5);
    float a = (1.0 - q * q) * (1.0 - q * q) / (1.0 + (d / c) * (d / c));
    if (a * L.w < 1e-4) continue;
    float w = a * L.w * softTrace(p, L.xy);
    lum += w;
    col += w * C;
  }
  vec3 hue = lum > 0.0 ? col / lum : vec3(1.0);
  hue /= max(max(hue.r, hue.g), max(hue.b, 1e-4));
  return vec4(hue, lum);
}
`;

// pass 1: the light at each sample (tone-mapped) and the eye's meter (log2 of the light, whether the cell is open)
const FS_LIGHT = `#version 300 es
${COMMON}
layout(location = 0) out vec4 color;
layout(location = 1) out vec4 meter;
void main() {
  vec2 p = gl_FragCoord.xy / ${glsl(SAMPLES)};
  vec4 L = lightAt(p);
  color = vec4(L.rgb, 1.0 - exp(-L.a * ${glsl(GAIN)} * uExposure));
  bool open = cellAt(ivec2(floor(p))).r < 0.5;
  float m = L.a;
  meter = vec4(m > 0.0 ? clamp((log2(m) - ${glsl(LOG_MIN)}) / ${glsl(LOG_SPAN)}, 1.0 / 255.0, 1.0) : 0.0, open ? 1.0 : 0.0, 0.0, 1.0);
}`;

// pass 2: per device pixel, the samples upsampled smoothly, onto one of the two outputs
const FS_COMPOSE = `#version 300 es
${COMMON}
uniform int uOutput;
out vec4 color;
void main() {
  vec2 px = vec2(gl_FragCoord.x, uCanvasH - gl_FragCoord.y);
  vec2 p = (px - uPlace.zw) / uPlace.xy;
  ivec2 cell = ivec2(floor(p));
  bool inside = cell.x >= 0 && cell.y >= 0 && cell.x < uCells.x && cell.y < uCells.y
    && float(cell.x) >= uMap.x && float(cell.y) >= uMap.y && float(cell.x) < uMap.z && float(cell.y) < uMap.w;
  if (!inside) { color = uOutput == 0 ? vec4(1.0) : vec4(0.0, 0.0, 0.0, 1.0); return; }
  vec4 L = texture(uLightTex, p / vec2(uCells));
  vec3 hue = L.rgb;
  float lt = cellAt(cell).r > 0.5 ? 0.0 : L.a; // a wall's own cell is never lit
  vec3 mul = vec3(uAmbient) + (1.0 - uAmbient) * lt * mix(vec3(1.0), hue, uTint);
  vec3 glow = hue * lt * uGlow;
  color = uOutput == 0 ? vec4(min(mul, vec3(1.0)), 1.0) : vec4(glow, 1.0);
}`;

const UNIFORMS = ["uGrid", "uLights", "uLightTex", "uGridSize", "uGridOrigin", "uCells", "uPlace", "uMap", "uCanvasH", "uAmbient", "uExposure", "uReach", "uCore", "uGlow", "uTint", "uN", "uOutput"];

/** What one render draws. */
export interface DrawArgs {
  w: number;
  h: number;
  grid: Uint8Array;
  bounds: [number, number, number, number];
  cols: number;
  rows: number;
  place: Place;
  lights: Float32Array;
  n: number;
  ambient: number;
  glow: number;
  tint: number;
  exposure: number;
  model: LightModel;
  meter: boolean;
}

/** The two passes on a Gpu's context: their programs, textures and framebuffer. */
class LightPass {
  private light: Program;
  private compose: Program;
  private gridTex: WebGLTexture | null;
  private lightsTex: WebGLTexture | null;
  private sampleTex: WebGLTexture | null;
  private meterTex: WebGLTexture | null;
  private fbo: WebGLFramebuffer | null;
  private vao: WebGLVertexArrayObject | null;
  private fboSize: [number, number] = [0, 0];
  private meterBuf = new Uint8Array(0);
  /** The last meter read: the mean light over the open samples (NaN: none yet). */
  metered = NaN;

  constructor(private gpu: Gpu) {
    const gl = gpu.context;
    this.light = gpu.program("light", QUAD_VS, FS_LIGHT, UNIFORMS);
    this.compose = gpu.program("light-compose", QUAD_VS, FS_COMPOSE, UNIFORMS);
    const tex = (filter: number) => {
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    this.gridTex = tex(gl.NEAREST);
    this.lightsTex = tex(gl.NEAREST);
    this.sampleTex = tex(gl.LINEAR);
    this.meterTex = tex(gl.NEAREST);
    this.fbo = gl.createFramebuffer();
    this.vao = gl.createVertexArray();
  }

  private uniforms(p: Program, a: DrawArgs, canvasH: number): void {
    const gl = this.gpu.context;
    const u = p.u;
    gl.useProgram(p.program);
    gl.uniform1i(u.uGrid, 0);
    gl.uniform1i(u.uLights, 1);
    gl.uniform1i(u.uLightTex, 2);
    gl.uniform2i(u.uGridSize, a.bounds[2], a.bounds[3]);
    gl.uniform2i(u.uGridOrigin, a.bounds[0], a.bounds[1]);
    gl.uniform2i(u.uCells, a.cols, a.rows);
    gl.uniform4f(u.uPlace, a.place.w, a.place.h, a.place.ox, a.place.oy);
    const [bx, by, bw, bh] = a.bounds;
    gl.uniform4f(u.uMap, bx + 1, by + 1, bx + bw - 1, by + bh - 1); // the map's own cells: the bounds less their ring
    gl.uniform1f(u.uCanvasH, canvasH);
    gl.uniform1f(u.uAmbient, a.ambient);
    gl.uniform1f(u.uExposure, a.exposure);
    gl.uniform1f(u.uReach, a.model.reach);
    gl.uniform1f(u.uCore, a.model.core);
    gl.uniform1f(u.uGlow, a.glow);
    gl.uniform1f(u.uTint, a.tint);
    gl.uniform1i(u.uN, a.n);
  }

  /** The two outputs drawn onto `mul` and `scr` (2D canvases of the map's size), each copied in this task. */
  draw(a: DrawArgs, mul: CanvasRenderingContext2D, scr: CanvasRenderingContext2D): void {
    const gl = this.gpu.context;
    const canvas = this.gpu.canvas;
    if (canvas.width !== a.w || canvas.height !== a.h) [canvas.width, canvas.height] = [a.w, a.h];
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    bind(gl, 0, this.gridTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, a.bounds[2], a.bounds[3], 0, gl.RGBA, gl.UNSIGNED_BYTE, a.grid);
    bind(gl, 1, this.lightsTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 2, MAX_LIGHTS, 0, gl.RGBA, gl.FLOAT, a.lights);
    bind(gl, 2, null);
    gl.bindVertexArray(this.vao);
    // pass 1 into the samples
    const fw = a.cols * SAMPLES;
    const fh = a.rows * SAMPLES;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
    if (this.fboSize[0] !== fw || this.fboSize[1] !== fh) {
      for (const t of [this.sampleTex, this.meterTex]) {
        gl.bindTexture(gl.TEXTURE_2D, t);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, fw, fh, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      }
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.sampleTex, 0);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, this.meterTex, 0);
      this.fboSize = [fw, fh];
      this.meterBuf = new Uint8Array(fw * fh * 4);
    }
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.viewport(0, 0, fw, fh);
    gl.disable(gl.BLEND);
    this.uniforms(this.light, a, fh);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (a.meter) {
      gl.readBuffer(gl.COLOR_ATTACHMENT1);
      gl.readPixels(0, 0, fw, fh, gl.RGBA, gl.UNSIGNED_BYTE, this.meterBuf);
      this.metered = meterMean(this.meterBuf);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    bind(gl, 2, this.sampleTex);
    // pass 2 onto the canvas, once per output
    gl.viewport(0, 0, a.w, a.h);
    this.uniforms(this.compose, a, a.h);
    for (const [out, target] of [
      [0, mul],
      [1, scr],
    ] as const) {
      gl.uniform1i(this.compose.u.uOutput, out);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      target.globalCompositeOperation = "copy";
      target.drawImage(canvas, 0, 0); // the same task: no preserveDrawingBuffer needed
      target.globalCompositeOperation = "source-over";
    }
    gl.bindVertexArray(null);
  }
}

// ------------------------------------------------------------------ the layer

/** Where the light is drawn: the node's cells, their place and boxes, the canvas's size, the fighters' cells. */
export interface LightView {
  cols: number;
  rows: number;
  place: Place;
  rect: CellRect;
  size: [number, number];
  /** The living fighters' cells (a cell flagged SOLID), read at each render. */
  fighters: () => [number, number][];
  /** The cells the light leaves alone (a callout's, flagged TOP: readable in the dark), read at each render. */
  unshaded?: () => [number, number][];
}

/** A map's light: its two canvases, its clock, its eye. */
export class LightLayer {
  /** Renders so far (the tests'). */
  renders = 0;
  /** The eye's exposure now. */
  exposure = 1;
  private data: LightData | null = null;
  private version = 0;
  private view: LightView | null = null;
  private transients: Transient[] = [];
  private gpu: Gpu;
  private shared: boolean; // its owner's, given back by them
  private pass: LightPass | null = null;
  private generation = -1;
  private lastKey = "";
  private lastAt = 0;
  private lastMeter = -Infinity;
  private running = false;
  private litSet: Set<string> | null = null;
  /** The clock the fire effects' light runs on, from the wall clock's ms (the motion's player's, Player.clock()). */
  effectClock: (now: number) => number = (now) => now;

  constructor(
    private mul: HTMLCanvasElement,
    private scr: HTMLCanvasElement,
    private schedule: (fn: (now: number) => void) => void = (fn) => requestAnimationFrame(fn),
    private hidden: () => boolean = () => typeof document !== "undefined" && document.visibilityState === "hidden",
    gl: HTMLCanvasElement | Gpu | null = null, // a Gpu: one shared by the layers of several maps (map-3d-levels)
  ) {
    this.shared = gl instanceof Gpu;
    this.gpu = gl instanceof Gpu ? gl : new Gpu(gl ?? document.createElement("canvas"));
  }

  /** Show `data` (null: none, the canvases emptied) over `view`; drawn now, the clock running while it moves. */
  set(data: LightData | null, view: LightView | null): void {
    if (data !== this.data) {
      this.data = data;
      this.version++;
      this.litSet = null;
      if (data && !data.dark) this.exposure = 1;
    }
    this.view = view;
    this.poke();
  }

  /** A fire effect burning from `t0 + at` (ms on `effectClock`): its cells light the map as the front reaches them. */
  addEffects(effects: FireEffect[], t0: number): void {
    for (const e of effects) this.transients.push(...transientsOf(e, t0));
    this.poke();
  }

  /** Something it depends on may have changed (the fighters' cells): drawn now if so, the clock started. */
  poke(): void {
    if (this.frame(performance.now())) this.run();
  }

  /** The context given back and the canvases emptied (the map goes). */
  release(): void {
    this.data = null;
    this.running = false;
    if (!this.shared) this.gpu.release();
    this.pass = null;
    this.clear();
  }

  private clear(): void {
    for (const c of [this.mul, this.scr]) {
      c.getContext("2d")?.clearRect(0, 0, c.width, c.height);
      c.style.display = "none"; // no blending layer over a map without light
    }
    this.lastKey = "";
    this.mul.dataset.mode = "off";
  }

  private run(): void {
    if (this.running) return;
    this.running = true;
    const tick = (now: number) => {
      if (!this.running) return;
      if (!measure("light", () => this.frame(now))) {
        this.running = false;
        return;
      }
      this.schedule(tick);
    };
    this.schedule(tick);
  }

  /** The light pass, when the GPU path can draw now (the first time: the context, made late). */
  private onGpu(): LightPass | null {
    const { gpu } = this;
    if (!gpu.can()) return null;
    if (!this.pass || this.generation !== gpu.generation) {
      this.pass = gpu.attempt(() => new LightPass(gpu));
      this.generation = gpu.generation;
    }
    return this.pass;
  }

  /** One frame at `now`: drawn if its key changed. Whether the clock should go on (something moves). */
  private frame(now: number): boolean {
    const { data, view } = this;
    if (!data || !view || !view.size[0] || !view.size[1] || !view.cols || !view.rows) {
      if (this.lastKey) this.clear();
      return false;
    }
    if (this.hidden()) return true; // drawn again when the tab shows (the clock keeps asking)
    const te = this.effectClock(now); // the flames' light keeps to the flames
    this.transients = this.transients.filter((t) => te - t.start < t.life);
    const pass = this.onGpu();
    if (!pass) {
      this.flat(data, view);
      return false;
    }
    const tq = Math.floor(now / STEP_MS) * STEP_MS; // the flicker's clock, stepped
    const L = new Float32Array(MAX_LIGHTS * 8);
    let count = 0;
    let moving = this.transients.length > 0;
    const push = (x: number, y: number, r: number, i: number, c: [number, number, number]) => {
      if (count >= MAX_LIGHTS || i <= 0.001 || r <= 0) return;
      const far = r * data.model.reach;
      if (x + far < 0 || y + far < 0 || x - far > view.cols || y - far > view.rows) return;
      L.set([x, y, r, i, c[0], c[1], c[2], 0], count * 8);
      count++;
    };
    for (const tr of this.transients) push(tr.x, tr.y, tr.r, envelope(tr, te), tr.color);
    for (const [x, y, r, colour, kind] of data.lights) {
      const [i, dr] = flicker(kind, x * 131 + y * 17, tq / 1000);
      if (flickers(kind)) moving = true;
      push(x + 0.5, y + 0.5, r + dr, i, rgb(colour));
    }
    const fighters = view.fighters();
    const unshaded = view.unshaded?.() ?? [];
    const grid = this.grid(data, fighters);
    const look = lookOf(data);
    // the eye: toward the exposure that shows the last meter's mean at its key (a map that isn't dark: 1)
    const dt = (now - (this.lastAt || now)) / 1000;
    this.lastAt = now;
    let target = 1;
    if (data.dark) {
      target = Number.isNaN(pass.metered) ? this.exposure : exposureTarget(pass.metered, look.eye);
      this.exposure = adapt(this.exposure, target, dt, look.eye);
      if (Math.abs(this.exposure - target) > SETTLED * target || Number.isNaN(pass.metered)) moving = true;
    } else this.exposure = 1;
    const p = view.place;
    const key = [p.w, p.h, p.ox, p.oy, ...view.size, view.cols, view.rows, this.version, fighters.join(";"), unshaded.join(";"), moving ? tq : "", this.exposure.toFixed(3)].join("|");
    if (key === this.lastKey && !this.transients.length) return moving;
    this.lastKey = key;
    const meter = data.dark && now - this.lastMeter >= METER_MS;
    pass.draw(
      { w: view.size[0], h: view.size[1], grid, bounds: data.bounds, cols: view.cols, rows: view.rows, place: p, lights: L, n: count, ambient: data.dark ? look.ambient : 1, glow: look.glow, tint: look.tint, exposure: this.exposure, model: data.model, meter },
      this.mul.getContext("2d")!,
      this.scr.getContext("2d")!,
    );
    if (meter) this.lastMeter = now;
    this.uncover(view, unshaded);
    this.renders++;
    this.hooks(view, "gl");
    return moving;
  }

  /**
   * The grid texture over the map's bounds: r opaque, g a living fighter, b how much the cell's cover blocks, a its
   * cover object's number (1..255, wrapping: two objects sharing one are far apart on any real map).
   */
  private grid(data: LightData, fighters: [number, number][]): Uint8Array {
    const [gx, gy, gw, gh] = data.bounds;
    const grid = new Uint8Array(gw * gh * 4);
    const at = (x: number, y: number) => (x - gx >= 0 && y - gy >= 0 && x - gx < gw && y - gy < gh ? ((y - gy) * gw + x - gx) * 4 : -1);
    for (const [x, y] of data.opaque) {
      const k = at(x, y);
      if (k >= 0) grid[k] = 255;
    }
    for (const [x, y, v, obj] of data.cover) {
      const k = at(x, y);
      const through = data.model.cover_pass[String(v)] ?? 1;
      if (k < 0) continue;
      grid[k + 2] = Math.round(255 * (1 - through));
      grid[k + 3] = obj ? ((obj - 1) % 255) + 1 : 0;
    }
    for (const [x, y] of fighters) {
      const k = at(x, y);
      if (k >= 0) grid[k + 1] = 255;
    }
    return grid;
  }

  /** No WebGL2: a dark map's cells outside `lit` shaded at the ambient level; nothing on a map that isn't dark. */
  private flat(data: LightData, view: LightView): void {
    const p = view.place;
    const unshaded = view.unshaded?.() ?? [];
    const key = ["flat", p.w, p.h, p.ox, p.oy, ...view.size, view.cols, view.rows, this.version, unshaded.join(";")].join("|");
    if (key === this.lastKey) return;
    this.lastKey = key;
    const mul = this.mul.getContext("2d");
    const scr = this.scr.getContext("2d");
    if (!mul || !scr) return;
    mul.clearRect(0, 0, this.mul.width, this.mul.height);
    scr.clearRect(0, 0, this.scr.width, this.scr.height);
    if (data.dark) {
      this.litSet ??= new Set((data.lit ?? []).map(([c, r]) => `${c},${r}`));
      const [bx, by, bw, bh] = data.bounds;
      const shade = Math.round(255 * lookOf(data).ambient);
      mul.fillStyle = `rgb(${shade},${shade},${shade})`;
      for (let r = Math.max(0, by + 1); r < Math.min(view.rows, by + bh - 1); r++)
        for (let c = Math.max(0, bx + 1); c < Math.min(view.cols, bx + bw - 1); c++) {
          if (this.litSet.has(`${c},${r}`)) continue;
          const [x0, y0, x1, y1] = view.rect(c, r);
          mul.fillRect(x0, y0, x1 - x0, y1 - y0);
        }
    }
    this.uncover(view, unshaded);
    this.renders++;
    this.hooks(view, "flat");
  }

  /** `cells` cut out of the light: white on the darkness (multiplied: unchanged), nothing on the glow. */
  private uncover(view: LightView, cells: [number, number][]): void {
    if (!cells.length) return;
    const mul = this.mul.getContext("2d");
    const scr = this.scr.getContext("2d");
    if (!mul || !scr) return;
    mul.fillStyle = "#ffffff";
    for (const [c, r] of cells) {
      const [x0, y0, x1, y1] = view.rect(c, r);
      mul.fillRect(x0, y0, x1 - x0, y1 - y0);
      scr.clearRect(x0, y0, x1 - x0, y1 - y0);
    }
  }

  /** The test hooks on the darkness canvas's dataset. */
  private hooks(view: LightView, mode: string): void {
    for (const c of [this.mul, this.scr]) c.style.display = "";
    const d = this.mul.dataset;
    d.mode = mode;
    d.renders = String(this.renders);
    d.exposure = this.exposure.toFixed(4);
    d.place = [view.place.w, view.place.h, view.place.ox, view.place.oy].join(",");
  }
}
