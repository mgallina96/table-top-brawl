// The map and its wet cells as a smooth field: a puddle is the cells' occupancy interpolated between their centres
// (so two wet cells side by side make one puddle and a lone one a round drop), its edge at 0.5, roughened by noise so
// it never reads as the cells' squares.

export const MAP = [
  "######################",
  "#....................#",
  "#.HHHH.....L.....HHH.#",
  "#..........ss........#",
  "#.....~~..ssss.......#",
  "#....~~~~.sssss..~...#",
  "#.....~~~..sss.......#",
  "#.......~.....s......#",
  "#.HHHH...........HHH.#",
  "#.....KK....KK.......#",
  "#....................#",
  "######################",
];
export const ROWS = MAP.length;
export const COLS = MAP[0].length;
export type Wet = "water" | "oil";
export const LAMP: [number, number] = [11.5, 2.5]; // the hanging light's centre (cells)

export const at = (c: number, r: number) => (r >= 0 && r < ROWS && c >= 0 && c < COLS ? MAP[r][c] : "#");
export const wetAt = (c: number, r: number): Wet | null => (at(c, r) === "~" ? "water" : at(c, r) === "s" ? "oil" : null);
export const blocks = (c: number, r: number) => "#HKL".includes(at(c, r));
export const cellsOf = (kind: Wet) => {
  const out: [number, number][] = [];
  for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) if (wetAt(c, r) === kind) out.push([c, r]);
  return out;
};

// ---------------------------------------------------------------- noise
export function hash(ix: number, iy: number, seed: number): number {
  let h = Math.imul(ix, 374761393) ^ Math.imul(iy, 668265263) ^ Math.imul(seed, 2246822519);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
const fade = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);
export function vnoise(x: number, y: number, seed: number): number {
  const [ix, iy] = [Math.floor(x), Math.floor(y)];
  const [fx, fy] = [fade(x - ix), fade(y - iy)];
  const a = hash(ix, iy, seed);
  const b = hash(ix + 1, iy, seed);
  const c = hash(ix, iy + 1, seed);
  const d = hash(ix + 1, iy + 1, seed);
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}
export function fbm(x: number, y: number, seed: number, oct = 3): number {
  let [s, amp, f, n] = [0, 0.5, 1, 0];
  for (let i = 0; i < oct; i++) {
    s += vnoise(x * f, y * f, seed + i * 17) * amp;
    n += amp;
    amp *= 0.5;
    f *= 2.03;
  }
  return s / n;
}
export const sstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// ---------------------------------------------------------------- the field
export const opts = { ragged: true };
const occ = (kind: Wet, c: number, r: number) => (wetAt(c, r) === kind ? 1 : 0);

/** How wet point (x, y) (cells) is for `kind`: 0.5 on the puddle's edge, 1 deep inside it. */
export function field(kind: Wet, x: number, y: number): number {
  const [u, v] = [x - 0.5, y - 0.5];
  const [i, j] = [Math.floor(u), Math.floor(v)];
  const [fx, fy] = [fade(u - i), fade(v - j)];
  const a = occ(kind, i, j);
  const b = occ(kind, i + 1, j);
  const c = occ(kind, i, j + 1);
  const d = occ(kind, i + 1, j + 1);
  let f = a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
  if (opts.ragged) f += (fbm(x * 1.3, y * 1.3, kind === "water" ? 11 : 29) - 0.5) * 0.55;
  else f += (Math.max(a, b, c, d) > 0 ? 0.08 : 0); // a touch fuller: rounded, the corners filled
  return f;
}

/** The point's wetness as a soft 0..1 mask (the edge a few samples wide), for either liquid. */
export function wet(x: number, y: number): { kind: Wet | null; m: number; f: number } {
  const fw = field("water", x, y);
  const fo = field("oil", x, y);
  const [kind, f] = fw >= fo ? (["water", fw] as const) : (["oil", fo] as const);
  const m = sstep(0.46, 0.54, f);
  return { kind: m > 0 ? kind : null, m, f };
}
