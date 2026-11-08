// Today's FireLayer and the WebGL2 path side by side on the same effects, the same tongues (the GL panel reads
// FireLayer's seeded plan). window.__compare() and window.__bench() are driven by the buttons or by a script.
import { FireLayer, lasts, type FireEffect } from "../../../../web/client/src/fire";
import { GlFlames, type Burning, type Place } from "./glflames";

const COLS = 16;
const ROWS = 11;
const CELL = 18; // css px a map cell at zoom 1
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

const make = (w: number, h: number) => {
  const c = document.createElement("canvas");
  c.width = Math.max(1, w);
  c.height = Math.max(1, h);
  return c;
};

function coneEffect(): FireEffect {
  const origin: [number, number] = [1, 5];
  const cells: [number, number][] = [];
  for (let dx = 1; dx <= 5; dx++) for (let dy = -dx; dy <= dx; dy++) if (origin[1] + dy >= 0 && origin[1] + dy < ROWS) cells.push([origin[0] + dx, origin[1] + dy]);
  return { at: 0, kind: "fire", origin, cells, aim: [origin[0] + 5, origin[1]] };
}
function burstEffect(): FireEffect {
  const origin: [number, number] = [12, 5];
  const cells: [number, number][] = [];
  for (let dx = -2; dx <= 2; dx++) for (let dy = -2; dy <= 2; dy++) cells.push([origin[0] + dx, origin[1] + dy]);
  return { at: 0, kind: "fire", origin, cells, aim: null };
}
const SCENES: Record<string, () => FireEffect[]> = { cone: () => [coneEffect()], burst: () => [burstEffect()], both: () => [coneEffect(), burstEffect()] };

const fire2d = $<HTMLCanvasElement>("fire2d");
const firegl = $<HTMLCanvasElement>("firegl");
const fl = new FireLayer(fire2d, make, () => {}); // drawn by this page's loop, at its `now`
const gl = new GlFlames(firegl);
const flAny = fl as unknown as { burning: Burning[]; step: unknown };

let place: Place = { w: 1, h: 1, ox: 0, oy: 0 };
let effects: FireEffect[] = [];
let duration = 900;
let t = 350;
const rnd = Math.round;
const rect = (c: number, r: number): [number, number, number, number] => [rnd(place.ox + c * place.w), rnd(place.oy + r * place.h), rnd(place.ox + (c + 1) * place.w), rnd(place.oy + (r + 1) * place.h)];

function paintBase(c: HTMLCanvasElement): void {
  const g = c.getContext("2d")!;
  for (let y = 0; y < ROWS; y++)
    for (let x = 0; x < COLS; x++) {
      const [x0, y0, x1, y1] = rect(x, y);
      g.fillStyle = (x + y) % 2 ? "#3a3631" : "#36322d";
      g.fillRect(x0, y0, x1 - x0, y1 - y0);
    }
}

function setup(): void {
  const zoom = Number($<HTMLSelectElement>("zoom").value);
  const dpr = window.devicePixelRatio || 1;
  const w = CELL * zoom * dpr;
  place = { w, h: w, ox: 0, oy: 0 };
  for (const id of ["base2d", "fire2d", "basegl", "firegl"]) {
    const c = $<HTMLCanvasElement>(id);
    c.width = rnd(COLS * w);
    c.height = rnd(ROWS * w);
    c.style.width = `${c.width / dpr}px`;
    c.style.height = `${c.height / dpr}px`;
  }
  paintBase($<HTMLCanvasElement>("base2d"));
  paintBase($<HTMLCanvasElement>("basegl"));
  fl.setPlace(place, rect);
  gl.setPlace(place);
  effects = SCENES[$<HTMLSelectElement>("scene").value]();
  restart();
  gl.load(flAny.burning);
  duration = Math.max(...effects.map(lasts));
  $<HTMLInputElement>("t").max = String(Math.ceil(duration));
}

/** FireLayer re-armed, its step forgotten: the next draw is a whole step at any `now`. */
function restart(): void {
  fl.drop();
  fl.start(effects, 0);
}

function drawBoth(now: number, cadence = false): void {
  if (!cadence) restart();
  fl.draw(now);
  gl.draw(now);
}

function setT(v: number): void {
  t = v;
  $<HTMLInputElement>("t").value = String(Math.round(t));
  $("tv").textContent = `${Math.round(t)} ms`;
}

let lastFrame = performance.now();
let busy = false;
function loop(frame: number): void {
  const dt = frame - lastFrame;
  lastFrame = frame;
  const speed = Number($<HTMLSelectElement>("speed").value);
  if (!busy && speed > 0) {
    let next = t + dt * speed;
    if (next > duration + 200) {
      next = 0;
      restart();
    }
    setT(next);
    if (next < duration) {
      fl.draw(next);
      gl.draw(next);
    } else {
      fl.draw(next);
      gl.gl.clearColor(0, 0, 0, 0);
      gl.gl.clear(gl.gl.COLOR_BUFFER_BIT);
    }
  }
  requestAnimationFrame(loop);
}

const out = (s: string) => {
  $("out").textContent = s;
};

/** Whether the characters of the two pickers agree at `now`, over the union of those drawn. */
function compareAt(now: number) {
  restart();
  fl.draw(now);
  gl.drawField(now);
  const m = fl.mosaic;
  const g = gl.readMarks();
  const [c0, r0] = gl.boxCells;
  const key = (col: number, row: number) => col + row * g.cols;
  const mine = new Map<number, (typeof m extends null ? never : NonNullable<typeof m>)["marks"][number]>();
  if (m) for (const x of m.marks) mine.set(key(x.col + (m.c0 - c0) * 8, x.row + (m.r0 - r0) * 4), x);
  let [union, sameKind, sameExact, sameLevel, inkDiff, inked] = [0, 0, 0, 0, 0, 0];
  const confusion: Record<string, number> = {};
  for (let row = 0; row < g.lines; row++)
    for (let col = 0; col < g.cols; col++) {
      const k = (row * g.cols + col) * 4;
      const a = mine.get(key(col, row));
      const gKind = g.kinds[k];
      const aKind = !a ? 0 : a.quads ? 1 : 2;
      if (!aKind && !gKind) continue;
      union++;
      confusion[`${aKind}>${gKind}`] = (confusion[`${aKind}>${gKind}`] ?? 0) + 1;
      if (aKind !== gKind || !a) continue;
      sameKind++;
      const aBits = (a.quads ?? a.dots!).reduce((s, on, i) => s | (on ? 1 << i : 0), 0);
      if (aBits === g.kinds[k + 1]) sameExact++;
      if (Math.round(a.level * 4) === g.kinds[k + 2]) sameLevel++;
      const n = parseInt(a.ink.slice(1), 16);
      inkDiff += (Math.abs(((n >> 16) & 255) - g.inks[k]) + Math.abs(((n >> 8) & 255) - g.inks[k + 1]) + Math.abs((n & 255) - g.inks[k + 2])) / 3;
      inked++;
    }
  return { now, union, sameKind: sameKind / (union || 1), sameExact: sameExact / (union || 1), sameLevel: sameLevel / (inked || 1), inkDiff: inkDiff / (inked || 1), confusion };
}

function compare() {
  const rows = [];
  for (let at = 60; at < duration; at += 60) rows.push(compareAt(at));
  const text = rows.map((r) => `t=${r.now} chars=${r.union} kind=${(r.sameKind * 100).toFixed(1)}% exact=${(r.sameExact * 100).toFixed(1)}% level=${(r.sameLevel * 100).toFixed(1)}% inkΔ=${r.inkDiff.toFixed(2)}/255 ${JSON.stringify(r.confusion)}`).join("\n");
  out(text);
  return rows;
}

const median = (xs: number[]) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)] ?? NaN;
const max = (xs: number[]) => xs.reduce((a, b) => Math.max(a, b), 0);

async function benchScene(zoom: number, scene: string, sweeps: number) {
  $<HTMLSelectElement>("zoom").value = String(zoom);
  $<HTMLSelectElement>("scene").value = scene;
  setup();
  const times: number[] = [];
  for (let at = 40; at < duration; at += 40) times.push(at);
  const c2 = { sync: new Map<number, number[]>(), flush: new Map<number, number[]>() };
  const g2 = { submit: new Map<number, number[]>(), wall: new Map<number, number[]>(), field: new Map<number, number[]>(), mosaic: new Map<number, number[]>() };
  const push = (m: Map<number, number[]>, k: number, v: number) => (m.has(k) ? m.get(k)!.push(v) : m.set(k, [v]));
  const readOne = new Uint8Array(4);
  for (let s = 0; s < sweeps; s++)
    for (const at of times) {
      restart();
      let t0 = performance.now();
      fl.draw(at);
      push(c2.sync, at, performance.now() - t0);
      t0 = performance.now();
      (await createImageBitmap(fire2d, 0, 0, 1, 1)).close(); // the deferred fills and blur, flushed
      push(c2.flush, at, performance.now() - t0);
      await new Promise((r) => setTimeout(r, 0));
      t0 = performance.now();
      gl.draw(at);
      push(g2.submit, at, performance.now() - t0);
      gl.gl.readPixels(0, 0, 1, 1, gl.gl.RGBA, gl.gl.UNSIGNED_BYTE, readOne);
      push(g2.wall, at, performance.now() - t0);
      if (gl.timer) {
        const r = await gl.timed(at);
        if (r.fieldNs !== null) push(g2.field, at, r.fieldNs / 1e6);
        if (r.mosaicNs !== null) push(g2.mosaic, at, r.mosaicNs / 1e6);
      }
      await new Promise((r) => setTimeout(r, 0));
    }
  const summary = (m: Map<number, number[]>) => {
    const meds = [...m.values()].map(median);
    return meds.length ? { mean: meds.reduce((a, b) => a + b, 0) / meds.length, peak: max(meds) } : null;
  };
  return {
    zoom,
    scene,
    canvas: { w: firegl.width, h: firegl.height },
    canvasSync: summary(c2.sync),
    canvasFlush: summary(c2.flush),
    glSubmit: summary(g2.submit),
    glWall: summary(g2.wall),
    gpuField: summary(g2.field),
    gpuMosaic: summary(g2.mosaic),
  };
}

/** Frame cadence while drawing a whole step on every display frame, t held near the peak. */
async function sustained(kind: "gl" | "canvas", ms: number) {
  const intervals: number[] = [];
  const work: number[] = [];
  await new Promise<void>((done) => {
    let last = 0;
    const started = performance.now();
    const peak = duration * 0.55;
    const step = (now: number) => {
      if (last) intervals.push(now - last);
      last = now;
      const at = peak + 40 * Math.sin(now / 90);
      const t0 = performance.now();
      if (kind === "gl") gl.draw(at);
      else {
        restart();
        fl.draw(at);
      }
      work.push(performance.now() - t0);
      if (now - started < ms) requestAnimationFrame(step);
      else done();
    };
    requestAnimationFrame(step);
  });
  const sorted = [...intervals].sort((a, b) => a - b);
  return { kind, frames: intervals.length, p50: sorted[Math.floor(sorted.length * 0.5)], p95: sorted[Math.floor(sorted.length * 0.95)], over20: intervals.filter((i) => i > 20).length, workMedian: median(work) };
}

async function bench(sweeps = 3) {
  busy = true;
  const results: unknown[] = [];
  const env = {
    visibility: document.visibilityState,
    dpr: window.devicePixelRatio,
    timerQuery: !!gl.timer,
    renderer: (() => {
      const dbg = gl.gl.getExtension("WEBGL_debug_renderer_info");
      return dbg ? gl.gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.gl.getParameter(gl.gl.RENDERER);
    })(),
  };
  const fmt = (o: { mean: number; peak: number } | null) => (o ? `${o.mean.toFixed(2)}/${o.peak.toFixed(2)}` : "-");
  const lines = [JSON.stringify(env), "mean/peak ms over the effect's life (median of the sweeps at each t)"];
  for (const zoom of [1, 2, 3])
    for (const scene of ["cone", "burst", "both"]) {
      const r = await benchScene(zoom, scene, sweeps);
      results.push(r);
      lines.push(`z${zoom} ${scene.padEnd(5)} ${r.canvas.w}x${r.canvas.h} | canvas sync ${fmt(r.canvasSync)} flush ${fmt(r.canvasFlush)} | gl submit ${fmt(r.glSubmit)} submit+wait ${fmt(r.glWall)} | gpu field ${fmt(r.gpuField)} mosaic ${fmt(r.gpuMosaic)}`);
      out(lines.join("\n"));
    }
  const cadence: unknown[] = [];
  for (const zoom of [1, 3]) {
    $<HTMLSelectElement>("zoom").value = String(zoom);
    $<HTMLSelectElement>("scene").value = "both";
    setup();
    for (const kind of ["canvas", "gl"] as const) {
      const c = await sustained(kind, 2000);
      cadence.push({ zoom, ...c });
      lines.push(`sustained z${zoom} ${kind}: ${c.frames} frames, interval p50 ${c.p50.toFixed(1)} p95 ${c.p95.toFixed(1)}, ${c.over20} over 20 ms, work median ${c.workMedian.toFixed(2)} ms`);
      out(lines.join("\n"));
    }
  }
  busy = false;
  return { env, results, cadence, text: lines.join("\n") };
}

async function snap(zoom: number, at: number, scene = "both") {
  busy = true;
  $<HTMLSelectElement>("zoom").value = String(zoom);
  $<HTMLSelectElement>("scene").value = scene;
  setup();
  setT(at);
  drawBoth(at);
  const [a, b] = [$<HTMLCanvasElement>("base2d"), $<HTMLCanvasElement>("basegl")];
  const c = make(a.width * 2 + 24, a.height);
  const g = c.getContext("2d")!;
  g.fillStyle = "#111214";
  g.fillRect(0, 0, c.width, c.height);
  for (const [base, flame, x] of [[a, fire2d, 0], [b, firegl, a.width + 24]] as const) {
    g.globalCompositeOperation = "source-over";
    g.drawImage(base, x, 0);
    g.globalCompositeOperation = "screen";
    g.drawImage(flame, x, 0);
  }
  await fetch(`/__save?name=z${zoom}-t${at}-${scene}.png`, { method: "POST", body: c.toDataURL("image/png") });
  busy = false;
}

for (const id of ["scene", "zoom"]) $(id).addEventListener("change", setup);
$("t").addEventListener("input", () => {
  $<HTMLSelectElement>("speed").value = "0";
  setT(Number($<HTMLInputElement>("t").value));
  drawBoth(t);
});
$("compare").addEventListener("click", () => void compare());
$("bench").addEventListener("click", () => void bench());
Object.assign(window, { __compare: compare, __bench: bench, __snap: snap });
setup();
setT(t);
drawBoth(t);
requestAnimationFrame(loop);
