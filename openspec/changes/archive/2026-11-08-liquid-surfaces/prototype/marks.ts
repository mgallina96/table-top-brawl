// The ground marks meeting the liquids. The marks are the client's own (ground.ts's Ground and shapes()), with the
// liquid cells passed as `raised`, so no stain ever settles on water or lava. A fresh mark whose shape reaches a
// liquid cell also gets a liquid treatment, made from the part of its own shape that fell on the liquid (the shape
// drawn, then kept only on that liquid's cells), for a few seconds while it is young:
//   blood on water: a cloud (it spreads, softens into braille, drifts with the water and fades)
//   soot on water:  steam (the shape's part, blurred, rising and thinning)
//   blood on lava:  a sizzle (a dark spot that crusts and shrinks) and a little steam
//   soot on lava:   nothing (lava already burns)
// Each is rastered at half the samples (4 x 8 a character) at most every YOUNG_FRAME_MS, as a young cluster is.
import { Ground, REACH, YOUNG_FRAME_MS, shapes, type GroundMark, type MarkStyle } from "../../../../web/client/src/ground";
import { drawInked, mosaicOfImage, type Inked } from "../../../../web/client/src/mosaic";
import { ACROSS, DOWN, SH, SW } from "../../../../web/client/src/icons";

type Kind = "water" | "lava";
type Fx = "cloud" | "steam" | "sizzle";
type Shape = ReturnType<typeof shapes>[number];

const RX = (ACROSS * SW) / 2; // half samples: 32 a cell
const RY = (DOWN * SH) / 2;
export const STYLE: MarkStyle = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };

/** The treatments' tunables. */
export const MP = {
  cloudS: 7, // a cloud's life
  cloudGrow: 0.9, // how much bigger it gets
  cloudDrift: 0.1, // cells a second, with the water
  cloudInk: 0.46, // its ink once it's a cloud (under 0.5: braille)
  steamS: 2,
  steamRise: 0.7, // cells
  steamInk: 0.46,
  sizzleS: 1.6,
};
const CLOUD = "#8a2a30"; // blood in dark water
const STEAM_WATER = "#dfe9f2";
const STEAM_LAVA = "#d8d0c8";
const DOTS = 1.8; // the braille's ink over its level (the treatments stay under a half: dots, not blocks)
const CRUST = "#1a0a05";

interface Effect {
  fx: Fx;
  kind: Kind;
  shape: Shape;
  born: number; // ms
  box: [number, number, number, number];
  mask: [number, number][];
  pivot: [number, number]; // cells
  ink: string;
  last?: { at: number; marks: Inked[] };
  src?: Src;
}
interface Src {
  W: number; // the half samples' size
  H: number;
  w: number; // this one's (a quarter of the samples)
  h: number;
  lit: [number, number, number, number]; // the samples holding ink
  a: Float32Array; // the alpha of the shape's part on the liquid
  mean: [number, number, number]; // its colour
  mask: Uint8Array; // the box's cells of the liquid
  cells: number; // the box's width in cells
  tmp: Float32Array;
  out: Float32Array;
  rgba: Uint8ClampedArray;
}

const sstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
type RGB = [number, number, number];
const rgbOf = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB;
const mixRgb = (x: RGB, y: RGB, k: number): RGB => x.map((v, i) => v + (y[i] - v) * k) as RGB;
const make = (w: number, h: number) => {
  const c = document.createElement("canvas");
  c.width = Math.max(1, w);
  c.height = Math.max(1, h);
  return c;
};

export class LiquidMarks {
  readonly ground = new Ground();
  private marks: GroundMark[] = [];
  private fx: Effect[] = [];
  private under = make(1, 1);
  private over = make(1, 1);
  parts = { shape: 0, move: 0, mosaic: 0 }; // the last step's cost by part (ms)
  rasterMs = 0; // the last step's treatments' cost

  constructor(
    private kindAt: (c: number, r: number) => Kind | null,
    private cols: number,
    private rows: number,
  ) {
    this.ground.update([], STYLE, 0); // past the first draw: what comes later arrives
  }

  /** New marks (the wire's form, fresh) at `now` ms. */
  add(list: GroundMark[], now: number): void {
    this.marks = [...this.marks.map((m) => [...m.slice(0, 8), 0, ...m.slice(9)] as GroundMark), ...list];
    this.ground.update(this.marks, STYLE, now);
    for (const shape of shapes(list, STYLE)) {
      const cs = shape.cells;
      const box: Effect["box"] = [
        Math.max(0, Math.min(...cs.map((x) => x[0])) - REACH),
        Math.max(0, Math.min(...cs.map((x) => x[1])) - REACH),
        Math.min(this.cols - 1, Math.max(...cs.map((x) => x[0])) + REACH),
        Math.min(this.rows - 1, Math.max(...cs.map((x) => x[1])) + REACH),
      ];
      const pivot: [number, number] = [cs.reduce((s, x) => s + x[0], 0) / cs.length + 0.5, cs.reduce((s, x) => s + x[1], 0) / cs.length + 0.5];
      for (const kind of ["water", "lava"] as Kind[]) {
        const mask: [number, number][] = [];
        for (let r = box[1]; r <= box[3]; r++) for (let c = box[0]; c <= box[2]; c++) if (this.kindAt(c, r) === kind) mask.push([c, r]);
        if (!mask.length) continue;
        const e = (fx: Fx, ink: string) => this.fx.push({ fx, kind, shape, born: now, box, mask, pivot, ink });
        if (kind === "water") e(shape.layer === "blood" ? "cloud" : "steam", shape.layer === "blood" ? CLOUD : STEAM_WATER);
        else if (shape.layer === "blood") {
          e("sizzle", CRUST);
          e("steam", STEAM_LAVA);
        }
      }
    }
  }

  clear(): void {
    this.marks = [];
    this.fx = [];
    this.ground.update([], STYLE, 0);
  }

  private life(e: Effect): number {
    return (e.fx === "cloud" ? MP.cloudS : e.fx === "steam" ? MP.steamS : MP.sizzleS) * 1000;
  }

  /** Something still moves at `now`: a young mark or a treatment. */
  busy(now: number): boolean {
    this.fx = this.fx.filter((e) => now - e.born < this.life(e));
    return this.ground.young(now) || this.fx.length > 0;
  }

  /** The marks on `g` at `now` (`px` device pixels a cell): the stains (cut on the liquid cells), the treatments,
   * the over-images (also cut there, which the real Ground would do itself). */
  draw(g: CanvasRenderingContext2D, now: number, px: number, liquid: [number, number][]): void {
    const [w, h] = [g.canvas.width, g.canvas.height];
    for (const c of [this.under, this.over]) if (c.width !== w || c.height !== h) [c.width, c.height] = [w, h];
    const rect = (c: number, r: number): [number, number, number, number] => [c * px, r * px, (c + 1) * px, (r + 1) * px];
    const hasOver = this.ground.compose(this.under, this.over, { w: px, h: px, ox: 0, oy: 0 }, liquid, rect, now, make);
    g.drawImage(this.under, 0, 0);
    const t0 = performance.now();
    this.parts = { shape: 0, move: 0, mosaic: 0 };
    for (const e of this.fx) {
      const age = now - e.born;
      if (age < 0 || age >= this.life(e)) continue;
      if (!e.last || now - e.last.at >= YOUNG_FRAME_MS || now < e.last.at) e.last = { at: now, marks: this.raster(e, age / 1000) };
      drawInked(g, e.last.marks, e.box[0], e.box[1], rect, e.fx === "sizzle" ? 1 : DOTS); // a dot's level is at most a half here
    }
    this.rasterMs = performance.now() - t0;
    if (hasOver) {
      const o = this.over.getContext("2d")!;
      o.globalCompositeOperation = "destination-out";
      for (const [c, r] of liquid) o.fillRect(c * px, r * px, px, px);
      o.globalCompositeOperation = "source-over";
      g.globalCompositeOperation = "lighter";
      g.drawImage(this.over, 0, 0);
      g.globalCompositeOperation = "source-over";
    }
  }

  /** The shape's part on the liquid as it lands, read back once, at a quarter of the samples (2 x 2 averaged:
   * the treatments are soft, and a dot of the mosaic is 2 x 4 of the half samples, so 1 x 2 of these): its alpha,
   * where it lies and its mean colour. */
  private read(e: Effect): Src {
    const [bx, by] = [e.box[0], e.box[1]];
    const [W, H] = [(e.box[2] - bx + 1) * RX, (e.box[3] - by + 1) * RY];
    const cv = make(W, H);
    const s = cv.getContext("2d", { willReadFrequently: true })!;
    s.setTransform(RX, 0, 0, RY, -bx * RX, -by * RY);
    e.shape.under(s, e.shape.layer === "blood" ? 1.2 : 0.35);
    s.globalAlpha = 1;
    s.globalCompositeOperation = "destination-in";
    s.beginPath();
    for (const [c, r] of e.mask) s.rect(c, r, 1, 1);
    s.fill();
    const d = s.getImageData(0, 0, W, H).data;
    const [w, h] = [W / 2, H / 2];
    const a = new Float32Array(w * h);
    let [rr, gg, bb, ww] = [0, 0, 0, 0];
    let [x0, y0, x1, y1] = [w, h, -1, -1];
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        let v = 0;
        for (const [ox, oy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
          const k = ((2 * y + oy) * W + 2 * x + ox) * 4;
          const al = d[k + 3] / 255;
          v += al;
          [rr, gg, bb, ww] = [rr + d[k] * al, gg + d[k + 1] * al, bb + d[k + 2] * al, ww + al];
        }
        a[y * w + x] = v / 4;
        if (v > 0.04) [x0, y0, x1, y1] = [Math.min(x0, x), Math.min(y0, y), Math.max(x1, x), Math.max(y1, y)];
      }
    const cells = e.box[2] - bx + 1;
    const mask = new Uint8Array(cells * (e.box[3] - by + 1));
    for (const [c, r] of e.mask) mask[(r - by) * cells + (c - bx)] = 1;
    const mean: RGB = ww ? [rr / ww, gg / ww, bb / ww] : [0, 0, 0];
    return { W, H, w, h, a, lit: [x0, y0, x1, y1], mean, mask, cells, tmp: new Float32Array(w * h), out: new Float32Array(w * h), rgba: new Uint8ClampedArray(W * H * 4) };
  }

  /** A step of the treatment at `ageS`, all in plain arrays (a canvas read back on every step cost ~3 ms an effect),
   * over the lit part only: the source moved and grown (bilinear), its alpha box-blurred, kept on the liquid's cells,
   * tinted, then doubled back to the mosaic's half samples. */
  private raster(e: Effect, ageS: number): Inked[] {
    let tp = performance.now();
    const lap = (k: keyof LiquidMarks["parts"]) => {
      const n = performance.now();
      this.parts[k] += n - tp;
      tp = n;
    };
    const src = (e.src ??= this.read(e));
    lap("shape");
    const { W, H, w, h, a, tmp, out, rgba, mask, cells } = src;
    const [qx, qy] = [RX / 2, RY / 2]; // samples a cell here
    const k = ageS / (this.life(e) / 1000);
    const [pcx, pcy] = [(e.pivot[0] - e.box[0]) * qx, (e.pivot[1] - e.box[1]) * qy];
    let [scale, dx, dy, blur, tint, alpha] = [1, 0, 0, 0, 0, 1];
    let ink = rgbOf(e.ink);
    if (e.fx === "cloud") {
      scale = 1 + MP.cloudGrow * (1 - (1 - k) ** 2);
      [dx, dy] = [MP.cloudDrift * ageS * qx, MP.cloudDrift * 0.35 * ageS * qy];
      blur = (0.03 + 0.12 * k) * qx;
      tint = 0.75 * sstep(0, 0.35, k);
      alpha = (1 - k) ** 0.9 * (0.92 + (MP.cloudInk - 0.92) * sstep(0.04, 0.3, k));
    } else if (e.fx === "steam") {
      scale = 1 + 0.6 * k;
      dy = -MP.steamRise * k * qy;
      blur = (0.08 + 0.15 * k) * qx;
      tint = 1;
      alpha = MP.steamInk * (1 - k) ** 0.8 * sstep(0, 0.08, k);
    } else {
      scale = 1 + 0.25 * sstep(0, 0.2, k) - 0.45 * sstep(0.2, 1, k); // it flares, then shrinks as it crusts
      tint = 1;
      ink = mixRgb(rgbOf("#ffd27a"), rgbOf(CRUST), sstep(0.05, 0.45, k)); // white-hot as it hits, then a dark crust
      alpha = 0.95 * (1 - k) ** 1.2;
    }
    const r = Math.round(blur);
    // the lit part, moved, grown and blurred: only these samples are worked
    const [lx0, ly0, lx1, ly1] = src.lit;
    const map = (v: number, p: number, d: number) => (v - p) * scale + p + d;
    const X0 = Math.max(0, Math.floor(map(lx0, pcx, dx)) - r - 1);
    const X1 = Math.min(w - 1, Math.ceil(map(lx1 + 1, pcx, dx)) + r + 1);
    const Y0 = Math.max(0, Math.floor(map(ly0, pcy, dy)) - r - 1);
    const Y1 = Math.min(h - 1, Math.ceil(map(ly1 + 1, pcy, dy)) + r + 1);
    out.fill(0);
    rgba.fill(0);
    if (lx1 < 0 || X1 < X0 || Y1 < Y0) return [];
    const inv = 1 / scale;
    for (let y = Y0; y <= Y1; y++) {
      const sy = (y + 0.5 - pcy - dy) * inv + pcy - 0.5;
      const y0 = Math.floor(sy);
      const fy = sy - y0;
      const okA = y0 >= 0 && y0 < h;
      const okB = y0 + 1 >= 0 && y0 + 1 < h;
      for (let x = X0; x <= X1; x++) {
        const sx = (x + 0.5 - pcx - dx) * inv + pcx - 0.5;
        const x0 = Math.floor(sx);
        const fx = sx - x0;
        const inA = x0 >= 0 && x0 < w;
        const inB = x0 + 1 >= 0 && x0 + 1 < w;
        const t0 = (okA && inA ? a[y0 * w + x0] : 0) * (1 - fx) + (okA && inB ? a[y0 * w + x0 + 1] : 0) * fx;
        const t1 = (okB && inA ? a[(y0 + 1) * w + x0] : 0) * (1 - fx) + (okB && inB ? a[(y0 + 1) * w + x0 + 1] : 0) * fx;
        out[y * w + x] = t0 * (1 - fy) + t1 * fy;
      }
    }
    if (r > 0) {
      const n = 2 * r + 1;
      for (let y = Y0; y <= Y1; y++) {
        let sum = 0;
        for (let x = X0 - r; x <= X0 + r; x++) sum += x >= 0 && x < w ? out[y * w + x] : 0;
        for (let x = X0; x <= X1; x++) {
          tmp[y * w + x] = sum / n;
          const [add, sub] = [x + r + 1, x - r];
          sum += (add < w ? out[y * w + add] : 0) - (sub >= 0 ? out[y * w + sub] : 0);
        }
      }
      for (let x = X0; x <= X1; x++) {
        let sum = 0;
        for (let y = Y0 - r; y <= Y0 + r; y++) sum += y >= Y0 && y <= Y1 ? tmp[y * w + x] : 0;
        for (let y = Y0; y <= Y1; y++) {
          out[y * w + x] = sum / n;
          const [add, sub] = [y + r + 1, y - r];
          sum += (add <= Y1 ? tmp[add * w + x] : 0) - (sub >= Y0 ? tmp[sub * w + x] : 0);
        }
      }
    }
    // kept on the liquid (a cloud stays in the water; steam rises over the bank), tinted, doubled back
    const col = mixRgb(src.mean, ink, tint);
    const keep = e.fx !== "steam";
    for (let y = Y0; y <= Y1; y++) {
      const row = Math.floor(y / qy) * cells;
      for (let x = X0; x <= X1; x++) {
        let v = out[y * w + x];
        if (keep && !mask[row + Math.floor(x / qx)]) v = 0;
        if (v < 0.01) continue;
        for (const [ox, oy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
          const i = ((2 * y + oy) * W + 2 * x + ox) * 4;
          rgba[i] = col[0];
          rgba[i + 1] = col[1];
          rgba[i + 2] = col[2];
          rgba[i + 3] = v * 255;
        }
      }
    }
    lap("move");
    const res = mosaicOfImage({ width: W, height: H, data: rgba }, alpha, true);
    lap("mosaic");
    return res;
  }
}
