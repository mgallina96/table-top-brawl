// Node benchmark of the marks' treatments (the browser pane's hidden tab gave timings off by 5x):
//   cd web/client && npx vite-node ../../openspec/changes/liquid-surfaces/prototype/bench.ts
import { createCanvas } from "@napi-rs/canvas";
(globalThis as any).document = { createElement: () => createCanvas(1, 1) };
const { LiquidMarks } = await import("./marks");
const MAP = [
  "####################",
  "#......~~~~~.......#",
  "#.....~~~~~~~~.....#",
  "#....~~~~a~~~~~..A.#",
  "#.....~~~~~~~~.....#",
  "#.......~~~~~......#",
  "#..................#",
  "#...LL.......Z.....#",
  "#..LLLLL...........#",
  "#.....LLLL.....LL..#",
  "####################",
];
const at = (c: number, r: number) => MAP[r]?.[c] ?? "#";
const kindAt = (c: number, r: number) => (at(c, r) === "~" || at(c, r) === "a" ? "water" : at(c, r) === "L" ? "lava" : null);
const liquid: [number, number][] = [];
for (let r = 0; r < 11; r++) for (let c = 0; c < 20; c++) if (kindAt(c, r)) liquid.push([c, r]);
let seed = 1;
const M = (c: number, r: number, kind: string, dx = 0, dy = 0, oc = -1, or = -1) => [c, r, kind, seed++ * 7919, dx, dy, oc, or, 1] as any;
const fire: any[] = [];
for (let dy = 1; dy <= 4; dy++) for (let dx = -dy + 1; dx <= dy - 1; dx++) if (at(8 + dx, 7 - dy) !== "#") fire.push(M(8 + dx, 7 - dy, "scorch", 0, 0, 8, 7));
const scenes: Record<string, any[]> = {
  water: [M(10, 3, "spray", 1, 0), M(9, 4, "drip", 0, 1), M(8, 3, "pool"), M(10, 2, "blood")],
  bank: [M(4, 3, "spray", 1, 0), M(5, 4, "drip", 1, 0), M(4, 2, "blood"), M(5, 5, "pool")],
  fire,
  lava: [M(5, 8, "drip", 0, 1), M(7, 8, "pool"), M(16, 9, "blood"), M(14, 9, "spray", 1, 0), M(8, 7, "blood")],
};
const px = 54;
const cv = createCanvas(20 * px, 11 * px);
const g = cv.getContext("2d") as any;
for (const set of [["water"], ["water", "bank", "fire", "lava"]]) {
  const rows: string[] = [];
  for (let rep = 0; rep < 3; rep++) {
    const m = new LiquidMarks(kindAt as any, 20, 11);
    const t0 = 1e6 * (rep + 1);
    m.add(set.flatMap((s) => scenes[s]), t0);
    for (let ms = 0; ms <= 7000; ms += 80) {
      const a = performance.now();
      m.draw(g, t0 + ms, px, liquid);
      const all = performance.now() - a;
      if (rep === 2 && [0, 160, 640, 1200, 2400, 4800, 6400].includes(ms))
        rows.push(`${String(ms).padStart(5)} ms  paint ${all.toFixed(1).padStart(5)}  treatments ${m.rasterMs.toFixed(1).padStart(5)}  ${JSON.stringify(Object.fromEntries(Object.entries(m.parts).map(([k, v]) => [k, +(v as number).toFixed(1)])))}`);
    }
  }
  console.log(`scenes ${set.join("+")}:\n${rows.join("\n")}`);
}
