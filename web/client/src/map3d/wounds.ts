// The raw ends of a body that lost parts (dismemberment): the parts' pictures trimmed at each cut, and the flesh and the
// bone painted there as stains over the card's own gore (bodies.ts puts them where the parts are, so they hold through
// the fall). A blade cuts clean and a little aslant; a blunt blow tears, and the bone sticks out of both sides.
//
// The shades are the approved prototype's dark reds for plain blood; any other material, or a colour of their own, has
// the same shades of its own ink (bloodied.ts's paletteOf()). Only what bleeds blood has a bone.
import { paletteOf, type StainLook } from "../bloodied";
import type { Cut, Stains } from "./bodies";
import { RIM_PX } from "./cards";
import { BONES, chances, HALF, waistOf, type LostEntry } from "./ragdoll";
import { rgbaOf } from "./vfx/arc";

export const OUT = RIM_PX + 2; // a part's stains reach this far outside it: the rim's
const DRAWN = 8 / 3; // the parts' pixels to one of the fall's units in the portrait the sizes below were settled on
const FLESH = [0x4a0a0a, 0x7a1212, 0x9c1c18, 0x6a0d0d];
const POOL = [0x6a0d0d, 0x7a1212, 0x560a0a, 0x8a1616];
const MIDTONE = 0x7a; // the red of the middle shade: the others are shares of it
const [BONE, MARROW] = [0xe0d3b4, 0xb89a80];
const WIDE = { half: 99, leg: 11, head: 9, arm: 8 }; // half the limb's width at the cut, at most (the torso beside it stays)
const SLANT = { half: 0.7, limb: 0.9 }; // a blade's: from minus half of it to half of it
const [TOOTH, NOTCH, TEETH] = [9, 3, 40]; // a torn edge: this deep, this much of it outwards; so many teeth, two pixels each
const DEEP = 7; // the flesh reaches this far in from the edge
const SPLASH = { clean: 9, torn: 16 }; // the spots past it, this much further
const JUT = 5; // a torn bone sticks out this far
const THICK = 2; // ... and is this thick, on each side of the limb's middle

/** Shades as 0xRRGGBB for that look: the reds given, or the same shares of its own ink. */
function shadesOf(look: StainLook, reds: number[]): number[] {
  if (look.mat === "blood" && !look.colour) return reds;
  const ink = rgbaOf(paletteOf(look).ink).slice(0, 3);
  return reds.map((red) => ink.reduce((c, v) => (c << 8) | Math.min(255, Math.round((v * 255 * (red >> 16)) / MIDTONE)), 0));
}

/** The four shades of a pool of that look. */
export const poolShades = (look: StainLook): number[] => shadesOf(look, POOL);

/** How a cut goes: its slant, and its torn edge's teeth. */
export interface Slash {
  slant: number;
  teeth: number[];
}

/** The parts `off` cut from the figure of `whole`: its pieces trimmed at each cut (HALF, the torso's upper part, a piece
 * more), and their stains with the raw ends over `stains`. `rest`: the T-pose's joints.
 * `slashes`: the cuts made already, of the other side of the body; the new ones are put there. */
export function wounded(whole: Cut, stains: Stains, off: string[], harm: LostEntry[0], look: StainLook, seed: number, rest: Record<string, [number, number]>, slashes = new Map<string, Slash>()): { pieces: Cut["pieces"]; stains: Stains } {
  const pieces = whole.pieces.map((p) => ({ ...p, px: p.px.slice() }));
  const over = stains.map((s) => s.slice());
  const k = whole.size * whole.scale; // the parts' pixels to one of the fall's units
  const g = k / DRAWN;
  const r = chances(seed * 31 + 5);
  const torn = harm === "blunt";
  const bony = look.mat === "blood";
  const flesh = shadesOf(look, FLESH);
  const joints: typeof rest = { ...rest, waist: waistOf(rest) };
  const halved = off.includes(HALF);
  if (halved) {
    // the torso's picture twice, one over the other: each keeps its own side of the cut
    const i = pieces.findIndex((p) => p.name === "torso");
    pieces.splice(i + 1, 0, { ...pieces[i], name: HALF, px: pieces[i].px.slice() });
    over.splice(i + 1, 0, over[i].slice());
  }
  for (const name of off) {
    const kind = name === HALF ? "half" : name === "head" ? "head" : name.endsWith("leg") ? "leg" : "arm";
    const { parent, joint, end } = kind === "half" ? { parent: "torso", joint: "waist", end: "neck" } : BONES[name];
    const holder = halved && parent === "torso" && (kind === "arm" || kind === "head") ? HALF : parent!;
    const [jx, jy] = joints[joint].map((v) => v * k);
    const [ex, ey] = [joints[end][0] * k - jx, joints[end][1] * k - jy];
    const [dx, dy] = [ex / Math.hypot(ex, ey), ey / Math.hypot(ex, ey)];
    const wide = WIDE[kind] * g;
    const { slant, teeth } = slashes.get(name) ?? {
      slant: torn ? 0 : (r() - 0.5) * (kind === "half" ? SLANT.half : SLANT.limb),
      teeth: Array.from({ length: TEETH }, () => (torn ? (r() * TOOTH - NOTCH) * g : 0)),
    };
    slashes.set(name, { slant, teeth });
    const edge = (n: number) => slant * n + teeth[Math.max(0, Math.min(TEETH - 1, Math.floor(n / g / 2) + TEETH / 2))];
    // the part that came off (side 1) keeps what is past the cut, the one it hung from (-1) what is before it
    for (const [who, side] of [[name, 1], [holder, -1]] as const) {
      const i = pieces.findIndex((p) => p.name === who);
      const p = pieces[i];
      const places: [number, number, number, number][] = []; // each pixel, how far past the joint it is and across the limb
      let [lo, hi] = [Infinity, -Infinity]; // the limb's sides at the cut: the joint isn't always at its middle
      for (let v = 0; v < p.h; v++)
        for (let u = 0; u < p.w; u++) {
          if (p.px[v * p.w + u] < 0) continue;
          const [x, y] = [u + 0.5 + p.x - jx, v + 0.5 + p.y - jy];
          const [s, n] = [x * dx + y * dy, y * dx - x * dy];
          if (side < 0 && Math.abs(n) > wide) continue; // the rest of the torso
          places.push([u, v, s, n]);
          if (Math.abs(s) < 3 * g && Math.abs(n) <= wide) [lo, hi] = [Math.min(lo, n), Math.max(hi, n)];
        }
      const middle = lo > hi ? 0 : (lo + hi) / 2;
      const [deep, splash] = [DEEP * g, (torn ? SPLASH.torn : SPLASH.clean) * g];
      for (const [u, v, s, n] of places) {
        const within = (s - edge(n)) * side; // how far inside what is left
        const bone = bony && Math.abs(n - middle) < THICK * g;
        const at = (v + OUT) * (p.w + 2 * OUT) + u + OUT;
        if (within < (bone && torn ? -JUT * g : 0)) p.px[v * p.w + u] = -1;
        else if (bone && within < (torn ? 1 : 3) * g) over[i][at] = (within < -2 * g || r() < 0.75 ? BONE : MARROW) + 1;
        else if (within < deep) over[i][at] = flesh[Math.floor(r() * flesh.length)] + 1;
        else if (within < deep + splash && r() < 0.75 * (1 - (within - deep) / splash)) over[i][at] = flesh[3] + 1;
      }
    }
  }
  return { pieces, stains: over };
}
