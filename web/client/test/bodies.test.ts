// The picture of a fallen body (map-3d-ragdoll): the mosaic of a pose, its rim and border, and the soil on its parts,
// on the fixture's jointed figure and a real canvas (@napi-rs/canvas).
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import type { Stain } from "../src/bloodied";
import { Body, cutOf, darkerOf, drawn, fallAt, painted, pixelsOf, soil, stainsOf } from "../src/map3d/bodies";
import { BORDER_PX, cardsOf, PORTRAIT_PX, type Portrait } from "../src/map3d/cards";
import type { FallEntry } from "../src/map3d/ragdoll";
import type { MakeCanvas } from "../src/ground";
import file from "../../../tests/fixtures/data/portraits/jointed.json";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const FIGURE = file as unknown as Portrait;
const CUT = cutOf(FIGURE)!;
const STOOD: FallEntry = [1, "heavy", 7, null];
const LAY: FallEntry = [-1, "normal", 8, [1, 1]];
const TIMES = [0, 0.3, Infinity];

/** The stain of a fighter of that soil (shares of their max HP), as their card has it. */
const stainOf = (share: Record<string, number>, material = ""): Stain => cardsOf([[0, 0, "k", share, material, "#7fb2ff", "K"]], [], [], [], true)[0].stain!;
const body = (entry: FallEntry, stain: Stain | null, border = false) => new Body(CUT, entry, "k", stain, make, border);

/** A canvas's drawn colours, "#rrggbb" by pixel number (none: a transparent one). */
function colours(canvas: HTMLCanvasElement): Map<number, string> {
  const data = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
  const out = new Map<number, string>();
  for (let i = 0; i < data.length; i += 4) {
    if (!data[i + 3]) continue;
    if (data[i + 3] !== 255) throw new Error("a pixel half drawn");
    out.set(i / 4, "#" + [0, 1, 2].map((k) => data[i + k].toString(16).padStart(2, "0")).join(""));
  }
  return out;
}
/** The pixels of `b` at `t` whose colour the soil changed. */
function soiled(entry: FallEntry, stain: Stain, t: number): Map<number, string> {
  const [clean, dirty] = [body(entry, null), body(entry, stain)];
  clean.draw(t);
  dirty.draw(t);
  const was = colours(clean.canvas);
  const now = colours(dirty.canvas);
  expect([...now.keys()]).toEqual([...was.keys()]); // over the body's ink alone
  return new Map([...now].filter(([i, c]) => was.get(i) !== c));
}
const rgb = (c: string) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16));
const reds = (cs: Iterable<string>) => [...cs].filter((c) => rgb(c)[0] > 60 && rgb(c)[0] > 3 * rgb(c)[1] && rgb(c)[0] > 3 * rgb(c)[2]).length;
const dark = (cs: Iterable<string>) => [...cs].filter((c) => Math.max(...rgb(c)) < 90 && rgb(c)[0] >= rgb(c)[2]).length;

describe("the picture of a body (map-3d-ragdoll)", () => {
  it('Scenario "Only the palette": every pixel a palette colour or the rim\'s black, on the mosaic\'s own pixels', () => {
    const known = new Set([...FIGURE.palette, "#000000"]);
    for (const entry of [STOOD, LAY])
      for (const t of TIMES) {
        const b = body(entry, null);
        b.draw(t);
        const all = colours(b.canvas);
        expect(all.size).toBeGreaterThan(4000);
        expect([...new Set(all.values())].filter((c) => !known.has(c))).toEqual([]);
        const off = [...all].filter(([i, c]) => {
          const [x, y] = [i % b.canvas.width, Math.floor(i / b.canvas.width)];
          return all.get((y - (y % PORTRAIT_PX)) * b.canvas.width + x - (x % PORTRAIT_PX)) !== c;
        });
        expect(off).toEqual([]);
      }
  });

  it("Each colour's darker one is the palette's, with less light (none darker: itself)", () => {
    const inks = [0x101010, 0xf0c0a0, 0xc09070, 0x203090, 0xe0e0e8, 0xa8a8b0];
    expect(darkerOf(inks)).toEqual([0, 2, expect.any(Number), 0, 5, expect.any(Number)]);
    expect(darkerOf(inks)[2]).not.toBe(2);
  });

  it("Drawn again only for another pose; still at rest, and the same fall again from its start", () => {
    const b = body(STOOD, null);
    expect(b.draw(0)).toBe(true);
    expect(b.draw(0)).toBe(false);
    expect([b.still, b.tip]).toEqual([false, 0]);
    expect(b.draw(0.3)).toBe(true);
    const mid = colours(b.canvas);
    expect(b.draw(Infinity)).toBe(true);
    expect([b.still, b.tip, b.draw(Infinity)]).toEqual([true, 1, false]);
    const again = body(STOOD, null);
    again.draw(0.3);
    expect(colours(again.canvas)).toEqual(mid);
  });

  it("The body is within its canvas in every pose", () => {
    for (let seed = 0; seed < 12; seed++)
      for (const push of [null, [1, 0], [-1, 1]] as const) {
        const b = body([seed % 2 ? 1 : -1, "heavy", seed, push as [number, number] | null], null);
        for (const t of TIMES) {
          b.draw(t);
          const [w, h] = [b.canvas.width, b.canvas.height];
          const data = b.canvas.getContext("2d")!.getImageData(0, 0, w, h).data;
          let out = 0;
          for (let i = 0; i < w * h; i++) if (data[4 * i + 3] && (i % w < 1 || i % w > w - 2 || i < w || i >= w * (h - 1))) out++;
          expect(out).toBe(0);
        }
      }
  });

  it('Scenario "The border of a body": white, BORDER_PX round the body as it lies, not the standing figure\'s', () => {
    const b = body(STOOD, null, true);
    b.draw(0);
    const standing = colours(b.border!);
    b.draw(Infinity);
    const lying = colours(b.border!);
    expect(new Set(lying.values())).toEqual(new Set(["#ffffff"]));
    expect(lying).not.toEqual(standing);
    const w = b.border!.width;
    const at = (i: number) => (Math.floor(i / b.canvas.width) + BORDER_PX) * w + (i % b.canvas.width) + BORDER_PX;
    const round = [0, BORDER_PX, -BORDER_PX, BORDER_PX * w, -BORDER_PX * w];
    expect([...colours(b.canvas).keys()].filter((i) => round.some((d) => !lying.has(at(i) + d)))).toEqual([]);
  });
});

describe("the soil on a body (map-3d-ragdoll)", () => {
  const BOTH = stainOf({ blood: 0.5, burnt: 0.3 });

  it('Scenario "Stains through a fall": the reds and the char in every pose, each place of a part the same', () => {
    const stains = stainsOf(CUT, "k", BOTH, make);
    for (const entry of [STOOD, LAY]) {
      const looks = TIMES.map((t) => {
        const found = soiled(entry, BOTH, t);
        expect(reds(found.values())).toBeGreaterThan(200);
        expect(dark(found.values())).toBeGreaterThan(100);
        // the head is in front of everything: its places, looked for where the pose puts them
        const pose = fallAt(CUT, entry, t).pose();
        const d = drawn(CUT, pose);
        const [clean, now] = [pixelsOf(CUT, d), pixelsOf(CUT, d)];
        soil(CUT, now, d, pose, stains);
        const [c, s, x, y, rx, ry] = pose.head;
        const head = FIGURE.parts!.pieces.head;
        const out: number[] = [];
        for (let v = 4; v < head.rows.length - 4; v += 2)
          for (let u = 4; u < head.rows[0].length - 4; u += 2) {
            const [a, b] = [(u + 0.5 + head.x) / 2 - rx, (v + 0.5 + head.y) / 2 - ry];
            const i = Math.floor((CUT.oy - 96 + y + s * a + c * b) * 2) * CUT.w * 2 + Math.floor((CUT.ox + x + c * a - s * b) * 2);
            out.push(now[i] === clean[i] ? 0 : now[i]);
          }
        return out;
      });
      expect(looks[0].some(Boolean)).toBe(true);
      for (const look of looks) expect(look.filter((v, i) => v === looks[0][i]).length / look.length).toBeGreaterThan(0.9); // a place falls between two pixels
    }
  });

  it('Scenario "No jump at the start": the stained pixels are the card\'s painter\'s on the same picture', () => {
    const pose = fallAt(CUT, STOOD, 0).pose();
    const d = drawn(CUT, pose);
    const clean = pixelsOf(CUT, d);
    const want = painted(CUT, clean, "k", BOTH, make);
    const got = clean.slice();
    soil(CUT, got, d, pose, stainsOf(CUT, "k", BOTH, make));
    let [stained, off] = [0, 0];
    want.forEach((c, i) => {
      if (c) stained++;
      if (got[i] !== (c || clean[i])) off++;
    });
    expect(stained).toBeGreaterThan(2000);
    expect(off / stained).toBeLessThan(0.005); // two of the picture's pixels may fall on one of a part's
  });

  it('Scenario "Another material": oil\'s stains and no blood\'s reds', () => {
    const found = soiled(LAY, stainOf({ blood: 0.5 }, "oil:#1a4fd0"), Infinity);
    expect(found.size).toBeGreaterThan(500);
    expect(reds(found.values())).toBe(0);
    expect([...found.values()].filter((c) => rgb(c)[2] > rgb(c)[0]).length).toBeGreaterThan(200);
  });

  it('Scenario "Soiled after death": more stained pixels, the same pose', () => {
    const [little, much] = [0.2, 0.9].map((blood) => soiled(STOOD, stainOf({ blood }), Infinity)); // soiled(): the ink the same
    expect(much.size).toBeGreaterThan(little.size);
  });

  it('Scenario "The gore flag off": no stain, so no pixel is one\'s', () => {
    const [card] = cardsOf([], [[0, 0, "k", 1, { blood: 0.5 }]], [], [], false, false, [], { k: "jointed" }, { k: STOOD });
    expect([card.stain, card.fall]).toEqual([null, STOOD]);
  });
});
