// The gore effects (gore-effects): how the web client draws the gore marks and fields when the map's `gore` flag is
// on. The marks are made by the engine whatever the flag (marks.py), so a fight replays the same; the flag only
// decides what is drawn here. With it off, ground.ts draws today's kinds exactly as before and nothing of these.
// The shapes, sizes and timings are the prototype's (openspec/changes/gore-effects/prototype/gore-preview.html): a
// lump's clot or splat, a blade's cast-off swooshes, a stab's three spurts, a fall's splat, smears, tracked blots,
// splash drops, debris bits, a char patch, the smudges a struggle pushes out of a pool. Each plan is a pure function
// of the mark's seed, so every viewer draws the same; a fresh mark (made by the change shown) animates in, an older
// one is drawn as it landed. Heat dries blood fast and blackens it, cold slows it (envOf()); a pool next to water
// feeds clouds into it for as long as it lies there (cloudsAt()).

/** A mark's gore fields on the wire (its ground entry's 11th element): none of them on most marks. */
export interface GoreFields {
  cut?: string;
  over?: number;
  share?: number; // a spray's: the hit's damage over the target's max HP (a harder blow draws more blood)
  gore?: string;
  left?: number;
  tone?: string;
}
/** What the gore shapes need of the map: the flag, the raised, burning, cold and water cells ("col,row"). */
export interface GoreScene {
  on: boolean;
  overkill?: boolean; // the `gore_overkill` flag: past today's caps an overkill's effects go on growing (RAISED)
  raised: Set<string>;
  heat: Set<string>; // the flame cells and the cells round them (a blood mark there dries fast)
  cold: Set<string>;
  water: Set<string>;
}
export type RGB = [number, number, number];
type G = CanvasRenderingContext2D;
type Pt = [number, number];

// `stain` (map-effects: blood on a partial cover) is never drawn on the floor, only as the cover glyph's (bloodied.ts)
export const GORE_KINDS = new Set(["lumps", "smear", "track", "splash", "splat", "debris", "charred", "smudge", "stain"]);
export const HEAT_RATE = 6; // blood by a fire dries this many times faster ...
export const CHAR: RGB = [0x24, 0x0e, 0x0a]; // ... toward this
export const COLD_RATE = 0.1; // and on a cold cell this many times as fast
export const LUMP_SHARE = 0.25; // the engine's: lumps are thrown from this share of max HP past the line
export const LUMP_FLIGHT_S = 0.4; // a fresh lump's flight
export const SPURT_GAP_S = 0.17; // a stab's three spurts, this far apart
export const SPURT_FLIGHT_S = 0.3;
export const SWOOSH_S = 0.2; // a cast-off sweeps in over this
export const CONE_LAND_S = 0.25; // a spray's cone drops land (ground.ts spray()) ...
export const SPLASH_LAND_S = 0.2; // ... a splash's drops ...
export const SPLAT_LAND_S = 0.12; // ... the drops at a splat's spikes' tips ...
export const DEBRIS_LAND_S = 0.25; // ... and debris's bits, this long after their mark's birth
export const EMBERS_S = 2; // a fresh char's embers die out over this
export const SOURCE_EVERY_S = 0.9; // a pool by the water adds a cloud this often ...
export const CLOUD_LIFE_S = 5.5; // ... each living this long ...
export const CLOUDS_MAX = 6; // ... and at most this many alive at once
const WATER_RGB: RGB = [27, 49, 61];
const TAU = Math.PI * 2;

// the materials (a sheet's `gore`): fresh and dried; oil and ichor take a sheet's own blood colour when it has one
export const MATERIALS: Record<string, [RGB, RGB]> = {
  ichor: [
    [0x4f, 0x8a, 0x22],
    [38, 72, 18],
  ],
  oil: [
    [44, 44, 48],
    [18, 18, 20],
  ],
  bone: [
    [214, 204, 180],
    [196, 186, 164],
  ],
  ash: [
    [96, 92, 88],
    [74, 71, 68],
  ],
};

const ease = (t: number) => 1 - Math.pow(1 - t, 3);
const clamp01 = (t: number) => Math.max(0, Math.min(1, t));
const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
const rgb = (c: RGB, alpha?: number) => (alpha === undefined ? `rgb(${c.join(",")})` : `rgba(${c.join(",")},${alpha})`);

export function circ(g: G, x: number, y: number, r: number): void {
  if (r <= 0) return;
  g.beginPath();
  g.arc(x, y, r, 0, TAU);
  g.fill();
}

export function oval(g: G, x: number, y: number, rx: number, ry: number, rot: number): void {
  if (rx <= 0 || ry <= 0) return;
  g.beginPath();
  g.ellipse(x, y, rx, ry, rot, 0, TAU);
  g.fill();
}

/** The scene's cells as a set of "col,row". */
const keyed = (cells: [number, number][]) => new Set(cells.map(([c, r]) => `${c},${r}`));

/** The gore scene of a map: its flag, raised cells, the cells within one of a flame cell, its cold and water cells. */
export function sceneOf(on: boolean, raised: [number, number][], flames: [number, number][], cold: [number, number][], water: [number, number][], overkill = false): GoreScene {
  const heat = new Set<string>();
  for (const [c, r] of flames) for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) heat.add(`${c + dx},${r + dy}`);
  return { on, overkill: on && overkill, raised: keyed(raised), heat, cold: keyed(cold), water: keyed(water) };
}

export const NO_GORE: GoreScene = sceneOf(false, [], [], [], []);

/** Where a blood mark on `col`, `row` dries: by a fire (heat), on a cold cell (cold), or as usual (""). */
export function envOf(scene: GoreScene, col: number, row: number): "heat" | "cold" | "" {
  if (!scene.on) return "";
  const k = `${col},${row}`;
  if (scene.cold.has(k)) return "cold";
  return scene.heat.has(k) ? "heat" : "";
}

/** The gore fields of a mark on the wire (an old server's ten-element mark: none). */
export function fieldsOf(m: readonly unknown[]): GoreFields {
  const f = m[10];
  return f && typeof f === "object" ? (f as GoreFields) : {};
}

// ------------------------------------------------------------------------------------------------ the caps

/** Where the overkill's effects stop growing (overkill-unbound), each in its own formula's terms. Only these bounds
 * differ between the flag on and off, so whatever is within CAPS is drawn alike with either. */
export interface Caps {
  lumps: number; // lumpCount()'s k (over: 0.25 + 0.75 k)
  over: number; // what sprayScale() adds to 1 (over: a 2.5th of it)
  heavy: number; // heavyScale()'s way to HEAVY_FULL, 1 being there (share: 0.25 + 1.25 of it)
}
export const CAPS: Caps = { lumps: 1, over: 1.6, heavy: 1 }; // over 1 and 0.64, share 1.5
export const RAISED: Caps = { lumps: 19 / 3, over: 4, heavy: 2 }; // over 5 and 1.6, share 2.75
export const capsOf = (scene: GoreScene): Caps => (scene.on && scene.overkill ? RAISED : CAPS);
export const CONE_FLAT = 5.2; // a cone's scale at CAPS (2.6 x 2): past it the reach grows only by its cube root

/** How far a cone of scale `big` reaches, as a scale: `big` up to CONE_FLAT, then flattening (its count doesn't). */
export const coneReach = (big: number) => (big <= CONE_FLAT ? big : CONE_FLAT * Math.cbrt(big / CONE_FLAT));

const within = (t: number, most: number) => Math.max(0, Math.min(most, t));

// ------------------------------------------------------------------------------------------------ lumps

/** How far past LUMP_SHARE a kill `over` past the line is: 0 there, 1 at a whole max HP, at most `caps.lumps`. */
const lumpGrowth = (over: number, caps: Caps) => within((over - LUMP_SHARE) / (1 - LUMP_SHARE), caps.lumps);
/** How many lumps a kill `over` past the line throws, `u` in [-1, 1] the mark's own give or take: 2 to 10, to 36 at
 * the RAISED caps. */
export function lumpCount(over: number, u: number, caps = CAPS): number {
  return Math.max(2, Math.round(3 + 5 * lumpGrowth(over, caps) + 1.5 * u));
}

export interface Lump {
  x: number; // where it lands
  y: number;
  r: number;
  ang: number; // its throw
  style: "clot" | "splat";
}

export const LUMP_FAT = 2; // a lump, this many times the prototype's: smaller, the mosaic left a few specks
export const LUMP_NEAR = 0.55; // a lump lands this far from the body at least (past the pool's edge) ...
export const LUMP_FAR = 1.3; // ... and this far at most, in cells, at CAPS ...
const LUMP_EXTENT = 0.93; // ... a splat's farthest spike, from where it landed

/** How much farther past LUMP_NEAR the lumps land than at CAPS: 1 there and under, then the root of their growth. */
const lumpThrow = (over: number, caps: Caps) => Math.sqrt(Math.max(1, lumpGrowth(over, caps)));

/** How many cells past its own a `lumps` mark's lumps may reach (lumpPlan()'s farthest, drawn whole). */
export const lumpReach = (over: number, caps = CAPS) => Math.ceil(LUMP_NEAR + (LUMP_FAR - LUMP_NEAR) * lumpThrow(over, caps) + LUMP_EXTENT - 0.5);

/** A `lumps` mark's lumps: `u` first from the seed, then each lump thrown away from `c` along `dir`, LUMP_NEAR to
 * LUMP_FAR cells, farther past today's cap. */
export function lumpPlan(r: () => number, c: Pt, dir: Pt, over: number, caps = CAPS): { u: number; lumps: Lump[] } {
  const u = r() * 2 - 1;
  const base = dir[0] || dir[1] ? Math.atan2(dir[1], dir[0]) : r() * TAU;
  const far = lumpThrow(over, caps);
  const lumps = Array.from({ length: lumpCount(over, u, caps) }, (): Lump => {
    const ang = base + (r() - 0.5) * 1.6;
    const dist = LUMP_NEAR + r() * (LUMP_FAR - LUMP_NEAR) * far;
    return { x: c[0] + Math.cos(ang) * dist, y: c[1] + Math.sin(ang) * dist, r: (0.11 + r() * 0.07) * LUMP_FAT, ang, style: r() < 0.5 ? "splat" : "clot" };
  });
  return { u, lumps };
}

/** A clot's or a splat's dark and pale inks (ichor's are green). */
function lumpInks(mat: string): [string, string, string] {
  return mat === "ichor" ? ["rgb(30,58,14)", "rgb(160,176,84)", "rgb(160,176,84)"] : ["rgb(62,6,9)", "rgb(140,64,60)", "rgb(150,78,72)"];
}

/** A lump's own colour by its material (a machine's bolts, bone's chips, ash); none: its blood's ink. */
export const LUMP_INK: Record<string, string> = { oil: "rgb(124,128,134)", bone: "rgb(222,212,188)", ash: "rgb(82,79,76)" };

/** One lump at its place on `g` (`k` its size so far), in `ink` and its material's look (on the floor, and on a wall
 * in 3D: map3d/stains.ts). */
export function drawLump(g: G, l: Lump, x: number, y: number, k: number, ink: string, mat: string, r: () => number): void {
  const [dark, pale, core] = lumpInks(mat);
  if (mat === "oil") {
    g.fillStyle = LUMP_INK.oil; // a machine's: bolts and bits of plate
    const w = l.r * 1.3 * k;
    g.fillRect(x - w / 2, y - w / 2, w, w * (0.6 + r() * 0.6));
    return;
  }
  if (mat === "bone") {
    g.fillStyle = LUMP_INK.bone;
    oval(g, x, y, l.r * 1.1 * k, l.r * 0.42 * k, r() * TAU);
    return;
  }
  if (mat === "ash") {
    g.fillStyle = LUMP_INK.ash;
    for (let i = 0; i < 4; i++) circ(g, x + (r() - 0.5) * l.r * 2, y + (r() - 0.5) * l.r * 2, l.r * 0.35 * k);
    return;
  }
  g.fillStyle = ink;
  if (l.style === "splat") {
    // flattened where it landed: a skid along the throw, spikes, a ragged chunk
    const [ux, uy, rr] = [Math.cos(l.ang), Math.sin(l.ang), l.r * 1.35];
    for (let i = 0; i < 6; i++) {
      const t = -0.4 + i * 0.35;
      circ(g, x + ux * t * rr, y + uy * t * rr, rr * (0.62 - i * 0.07) * k);
    }
    for (let i = 0; i < 7; i++) {
      const sa = l.ang + Math.PI + (r() - 0.5) * 4.2;
      const len = rr * (0.7 + r() * 0.9) * k;
      oval(g, x + Math.cos(sa) * len * 0.55, y + Math.sin(sa) * len * 0.55, len * 0.5, rr * 0.1, sa);
      circ(g, x + Math.cos(sa) * (len + rr * 0.2), y + Math.sin(sa) * (len + rr * 0.2), rr * 0.1 * k);
    }
    g.fillStyle = dark;
    for (let i = 0; i < 5; i++) circ(g, x + ux * rr * 0.25 + (r() - 0.5) * rr * 0.6, y + uy * rr * 0.25 + (r() - 0.5) * rr * 0.45, rr * (0.18 + r() * 0.16) * k);
    g.fillStyle = pale;
    circ(g, x + ux * rr * 0.3 + (r() - 0.5) * rr * 0.3, y + uy * rr * 0.3, rr * 0.12 * k);
    return;
  }
  // a clot: a little blood under it, a dark lobe, a paler core
  circ(g, x + (r() - 0.5) * l.r * 2, y + l.r * 0.9, l.r * 0.5 * k);
  g.fillStyle = dark;
  for (let i = 0; i < 3; i++) circ(g, x + (r() - 0.5) * l.r, y + (r() - 0.5) * l.r * 0.7, l.r * (0.6 + r() * 0.4) * k);
  g.fillStyle = core; // big enough to keep a paler character of its own in the mosaic, not averaged into the dark
  circ(g, x - l.r * 0.15, y - l.r * 0.15, l.r * 0.5 * k);
}

/** The ink of what only the lumps' own pieces are wanted of. */
export const NO_INK = "rgba(0,0,0,0)";

/** A `lumps` mark: its lumps flying out from `c` and landing within LUMP_FLIGHT_S when fresh, landed otherwise
 * (`airborne`, the 3D view's: none drawn before they land, the scene flies them). */
export function lumps(seed: number, rng: (s: number) => () => number, c: Pt, dir: Pt, over: number, ink: (age: number) => string, mat: string, caps = CAPS, airborne = false) {
  const { lumps: plan } = lumpPlan(rng(seed), c, dir, over, caps);
  return (g: G, age: number) => {
    const t = clamp01(age / LUMP_FLIGHT_S);
    if (airborne && t < 1) return;
    const p = ease(t);
    plan.forEach((l, i) => {
      const r = rng(seed + 31 * (i + 1));
      const [x, y] = [lerp(c[0], l.x, p), lerp(c[1], l.y, p)];
      drawLump(g, l, x, y, t < 1 ? 0.5 + 0.5 * p : 1, ink(age), mat, r);
    });
  };
}

// ------------------------------------------------------------------------------------------------ sprays

/** The struck fighter's cell centre for a spray drawn on `c` along `dir`: the cell behind them unless it is raised
 * (then the spray lies on their own cell). */
export function targetOf(c: Pt, dir: Pt, raised: Set<string>): Pt {
  if (!dir[0] && !dir[1]) return c;
  const ahead = `${Math.floor(c[0]) + dir[0]},${Math.floor(c[1]) + dir[1]}`;
  return raised.has(ahead) ? c : [c[0] - dir[0], c[1] - dir[1]];
}

export interface Drop {
  x: number;
  y: number;
  r: number;
  h: number; // its heading (radians)
  t: number; // when along its run it shows (0 to 1)
}

/** How much bigger a spray's blood is for a blow taking `share` of the target's max HP: 1 up to a quarter (the
 * prototype's look), then growing to HEAVY_MAX at a blow of HEAVY_FULL times their max HP (5 at 2.75 times, RAISED). */
export const HEAVY_FULL = 1.5;
export const HEAVY_MAX = 3;
export const CUT_FAT = 2; // a cut's drops and splats, this many times the prototype's: thinner, the mosaic drops them
export const heavyScale = (share: number | undefined, caps = CAPS) =>
  1 + (HEAVY_MAX - 1) * within(((share ?? 0) - 0.25) / (HEAVY_FULL - 0.25), caps.heavy);

/** A blade's cast-off: three small splats on the target, two swooshes of drops from its edge bending to one side.
 * `big` (heavyScale()) adds swooshes and splats, lengthens the swooshes and fattens the drops; at 1 it is exactly the
 * prototype's (the extra ones are drawn from the seed after it). */
export function castoffPlan(r: () => number, target: Pt, dir: Pt, big = 1): { splats: [number, number, number][]; swooshes: Drop[][] } {
  const base = dir[0] || dir[1] ? Math.atan2(dir[1], dir[0]) : r() * TAU;
  const side = r() < 0.5 ? 1 : -1;
  const fat = Math.sqrt(big) * CUT_FAT;
  const splat = (spread: number): [number, number, number] => [target[0] + (r() - 0.5) * spread, target[1] + (r() - 0.5) * spread, (0.05 + r() * 0.04) * fat];
  const splats = Array.from({ length: 3 }, () => splat(0.18));
  const swoosh = (k: number, wide: number) => {
    const a0 = base + (r() - 0.5) * wide + side * k * 0.3;
    const bend = side * (1.3 + r() * 1.1);
    const len = (0.5 + r() * 0.35) * (1 + 0.45 * (big - 1));
    const n = Math.round((6 + Math.floor(r() * 3)) * (1 + 0.5 * (big - 1)));
    let [x, y] = [target[0] + Math.cos(a0) * 0.18, target[1] + Math.sin(a0) * 0.18];
    const drops: Drop[] = [];
    for (let i = 0; i < n; i++) {
      const t = i / n;
      const h = a0 + bend * t;
      x += Math.cos(h) * (len / n);
      y += Math.sin(h) * (len / n);
      const skip = r() < 0.18;
      const rr = (0.05 * (1 - t * 0.6) + r() * 0.012) * fat;
      if (!skip) drops.push({ x, y, r: rr, h, t });
    }
    return drops;
  };
  const swooshes = Array.from({ length: 2 }, (_, k) => swoosh(k, 0.4));
  const more = Math.round(2 * (big - 1)); // a heavier blow: up to four more swooshes, fanned wider, and more splats
  for (let k = 0; k < more; k++) swooshes.push(swoosh(k + 2, 1.6));
  for (let k = 0; k < Math.round(3 * (big - 1)); k++) splats.push(splat(0.5));
  return { splats, swooshes };
}

/** When drop `d` of swoosh `k` of a cast-off has landed (s from its mark's birth): castoff() draws it whole from then. */
export const swooshLand = (k: number, d: Drop) => (k % 2) * 0.05 + d.t * (SWOOSH_S - 0.06) + 0.05;

/** A blade's cast-off drawn at `age`; `airborne` (the 3D view's): each swoosh drop only once landed, whole. */
export function castoff(r: () => number, target: Pt, dir: Pt, ink: (age: number) => string, big = 1, airborne = false) {
  const plan = castoffPlan(r, target, dir, big);
  return (g: G, age: number) => {
    g.fillStyle = ink(age);
    for (const [x, y, rr] of plan.splats) circ(g, x, y, rr * ease(clamp01(age / 0.1)));
    plan.swooshes.forEach((drops, k) => {
      for (const d of drops) {
        if (airborne && age < swooshLand(k, d)) continue;
        const show = ease(clamp01((age - (k % 2) * 0.05 - d.t * (SWOOSH_S - 0.06)) / 0.05));
        if (show > 0) oval(g, d.x, d.y, d.r * 1.7 * show, d.r * show, d.h);
      }
    });
  };
}

/** A stab's fountain: a small splat on the target, then three spurts SPURT_GAP_S apart whose drops land 0.35 to 0.7
 * cell ahead along `dir`, in a narrow band. `big` (heavyScale()) adds drops to each spurt, carries them farther and
 * fattens them; at 1 it is exactly the prototype's. */
export function stabPlan(r: () => number, target: Pt, dir: Pt, big = 1): { splat: [number, number, number][]; spurts: Drop[][] } {
  const base = dir[0] || dir[1] ? Math.atan2(dir[1], dir[0]) : r() * TAU;
  const [ux, uy] = [Math.cos(base), Math.sin(base)];
  const fat = Math.sqrt(big) * CUT_FAT;
  const reach = 1 + 0.4 * (big - 1);
  const splat = Array.from({ length: 3 }, (): [number, number, number] => [target[0] + ux * 0.1 + (r() - 0.5) * 0.12, target[1] + uy * 0.1 + (r() - 0.5) * 0.12, (0.05 + r() * 0.05) * fat]);
  const spurts = Array.from({ length: 3 }, (_, pulse) =>
    Array.from({ length: Math.round(5 * (1 + 0.6 * (big - 1))) }, (): Drop => {
      const h = base + (r() - 0.5) * 0.35;
      const dist = Math.max(0.35, 0.4 + r() * 0.3 - pulse * 0.04) * reach;
      return { x: target[0] + Math.cos(h) * dist, y: target[1] + Math.sin(h) * dist, r: (0.025 + r() * 0.022) * fat, h, t: pulse * SPURT_GAP_S };
    }),
  );
  return { splat, spurts };
}

/** Where a stab's spurts leave from: 0.12 of a cell ahead of the target's centre along `dir`. */
export const spurtFrom = (target: Pt, dir: Pt): Pt => [target[0] + Math.cos(Math.atan2(dir[1], dir[0])) * 0.12, target[1] + Math.sin(Math.atan2(dir[1], dir[0])) * 0.12];

/** A stab's fountain drawn at `age`; `airborne` (the 3D view's): each spurt's drop only once landed. */
export function fountain(r: () => number, target: Pt, dir: Pt, ink: (age: number) => string, big = 1, airborne = false) {
  const plan = stabPlan(r, target, dir, big);
  const from = spurtFrom(target, dir);
  return (g: G, age: number) => {
    g.fillStyle = ink(age);
    for (const [x, y, rr] of plan.splat) circ(g, x, y, rr * ease(clamp01(age / 0.1)));
    for (const spurt of plan.spurts)
      for (const d of spurt) {
        const t = (age - d.t) / SPURT_FLIGHT_S;
        if (t <= 0 || (airborne && t < 1)) continue;
        const k = clamp01(t);
        const lift = k < 1 ? 4 * 0.25 * k * (1 - k) : 0; // the arc up and down, drawn as a rise on the map
        circ(g, lerp(from[0], d.x, k), lerp(from[1], d.y, k) - lift, d.r * (k < 1 ? 0.8 : 1));
      }
  };
}

/** The overkill's scaling of a spray's drop count and reach. */
export const sprayScale = (over: number, caps = CAPS) => 1 + Math.min(caps.over, 2.5 * over);

/** The scale of a spray mark's cone: the overkill's and half of the blow's weight; each stops at its own cap. */
export const coneScale = (f: GoreFields, caps = CAPS) => (f.over ? sprayScale(f.over, caps) : 1) * (1 + 0.5 * (heavyScale(f.share, caps) - 1));

/** The way a raised cell's side looks (web-map-3d's sides: `x,z,s|n|e|w`). */
export type Facing = "n" | "s" | "e" | "w";
/** Where a way stopped at a raised cell: that cell, and its side the way crossed into it. */
export interface Edge {
  cell: Pt;
  face: Facing;
}

/** The farthest floor point from (x0, y0) toward (x1, y1), and the raised cell that stopped it with the side it crossed
 * (null: none did). A change of column is the cell's west side (moving east) or east side, a change of row its north
 * or south side; a corner crossing (both at once) takes the axis the way moves along more. A cell is looked up once,
 * when the way enters it: the cone of a huge kill asks this for hundreds of long flights a frame. */
export function edgeOf(x0: number, y0: number, x1: number, y1: number, raised: Set<string>): [number, number, Edge | null] {
  const d = Math.hypot(x1 - x0, y1 - y0);
  const n = Math.max(1, Math.ceil(d / 0.02));
  if (!raised.size) return [x1, y1, null];
  let [lx, ly, cx, cy] = [x0, y0, Math.floor(x0), Math.floor(y0)];
  let entered = false; // the first step is looked up even in the way's own cell (as it always was)
  for (let i = 1; i <= n; i++) {
    const [x, y] = [lerp(x0, x1, i / n), lerp(y0, y1, i / n)];
    const [fx, fy] = [Math.floor(x), Math.floor(y)];
    if ((!entered || fx !== cx || fy !== cy) && raised.has(`${fx},${fy}`)) {
      const across = fx !== cx && (fy === cy || Math.abs(x1 - x0) >= Math.abs(y1 - y0));
      const face: Facing = across ? (fx > cx ? "w" : "e") : fy > cy ? "n" : "s";
      return [lx, ly, { cell: [fx, fy], face }];
    }
    entered = true;
    [cx, cy] = [fx, fy];
    [lx, ly] = [x, y];
  }
  return [x1, y1, null];
}

/** The farthest floor point from (x0, y0) toward (x1, y1): whether a raised cell stopped it (edgeOf()'s). */
export function toEdge(x0: number, y0: number, x1: number, y1: number, raised: Set<string>): [number, number, boolean] {
  const [x, y, edge] = edgeOf(x0, y0, x1, y1, raised);
  return [x, y, edge !== null];
}

// ------------------------------------------------------------------------------------------------ floor marks

/** A smear: five streaky strokes from the previous cell's centre (`c` less `dir`) to this one's. */
export function smear(r: () => number, c: Pt, dir: Pt, ink: (age: number) => string) {
  const [x0, y0, x1, y1] = [c[0] - dir[0], c[1] - dir[1] + 0.05, c[0], c[1] + 0.05];
  const L = Math.hypot(x1 - x0, y1 - y0) || 1;
  const [nx, ny] = [-(y1 - y0) / L, (x1 - x0) / L];
  const strokes = Array.from({ length: 5 }, (_, i) => {
    const s = i - 2;
    return { o: s * 0.07, alpha: s === 0 ? 0.2 + r() * 0.5 : 0.45 + r() * 0.55, w: s === 0 ? 0.1 : 0.025 + r() * 0.045 };
  });
  return (g: G, age: number) => {
    const p = ease(clamp01(age / 0.15));
    g.strokeStyle = ink(age);
    g.lineCap = "round";
    for (const s of strokes) {
      g.globalAlpha = s.alpha;
      g.lineWidth = s.w;
      g.beginPath();
      g.moveTo(x0 + nx * s.o, y0 + ny * s.o);
      g.lineTo(lerp(x0, x1, p) + nx * s.o, lerp(y0, y1, p) + ny * s.o);
      g.stroke();
    }
    g.globalAlpha = 1;
  };
}

/** Tracked blood: two to four shapeless blots, fainter the less is `left` on the feet (4 to 1). */
export function track(r: () => number, c: Pt, left: number, ink: (age: number) => string) {
  const at: Pt = [c[0] + (r() - 0.5) * 0.3, c[1] + 0.1 + (r() - 0.5) * 0.25];
  const blots = Array.from({ length: 2 + Math.floor(r() * 3) }, () => [at[0] + (r() - 0.5) * 0.16, at[1] + (r() - 0.5) * 0.12, 0.04 + r() * 0.06]);
  const alpha = 0.3 + (0.7 * clamp01(left)) / 4;
  return (g: G, age: number) => {
    g.globalAlpha = Math.min(1, alpha);
    g.fillStyle = ink(age);
    for (const [x, y, rr] of blots) circ(g, x, y, rr * ease(clamp01(age / 0.1)));
    g.globalAlpha = 1;
  };
}

/** A pool's centre on cell `c` (its lobes lie a little low on the cell). */
export const poolCentre = (c: Pt): Pt => [c[0], c[1] + 0.05];

/** A splash's ring of drops round its pool's centre `o`: each drop's angle, distance and radius. */
export function splashPlan(r: () => number, c: Pt): { o: Pt; drops: [number, number, number][] } {
  const o = poolCentre(c);
  const drops = Array.from({ length: 6 + Math.floor(r() * 3) }, (): [number, number, number] => {
    const a = r() * TAU;
    return [a, 0.58 + r() * 0.22, 0.035 + r() * 0.03];
  });
  return { o, drops };
}

/** Where a splash's drop (splashPlan()'s) is `p` of the way out (1: landed). */
export const splashAt = (o: Pt, [a, d]: [number, number, number], p: number): Pt => [o[0] + Math.cos(a) * d * (0.4 + 0.6 * p), o[1] + Math.sin(a) * d * 0.7 * (0.4 + 0.6 * p)];

/** A splash: six to eight drops in a ring just outside the cell's pool, flicked out within SPLASH_LAND_S; `airborne`
 * (the 3D view's): drawn only once landed. */
export function splash(r: () => number, c: Pt, ink: (age: number) => string, airborne = false) {
  const { o, drops } = splashPlan(r, c);
  return (g: G, age: number) => {
    if (airborne && age < SPLASH_LAND_S) return;
    const p = ease(clamp01(age / SPLASH_LAND_S));
    g.fillStyle = ink(age);
    for (const drop of drops) {
      const [x, y] = splashAt(o, drop, p);
      circ(g, x, y, drop[2]);
    }
  };
}

/** A fall's splat: its disc's centre `o`, and its ten spikes' angles and lengths. */
export function splatPlan(r: () => number, c: Pt): { o: Pt; spikes: [number, number][] } {
  const o: Pt = [c[0], c[1] + 0.05];
  const spikes = Array.from({ length: 10 }, (_, i): [number, number] => [(i / 10) * TAU + (r() - 0.5) * 0.4, 0.35 + r() * 0.45]);
  return { o, spikes };
}

export const SPLAT_TIP = 0.035; // the drop at a splat's spike's tip: its radius, landed

/** Where the drop at the tip of a splat's spike `len` long at angle `a` lies. */
export const splatTip = (o: Pt, a: number, len: number): Pt => [o[0] + Math.cos(a) * (len + 0.07), o[1] + Math.sin(a) * (len + 0.07)];

/** A fall's splat: a disc with ten spikes all round and a drop at each tip, spreading in SPLAT_LAND_S; `airborne`
 * (the 3D view's): the tips' drops only once landed. */
export function splat(r: () => number, c: Pt, ink: (age: number) => string, airborne = false) {
  const { o, spikes } = splatPlan(r, c);
  return (g: G, age: number) => {
    const k = ease(clamp01(age / SPLAT_LAND_S));
    g.fillStyle = ink(age);
    circ(g, o[0], o[1], 0.22 * k);
    for (const [a, l] of spikes) {
      const len = l * k;
      oval(g, o[0] + (Math.cos(a) * len) / 2, o[1] + (Math.sin(a) * len) / 2, len / 2, 0.045, a);
      if (airborne && age < SPLAT_LAND_S) continue;
      const [x, y] = splatTip(o, a, len);
      circ(g, x, y, SPLAT_TIP * k);
    }
  };
}

/** Debris's bits: its two tones, and each bit landed (its corner, width and height in cells, 1 when dark). */
export function debrisPlan(r: () => number, c: Pt, tone?: string): { light: RGB; dark: RGB; bits: [number, number, number, number, number][] } {
  const own = tone ? hexRgb(tone) : null;
  const [light, dark]: [RGB, RGB] = own ? [own, own.map((v) => Math.round(v * 0.72)) as RGB] : [[96, 110, 100], [70, 82, 74]];
  const bits = Array.from({ length: 12 + Math.floor(r() * 6) }, (): [number, number, number, number, number] => {
    const a = r() * TAU;
    const d = Math.sqrt(r()) * 0.48;
    return [c[0] + Math.cos(a) * d, c[1] + Math.sin(a) * d * 0.8, (1 + Math.floor(r() * 4)) / 16, (1 + Math.floor(r() * 3)) / 16, r() < 0.5 ? 1 : 0];
  });
  return { light, dark, bits };
}

/** Debris: a dozen or more matte bits of 1 to 4 of the prototype's 16 pixels a cell, in `tone` or grey-green, out
 * within DEBRIS_LAND_S; `airborne` (the 3D view's): drawn only once landed. */
export function debris(r: () => number, c: Pt, tone?: string, airborne = false) {
  const { light, dark, bits } = debrisPlan(r, c, tone);
  return (g: G, age: number) => {
    if (airborne && age < DEBRIS_LAND_S) return;
    const p = ease(clamp01(age / DEBRIS_LAND_S));
    for (const [x, y, w, h, d] of bits) {
      g.fillStyle = rgb(d ? dark : light);
      g.fillRect(lerp(c[0], x, p), lerp(c[1], y, p), w, h);
    }
  };
}

/** What a fighter who died burning leaves: a black-brown patch, with embers dying out over EMBERS_S when fresh. */
export function charred(r: () => number, c: Pt) {
  const o = poolCentre(c);
  const outer = Array.from({ length: 9 }, () => [o[0] + (r() - 0.5) * 0.9, o[1] + (r() - 0.5) * 0.5, 0.22 + r() * 0.22]);
  const inner = Array.from({ length: 6 }, () => [o[0] + (r() - 0.5) * 0.6, o[1] + (r() - 0.5) * 0.3, 0.16 + r() * 0.16]);
  const embers = Array.from({ length: 14 }, () => [o[0] + (r() - 0.5) * 1.1, o[1] + (r() - 0.5) * 0.6, 1.2 + r() * (EMBERS_S - 1.2), 0.03 + r() * 0.02]);
  return {
    under(g: G, age: number) {
      const p = ease(clamp01(age / 0.3));
      g.fillStyle = "rgb(48,30,20)";
      for (const [x, y, rr] of outer) circ(g, x, y, rr * p);
      g.fillStyle = "rgb(22,14,10)";
      for (const [x, y, rr] of inner) circ(g, x, y, rr * p);
    },
    over(g: G, age: number) {
      for (const [x, y, life, rr] of embers) {
        const a = 1 - age / life;
        if (a <= 0) continue;
        g.fillStyle = `rgba(255,${100 + Math.round(60 * a)},30,${a * 0.9})`;
        circ(g, x, y, rr);
      }
    },
  };
}

/** A struggle's smudge: the cell's stain (centred on `o`) pushed out along `dir` as a bulge and a few streaks 0.3 to
 * 0.55 cell long. */
export function smudge(r: () => number, o: Pt, dir: Pt, ink: (age: number) => string) {
  const ang = dir[0] || dir[1] ? Math.atan2(dir[1], dir[0]) : r() * TAU;
  const [ux, uy] = [Math.cos(ang), Math.sin(ang)];
  const len = 0.3 + r() * 0.25;
  const streaks = Array.from({ length: 5 }, (_, j) => ({ o: (j - 2) * 0.06, l: len * (0.6 + r() * 0.6), alpha: 0.5 + r() * 0.5, w: 0.03 + r() * 0.05 }));
  return (g: G, age: number) => {
    const p = ease(clamp01(age / 0.3));
    g.fillStyle = ink(age);
    g.strokeStyle = ink(age);
    g.lineCap = "round";
    oval(g, o[0] + ux * len * 0.35 * p, o[1] + uy * len * 0.35 * p, 0.14 + len * 0.3 * p, 0.1, ang);
    for (const s of streaks) {
      const [sx, sy] = [o[0] + ux * 0.1 - uy * s.o, o[1] + uy * 0.1 + ux * s.o];
      g.globalAlpha = s.alpha;
      g.lineWidth = s.w;
      g.beginPath();
      g.moveTo(sx, sy);
      g.lineTo(sx + ux * s.l * p, sy + uy * s.l * p);
      g.stroke();
    }
    g.globalAlpha = 1;
  };
}

function hexRgb(hex: string): RGB {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) || 0) as RGB;
}

// ------------------------------------------------------------------------------------------------ pools by the water

export interface Source {
  key: string; // its pool's mark key
  x: number; // where its pool meets the water (cells)
  y: number;
  seed: number;
  ink: RGB;
  born: number; // ms: its first cloud
  cells: [number, number][]; // the water cells round it its clouds are drawn on
}

/** The water cells 8-adjacent to a pool on `col`, `row`. */
export function waterBeside(col: number, row: number, water: Set<string>): [number, number][] {
  const out: [number, number][] = [];
  for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) if ((dx || dy) && water.has(`${col + dx},${row + dy}`)) out.push([col + dx, row + dy]);
  return out;
}

/** A pool's source by the water: where its shape meets the water (the edge toward the water cells' middle). */
export function sourceOf(key: string, col: number, row: number, seed: number, ink: RGB, born: number, water: Set<string>): Source | null {
  const beside = waterBeside(col, row, water);
  if (!beside.length) return null;
  const mx = beside.reduce((s, [c]) => s + c + 0.5, 0) / beside.length;
  const my = beside.reduce((s, [, r]) => s + r + 0.5, 0) / beside.length;
  const [cx, cy] = [col + 0.5, row + 0.55];
  const cells: [number, number][] = [];
  for (let dy = -3; dy <= 3; dy++) for (let dx = -3; dx <= 3; dx++) if (water.has(`${col + dx},${row + dy}`)) cells.push([col + dx, row + dy]);
  return { key, x: cx + (mx - cx) * 0.6, y: cy + (my - cy) * 0.6, seed, ink, born, cells };
}

export interface Cloud {
  x: number;
  y: number;
  r: number;
  alpha: number;
  ink: RGB;
  seed: number;
}

/** A source's clouds alive at `now` (ms): one born every SOURCE_EVERY_S from its `born`, each drifting off, growing and
 * fading over CLOUD_LIFE_S, the newest CLOUDS_MAX of them. Worked out from the clock alone: the same at any frame. */
export function cloudsAt(s: Source, now: number): Cloud[] {
  const age = (now - s.born) / 1000;
  if (age < 0) return [];
  const last = Math.floor(age / SOURCE_EVERY_S);
  const out: Cloud[] = [];
  for (let k = last; k >= 0 && out.length < CLOUDS_MAX; k--) {
    const a = age - k * SOURCE_EVERY_S;
    if (a >= CLOUD_LIFE_S) break;
    const r = rngOf(s.seed + k * 7919);
    const [vx, vy, rad, wob] = [0.14 + r() * 0.08, (r() - 0.5) * 0.08, 0.28 + r() * 0.14, (r() - 0.5) * 0.3];
    const t = a / CLOUD_LIFE_S;
    const alpha = (t < 0.12 ? t / 0.12 : 1 - (t - 0.12) / 0.88) * 0.6;
    out.push({ x: s.x + vx * a, y: s.y + wob + vy * a, r: rad * (1 + a * 0.3), alpha, ink: mix(s.ink, WATER_RGB, 0.55), seed: s.seed + k });
  }
  return out;
}

const mix = (a: RGB, b: RGB, k: number): RGB => a.map((v, i) => Math.round(v + (b[i] - v) * k)) as RGB;

/** mulberry32 (ground.ts's rng(), here so this module imports none). */
function rngOf(seed: number): () => number {
  let s = seed | 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** The clouds on `g` (cell units), each a few soft blots of its ink. */
export function drawClouds(g: G, clouds: Cloud[]): void {
  for (const c of clouds) {
    const r = rngOf(c.seed);
    g.fillStyle = rgb(c.ink, c.alpha);
    for (let i = 0; i < 4; i++) circ(g, c.x + (r() - 0.5) * 0.3, c.y + (r() - 0.5) * 0.25, c.r * (0.6 + r() * 0.5));
  }
}
