// The ground marks meeting a wet surface. The marks are the client's own (ground.ts's Ground and shapes(), gore on).
// With a treatment picked, the part of a stain that falls on a puddle is cut out of the ground's image (along the
// puddle's own edge, not its cells) and drawn again from the shape, treated, as a mosaic, and it stays:
//   feather: a soft edge and a little diluted, at once
//   bloom:   it spreads and dilutes over a few seconds, kept inside the puddle
//   swirl:   it is carried by a slow flow into tendrils, then settles
//   bead:    (oil) it won't mix: it pulls into droplets
// The left map's WetMarks draws the marks as today (no cut, no treatment).
import { Ground, REACH, YOUNG_FRAME_MS, shapes, type GroundMark, type MarkStyle } from "../../../../web/client/src/ground";
import { sceneOf } from "../../../../web/client/src/gore";
import { drawInked, mosaicOfImage, type Inked } from "../../../../web/client/src/mosaic";
import { ACROSS, DOWN, SH, SW } from "../../../../web/client/src/icons";
import { COLS, ROWS, blocks, sstep, vnoise, wet, type Wet } from "./field";

export type Treat = "none" | "feather" | "bloom" | "swirl" | "bead";
type Shape = ReturnType<typeof shapes>[number];

const RX = (ACROSS * SW) / 2; // half samples: 32 a cell
const RY = (DOWN * SH) / 2;
const Q = RX / 2; // quarter samples a cell (16): the treatments are soft
const LIFE: Record<Treat, number> = { none: 0, feather: 0.8, bloom: 3, swirl: 4, bead: 0.7 };

type RGB = [number, number, number];
const rgbOf = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB;
const mixRgb = (x: RGB, y: RGB, k: number): RGB => x.map((v, i) => v + (y[i] - v) * k) as RGB;
const make = (w: number, h: number) => {
  const c = document.createElement("canvas");
  c.width = Math.max(1, w);
  c.height = Math.max(1, h);
  return c;
};

/** What blood and soot turn toward once diluted in each liquid, per tileset. */
const DILUTE: Record<"dark" | "light", Record<Wet, Record<string, string>>> = {
  dark: { water: { blood: "#a8404a", soot: "#4a4e52" }, oil: { blood: "#4a0a0a", soot: "#1a1814" } },
  light: { water: { blood: "#d0606a", soot: "#8a8e92" }, oil: { blood: "#5a0a0a", soot: "#2a2620" } },
};

interface Effect {
  treat: Treat;
  kind: Wet;
  shape: Shape;
  born: number;
  box: [number, number, number, number];
  pivot: [number, number];
  last?: { at: number; marks: Inked[] };
  final?: Inked[];
  src?: Src;
}
interface Src {
  w: number;
  h: number;
  a: Float32Array; // the shape's alpha in the box (quarter samples), on the liquid only
  mask: Float32Array; // the liquid's soft mask there
  mean: RGB;
  out: Float32Array;
  tmp: Float32Array;
}

export class WetMarks {
  readonly ground = new Ground();
  private marks: GroundMark[] = [];
  private fx: Effect[] = [];
  private under = make(1, 1);
  private over = make(1, 1);
  private fxCv = make(1, 1);
  private cut: { px: number; cv: HTMLCanvasElement } | null = null;
  treatMs = 0;

  constructor(
    private treated: boolean,
    public style: MarkStyle,
    public tileset: "dark" | "light",
  ) {
    const raised: [number, number][] = [];
    for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) if (blocks(c, r)) raised.push([c, r]);
    this.ground.setGore(sceneOf(true, raised, [], [], []));
    this.ground.update([], style, 0); // past the first draw: what comes later arrives
  }

  add(list: GroundMark[], now: number, treat: Record<Wet, Treat>): void {
    this.marks = [...this.marks, ...list];
    this.ground.update(this.marks, this.style, now);
    if (!this.treated) return;
    for (const shape of shapes(list, this.style)) {
      if (shape.layer === "grit") continue;
      const cs = shape.cells;
      const box: Effect["box"] = [
        Math.max(0, Math.min(...cs.map((x) => x[0])) - REACH),
        Math.max(0, Math.min(...cs.map((x) => x[1])) - REACH),
        Math.min(COLS - 1, Math.max(...cs.map((x) => x[0])) + REACH),
        Math.min(ROWS - 1, Math.max(...cs.map((x) => x[1])) + REACH),
      ];
      const pivot: [number, number] = [cs.reduce((s, x) => s + x[0], 0) / cs.length + 0.5, cs.reduce((s, x) => s + x[1], 0) / cs.length + 0.5];
      for (const kind of ["water", "oil"] as Wet[]) {
        if (treat[kind] === "none") continue;
        let reaches = false;
        for (let r = box[1]; r <= box[3] && !reaches; r++) for (let c = box[0]; c <= box[2] && !reaches; c++) reaches = wet(c + 0.5, r + 0.5).kind === kind || wet(c + 0.1, r + 0.1).kind === kind;
        if (reaches) this.fx.push({ treat: treat[kind], kind, shape, born: now, box, pivot });
      }
    }
  }

  /** The cells a treatment cuts the stains on: those of a liquid whose treatment is not `none` (all, if any). */
  cutting(): boolean {
    return this.treated && this.fx.length > 0;
  }

  clear(): void {
    this.marks = [];
    this.fx = [];
    this.ground.update([], this.style, 0);
  }

  busy(now: number): boolean {
    return this.ground.young(now) || this.fx.some((e) => !e.final);
  }

  /** The cut: the puddles' soft mask at `px` device pixels a cell (made once a zoom). */
  private cutMask(px: number): HTMLCanvasElement {
    if (this.cut?.px === px) return this.cut.cv;
    const cv = make(COLS * px, ROWS * px);
    const g = cv.getContext("2d")!;
    const img = g.createImageData(cv.width, cv.height);
    for (let y = 0; y < cv.height; y++)
      for (let x = 0; x < cv.width; x++) {
        const [cx, cy] = [Math.floor(x / px), Math.floor(y / px)];
        if (cx < 1 || cy < 1 || cx > COLS - 2 || cy > ROWS - 2) continue;
        const m = wet((x + 0.5) / px, (y + 0.5) / px).m;
        if (m > 0) img.data[(y * cv.width + x) * 4 + 3] = m * 255;
      }
    g.putImageData(img, 0, 0);
    this.cut = { px, cv };
    return cv;
  }

  /** The marks on `g` at `now` (`px` device pixels a cell). */
  draw(g: CanvasRenderingContext2D, now: number, px: number): void {
    const [w, h] = [g.canvas.width, g.canvas.height];
    for (const c of [this.under, this.over, this.fxCv]) if (c.width !== w || c.height !== h) [c.width, c.height] = [w, h];
    const rect = (c: number, r: number): [number, number, number, number] => [c * px, r * px, (c + 1) * px, (r + 1) * px];
    const hasOver = this.ground.compose(this.under, this.over, { w: px, h: px, ox: 0, oy: 0 }, [], rect, now, make);
    if (this.cutting()) {
      const mask = this.cutMask(px);
      for (const cv of [this.under, this.over]) {
        const o = cv.getContext("2d")!;
        o.globalCompositeOperation = "destination-out";
        o.drawImage(mask, 0, 0);
        o.globalCompositeOperation = "source-over";
      }
    }
    g.drawImage(this.under, 0, 0);
    const t0 = performance.now();
    if (this.fx.length) {
      const f = this.fxCv.getContext("2d")!;
      f.clearRect(0, 0, w, h);
      for (const e of this.fx) {
        const age = (now - e.born) / 1000;
        if (age < 0) continue;
        let marks: Inked[];
        if (e.final) marks = e.final;
        else if (age >= LIFE[e.treat]) marks = e.final = this.raster(e, 1);
        else {
          if (!e.last || now - e.last.at >= YOUNG_FRAME_MS || now < e.last.at) e.last = { at: now, marks: this.raster(e, age / LIFE[e.treat]) };
          marks = e.last.marks;
        }
        drawInked(f, marks, e.box[0], e.box[1], rect, 1.6);
      }
      g.globalAlpha = Math.min(1, this.style.opacity * 1.25);
      g.drawImage(this.fxCv, 0, 0);
      g.globalAlpha = 1;
    }
    this.treatMs = performance.now() - t0;
    if (hasOver) {
      g.globalCompositeOperation = "lighter";
      g.drawImage(this.over, 0, 0);
      g.globalCompositeOperation = "source-over";
    }
  }

  /** The shape's part on the liquid, read back once at quarter samples, and the liquid's soft mask there. */
  private read(e: Effect): Src {
    const [bx, by] = [e.box[0], e.box[1]];
    const [W, H] = [(e.box[2] - bx + 1) * RX, (e.box[3] - by + 1) * RY];
    const cv = make(W, H);
    const s = cv.getContext("2d", { willReadFrequently: true })!;
    s.setTransform(RX, 0, 0, RY, -bx * RX, -by * RY);
    e.shape.under(s, e.shape.layer === "blood" ? 1.2 : 0.35); // as it settles
    const d = s.getImageData(0, 0, W, H).data;
    const [w, h] = [W / 2, H / 2];
    const a = new Float32Array(w * h);
    const mask = new Float32Array(w * h);
    let [rr, gg, bb, ww] = [0, 0, 0, 0];
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        const p = wet(bx + (x + 0.5) / Q, by + (y + 0.5) / Q);
        const m = p.kind === e.kind ? p.m : 0;
        mask[y * w + x] = m;
        let v = 0;
        for (const [ox, oy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
          const k = ((2 * y + oy) * W + 2 * x + ox) * 4;
          const al = d[k + 3] / 255;
          v += al;
          if (m > 0) [rr, gg, bb, ww] = [rr + d[k] * al, gg + d[k + 1] * al, bb + d[k + 2] * al, ww + al];
        }
        a[y * w + x] = (v / 4) * m;
      }
    const mean: RGB = ww ? [rr / ww, gg / ww, bb / ww] : [0, 0, 0];
    return { w, h, a, mask, mean, out: new Float32Array(w * h), tmp: new Float32Array(w * h) };
  }

  /** A step of the treatment, `k` 0..1 of its life: the source moved (grown about its pivot, carried by a flow),
   * blurred, kept on the liquid, tinted toward its diluted ink, then doubled to the mosaic's half samples. */
  private raster(e: Effect, k: number): Inked[] {
    const src = (e.src ??= this.read(e));
    const { w, h, a, mask, out, tmp } = src;
    const [pcx, pcy] = [(e.pivot[0] - e.box[0]) * Q, (e.pivot[1] - e.box[1]) * Q];
    let [scale, blur, tint, alpha, flow, beads] = [1, 0, 0, 1, 0, 0];
    if (e.treat === "feather") [scale, blur, tint, alpha] = [1 + 0.05 * k, (0.03 + 0.09 * k) * Q, 0.4 * k, 1 - 0.25 * k];
    else if (e.treat === "bloom") {
      const g = 1 - (1 - k) ** 2;
      [scale, blur, tint, alpha] = [1 + 0.8 * g, (0.03 + 0.18 * g) * Q, 0.7 * sstep(0, 0.5, k), 1 - 0.45 * sstep(0, 1, k)];
    } else if (e.treat === "swirl") {
      const g = 1 - (1 - k) ** 2;
      [scale, blur, tint, alpha, flow] = [1 + 0.25 * g, 0.04 * Q, 0.55 * g, 1 - 0.35 * k, 0.9 * g * Q];
    } else if (e.treat === "bead") [scale, tint, alpha, beads] = [1 - 0.12 * k, 0.35 * k, 1, sstep(0, 0.6, k)];
    const inv = 1 / scale;
    const seed = e.born % 997;
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        let sx = (x + 0.5 - pcx) * inv + pcx - 0.5;
        let sy = (y + 0.5 - pcy) * inv + pcy - 0.5;
        if (flow) {
          // a slow swirl: the source sampled back along a noise flow (two fields, one an angle)
          const ang = vnoise(x / Q * 0.8, y / Q * 0.8, seed) * Math.PI * 4;
          const amp = vnoise(x / Q * 1.7 + 9, y / Q * 1.7, seed + 3);
          sx -= Math.cos(ang) * amp * flow;
          sy -= Math.sin(ang) * amp * flow;
        }
        const x0 = Math.floor(sx);
        const y0 = Math.floor(sy);
        const [fx, fy] = [sx - x0, sy - y0];
        const s = (xx: number, yy: number) => (xx >= 0 && xx < w && yy >= 0 && yy < h ? a[yy * w + xx] : 0);
        out[y * w + x] = (s(x0, y0) * (1 - fx) + s(x0 + 1, y0) * fx) * (1 - fy) + (s(x0, y0 + 1) * (1 - fx) + s(x0 + 1, y0 + 1) * fx) * fy;
      }
    const r = Math.round(blur);
    if (r > 0) {
      const n = 2 * r + 1;
      for (let y = 0; y < h; y++) {
        let sum = 0;
        for (let x = -r; x <= r; x++) sum += x >= 0 && x < w ? out[y * w + x] : 0;
        for (let x = 0; x < w; x++) {
          tmp[y * w + x] = sum / n;
          const [add, sub] = [x + r + 1, x - r];
          sum += (add < w ? out[y * w + add] : 0) - (sub >= 0 ? out[y * w + sub] : 0);
        }
      }
      for (let x = 0; x < w; x++) {
        let sum = 0;
        for (let y = -r; y <= r; y++) sum += y >= 0 && y < h ? tmp[y * w + x] : 0;
        for (let y = 0; y < h; y++) {
          out[y * w + x] = sum / n;
          const [add, sub] = [y + r + 1, y - r];
          sum += (add < h ? tmp[add * w + x] : 0) - (sub >= 0 ? tmp[sub * w + x] : 0);
        }
      }
    }
    const ink = mixRgb(src.mean, rgbOf(DILUTE[this.tileset][e.kind][e.shape.layer] ?? "#808080"), tint);
    const [W, H] = [w * 2, h * 2];
    const rgba = new Uint8ClampedArray(W * H * 4);
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        let v = out[y * w + x] * mask[y * w + x];
        if (beads) {
          const b = sstep(0.52, 0.64, vnoise(x / Q * 4.5, y / Q * 4.5, 41));
          v = v * (1 - beads) + beads * Math.min(1, v * 3) * b; // pulled together into drops
        }
        if (v < 0.01) continue;
        for (const [ox, oy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
          const i = ((2 * y + oy) * W + 2 * x + ox) * 4;
          [rgba[i], rgba[i + 1], rgba[i + 2], rgba[i + 3]] = [ink[0], ink[1], ink[2], Math.min(1, v) * 255];
        }
      }
    return mosaicOfImage({ width: W, height: H, data: rgba }, alpha, true);
  }
}
