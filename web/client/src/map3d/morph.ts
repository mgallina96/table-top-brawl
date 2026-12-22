// The tactical transition (map-3d-tactical-transition): the way between the 3D view and the tactical view (the flat
// map), with no three.js. One number `p` from 0 (the 3D view at rest) to 1 (the tactical view) and a direction: the
// morph from 0 to M (the camera comes down onto the board, what stands folds), then the handoff from M to 1 (the 3D
// canvas fades out over the flat map, the camera held). Toward 3D the same plays backwards.
//
// The camera is one projective camera all the way (a dolly zoom): its pitch goes from TILT to straight down while it
// moves DOLLY times farther and its field narrows, the scales at the look point (the window's centre) moved
// geometrically from the 3D view's to the tactical view's, the principal point (where the look point shows) linearly
// from the canvas's centre to the window centre's place in the tactical layout. Straight down, the floor is parallel
// to the image: its projection is exactly affine, so at M every cell corner lies on the flat map's (cellRect()'s)
// whatever the distance, and no orthographic camera is needed at the end.
import { STALL_MS } from "../player";

export const TILT = 38; // degrees from straight down (the 3D view at rest)
export const FOV = 26; // the 3D camera's vertical field of view, degrees
export const TRANSITION_MS = 480; // the whole transition ...
export const MORPH_MS = 380; // ... its morph ...
export const HANDOFF_MS = 100; // ... and its handoff (the 3D canvas fading over the tactical view)
export const M = MORPH_MS / TRANSITION_MS; // where the morph ends on `p`
export const DOLLY = 8; // the camera ends this many times farther than the 3D view's
export const FADE_FROM = 0.5; // the rings, the tags, the embers, the level beyond the window: they fade past this `e`
const RAD = Math.PI / 180;

/** Where the tactical view draws the window, as the 3D canvas sees it. */
export interface Layout {
  cam: [number, number, number, number]; // the tactical view's window (inside the map): [col, row, cols, rows] of the 3D node's cells
  tactical: [number, number]; // where the flat map's text puts the window's first cell (chars, lines)
  cw: number; // a character's width at the map's zoom (CSS pixels: the flat MapCanvas's metrics)
  lh: number; // a line's height at the zoom
  dpr: number; // the flat canvas's device pixels a CSS pixel
  pr: number; // the 3D canvas's buffer pixels a CSS pixel
  size: [number, number]; // the 3D canvas's buffer (pixels)
  corner: [number, number]; // the flat canvas's corner in the 3D canvas's box (CSS pixels)
}

/** Where the 3D view's camera is at rest: the point it looks at on the floor and its distance. */
export interface Start {
  cx: number;
  cz: number;
  r: number;
}

/** A camera: its pitch from straight down (degrees), its distance, its place, its intrinsics (buffer pixels), its
 * view and projection as 4x4 column-major arrays (three.js's order), its clip planes. */
export interface Pose {
  pitch: number;
  r: number;
  eye: [number, number, number];
  fx: number;
  fy: number;
  px: number;
  py: number;
  near: number;
  far: number;
  view: number[];
  proj: number[];
}

/** The morph's shape: the smoothstep of `p / M` (0 at rest in 3D, 1 at the end of the morph). */
export function ease(p: number): number {
  const t = Math.min(1, Math.max(0, p / M));
  return t * t * (3 - 2 * t);
}

/** Node cell (`c`, `r`)'s box in the tactical view, as MapCanvas.cellRect() computes it (the same rounding, in the
 * flat canvas's device pixels), in the 3D canvas's buffer pixels: [x0, y0, x1, y1]. */
export function tacticalRect(l: Layout, c: number, r: number): [number, number, number, number] {
  const col = l.tactical[0] + 2 * (c - l.cam[0]);
  const line = l.tactical[1] + (r - l.cam[1]);
  const k = l.pr / l.dpr;
  const [ox, oy] = [l.corner[0] * l.pr, l.corner[1] * l.pr];
  return [
    ox + Math.round(col * l.cw * l.dpr) * k,
    oy + Math.round(line * l.lh * l.dpr) * k,
    ox + Math.round((col + 2) * l.cw * l.dpr) * k,
    oy + Math.round((line + 1) * l.lh * l.dpr) * k,
  ];
}

/** The camera at morph shape `e` (ease()) between the 3D view's at rest (`start`) and the tactical view (`l`). */
export function poseAt(e: number, start: Start, l: Layout): Pose {
  const [w, h] = l.size;
  const f0 = h / 2 / Math.tan((FOV / 2) * RAD); // the 3D view's focal length (square pixels)
  const r = start.r * (1 + (DOLLY - 1) * e);
  const a0 = f0 / start.r; // pixels a cell at the look point, 3D ...
  const [ax1, ay1] = [2 * l.cw * l.pr, l.lh * l.pr]; // ... and tactical (across, down)
  const fx = a0 ** (1 - e) * ax1 ** e * r;
  const fy = a0 ** (1 - e) * ay1 ** e * r;
  // where the look point shows in the tactical view (off the window's centre when the camera looks past the map)
  const centre: [number, number] = [
    l.corner[0] * l.pr + (l.tactical[0] + 2 * (start.cx - l.cam[0])) * l.cw * l.pr,
    l.corner[1] * l.pr + (l.tactical[1] + start.cz - l.cam[1]) * l.lh * l.pr,
  ];
  const px = w / 2 + (centre[0] - w / 2) * e;
  const py = h / 2 + (centre[1] - h / 2) * e;
  const pitch = TILT * (1 - e);
  const t = pitch * RAD;
  const eye: [number, number, number] = [start.cx, r * Math.cos(t), start.cz + r * Math.sin(t)];
  // the camera turned about x by t - 90 degrees (looking down -y at t = 0, north up), then moved to `eye`: its view
  // is that turn's transpose applied after the move back
  const [ca, sa] = [Math.sin(t), -Math.cos(t)]; // cos and sin of t - 90 degrees
  const rows = [
    [1, 0, 0],
    [0, ca, sa],
    [0, -sa, ca],
  ];
  const tr = rows.map((row) => -(row[0] * eye[0] + row[1] * eye[1] + row[2] * eye[2]));
  const view = [rows[0][0], rows[1][0], rows[2][0], 0, rows[0][1], rows[1][1], rows[2][1], 0, rows[0][2], rows[1][2], rows[2][2], 0, tr[0], tr[1], tr[2], 1];
  const near = Math.max(0.05, r * 0.05);
  const far = r * 3 + 50;
  const [A, B] = [-(far + near) / (far - near), (-2 * far * near) / (far - near)];
  // pixel u = px + fx xc / d, v = py - fy yc / d (d = -zc), as clip coordinates
  const proj = [(2 * fx) / w, 0, 0, 0, 0, (2 * fy) / h, 0, 0, 1 - (2 * px) / w, (2 * py) / h - 1, A, -1, 0, 0, B, 0];
  return { pitch, r, eye, fx, fy, px, py, near, far, view, proj };
}

/** Where scene point (`x`, `y`, `z`) shows in the 3D canvas's buffer under `pose` (pixels from its top-left). */
export function project(pose: Pose, [w, h]: [number, number], x: number, y: number, z: number): [number, number] {
  const v = pose.view;
  const p = pose.proj;
  const cam = [0, 1, 2].map((i) => v[i] * x + v[4 + i] * y + v[8 + i] * z + v[12 + i]);
  const clip = [0, 1, 3].map((i) => p[i] * cam[0] + p[4 + i] * cam[1] + p[8 + i] * cam[2] + p[12 + i]);
  return [((clip[0] / clip[2] + 1) / 2) * w, ((1 - clip[1] / clip[2]) / 2) * h];
}

/** How the scene looks at progress `p`: the morph's shape, the standing cells' height scale, the shared fade of what
 * belongs to the 3D view alone, how far the level beyond the window is mixed toward the background, and the 3D
 * canvas's opacity (the handoff). */
export interface Fold {
  e: number;
  lift: number;
  fade: number;
  outside: number;
  opacity: number;
}

/** The fold at progress `p`. */
export function foldAt(p: number): Fold {
  const e = ease(p);
  const fade = e <= FADE_FROM ? 1 : Math.max(0, 1 - (e - FADE_FROM) / (1 - FADE_FROM));
  const opacity = p <= M ? 1 : Math.max(0, 1 - (p - M) / (1 - M));
  return { e, lift: 1 - e, fade, outside: 1 - fade, opacity };
}

export type Toward = "tactical" | "3d";

/** The transition's clock: `p` moved by each display frame's gap (at most STALL_MS) toward its end. A reversal keeps
 * `p` and turns back; `hold` (a test's) stops it at M. */
export class Transition {
  p: number;
  dir: 1 | -1;
  private last: number | null = null;

  constructor(toward: Toward) {
    this.dir = toward === "tactical" ? 1 : -1;
    this.p = toward === "tactical" ? 0 : 1;
  }

  get toward(): Toward {
    return this.dir > 0 ? "tactical" : "3d";
  }

  get done(): boolean {
    return this.dir > 0 ? this.p >= 1 : this.p <= 0;
  }

  /** A display frame at `now`: the first one starts the clock (nothing moves), the next ones move `p`. */
  step(now: number, hold = false): void {
    const gap = this.last === null ? 0 : Math.min(STALL_MS, Math.max(0, now - this.last));
    this.last = now;
    const next = Math.min(1, Math.max(0, this.p + (this.dir * gap) / TRANSITION_MS));
    const crosses = (this.p - M) * (next - M) <= 0 && this.p !== M;
    this.p = hold && (crosses || this.p === M) ? M : next;
  }

  /** The other way, from where it is. */
  reverse(): void {
    this.dir = this.dir > 0 ? -1 : 1;
  }

  /** At its end now. */
  finish(): void {
    this.p = this.dir > 0 ? 1 : 0;
  }

  /** The hook's text: `toward,p` (p to three places). */
  hook(): string {
    return `${this.toward},${this.p.toFixed(3)}`;
  }
}
