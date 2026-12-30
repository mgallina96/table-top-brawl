// The picture of a fallen body (map-3d-ragdoll): the mosaic of a pose, its rim and border, and the soil on its parts,
// on the fixture's jointed figure and a real canvas (@napi-rs/canvas).
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import type { Stain } from "../src/bloodied";
import { Body, cutOf, darkerOf, drawn, fallAt, painted, pixelsOf, soil, stainsOf } from "../src/map3d/bodies";
import { BORDER_PX, cardsOf, PORTRAIT_PX, type Portrait } from "../src/map3d/cards";
import type { Garment } from "../src/map3d/garments";
import type { FallEntry } from "../src/map3d/ragdoll";
import type { MakeCanvas } from "../src/ground";
import file from "../../../tests/fixtures/data/portraits/jointed.json";
import skirtedFile from "../../../tests/fixtures/data/portraits/skirted.json";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const FIGURE = file as unknown as Portrait;
const CUT = cutOf(FIGURE)!;
const STOOD: FallEntry = [1, "heavy", 7, [1, 0], true, [3, 3, 3, 3]];
const LAY: FallEntry = [-1, "normal", 8, [1, 1], false, [3, 3, 3, 3]];
const TIMES = [0, 0.3, Infinity];

/** The stain of a fighter of that soil (shares of their max HP), as their card has it. */
const stainOf = (share: Record<string, number>, material = ""): Stain => cardsOf([[0, 0, "k", share, material, "#7fb2ff", "K"]], [], [], [], true)[0].stain!;
const body = (entry: FallEntry, stain: Stain | null, border = false, cut = CUT) => new Body(cut, entry, "k", stain, make, border);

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
function soiled(entry: FallEntry, stain: Stain, t: number, cut = CUT): Map<number, string> {
  const [clean, dirty] = [body(entry, null, false, cut), body(entry, stain, false, cut)];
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

/** How many pixels of ink are on a canvas's edge. */
function atEdge(c: HTMLCanvasElement): number {
  const [w, h] = [c.width, c.height];
  const data = c.getContext("2d")!.getImageData(0, 0, w, h).data;
  let out = 0;
  for (let i = 0; i < w * h; i++) if (data[4 * i + 3] && (i % w < 1 || i % w > w - 2 || i < w || i >= w * (h - 1))) out++;
  return out;
}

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
        const side = seed % 2 ? 1 : -1;
        const b = body([side, "heavy", seed, [...(push ?? [side, 0])] as [number, number], !push, [3, 3, 3, 3]], null);
        for (const t of TIMES) {
          b.draw(t);
          expect(atEdge(b.canvas)).toBe(0);
        }
      }
  });

  it("... and one thrown twice, downed and then killed, at rest", () => {
    for (const seed of [1, 2, 3, 4])
      for (const push of [[1, 0], [0, -1], [0, 1]] as [number, number][]) {
        const side = seed % 2 ? 1 : -1;
        const way: [number, number] = [push[0] * side, push[1]];
        const b = body([side, "heavy", seed, way, false, [3, 3, 3, 3], [side, "heavy", seed, way, true, [3, 3, 3, 3]]], null);
        b.draw(Infinity);
        expect(atEdge(b.canvas)).toBe(0);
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
        soil(CUT, now, d, stains);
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
    soil(CUT, got, d, stainsOf(CUT, "k", BOTH, make));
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

// =============================================================================== garments (fighter-garments)

const SKIRTED = skirtedFile as unknown as Portrait;
const SKIRT = SKIRTED.parts!.garments![0];
const [BLUE, NAVY, LINING] = [4, 5, 6]; // the skirt's colours, and one nothing of the fixture has
/** The skirted figure with other garments, and its pieces changed. */
const wearing = (garments: Garment[], change: (name: string, rows: string[]) => string[] = (_, rows) => rows): Portrait => ({
  ...SKIRTED,
  parts: {
    ...SKIRTED.parts!,
    garments,
    pieces: Object.fromEntries(Object.entries(SKIRTED.parts!.pieces).map(([k, p]) => [k, { ...p, rows: change(k, p.rows) }])),
  },
});
/** An open coat: two panels and the lining behind the legs. */
const COAT: Garment[] = [
  { ...SKIRT, closed: false, behind: true, rows: SKIRT.rows.map((r) => r.replace(/[45]/g, String(LINING))) },
  { ...SKIRT, closed: false, follow: "left", rows: SKIRT.rows.map((r) => r.slice(0, 22)) },
  { ...SKIRT, closed: false, follow: "right", x: SKIRT.x + 38, rows: SKIRT.rows.map((r) => r.slice(38)) },
];
/** Falls of every kind: standing and lying, both sides, every force. */
const FALLS = Array.from({ length: 12 }, (_, i): FallEntry => {
  const side = i % 2 ? 1 : -1;
  const push = (i < 6 ? [side, 0] : [[1, 0], [-1, 1], [0, -1]][i % 3]) as [number, number];
  return [side, ["light", "normal", "heavy"][i % 3], i * 31 + 1, push, i < 6, [3, 3, 3, 3]];
});

/** The skirted figure a third finer: a portrait of 128 rows. */
const grow = (rows: string[]) => Array.from({ length: Math.round((rows.length * 4) / 3) }, (_, y) => Array.from({ length: Math.round((rows[0].length * 4) / 3) }, (_, x) => rows[Math.floor((y * 3) / 4)][Math.floor((x * 3) / 4)] ?? ".").join(""));
const up = (v: number) => (v * 4) / 3;
const larger = <P extends { x: number; y: number; rows: string[] }>(p: P): P => ({ ...p, x: Math.round(up(p.x)), y: Math.round(up(p.y)), rows: grow(p.rows) });
const FINE: Portrait = {
  ...SKIRTED, width: 40, height: 128, rows: grow(SKIRTED.rows),
  parts: {
    ...SKIRTED.parts!,
    joints: Object.fromEntries(Object.entries(SKIRTED.parts!.joints).map(([k, [x, y]]) => [k, [up(x), up(y)] as [number, number]])),
    pieces: Object.fromEntries(Object.entries(SKIRTED.parts!.pieces).map(([k, p]) => [k, larger(p)])),
    garments: SKIRTED.parts!.garments!.map(larger),
  },
};

/** The sizes of a mosaic's connected shapes but the largest. */
function loose(ink: Int8Array, w: number): number[] {
  const seen = new Uint8Array(ink.length);
  const sizes: number[] = [];
  ink.forEach((v, i) => {
    if (v < 0 || seen[i]) return;
    const todo = [i];
    seen[i] = 1;
    let size = 0;
    while (todo.length) {
      const k = todo.pop()!;
      size++;
      for (const d of [-1, 1, -w, w, -w - 1, -w + 1, w - 1, w + 1])
        if (ink[k + d] >= 0 && !seen[k + d]) {
          seen[k + d] = 1;
          todo.push(k + d);
        }
    }
    sizes.push(size);
  });
  return sizes.sort((a, b) => b - a).slice(1);
}

describe("garments drawn (fighter-garments)", () => {
  const pictured = (cut: NonNullable<ReturnType<typeof cutOf>>, entry: FallEntry, t: number) => {
    const fall = fallAt(cut, entry, t);
    return drawn(cut, fall.pose(), fall.nets);
  };

  it('Scenario "No bare thigh": none of what the skirt covers of a thigh is drawn, and the body is one shape', () => {
    // the covered part in a colour that is nobody's shadow: no pixel has it
    const covered = Math.round(SKIRTED.parts!.pieces.left_upper_leg.rows.length * 0.6);
    const marked = wearing([SKIRT], (name, rows) => (name.endsWith("upper_leg") ? rows.map((r, y) => (y < covered ? r.replace(/3/g, String(LINING)) : r)) : rows));
    const cut = cutOf({ ...marked, palette: marked.palette.map((c, i) => (i === LINING ? "#ff00ff" : c)) })!;
    let bits = 0;
    for (const entry of FALLS)
      for (let t = 0; t < 1.4; t += 0.1) {
        const { ink } = pictured(cut, entry, t);
        expect(ink.includes(LINING)).toBe(false);
        expect(ink.includes(BLUE)).toBe(true);
        bits = Math.max(bits, ...loose(ink, cut.w));
      }
    expect(bits).toBeLessThanOrEqual(2);
  });

  it("A garment has no gap inside: every place of it that nothing covers is drawn", () => {
    const cut = cutOf(wearing([SKIRT]))!;
    for (const entry of FALLS) {
      const { ink } = pictured(cut, entry, Infinity);
      const { w } = cut;
      const holes = [...ink].filter((v, i) => v < 0 && [-1, 1, -w, w].every((d) => ink[i + d] === BLUE || ink[i + d] === NAVY));
      expect(holes).toEqual([]);
    }
  });

  it('Scenario "The lining behind the legs": between them, never over one', () => {
    const [with_, without] = [COAT, [{ ...COAT[0], rows: COAT[0].rows.map((r) => ".".repeat(r.length)) }, ...COAT.slice(1)]].map((g) => cutOf(wearing(g))!);
    let shown = 0;
    for (const entry of FALLS) {
      const [a, b] = [pictured(with_, entry, Infinity), pictured(without, entry, Infinity)];
      // where the lining shows there is nothing without it
      const lining = [...a.on].flatMap((f, i) => (f >= 0 && with_.pieces[a.facets[f].piece].garment === 0 ? [i] : []));
      expect(lining.filter((i) => b.on[i] >= 0)).toEqual([]);
      shown = Math.max(shown, [...a.ink].filter((v) => v === LINING).length);
    }
    expect(shown).toBeGreaterThan(50);
  });

  it("A leg is darker beside a garment's edge", () => {
    const cut = cutOf(wearing([SKIRT]))!;
    const { ink, box } = pictured(cut, [1, "normal", 0, [1, 0], true, [3, 3, 3, 3]], 0);
    const w = cut.w;
    const under: number[] = []; // the pixels just under the hem
    for (let i = box[1] * w; i < (box[3] - 1) * w; i++) if ((ink[i] === BLUE || ink[i] === NAVY) && ink[i + w] >= 0 && ink[i + w] !== BLUE && ink[i + w] !== NAVY) under.push(ink[i + w]);
    expect(under.length).toBeGreaterThan(8);
    expect(under.filter((v) => v === 3).length).toBeLessThan(3); // the legs' green, not its darker one
  });

  it('Scenario "A grey shadow": the white\'s darker colour is the grey, though the brown is nearer in light', () => {
    expect(darkerOf([0xfafafa, 0xb4b4b6, 0xe0c8a8, 0x402010])[0]).toBe(1);
  });

  it("A portrait with an arm over the head falls as large as without it", () => {
    const raised = { ...SKIRTED, height: SKIRTED.height + 9, raised: 9, rows: [...Array(9).fill("0".repeat(SKIRTED.width)), ...SKIRTED.rows] };
    const [a, b] = [cutOf(SKIRTED)!, cutOf(raised)!];
    expect([b.w, b.h, b.size]).toEqual([a.w, a.h, a.size]);
    for (const entry of FALLS) expect(fallAt(b, entry, Infinity).pose()).toEqual(fallAt(a, entry, Infinity).pose());
  });

  it('Scenario "A finer portrait": the same pose on a grid a third finer, and nothing cut by the canvas', () => {
    const [coarse, finer] = [cutOf(SKIRTED)!, cutOf(FINE)!];
    expect([coarse.w, coarse.h, finer.w, finer.h]).toEqual([290, 210, 387, 280]);
    for (const entry of FALLS) {
      const [a, b] = [fallAt(coarse, entry, Infinity), fallAt(finer, entry, Infinity)];
      for (const [k, p] of Object.entries(a.points)) expect(Math.hypot(p.x - b.points[k].x, p.y - b.points[k].y)).toBeLessThan(0.01);
      for (const [cut, d] of [[coarse, drawn(coarse, a.pose(), a.nets)], [finer, drawn(finer, b.pose(), b.nets)]] as const)
        d.ink.forEach((v, i) => {
          const [x, y] = [i % cut.w, Math.floor(i / cut.w)];
          if (v >= 0 && (x < 2 || y < 2 || x > cut.w - 3 || y > cut.h - 3)) throw new Error("cut by the canvas");
        });
    }
  });

  describe("their soil", () => {
    const CLAD = cutOf(SKIRTED)!;
    const at = CLAD.pieces.findIndex((p) => p.garment === 0);

    it('Scenario "Blood on a skirt": in the first pose and at rest, on the same places; none on the legs it hid', () => {
      const stain = stainOf({ blood: 0.5 });
      for (const entry of [STOOD, LAY]) {
        const stains = stainsOf(CLAD, "k", stain, make, entry);
        /** The skirt's places a pose shows, by their number: the stain's colour, 0 a clean one. */
        const places = (t: number) => {
          const d = pictured(CLAD, entry, t);
          const clean = pixelsOf(CLAD, d);
          const now = clean.slice();
          soil(CLAD, now, d, stains);
          const out = new Map<number, number>();
          d.on.forEach((f, i) => {
            if (f < 0 || d.facets[f].piece !== at) return;
            const [a, b, c, e, g, h] = d.facets[f].back;
            const W = CLAD.w * CLAD.scale;
            const [x, y] = [(i % W) + 0.5, Math.floor(i / W) + 0.5];
            const [u, v] = [Math.floor(a * x + b * y + c), Math.floor(e * x + g * y + h)];
            out.set(v * 1000 + u, now[i] === clean[i] ? 0 : now[i]);
          });
          return out;
        };
        const [first, rest] = [places(0), places(Infinity)];
        const hex = (m: Map<number, number>) => [...m.values()].filter(Boolean).map((c) => "#" + (c - 1).toString(16).padStart(6, "0"));
        expect(reds(hex(first))).toBeGreaterThan(100);
        expect(reds(hex(rest))).toBeGreaterThan(100);
        const both = [...first].filter(([k]) => rest.has(k));
        expect(both.length).toBeGreaterThan(500);
        expect(both.filter(([k, c]) => rest.get(k) === c).length / both.length).toBeGreaterThan(0.97);
        // a thigh's rows well over the hem were hidden: clean but at the skirt's edge
        CLAD.pieces.forEach((p, i) => {
          if (!p.name.endsWith("upper_leg")) return;
          const wide = stains[i].length / (p.h + 2 * (stains[i].length / (p.w + 12) - p.h) / 2);
          expect(stains[i].slice(0, wide * 30).some(Boolean)).toBe(false);
        });
      }
    });

    it("On a finer card the painter's stains cover as much of the figure as on a card of 96 rows", () => {
      const [coarse, finer] = [SKIRTED, FINE].map((p) => {
        const cut = cutOf(p)!;
        return ["k", "ada", "bo", "zoie"].map((key) => {
          const clean = pixelsOf(cut, pictured(cut, STOOD, 0));
          return painted(cut, clean, key, stainOf({ blood: 0.5 }), make).filter(Boolean).length / clean.filter(Boolean).length;
        });
      });
      const mean = (all: number[]) => all.reduce((a, b) => a + b) / all.length;
      expect(Math.abs(mean(finer) / mean(coarse) - 1)).toBeLessThan(0.15);
    });

    it("At the start the stained pixels are the card's painter's, garments and all", () => {
      const stain = stainOf({ blood: 0.5, burnt: 0.3 });
      for (const entry of [STOOD, [1, "normal", 12, [1, 0], true, [3, 3, 3, 3]] as FallEntry]) {
        const d = pictured(CLAD, entry, 0);
        const clean = pixelsOf(CLAD, d);
        const want = painted(CLAD, clean, "k", stain, make);
        const got = clean.slice();
        soil(CLAD, got, d, stainsOf(CLAD, "k", stain, make, entry));
        const stained = want.filter(Boolean).length;
        expect(want.filter((c, i) => got[i] !== (c || clean[i])).length / stained).toBeLessThan(0.02);
      }
    });
  });
});
