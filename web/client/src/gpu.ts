// The mosaic on the GPU (gpu-mosaic): a WebGL2 pass that turns a field texture (RX x RY samples a cell, premultiplied)
// into the characters mosaic.ts picks in JavaScript, with no read back and no paths. A new effect plugs in by writing a
// field (a pass of its own, or an upload) and calling MosaicPass.draw() over it. Every number comes from mosaic.ts and
// icons.ts (mosaicSource()), so the two paths can't drift apart; the Canvas 2D path stays as the fallback (Gpu.can()).
//
// The caller asks Gpu.can() before every draw: it makes the context the first time (a browser keeps about 16 live and
// silently drops the oldest, so a map makes one only when it has something to draw on it), and it answers no with no
// WebGL2, on a software renderer (failIfMajorPerformanceCaveat), after a shader fails, while the context is lost, and
// for the whole page with `?gpu=0`.
import { DOT_R } from "./icons";
import { CLEAN, DOT, FAINT, LIGHTEST, RX, RY, SHADES, SOLID } from "./mosaic";

/** Whether the page's address turned the GPU path off (`?gpu=0`; setGpuOff() for the tests). */
export let gpuOff: boolean = typeof location !== "undefined" && /[?&]gpu=0(&|$)/.test(location.search);

/** Turn the GPU path off or on for the page (the tests'). */
export function setGpuOff(off: boolean): void {
  gpuOff = off;
}

let warned = false; // a shader that fails is said once for the page, however many effects follow

/** Forget the warning given (the tests'). */
export function resetGpuWarning(): void {
  warned = false;
}

/** The opaque handle of a linked program and its uniforms' locations. */
export interface Program {
  program: WebGLProgram;
  u: Record<string, WebGLUniformLocation | null>;
}

const CONTEXT: WebGLContextAttributes = {
  alpha: true,
  premultipliedAlpha: true,
  antialias: false,
  depth: false,
  stencil: false,
  failIfMajorPerformanceCaveat: true,
};
const FIELDS_KEPT = 16; // field textures kept by size (a cluster's steps reuse its size's)

/** A number as GLSL reads it. */
export const glsl = (v: number) => v.toFixed(6);

/** A field: an RGBA8 texture with its mips, the target of a pass (`fbo`) or of an upload. */
export class Field {
  fbo: WebGLFramebuffer | null;
  tex: WebGLTexture | null;

  constructor(
    private gl: WebGL2RenderingContext,
    readonly w: number,
    readonly h: number,
    readonly levels: number,
  ) {
    this.tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.texStorage2D(gl.TEXTURE_2D, levels, gl.RGBA8, w, h);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    this.fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.tex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  /** `source` (a canvas, its samples premultiplied as a canvas keeps them) as the field, its mips built. */
  upload(source: TexImageSource): void {
    const { gl } = this;
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, this.w, this.h, gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D);
  }

  /** The mips built from what a pass wrote. */
  mips(): void {
    const { gl } = this;
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.generateMipmap(gl.TEXTURE_2D);
  }

  /** The texture and its framebuffer given back. */
  delete(): void {
    this.gl.deleteTexture(this.tex);
    this.gl.deleteFramebuffer(this.fbo);
  }
}

/** A canvas's WebGL2 context, made late, watched and given back; the programs and the field textures on it. */
export class Gpu {
  private gl: WebGL2RenderingContext | null = null;
  private failed = false;
  private lost = false;
  private gone = false;
  private programs = new Map<string, Program>();
  private fields = new Map<string, Field>();
  private readonly onLost = (ev: Event): void => {
    ev.preventDefault(); // or the browser never restores it
    this.lost = true;
    this.programs.clear();
    this.fields.clear();
  };
  private readonly onRestored = (): void => {
    this.lost = false;
    this.generation++;
  };
  /** Raised when a lost context comes back: what was built on the old one is gone. */
  generation = 0;

  constructor(readonly canvas: HTMLCanvasElement) {}

  /** Can you draw now? The first yes makes the context. */
  can(): boolean {
    if (gpuOff || this.failed || this.lost || this.gone) return false;
    if (this.gl) return true;
    let gl: WebGL2RenderingContext | null = null;
    try {
      gl = this.canvas.getContext("webgl2", CONTEXT);
    } catch {
      gl = null; // a canvas (a test's) that knows no WebGL at all
    }
    if (!gl) {
      this.failed = true;
      return false;
    }
    this.gl = gl;
    this.canvas.addEventListener("webglcontextlost", this.onLost);
    this.canvas.addEventListener("webglcontextrestored", this.onRestored);
    return true;
  }

  /** The context, once can() said yes. */
  get context(): WebGL2RenderingContext {
    return this.gl!;
  }

  /** `build()`'s result, or null when a shader failed there: the GPU path ends for this context, said once. */
  attempt<T>(build: () => T): T | null {
    try {
      return build();
    } catch (e) {
      this.failed = true;
      if (!warned) console.warn("gpu mosaic: the canvas path takes over:", e);
      warned = true;
      return null;
    }
  }

  /** The program `name`, compiled and linked the first time (throws when a shader fails: attempt() catches). */
  program(name: string, vs: string, fs: string, uniforms: string[]): Program {
    const had = this.programs.get(name);
    if (had) return had;
    const gl = this.context;
    const program = gl.createProgram();
    if (!program) throw new Error(`${name}: no program`);
    for (const [type, src] of [
      [gl.VERTEX_SHADER, vs],
      [gl.FRAGMENT_SHADER, fs],
    ] as const) {
      const s = gl.createShader(type);
      if (!s) throw new Error(`${name}: no shader`);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(`${name}: ${gl.getShaderInfoLog(s)}`);
      gl.attachShader(program, s);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(`${name}: ${gl.getProgramInfoLog(program)}`);
    const u = Object.fromEntries(uniforms.map((n) => [n, gl.getUniformLocation(program, n)]));
    const made = { program, u };
    this.programs.set(name, made);
    return made;
  }

  /** A field of `w` x `h` with `levels` mips, kept by its size (the steps of a cluster reuse theirs; only one is in use
   * at a time, drawn and copied in the same task). */
  field(w: number, h: number, levels: number): Field {
    const key = `${w}x${h}x${levels}`;
    let f = this.fields.get(key);
    if (f) {
      this.fields.delete(key); // kept in order of use: the oldest goes first
    } else {
      f = new Field(this.context, w, h, levels);
      if (this.fields.size >= FIELDS_KEPT) {
        const [oldest] = this.fields.keys();
        this.fields.get(oldest)!.delete();
        this.fields.delete(oldest);
      }
    }
    this.fields.set(key, f);
    return f;
  }

  /** The context given back for good. */
  release(): void {
    this.gone = true;
    if (!this.gl) return;
    this.canvas.removeEventListener("webglcontextlost", this.onLost);
    this.canvas.removeEventListener("webglcontextrestored", this.onRestored);
    this.gl.getExtension("WEBGL_lose_context")?.loseContext();
    this.gl = null;
    this.programs.clear();
    this.fields.clear();
  }
}

/** An integer texture of `cols` x `rows` (non-zero: the cell counts), for a pass to clip by. */
export function maskTexture(gl: WebGL2RenderingContext, cols: number, rows: number, cells: Uint32Array, old: WebGLTexture | null): WebGLTexture | null {
  gl.deleteTexture(old);
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32UI, cols, rows, 0, gl.RED_INTEGER, gl.UNSIGNED_INT, cells);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  return tex;
}

/** Bind `tex` to texture unit `unit`. */
export function bind(gl: WebGL2RenderingContext, unit: number, tex: WebGLTexture | null): void {
  gl.activeTexture(gl.TEXTURE0 + unit);
  gl.bindTexture(gl.TEXTURE_2D, tex);
}

/** The vertex shader of a pass that shades a rectangle: a triangle strip of four, no attributes. */
export const QUAD_VS = `#version 300 es
void main() {
  vec2 p = vec2((gl_VertexID & 1) * 2, gl_VertexID & 2);
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

const shadeOf = SHADES.map(([over, alpha]) => `a > ${glsl(over)} ? ${glsl(alpha)} : `).join("") + glsl(LIGHTEST);

/** mosaic.ts's picker in GLSL: `pick(character)` from level `uLevel`'s 2 x 4 texels, the alpha times `uScale`. */
export const PICK = `
struct Mark { int kind; int bits; float lev; vec3 ink; }; // kind: 0 none, 1 block (bits: quadrants), 2 dots (bits: 2 x 4)
float level(float a) { return ${shadeOf}; }
Mark pick(ivec2 gc) {
  float s[8];
  vec3 rgb = vec3(0.0);
  float w = 0.0;
  for (int j = 0; j < 4; j++) for (int i = 0; i < 2; i++) {
    vec4 t = texelFetch(uField, gc * ivec2(2, 4) + ivec2(i, j), uLevel);
    s[j * 2 + i] = t.a * uScale;
    rgb += t.rgb;
    w += t.a;
  }
  float q[4];
  float top = 0.0;
  bool solid = true, clean = true, some = false;
  for (int k = 0; k < 4; k++) {
    int j = (k >> 1) * 2, i = k & 1;
    q[k] = (s[j * 2 + i] + s[(j + 1) * 2 + i]) * 0.5;
    top = max(top, q[k]);
    solid = solid && q[k] > ${glsl(SOLID)};
    clean = clean && (q[k] > ${glsl(CLEAN)} || q[k] < ${glsl(FAINT)});
    some = some || q[k] > ${glsl(CLEAN)};
  }
  Mark m = Mark(0, 0, 0.0, vec3(0.0));
  if (top < ${glsl(FAINT)} || w <= 0.0) return m;
  m.ink = rgb / w;
  if (solid) {
    m.kind = 1; m.bits = 15;
    m.lev = level((q[0] + q[1] + q[2] + q[3]) * 0.25);
    return m;
  }
  if (clean && some) {
    float sum = 0.0, n = 0.0;
    for (int k = 0; k < 4; k++) if (q[k] > ${glsl(CLEAN)}) { m.bits |= 1 << k; sum += q[k]; n += 1.0; }
    m.kind = 1;
    m.lev = level(sum / n);
    return m;
  }
  float sum = 0.0, n = 0.0;
  for (int k = 0; k < 8; k++) if (s[k] > ${glsl(DOT)}) { m.bits |= 1 << k; sum += s[k]; n += 1.0; }
  if (n > 0.0) { m.kind = 2; m.lev = level(sum / n); }
  return m;
}`;

/** The fragment shader of the mosaic pass, its numbers from mosaic.ts and icons.ts. */
export function mosaicSource(glowRadius: number): string {
  return `#version 300 es
precision highp float;
precision highp int;
precision highp usampler2D;
precision highp sampler2D;
uniform sampler2D uField;
uniform usampler2D uMask;
uniform bool uMasked;
uniform vec4 uPlace; // a cell's w, h, the first cell's ox, oy
uniform ivec2 uBox0, uBoxCells;
uniform float uCanvasH, uScale, uDots, uGlow;
uniform int uLevel; // the mip whose texels are a braille dot's box: 2, or 1 at half samples
out vec4 color;
${PICK}
float rnd(float v) { return floor(v + 0.5); } // Math.round
int locate(float px, float v, float o, float size, int top) { // the index whose rounded [edge, next edge) holds px
  int c = clamp(int(floor((v - o) / size)), -1000000, top);
  if (px < rnd(o + float(c) * size)) c -= 1;
  else if (px >= rnd(o + float(c + 1) * size)) c += 1;
  return c;
}
vec4 glow(vec2 uv) { // eight taps of level 3, a ring whose variance with the mip's own box and tent is the blur's
  vec2 unit = ${glsl(glowRadius)} / (vec2(uBoxCells) * vec2(${glsl(RX)}, ${glsl(RY)}));
  vec4 sum = vec4(0.0);
  for (int k = 0; k < 8; k++) {
    float a = float(k) * 0.7853981634;
    vec2 p = uv + vec2(cos(a), sin(a)) * unit;
    if (p.x > 0.0 && p.y > 0.0 && p.x < 1.0 && p.y < 1.0) sum += textureLod(uField, p, 3.0);
  }
  return sum * 0.125;
}
void main() {
  vec2 p = vec2(gl_FragCoord.x, uCanvasH - gl_FragCoord.y);
  vec2 px = floor(p);
  ivec2 c = ivec2(locate(px.x, p.x, uPlace.z, uPlace.x, 1000000), locate(px.y, p.y, uPlace.w, uPlace.y, 1000000));
  ivec2 b = c - uBox0;
  color = vec4(0.0);
  if (b.x < 0 || b.y < 0 || b.x >= uBoxCells.x || b.y >= uBoxCells.y) return;
  if (uMasked && texelFetch(uMask, b, 0).r == 0u) return;
  vec2 e0 = vec2(rnd(uPlace.z + float(c.x) * uPlace.x), rnd(uPlace.w + float(c.y) * uPlace.y));
  vec2 e1 = vec2(rnd(uPlace.z + float(c.x + 1) * uPlace.x), rnd(uPlace.w + float(c.y + 1) * uPlace.y));
  vec2 ch = (e1 - e0) / vec2(8.0, 4.0);
  // the half-character the pixel is in, on the blocks' rounded edges (drawInked rounds each quadrant's)
  ivec2 h = ivec2(locate(px.x - e0.x, p.x - e0.x, 0.0, ch.x * 0.5, 15), locate(px.y - e0.y, p.y - e0.y, 0.0, ch.y * 0.5, 7));
  h = clamp(h, ivec2(0), ivec2(15, 7));
  ivec2 cc = h >> 1;
  Mark m = pick(b * ivec2(8, 4) + cc);
  vec4 under = uGlow > 0.0 ? glow(((p - uPlace.zw) / uPlace.xy - vec2(uBox0)) / vec2(uBoxCells)) * uGlow : vec4(0.0);
  float a = 0.0;
  if (m.kind == 1) {
    int k = (h.y & 1) * 2 + (h.x & 1);
    if ((m.bits & (1 << k)) != 0) a = m.lev; // a block is its shade whatever the layer's opacity (drawInked)
  } else if (m.kind == 2) {
    vec2 at = p - e0 - vec2(cc) * ch;
    vec2 pitch = ch * vec2(0.5, 0.25);
    ivec2 d = clamp(ivec2(floor(at / pitch)), ivec2(0), ivec2(1, 3));
    if ((m.bits & (1 << (d.y * 2 + d.x))) != 0) {
      float r = min(pitch.x, pitch.y) * ${glsl(DOT_R)};
      a = min(1.0, uDots * m.lev) * clamp(r - length(at - (vec2(d) + 0.5) * pitch) + 0.5, 0.0, 1.0);
    }
  }
  color = under + vec4(m.ink * a, a);
}`;
}

const DEBUG_FS = `#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
uniform sampler2D uField;
uniform float uScale;
uniform int uLevel;
uniform int uMode;
out vec4 color;
${PICK}
void main() {
  Mark m = pick(ivec2(gl_FragCoord.xy));
  color = uMode == 0 ? vec4(float(m.kind), float(m.bits), m.lev * 4.0, 255.0) / 255.0 : vec4(m.ink, 1.0);
}`;

/** What one draw of the mosaic pass covers: its field, its box of cells and how it is drawn. */
export interface MosaicDraw {
  field: Field;
  box: [number, number, number, number]; // first column, first row, columns, rows
  place: { w: number; h: number; ox: number; oy: number };
  mask?: WebGLTexture | null; // integer, a cell each: non-zero where characters may be drawn
  scale?: number; // the field's alpha times this before the pick (blood's × 0.92, a treatment's fade)
  dots?: number; // braille drawn at this times its shade (a layer's opacity, DOTS)
  half?: boolean; // the field holds half the samples
  glow?: number; // the soft glow under the flames' characters at this alpha (0: none)
}

/** The mosaic pass: for each pixel of a box of cells, its character's mark drawn in its ink, premultiplied. */
export class MosaicPass {
  private empty: WebGLVertexArrayObject | null = null;
  private noMask: WebGLTexture | null = null; // a pass with no mask keeps a valid integer texture on its sampler
  private built = -1;
  /** The draws done, for the tests. */
  draws = 0;

  constructor(
    private gpu: Gpu,
    private glowRadius = 0,
  ) {}

  /** The program, and the draw's vertex array (none: the quad is the vertex ID's). */
  private program(): Program {
    const { gpu } = this;
    const gl = gpu.context;
    if (this.built !== gpu.generation) {
      this.empty = gl.createVertexArray();
      this.noMask = maskTexture(gl, 1, 1, new Uint32Array(1), null);
      this.built = gpu.generation;
    }
    return gpu.program("mosaic", QUAD_VS, mosaicSource(this.glowRadius), ["uField", "uMask", "uMasked", "uPlace", "uBox0", "uBoxCells", "uCanvasH", "uScale", "uDots", "uGlow", "uLevel"]);
  }

  /** The program compiled now (throws when a shader fails: inside Gpu.attempt()). */
  ready(): void {
    this.program();
  }

  /** The characters of `d`'s box on the current drawing target, cleared first. */
  draw(d: MosaicDraw, canvasW: number, canvasH: number): void {
    const { u, program } = this.program();
    const gl = this.gpu.context;
    const [c0, r0, cols, rows] = d.box;
    const { w, h, ox, oy } = d.place;
    const x0 = Math.round(ox + c0 * w);
    const y0 = Math.round(oy + r0 * h);
    const x1 = Math.round(ox + (c0 + cols) * w);
    const y1 = Math.round(oy + (r0 + rows) * h);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvasW, canvasH);
    gl.enable(gl.SCISSOR_TEST);
    gl.scissor(x0, canvasH - y1, x1 - x0, y1 - y0);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(program);
    bind(gl, 0, d.field.tex);
    bind(gl, 1, d.mask ?? this.noMask);
    gl.uniform1i(u.uField, 0);
    gl.uniform1i(u.uMask, 1);
    gl.uniform1i(u.uMasked, d.mask ? 1 : 0);
    gl.uniform4f(u.uPlace, w, h, ox, oy);
    gl.uniform2i(u.uBox0, c0, r0);
    gl.uniform2i(u.uBoxCells, cols, rows);
    gl.uniform1f(u.uCanvasH, canvasH);
    gl.uniform1f(u.uScale, d.scale ?? 1);
    gl.uniform1f(u.uDots, d.dots ?? 1);
    gl.uniform1f(u.uGlow, d.glow ?? 0);
    gl.uniform1i(u.uLevel, d.half ? 1 : 2);
    gl.bindVertexArray(this.empty);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.bindVertexArray(null);
    gl.disable(gl.SCISSOR_TEST);
    this.draws++;
  }
}

/** A character the GPU picked, read back: for comparing with the canvas's, never in a frame. */
export interface PickedMarks {
  cols: number; // characters across
  lines: number; // and down
  kinds: Uint8Array; // RGBA: kind (0 none, 1 block, 2 dots), bits, level * 4, 255
  inks: Uint8Array; // RGBA: ink, 255
}

/** The characters of `field` as the shader picks them, drawn into a texture of a texel each and read back (the
 * comparison with the canvas's: `window.__fights.compareMosaics`, never in a frame). */
export function readPicks(gpu: Gpu, field: Field, cols: number, lines: number, scale: number, half: boolean): PickedMarks {
  const gl = gpu.context;
  const { program, u } = gpu.program("debug", QUAD_VS, DEBUG_FS, ["uField", "uMode", "uScale", "uLevel"]);
  const tex = gl.createTexture();
  bind(gl, 2, tex);
  gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, cols, lines);
  const fbo = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
  gl.viewport(0, 0, cols, lines);
  gl.useProgram(program);
  bind(gl, 0, field.tex);
  gl.uniform1i(u.uField, 0);
  gl.uniform1f(u.uScale, scale);
  gl.uniform1i(u.uLevel, half ? 1 : 2);
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  const read = (mode: number): Uint8Array => {
    gl.uniform1i(u.uMode, mode);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    const out = new Uint8Array(cols * lines * 4);
    gl.readPixels(0, 0, cols, lines, gl.RGBA, gl.UNSIGNED_BYTE, out);
    return out;
  };
  const [kinds, inks] = [read(0), read(1)];
  gl.bindVertexArray(null);
  gl.deleteVertexArray(vao);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.deleteFramebuffer(fbo);
  gl.deleteTexture(tex);
  return { cols, lines, kinds, inks };
}
