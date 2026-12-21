// The flames in 3D (map-3d-vfx), with no three.js: each burning cell of a fire's plan (fire.ts plan(), the flat
// flames' own seeded tongues) sends up its four tongues, standing on the cell and turned to the camera by the mesh,
// as tall as the flat tongue is long (TONGUE_HEIGHT of it) with the flat flicker, leaning LEAN toward the flat
// tongue's direction; a soft glow lies on the cell under them. A burning tile's flames (planStanding()) stand straight
// up at standingHeat(). The tongue's picture is the flame atlas: blocks of a sixteenth of a cell in the flat flames'
// colours (FLAME_STOPS), one frame a step of heat.
import { FLAME_STOPS, GLOW_ALPHA, heat, standingHeat, type Burning } from "../../fire";
import { GLOW, TONGUE, rgbaOf, type Pieces } from "./arc";

export const TONGUE_HEIGHT = 0.7; // a tongue's height: this times the flat tongue's length (cells)
export const TONGUE_WIDTH = 0.45; // its width: this times the flat tongue's width
export const LEAN = 0.35; // its top leans this far off the vertical (radians) toward its flat direction
export const GLOW_LIFT = 0.012; // the glow lies this far over the floor
export const ATLAS_FRAMES = 4; // the atlas's frames: one a step of heat ...
export const ATLAS_W = 8; // ... each this many texels across ...
export const ATLAS_H = 16; // ... and this many up (a sixteenth of a cell at a full tongue's height)
const CORE = 0.25; // the flame's heart: the pale core's colour within this of its axis and its base
const GLOW_INK = rgbaOf(`rgb(${FLAME_STOPS[2].slice(1, 4).join(",")})`); // the flat flames' orange (#f06818)

/** A tongue's height (cells) `local` ms into its cell's burn at heat `k`, phase `phase`, flat length `len`. */
export function tongueHeight(len: number, k: number, local: number, phase: number): number {
  const flicker = Math.sin(local / 45 + phase);
  return TONGUE_HEIGHT * len * (0.45 + 0.55 * k) * (1 + flicker * 0.08);
}

/** The tongues and glows of `b` at `now` (ms on its clock) into `out`, in its cells' order: a cell's glow, then its
 * tongues; nothing for a cell not burning (heat 0). */
export function writeFlames(b: Burning, now: number, out: Pieces): void {
  const t = now - b.start;
  for (const c of b.cells) {
    const local = t - c.d * b.step;
    const k = b.standing ? standingHeat(local) : heat(local);
    if (k <= 0) continue;
    const [cx, cz] = [c.at[0] + 0.5, c.at[1] + 0.5];
    out.push(GLOW, cx, GLOW_LIFT, cz, 1, 0, 1, GLOW_INK[0], GLOW_INK[1], GLOW_INK[2], GLOW_ALPHA * k);
    for (const tg of c.tongues) {
      const flicker = Math.sin(local / 45 + tg.phase);
      const an = c.angle + tg.turn + flicker * 0.12; // its flat direction (x across, z down the map)
      const height = tongueHeight(tg.len, k, local, tg.phase);
      const width = TONGUE_WIDTH * tg.wide * (0.6 + 0.4 * k);
      // its colour's alpha is the flat tongue's; its heat (sz) picks the atlas's frame
      out.push(TONGUE, cx + tg.dx, 0, cz + tg.dy, width, height, k, 1, 1, 1, Math.min(1, tg.alpha * k), an, b.standing ? 0 : LEAN);
    }
  }
}

/** Where tongue `p` (a TONGUE piece of Pieces.get()) has its top: its base, up its height and leaned. */
export function tongueTop(p: number[]): [number, number, number] {
  const [x, , z, , h, , , , , , an, lean] = p;
  return [x + Math.cos(an) * Math.sin(lean) * h, Math.cos(lean) * h, z + Math.sin(an) * Math.sin(lean) * h];
}

/** The flame atlas: ATLAS_FRAMES frames side by side (the coolest first), each a flame of ATLAS_W x ATLAS_H texels
 * in the flat flames' colours, RGBA, its rows from the bottom (the flame's base; a GL texture's first row). A texel's colour is the flat
 * tongue's gradient at its distance from the flame's heart, the heart bigger the hotter the frame. */
export function flameAtlas(): { data: Uint8Array; width: number; height: number } {
  const width = ATLAS_FRAMES * ATLAS_W;
  const data = new Uint8Array(width * ATLAS_H * 4);
  for (let f = 0; f < ATLAS_FRAMES; f++) {
    const hot = 0.55 + (0.45 * f) / (ATLAS_FRAMES - 1);
    for (let y = 0; y < ATLAS_H; y++) {
      const v = (y + 0.5) / ATLAS_H; // 0 at the base, 1 at the tip
      const half = v < 0.2 ? 0.55 + 2.25 * v : Math.pow((1 - v) / 0.8, 0.75); // a teardrop: round below, a point above
      for (let x = 0; x < ATLAS_W; x++) {
        const u = Math.abs(((x + 0.5) / ATLAS_W) * 2 - 1); // 0 on its axis, 1 at its sides
        const i = (y * width + f * ATLAS_W + x) * 4;
        if (u >= half) continue;
        const r = Math.min(1, Math.max(0, Math.max(u / half, v) - CORE) / (1 - CORE) / hot); // a pale heart, then out
        const [cr, cg, cb] = stopAt(r);
        data[i] = cr;
        data[i + 1] = cg;
        data[i + 2] = cb;
        data[i + 3] = 255;
      }
    }
  }
  return { data, width, height: ATLAS_H };
}

/** The flat tongue's colour at `r` of its radius (FLAME_STOPS, between its stops), its alpha left out. */
function stopAt(r: number): [number, number, number] {
  for (let s = 1; s < FLAME_STOPS.length; s++) {
    const [b, ...hi] = FLAME_STOPS[s];
    const [a, ...lo] = FLAME_STOPS[s - 1];
    if (r <= b || s === FLAME_STOPS.length - 1) {
      const k = Math.max(0, Math.min(1, (r - a) / (b - a)));
      return [0, 1, 2].map((j) => Math.round(lo[j] + (hi[j] - lo[j]) * k)) as [number, number, number];
    }
  }
  return [FLAME_STOPS[0][1], FLAME_STOPS[0][2], FLAME_STOPS[0][3]];
}
