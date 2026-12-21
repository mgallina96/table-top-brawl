// The patterns on the 3D view's sides (web-map-3d): a short list, each drawn as a FACE_PX square in a shape's own
// colours (its tile's fg on its bg), side by side on one canvas, so every side of the map is one texture. A tileset
// names one by its tile's `face` (schema.FACES lists the same names); a new pattern is code here.
import type { MakeCanvas } from "../ground";
import type { Shape } from "./solids";

export const FACE_PX = 64; // a pattern's side in pixels
export const FACES = ["brick", "stone", "plank", "rib", "cone", "felt", "plain"] as const;
export type Face = (typeof FACES)[number];

const S = FACE_PX;

const DRAW: Record<Face, (g: CanvasRenderingContext2D, fg: string) => void> = {
  brick(g) {
    for (let r = 0; r < 6; r++)
      for (let c = -1; c < 3; c++) {
        g.globalAlpha = 0.55 + 0.1 * ((r * 7 + c * 3 + 9) % 3);
        g.fillRect(c * 32 + (r % 2 ? 16 : 0) + 1, r * 10.67 + 1, 30, 8.6);
      }
  },
  stone(g) {
    for (let r = 0; r < 3; r++)
      for (let c = -1; c < 2; c++) {
        g.globalAlpha = 0.4 + 0.12 * ((r * 5 + c * 3 + 9) % 3);
        g.fillRect(c * 64 + (r % 2 ? 32 : 0) + 1, r * 21.33 + 1, 62, 19.3);
      }
  },
  plank(g) {
    for (let c = 0; c < 4; c++) {
      g.globalAlpha = 0.4 + 0.12 * (c % 3);
      g.fillRect(c * 16 + 1, 0, 14, S);
    }
  },
  rib(g) {
    for (let c = 0; c < 8; c++) {
      g.globalAlpha = c % 2 ? 0.35 : 0.7;
      g.fillRect(c * 8, 0, 8, S);
    }
  },
  cone(g, fg) {
    g.globalAlpha = 0.6;
    for (const [y, r] of [
      [18, 10],
      [44, 17],
    ])
      for (const [k, ink] of [
        [1, fg],
        [0.5, "#000"],
      ] as const) {
        g.fillStyle = ink;
        g.beginPath();
        g.arc(32, y, r * k, 0, 7);
        g.fill();
      }
  },
  felt(g) {
    g.fillStyle = "#5a3a1e";
    g.fillRect(0, 0, S, 22);
    g.fillStyle = "#1a120a";
    g.fillRect(0, 22, S, 42);
  },
  plain(g) {
    g.globalAlpha = 0.55;
    g.fillRect(0, 0, S, S);
  },
};

/** The face a shape names (an unknown one: plain). */
export function faceOf(name: string): Face {
  return (FACES as readonly string[]).includes(name) ? (name as Face) : "plain";
}

/** Every shape's sides' pattern, shape k's square the k-th from the left, on one canvas. */
export function faceAtlas(shapes: Shape[], make: MakeCanvas): HTMLCanvasElement {
  const canvas = make(S * Math.max(1, shapes.length), S);
  const g = canvas.getContext("2d")!;
  shapes.forEach(([, , face, fg, bg], k) => {
    g.save();
    g.translate(S * k, 0);
    g.beginPath();
    g.rect(0, 0, S, S);
    g.clip();
    g.globalAlpha = 1;
    g.fillStyle = bg;
    g.fillRect(0, 0, S, S);
    g.fillStyle = fg;
    DRAW[faceOf(face)](g, fg);
    g.restore();
  });
  return canvas;
}

/** A side's place `u` (0..1 across it) on shape `k`'s square of an atlas of `n` (a hair in from its edges: the
 * squares beside it never bleed in). */
export function atlasU(k: number, n: number, u: number): number {
  return (k + 0.01 + 0.98 * u) / Math.max(1, n);
}
