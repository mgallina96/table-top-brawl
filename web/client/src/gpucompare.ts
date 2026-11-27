// The GPU's characters against the canvas's (`window.__fights.compareMosaics()`, with `?perf`): the same fire effect at
// 350 ms, the same settled pool and the same settled gore marks (gore-effects) through both pickers, at zoom 1 and 3, read back. A check on demand (tests/test_web_gpu.py
// and the browser pane), never in a frame.
import { FireLayer, GlFlames, plan, type FireEffect } from "./fire";
import { BLOOD_OPACITY, shapes, type GroundMark, type MakeCanvas, type MarkStyle } from "./ground";
import { Gpu, MosaicPass, readPicks, type PickedMarks } from "./gpu";
import { RX, RY, drawInked, mosaicOfImage, type Inked } from "./mosaic";
import { sceneOf, type GoreScene } from "./gore";

const CELL = 18; // CSS pixels a cell at zoom 1
const AT_MS = 350;
const FIRE_COLS = 12;
const FIRE_ROWS = 11;
const STYLE: MarkStyle = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const POOL: GroundMark = [2, 2, "pool", 12345, 0, 0, -1, -1, 0];
const POOL_BOX: [number, number, number, number] = [0, 0, 5, 5]; // first column, first row, columns, rows
const POOL_AGE_S = 99; // settled
// gore-effects: a ground holding the gore kinds, drawn with the flag on
const GORE: GroundMark[] = [
  [1, 1, "lumps", 271, 1, 0, -1, -1, 0, "", { over: 0.6 }],
  [3, 2, "splat", 272, 0, 0, -1, -1, 0, "", {}],
  [2, 3, "smear", 273, 1, 0, -1, -1, 0, "", {}],
  [4, 4, "debris", 274, 0, 0, -1, -1, 0, "", {}],
];
const GORE_ON: GoreScene = sceneOf(true, [], [], [], []);

/** One comparison: of the characters either path drew, how many are of the same kind; and of the pixels either inked. */
export interface Compared {
  what: string;
  chars: number;
  sameKind: number;
  samePixels: number;
}

/** A dragon's cone of size 5 from 1,5. */
function cone(): FireEffect {
  const origin: [number, number] = [1, 5];
  const cells: [number, number][] = [];
  for (let dx = 1; dx <= 5; dx++) for (let dy = -dx; dy <= dx; dy++) if (origin[1] + dy >= 0 && origin[1] + dy < FIRE_ROWS) cells.push([origin[0] + dx, origin[1] + dy]);
  return { at: 0, kind: "fire", origin, cells, aim: [origin[0] + 5, origin[1]] };
}

const make: MakeCanvas = (w, h) => {
  const c = document.createElement("canvas");
  [c.width, c.height] = [Math.max(1, w), Math.max(1, h)];
  return c;
};

/** Of the characters in `picks` or `marks` (`marks` offset by `dcol`, `dline` characters), the share of the same kind. */
function sameKinds(picks: PickedMarks, marks: Inked[], dcol = 0, dline = 0): { chars: number; sameKind: number } {
  const mine = new Map(marks.map((m) => [`${m.col + dcol},${m.row + dline}`, m]));
  let [union, same] = [0, 0];
  for (let row = 0; row < picks.lines; row++)
    for (let col = 0; col < picks.cols; col++) {
      const k = picks.kinds[(row * picks.cols + col) * 4];
      const m = mine.get(`${col},${row}`);
      const kind = !m ? 0 : m.quads ? 1 : 2;
      if (!k && !kind) continue;
      union++;
      if (k === kind) same++;
    }
  return { chars: union, sameKind: union ? same / union : 1 };
}

/** Of the pixels either `flat` (2D) or `gl` (a WebGL canvas drawn in this task) inked, the share inked by both. */
function samePixels(flat: HTMLCanvasElement, gl: WebGL2RenderingContext, x: number, y: number, w: number, h: number): number {
  const a = flat.getContext("2d")!.getImageData(x, y, w, h).data;
  const b = new Uint8Array(w * h * 4);
  gl.readPixels(x, flat.height - y - h, w, h, gl.RGBA, gl.UNSIGNED_BYTE, b);
  let [either, both] = [0, 0];
  for (let row = 0; row < h; row++)
    for (let col = 0; col < w; col++) {
      const inked2d = a[(row * w + col) * 4 + 3] > 0;
      const inkedGl = b[((h - 1 - row) * w + col) * 4 + 3] > 0;
      if (inked2d || inkedGl) either++;
      if (inked2d && inkedGl) both++;
    }
  return either ? both / either : 1;
}

/** The fire effect at AT_MS through both paths at `zoom`. */
function compareFire(zoom: number, dpr: number): Compared | null {
  const w = CELL * zoom * dpr;
  const place = { w, h: w, ox: 0, oy: 0 };
  const rect = (c: number, r: number): [number, number, number, number] => [Math.round(c * w), Math.round(r * w), Math.round((c + 1) * w), Math.round((r + 1) * w)];
  const [W, H] = [Math.round(FIRE_COLS * w), Math.round(FIRE_ROWS * w)];
  const effect = cone();
  const flat = make(W, H);
  const layer = new FireLayer(flat, make, () => {});
  layer.setPlace(place, rect);
  layer.start([effect], 0);
  layer.draw(AT_MS);
  const gpu = new Gpu(make(W, H));
  if (!gpu.can()) return null;
  const flames = new GlFlames(gpu);
  flames.load([plan(effect, 0)]);
  flames.draw(AT_MS, place);
  const pixels = samePixels(flat, gpu.context, 0, 0, W, H);
  const { field, box } = flames.drawn;
  const picks = readPicks(gpu, field!, box[2] * 8, box[3] * 4, 1, false);
  const m = layer.mosaic!;
  const { chars, sameKind } = sameKinds(picks, m.marks, (m.c0 - box[0]) * 8, (m.r0 - box[1]) * 4);
  gpu.release();
  return { what: `fire at zoom ${zoom}`, chars, sameKind, samePixels: pixels };
}

/** The settled `ground` (the pool, or the gore kinds with `scene`) through both pickers and both drawings at `zoom`. */
function comparePool(zoom: number, dpr: number, ground: GroundMark[] = [POOL], scene?: GoreScene, what = "settled pool"): Compared | null {
  const [, , cols, rows] = POOL_BOX;
  const [W, H] = [cols * RX, rows * RY];
  const raster = make(W, H);
  const g = raster.getContext("2d", { willReadFrequently: true })!;
  g.setTransform(RX, 0, 0, RY, 0, 0);
  for (const shape of shapes(ground, STYLE, scene)) shape.under(g, POOL_AGE_S);
  g.setTransform(1, 0, 0, 1, 0, 0);
  const marks = mosaicOfImage(g.getImageData(0, 0, W, H), BLOOD_OPACITY);
  const w = CELL * zoom * dpr;
  const place = { w, h: w, ox: 0, oy: 0 };
  const rect = (c: number, r: number): [number, number, number, number] => [Math.round(c * w), Math.round(r * w), Math.round((c + 1) * w), Math.round((r + 1) * w)];
  const [pw, ph] = [Math.round(cols * w), Math.round(rows * w)];
  const flat = make(pw, ph);
  drawInked(flat.getContext("2d")!, marks, 0, 0, rect, STYLE.opacity);
  const gpu = new Gpu(make(pw, ph));
  if (!gpu.can()) return null;
  const field = gpu.field(W, H, 3);
  field.upload(raster);
  const pass = new MosaicPass(gpu);
  pass.draw({ field, box: POOL_BOX, place, scale: BLOOD_OPACITY, dots: STYLE.opacity }, pw, ph);
  const pixels = samePixels(flat, gpu.context, 0, 0, pw, ph);
  const picks = readPicks(gpu, field, cols * 8, rows * 4, BLOOD_OPACITY, false);
  const { chars, sameKind } = sameKinds(picks, marks);
  gpu.release();
  return { what: `${what} at zoom ${zoom}`, chars, sameKind, samePixels: pixels };
}

/** The comparison at zoom 1 and 3 (null: this browser has no GPU path to compare). */
export function compareMosaics(): Compared[] | null {
  const dpr = window.devicePixelRatio || 1;
  const out: Compared[] = [];
  for (const zoom of [1, 3]) {
    const [fire, pool, gore] = [compareFire(zoom, dpr), comparePool(zoom, dpr), comparePool(zoom, dpr, GORE, GORE_ON, "settled gore marks")];
    if (!fire || !pool || !gore) return null;
    out.push(fire, pool, gore);
  }
  return out;
}
