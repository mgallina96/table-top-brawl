// The picture of a dragged body (map-3d-drag): its parts in space (drag.ts) as the camera sees them, which never turns, each
// foreshortened as it lies, on the portrait's own mosaic. bodies.ts's pieces, inks, rim and soil, but for parts that aren't
// all in one plane: each patch of a piece is a facet of its own, so what follows a place of the body works on both.
//
// With the picture goes how near the camera each place is, on a net of points: scene.ts bends the picture over it, so the
// body lies on what holds it up and goes behind what stands before it. No three.js.
import { lastGarment, mosaic, paintOn, Veil, type Cut, type Drawn, type Facet, type Picture } from "./bodies";
import { BLEND, dot, smooth, sub, WAIST, type Frame, type Rag, type V } from "./drag";
import { NET } from "./garments";
import type { MakeCanvas } from "../ground";

const SPAN = 236; // a body's canvas's side, in the fall's units: it holds one stretched out however it turns
const WIDER = 1.3; // a piece's, of its canvas while it fell: here its middle is by weight
const TILT = (38 * Math.PI) / 180; // the camera's (morph.ts)
const [C, S] = [Math.cos(TILT), Math.sin(TILT)];
export const CELLS = 6; // the net's squares, in the mosaic's pixels
const STRIPS = 10; // the torso is bent round its waist in so many, the hair round the neck
const HAIR = 14; // the hair goes from the head's to the chest's over this much, in the fall's units
const [UNDER, OVER] = [-9, -4]; // from behind an arm is under the torso until it is so far behind the neck, and again past the other

/** A picture in space: the mosaic, how near the camera each of the net's points is, and each sample's own nearness. */
export interface Seen extends Drawn {
  near: Float32Array;
}

/** A place of the world as the camera has it: right, down and near. */
const eye = ([x, y, z]: V): V => [x, z * C - y * S, y * C + z * S];

/** The world's place of a pixel of the mosaic, `near` the camera. */
export function inSpace(cut: Cut, px: number, py: number, near: number): V {
  const [x, down] = [(px - cut.ox) / cut.size, (py - cut.oy) / cut.size];
  return [x, near * C - down * S, near * S + down * C];
}

/** The mosaic's pixel a place of the world is on, not whole: inSpace()'s way back. */
export function onMosaic(cut: Cut, at: V): [number, number] {
  const [x, down] = eye(at);
  return [cut.ox + x * cut.size, cut.oy + down * cut.size];
}

/** The Cut a dragged body is drawn from: `of`'s pieces on a canvas that holds them however they turn. */
export function spanned(of: Picture): Cut {
  const side = of.loose ? of.cut.w * WIDER : SPAN * of.cut.size;
  const span = Math.ceil(side / CELLS) * CELLS;
  const { back } = of.cut;
  return { ...of.cut, w: span, h: span, back: back && { ...back, w: span, h: span } };
}

/** The arms ("left", "right") that are over a trunk seen from behind; kept from a picture to the next, or one that lies beside
 * the trunk would go over it and under. */
export type Arms = Set<string>;

/** The numbers of the pieces from the farthest to the nearest: as they are listed, but from behind the arms `over` the torso
 * go after it. */
function order({ pieces }: Cut, rag: Rag, over: Arms): number[] {
  const all = pieces.map((_, i) => i);
  if (rag.shows > 0) return all;
  const { p } = rag;
  const [, , face] = rag.axesNow();
  for (const side of ["left", "right"]) {
    const [e, w] = [p[`${side}_elbow`], p[`${side}_wrist`]];
    if (!p.neck || !e || !w) continue;
    const before = dot(sub([(e.x + w.x) / 2, (e.y + w.y) / 2, (e.z + w.z) / 2], [p.neck.x, p.neck.y, p.neck.z]), face);
    if (before > (over.has(side) ? OVER : UNDER)) over.delete(side);
    else over.add(side);
  }
  const high = (i: number) => pieces[i].arm && over.has(pieces[i].name.split("_")[0]);
  const head = pieces.findIndex((q) => q.name === "head");
  const upTo = head < 0 ? all.length : head;
  return [...all.filter((i) => i < upTo && !high(i)), ...all.filter(high), ...all.filter((i) => i >= upTo && !high(i))];
}

/** The body as the camera sees it now, `cut` its side's; its middle goes in the middle of `cut`'s mosaic. */
export function picture(cut: Cut, rag: Rag, over: Arms = new Set()): Seen {
  const { scale, pieces, w, h } = cut;
  const [W, H] = [w * scale, h * scale];
  const k = cut.size * scale;
  const middle = eye(rag.middle());
  cut.ox = Math.round(w / 2 - middle[0] * cut.size);
  cut.oy = Math.round(h / 2 - middle[1] * cut.size);
  const digit = new Int8Array(W * H).fill(-1);
  const on = new Int16Array(W * H).fill(-1);
  const deep = new Float32Array(W * H);
  const veil = new Veil(cut, digit, on);
  const last = lastGarment(pieces);
  const facets: Facet[] = [];
  const all = [W, H, 0, 0];
  const grid = (p: V): V => {
    const [x, y, near] = eye(p);
    return [cut.ox * scale + x * k, cut.oy * scale + y * k, near];
  };
  // a patch of piece `i`: a corner and the two beside it, seen, and where they are in the piece's pixels; half of it is a
  // triangle
  const patch = (i: number, [o, a, b]: [V, V, V], [u0, v0, du, dv]: [number, number, number, number], half: boolean) => {
    const [ax, ay, bx, by] = [a[0] - o[0], a[1] - o[1], b[0] - o[0], b[1] - o[1]];
    const area = ax * by - ay * bx;
    if (Math.abs(area) < 1e-3) return; // edge on
    const xs = [o[0], a[0], b[0], ...(half ? [] : [a[0] + bx])];
    const ys = [o[1], a[1], b[1], ...(half ? [] : [a[1] + by])];
    const [x0, x1] = [Math.max(0, Math.floor(Math.min(...xs))), Math.min(W, Math.ceil(Math.max(...xs)))];
    const [y0, y1] = [Math.max(0, Math.floor(Math.min(...ys))), Math.min(H, Math.ceil(Math.max(...ys)))];
    [all[0], all[1], all[2], all[3]] = [Math.min(all[0], x0), Math.min(all[1], y0), Math.max(all[2], x1), Math.max(all[3], y1)];
    const p = pieces[i];
    const e = 1e-6; // a hair wide: no gap between two
    for (let Y = y0; Y < y1; Y++)
      for (let X = x0; X < x1; X++) {
        const [x, y] = [X + 0.5 - o[0], Y + 0.5 - o[1]];
        const s = (x * by - y * bx) / area;
        const t = (y * ax - x * ay) / area;
        if (s < -e || t < -e || (half ? s + t > 1 + e : s > 1 || t > 1)) continue;
        const u = Math.min(p.w - 1, Math.max(0, Math.floor(u0 + s * du)));
        const v = Math.min(p.h - 1, Math.max(0, Math.floor(v0 + t * dv)));
        const q = Y * W + X;
        const ink = veil.ink(p, q, v * p.w + u, v, p.px[v * p.w + u], cut.darker);
        if (ink < 0) continue;
        digit[q] = ink;
        on[q] = facets.length;
        deep[q] = o[2] + s * (a[2] - o[2]) + t * (b[2] - o[2]);
      }
    const [m, n] = [du / area, dv / area];
    facets.push({ piece: i, back: [m * by, -m * bx, u0 - m * (by * o[0] - bx * o[1]), -n * ay, n * ax, v0 + n * (ay * o[0] - ax * o[1])] });
  };
  // a patch bent along its diagonal: two halves
  const bent = (i: number, [o, a, b, c]: [V, V, V, V], [u, v, du, dv]: [number, number, number, number]) => {
    patch(i, [o, a, b], [u, v, du, dv], true);
    patch(i, [c, b, a], [u + du, v + dv, -du, -dv], true);
  };
  const frames = rag.frames();
  const piece = (i: number) => {
    const p = pieces[i];
    if (p.garment >= 0) {
      const net = rag.nets[p.garment];
      if (!net) return;
      const at = net.points.map((q) => grid([q.x, q.y, q.z]));
      const n = NET + 1;
      const [du, dv] = [p.w / NET, p.h / NET];
      for (let r = 0; r < NET; r++)
        for (let c = 0; c < NET; c++) {
          const q = r * n + c;
          bent(i, [at[q], at[q + 1], at[q + n], at[q + n + 1]], [c * du, r * dv, du, dv]);
        }
      return;
    }
    // the place of the piece's pixel (u, v) on a part turned as `f`
    const put = (f: Frame, u: number, v: number): V => {
      const [a, b] = [(p.x + u) / k - f.rx, (p.y + v) / k - f.ry];
      return [f.o[0] + f.ex[0] * a + f.ey[0] * b, f.o[1] + f.ex[1] * a + f.ey[1] * b, f.o[2] + f.ex[2] * a + f.ey[2] * b];
    };
    const { chest, hips } = frames;
    const f = frames[p.name] ?? hips ?? chest; // a trunk cut in half: one rigid piece
    // bent from one turn into another, round the height `middle` and over so much
    const strips = (upper: Frame, lower: Frame, middle: number, over: number) => {
      const at = Array.from({ length: STRIPS + 1 }, (_, r) => {
        const v = (p.h * r) / STRIPS;
        const e = smooth(Math.min(1, Math.max(0, ((p.y + v) / k - middle) / over + 0.5)));
        return [0, p.w].map((u) => {
          const [a, b] = [put(upper, u, v), put(lower, u, v)];
          return grid([a[0] * (1 - e) + b[0] * e, a[1] * (1 - e) + b[1] * e, a[2] * (1 - e) + b[2] * e]);
        });
      });
      for (let r = 0; r < STRIPS; r++) bent(i, [at[r][0], at[r][1], at[r + 1][0], at[r + 1][1]], [0, (p.h * r) / STRIPS, p.w, p.h / STRIPS]);
    };
    if (p.name === "torso" && chest && hips) return strips(chest, hips, hips.ry + WAIST * (chest.ry - hips.ry), BLEND);
    if (p.hair && chest && frames.head) return strips(frames.head, chest, chest.ry + HAIR / 2, HAIR);
    const place = (u: number, v: number) => grid(put(f, u, v));
    patch(i, [place(0, 0), place(p.w, 0), place(0, p.h)], [0, 0, p.w, p.h], false);
  };
  for (const i of order(cut, rag, over)) {
    piece(i);
    if (i === last) veil.drop();
  }
  return { ...mosaic(cut, digit, on, facets, all, rag.nets.length > 0), near: nearness(cut, on, deep, middle[2]) };
}

/** How near each of the net's points is: its samples' middle, and off the body its neighbours'. */
function nearness({ w, h, scale }: Cut, on: Int16Array, deep: Float32Array, middle: number): Float32Array {
  const W = w * scale;
  const [n, m] = [w / CELLS + 1, h / CELLS + 1];
  let near = new Float32Array(n * m).fill(NaN);
  const far = (CELLS / 2) * scale;
  for (let j = 0; j < m; j++)
    for (let i = 0; i < n; i++) {
      let [sum, count] = [0, 0];
      const [cx, cy] = [i * CELLS * scale, j * CELLS * scale];
      for (let y = Math.max(0, cy - far); y < Math.min(h * scale, cy + far); y += 2)
        for (let x = Math.max(0, cx - far); x < Math.min(W, cx + far); x += 2)
          if (on[y * W + x] >= 0) [sum, count] = [sum + deep[y * W + x], count + 1];
      if (count) near[j * n + i] = sum / count;
    }
  for (let ring = 0; ring < 3; ring++) {
    const next = near.slice();
    for (let j = 0; j < m; j++)
      for (let i = 0; i < n; i++) {
        if (!Number.isNaN(near[j * n + i])) continue;
        let [sum, count] = [0, 0];
        for (let b = Math.max(0, j - 1); b <= Math.min(m - 1, j + 1); b++)
          for (let a = Math.max(0, i - 1); a <= Math.min(n - 1, i + 1); a++) {
            const v = near[b * n + a];
            if (!Number.isNaN(v)) [sum, count] = [sum + v, count + 1];
          }
        if (count) next[j * n + i] = sum / count;
      }
    near = next;
  }
  return near.map((v) => (Number.isNaN(v) ? middle : v));
}

/** A body or a piece as it is drawn once taken: its canvas, as big as it may need, and its outline's. */
export class DragPicture {
  readonly cut: Cut;
  readonly canvas: HTMLCanvasElement;
  readonly border: HTMLCanvasElement | null;
  seen: Seen | null = null;
  private side: Cut; // the one of its two the last picture was of
  private readonly over: Arms = new Set();

  constructor(
    readonly of: Picture,
    make: MakeCanvas,
  ) {
    this.cut = this.side = spanned(of);
    const side = this.cut.w * this.cut.scale;
    this.canvas = make(side, side);
    this.border = of.border ? make(side, side) : null;
  }

  /** `rag` as it is now, drawn. */
  paint(rag: Rag): Seen {
    const { cut, of } = this;
    const behind = rag.shows < 0 ? cut.back : null;
    this.side = behind ?? cut;
    const seen = (this.seen = picture(this.side, rag, this.over));
    [cut.ox, cut.oy] = [this.side.ox, this.side.oy];
    paintOn(this.side, seen, behind ? of.stainsBehind : of.stains, this.canvas, this.border);
    return seen;
  }

  /** The name of the part at a place of the world, by up to `miss` samples off its ink: "" a garment's, null none there. */
  partAt(at: V, miss: number): string | null {
    return this.placeAt(at, miss)?.name ?? null;
  }

  /** ... and the T-pose's row that place is on. */
  placeAt(at: V, miss: number): { name: string; row: number } | null {
    const { side: cut, seen } = this;
    if (!seen) return null;
    const [W, H] = [cut.w * cut.scale, cut.h * cut.scale];
    const [u, v] = onMosaic(cut, at).map((q) => q * cut.scale);
    let [best, far, sample] = [-1, miss, 0];
    for (let y = Math.max(0, Math.floor(v) - miss); y <= Math.min(H - 1, v + miss); y++)
      for (let x = Math.max(0, Math.floor(u) - miss); x <= Math.min(W - 1, u + miss); x++) {
        const d = Math.hypot(x - u, y - v);
        if (seen.on[y * W + x] >= 0 && d < far) [far, best, sample] = [d, seen.on[y * W + x], y * W + x];
      }
    if (best < 0) return null;
    const { piece, back } = seen.facets[best];
    const p = cut.pieces[piece];
    return { name: p.name, row: p.y + back[3] * ((sample % W) + 0.5) + back[4] * (Math.floor(sample / W) + 0.5) + back[5] };
  }
}
