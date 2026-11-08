// The flames on the GPU. Pass 1 (field): every tongue is an instanced quad whose placement, heat and flicker are worked
// out in the vertex shader from static per-tongue data and one clock uniform, its colour the sprite's radial gradient
// in the fragment shader, added into an RGBA8 texture of 64 x 64 samples a cell, clipped to its effect's cells by an
// integer mask of the cells. The texture's mips are built: level 2 is one texel per 4 x 4 samples, a braille dot's box.
// Pass 2 (mosaic): per screen pixel, find the cell (on the map's rounded edges), the character, its 2 x 4 level-2
// texels, pick the mark with mosaic.ts's thresholds and draw the block or dot analytically in the character's mean ink,
// over the soft glow (eight taps of level 3). No readback, no paths; JS sets a uniform and calls draw twice.
import { GLOW_ALPHA, GLOW_BLUR } from "../../../../web/client/src/fire";
import { CLEAN, DOT, FAINT, RX, RY, SOLID } from "../../../../web/client/src/mosaic";
import { DOT_R } from "../../../../web/client/src/icons";

export interface Place {
  w: number;
  h: number;
  ox: number;
  oy: number;
}

/** FireLayer's plan of an effect (its private `Burning`), read so that both panels burn the very same tongues. */
export interface Burning {
  effect: { cells: [number, number][] };
  start: number;
  step: number;
  cells: { at: [number, number]; d: number; angle: number; tongues: { dx: number; dy: number; turn: number; len: number; wide: number; phase: number; alpha: number }[] }[];
}

export interface Timings {
  fieldNs: number | null; // the GPU timer's pass 1 and mips, ns (null: no timer query here)
  mosaicNs: number | null; // and pass 2
}

const f = (v: number) => v.toFixed(6);
const LEVELS = 4; // base, 1, 2 (a dot's box) and 3 (the glow's taps)

const FIELD_VS = `#version 300 es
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
  if (t <= 0.0 || t >= 450.0) return 0.0;
  float k = t / 450.0;
  return k < 0.22 ? k / 0.22 : pow(1.0 - (k - 0.22) / 0.78, 1.6);
}
void main() {
  float local = uNow - delay;
  float k = heat(local);
  if (k <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  vec2 world;
  float alpha;
  if (kind < 0.5) {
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

const FIELD_FS = `#version 300 es
precision highp float;
precision highp usampler2D;
precision highp sampler2D;
in vec2 vUv, vWorld;
in float vAlpha;
flat in uint vBit;
uniform usampler2D uMask;
uniform ivec2 uBox0i, uBoxCellsI;
out vec4 color;
vec4 stop(float r) { // unpremultiplied, as a canvas gradient interpolates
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

const PICK = `
struct Mark { int kind; int bits; float lev; vec3 ink; }; // kind: 0 none, 1 block (bits: quadrants), 2 dots (bits: 2 x 4)
float level(float a) { return a > 0.8 ? 1.0 : a > 0.55 ? 0.75 : a > 0.3 ? 0.5 : 0.25; }
Mark pick(ivec2 gc) {
  float s[8];
  vec3 rgb = vec3(0.0);
  float w = 0.0;
  for (int j = 0; j < 4; j++) for (int i = 0; i < 2; i++) {
    vec4 t = texelFetch(uField, gc * ivec2(2, 4) + ivec2(i, j), 2);
    s[j * 2 + i] = t.a;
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
    solid = solid && q[k] > ${f(SOLID)};
    clean = clean && (q[k] > ${f(CLEAN)} || q[k] < ${f(FAINT)});
    some = some || q[k] > ${f(CLEAN)};
  }
  Mark m = Mark(0, 0, 0.0, vec3(0.0));
  if (top < ${f(FAINT)} || w <= 0.0) return m;
  m.ink = rgb / w;
  if (solid) {
    m.kind = 1; m.bits = 15;
    m.lev = level((q[0] + q[1] + q[2] + q[3]) * 0.25);
    return m;
  }
  if (clean && some) {
    float sum = 0.0, n = 0.0;
    for (int k = 0; k < 4; k++) if (q[k] > ${f(CLEAN)}) { m.bits |= 1 << k; sum += q[k]; n += 1.0; }
    m.kind = 1;
    m.lev = level(sum / n);
    return m;
  }
  float sum = 0.0, n = 0.0;
  for (int k = 0; k < 8; k++) if (s[k] > ${f(DOT)}) { m.bits |= 1 << k; sum += s[k]; n += 1.0; }
  if (n > 0.0) { m.kind = 2; m.lev = level(sum / n); }
  return m;
}`;

const QUAD_VS = `#version 300 es
void main() {
  vec2 p = vec2((gl_VertexID & 1) * 2, gl_VertexID & 2);
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

const MOSAIC_FS = `#version 300 es
precision highp float;
precision highp usampler2D;
precision highp sampler2D;
uniform sampler2D uField;
uniform usampler2D uMask;
uniform vec4 uPlace; // w, h, ox, oy
uniform ivec2 uBox0, uBoxCells;
uniform float uCanvasH;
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
  const float R = ${f((Math.sqrt(2) * Math.sqrt(Math.max(0, (GLOW_BLUR * RX) ** 2 - 16))).valueOf())};
  vec2 unit = R / (vec2(uBoxCells) * vec2(${f(RX)}, ${f(RY)}));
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
  if (texelFetch(uMask, b, 0).r == 0u) return;
  vec2 e0 = vec2(rnd(uPlace.z + float(c.x) * uPlace.x), rnd(uPlace.w + float(c.y) * uPlace.y));
  vec2 e1 = vec2(rnd(uPlace.z + float(c.x + 1) * uPlace.x), rnd(uPlace.w + float(c.y + 1) * uPlace.y));
  vec2 ch = (e1 - e0) / vec2(8.0, 4.0);
  // the half-character the pixel is in, on the blocks' rounded edges (drawInked rounds each quadrant's)
  ivec2 h = ivec2(locate(px.x - e0.x, p.x - e0.x, 0.0, ch.x * 0.5, 15), locate(px.y - e0.y, p.y - e0.y, 0.0, ch.y * 0.5, 7));
  h = clamp(h, ivec2(0), ivec2(15, 7));
  ivec2 cc = h >> 1;
  Mark m = pick(b * ivec2(8, 4) + cc);
  vec4 out0 = glow(((p - uPlace.zw) / uPlace.xy - vec2(uBox0)) / vec2(uBoxCells)) * ${f(GLOW_ALPHA)};
  float a = 0.0;
  if (m.kind == 1) {
    int k = (h.y & 1) * 2 + (h.x & 1);
    if ((m.bits & (1 << k)) != 0) a = m.lev;
  } else if (m.kind == 2) {
    vec2 at = p - e0 - vec2(cc) * ch;
    vec2 pitch = ch * vec2(0.5, 0.25);
    ivec2 d = clamp(ivec2(floor(at / pitch)), ivec2(0), ivec2(1, 3));
    if ((m.bits & (1 << (d.y * 2 + d.x))) != 0) {
      float r = min(pitch.x, pitch.y) * ${f(DOT_R)};
      a = m.lev * clamp(r - length(at - (vec2(d) + 0.5) * pitch) + 0.5, 0.0, 1.0);
    }
  }
  color = out0 + vec4(m.ink * a, a);
}`;

const DEBUG_FS = `#version 300 es
precision highp float;
precision highp sampler2D;
uniform sampler2D uField;
uniform int uMode;
out vec4 color;
${PICK}
void main() {
  Mark m = pick(ivec2(gl_FragCoord.xy));
  color = uMode == 0 ? vec4(float(m.kind), float(m.bits), m.lev * 4.0, 255.0) / 255.0 : vec4(m.ink, 1.0);
}`;

/** A character the GPU picked: kind (0 none, 1 block, 2 dots), its bits, its level and ink (0..255). */
export interface GlMarks {
  cols: number;
  lines: number;
  kinds: Uint8Array; // RGBA: kind, bits, level * 4, 255
  inks: Uint8Array; // RGBA: ink, 255
}

export class GlFlames {
  gl: WebGL2RenderingContext;
  timer: any;
  private field: WebGLProgram;
  private mosaic: WebGLProgram;
  private debug: WebGLProgram;
  private u: Record<string, Record<string, WebGLUniformLocation | null>> = {};
  private fbo: WebGLFramebuffer;
  private tex: WebGLTexture | null = null;
  private maskTex: WebGLTexture | null = null;
  private vao: WebGLVertexArrayObject;
  private empty: WebGLVertexArrayObject;
  private buf: WebGLBuffer;
  private count = 0;
  private box = [0, 0, 1, 1]; // first cell, cells across and down
  private place: Place = { w: 1, h: 1, ox: 0, oy: 0 };

  constructor(private canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false });
    if (!gl) throw new Error("no WebGL2");
    this.gl = gl;
    this.timer = gl.getExtension("EXT_disjoint_timer_query_webgl2");
    this.field = this.link(FIELD_VS, FIELD_FS, "field", ["uNow", "uBox0", "uBoxCells", "uMask", "uBox0i", "uBoxCellsI"]);
    this.mosaic = this.link(QUAD_VS, MOSAIC_FS, "mosaic", ["uField", "uMask", "uPlace", "uBox0", "uBoxCells", "uCanvasH"]);
    this.debug = this.link(QUAD_VS, DEBUG_FS, "debug", ["uField", "uMode"]);
    this.fbo = gl.createFramebuffer()!;
    this.buf = gl.createBuffer()!;
    this.empty = gl.createVertexArray()!;
    this.vao = gl.createVertexArray()!;
    gl.bindVertexArray(this.vao);
    const corners = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, corners);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-0.5, -0.5, 0.5, -0.5, -0.5, 0.5, 0.5, 0.5]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf);
    const attrs: [number, number, number][] = [[1, 2, 0], [2, 1, 2], [3, 1, 3], [4, 1, 4], [5, 2, 5], [6, 4, 7], [7, 1, 11], [8, 1, 12]];
    for (const [loc, n, at] of attrs) {
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, n, gl.FLOAT, false, 13 * 4, at * 4);
      gl.vertexAttribDivisor(loc, 1);
    }
    gl.bindVertexArray(null);
  }

  private link(vs: string, fs: string, name: string, uniforms: string[]): WebGLProgram {
    const { gl } = this;
    const p = gl.createProgram()!;
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]] as const) {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(name + ": " + gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(name + ": " + gl.getProgramInfoLog(p));
    this.u[name] = Object.fromEntries(uniforms.map((u) => [u, gl.getUniformLocation(p, u)]));
    return p;
  }

  setPlace(place: Place): void {
    this.place = place;
  }

  /** The effects' tongues into the instance buffer, their cells into the mask, the field texture sized to their box. */
  load(burning: Burning[]): void {
    const { gl } = this;
    const all = burning.flatMap((b) => b.effect.cells);
    const [c0, r0] = [Math.min(...all.map((c) => c[0])), Math.min(...all.map((c) => c[1]))];
    const [cols, rows] = [Math.max(...all.map((c) => c[0])) - c0 + 1, Math.max(...all.map((c) => c[1])) - r0 + 1];
    this.box = [c0, r0, cols, rows];
    const mask = new Uint8Array(cols * rows);
    const data: number[] = [];
    burning.forEach((b, e) => {
      const bit = 1 << e;
      for (const [x, y] of b.effect.cells) mask[(y - r0) * cols + (x - c0)] |= bit;
      for (const c of b.cells) {
        const [cx, cy] = [c.at[0] + 0.5, c.at[1] + 0.5];
        const delay = b.start + c.d * b.step;
        data.push(cx, cy, delay, 0, 0, 0, 0, 0, 0, 0, 0, 0, bit);
        for (const t of c.tongues) data.push(cx, cy, delay, 1, c.angle, t.dx, t.dy, t.turn, t.len, t.wide, t.phase, t.alpha, bit);
      }
    });
    this.count = data.length / 13;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    gl.deleteTexture(this.maskTex);
    this.maskTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.maskTex);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8UI, cols, rows, 0, gl.RED_INTEGER, gl.UNSIGNED_BYTE, mask);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.deleteTexture(this.tex);
    this.tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.texStorage2D(gl.TEXTURE_2D, LEVELS, gl.RGBA8, cols * RX, rows * RY);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.tex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  private bindTex(unit: number, tex: WebGLTexture | null): void {
    const { gl } = this;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, tex);
  }

  /** Pass 1 and the mips. */
  drawField(now: number): void {
    const { gl } = this;
    const [c0, r0, cols, rows] = this.box;
    const u = this.u.field;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fbo);
    gl.viewport(0, 0, cols * RX, rows * RY);
    gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(this.field);
    gl.uniform1f(u.uNow, now);
    gl.uniform2f(u.uBox0, c0, r0);
    gl.uniform2f(u.uBoxCells, cols, rows);
    gl.uniform2i(u.uBox0i, c0, r0);
    gl.uniform2i(u.uBoxCellsI, cols, rows);
    this.bindTex(1, this.maskTex);
    gl.uniform1i(u.uMask, 1);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.bindVertexArray(this.vao);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.count);
    gl.bindVertexArray(null);
    gl.disable(gl.BLEND);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    this.bindTex(0, this.tex);
    gl.generateMipmap(gl.TEXTURE_2D);
  }

  /** Pass 2, on the canvas: only the box's pixels are shaded. */
  drawMosaic(): void {
    const { gl, canvas, place } = this;
    const [c0, r0, cols, rows] = this.box;
    const u = this.u.mosaic;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.disable(gl.SCISSOR_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.SCISSOR_TEST);
    const y1 = Math.round(place.oy + (r0 + rows) * place.h);
    const x0 = Math.round(place.ox + c0 * place.w);
    gl.scissor(x0, canvas.height - y1, Math.round(place.ox + (c0 + cols) * place.w) - x0, y1 - Math.round(place.oy + r0 * place.h));
    gl.useProgram(this.mosaic);
    this.bindTex(0, this.tex);
    this.bindTex(1, this.maskTex);
    gl.uniform1i(u.uField, 0);
    gl.uniform1i(u.uMask, 1);
    gl.uniform4f(u.uPlace, place.w, place.h, place.ox, place.oy);
    gl.uniform2i(u.uBox0, c0, r0);
    gl.uniform2i(u.uBoxCells, cols, rows);
    gl.uniform1f(u.uCanvasH, canvas.height);
    gl.bindVertexArray(this.empty);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.bindVertexArray(null);
    gl.disable(gl.SCISSOR_TEST);
  }

  /** One frame at `now` (ms since the effects' clock began). */
  draw(now: number): void {
    this.drawField(now);
    this.drawMosaic();
  }

  /** The time each pass took on the GPU, by the timer query; null where the extension is missing or the result was lost. */
  async timed(now: number): Promise<Timings> {
    const { gl, timer } = this;
    if (!timer) {
      this.draw(now);
      return { fieldNs: null, mosaicNs: null };
    }
    const run = async (fn: () => void): Promise<number | null> => {
      const q = gl.createQuery()!;
      gl.beginQuery(timer.TIME_ELAPSED_EXT, q);
      fn();
      gl.endQuery(timer.TIME_ELAPSED_EXT);
      for (let i = 0; i < 400; i++) {
        await new Promise((r) => setTimeout(r, 1));
        if (gl.getQueryParameter(q, gl.QUERY_RESULT_AVAILABLE)) {
          const v = gl.getParameter(timer.GPU_DISJOINT_EXT) ? null : (gl.getQueryParameter(q, gl.QUERY_RESULT) as number);
          gl.deleteQuery(q);
          return v;
        }
      }
      return null;
    };
    const fieldNs = await run(() => this.drawField(now));
    const mosaicNs = await run(() => this.drawMosaic());
    return { fieldNs, mosaicNs };
  }

  /** The characters of the field drawn last, read back: for comparing with the Canvas 2D picker, never in a frame. */
  readMarks(): GlMarks {
    const { gl } = this;
    const [, , cols, rows] = this.box;
    const [w, h] = [cols * 8, rows * 4];
    const tex = gl.createTexture();
    this.bindTex(2, tex);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, w, h);
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    gl.viewport(0, 0, w, h);
    gl.useProgram(this.debug);
    this.bindTex(0, this.tex);
    gl.uniform1i(this.u.debug.uField, 0);
    gl.bindVertexArray(this.empty);
    const read = (mode: number) => {
      gl.uniform1i(this.u.debug.uMode, mode);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      const out = new Uint8Array(w * h * 4);
      gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, out);
      return out;
    };
    const [kinds, inks] = [read(0), read(1)];
    gl.bindVertexArray(null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.deleteFramebuffer(fbo);
    gl.deleteTexture(tex);
    return { cols: w, lines: h, kinds, inks };
  }

  /** The first cell of the box and its size in cells. */
  get boxCells(): number[] {
    return this.box;
  }
}
