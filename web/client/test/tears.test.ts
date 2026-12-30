// What rips tear (torn-clothes): the holes, what shows through them and the marks, the same on the card, in the fall and on the
// dragged body; and the limits nothing passes. On the fixture's figure in a dress over grey tights over a white swimsuit.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import type { MakeCanvas } from "../src/ground";
import { Body, cutOf, drawn, pixelsOf, wornCut } from "../src/map3d/bodies";
import { borderCanvas, cardCanvas, cardsOf, looksOf, type Card, type Portrait } from "../src/map3d/cards";
import { DragPicture } from "../src/map3d/dragpicture";
import { light } from "../src/map3d/inks";
import { Fall, type FallEntry } from "../src/map3d/ragdoll";
import { Clothes, clothesOf, HOLE, MOST, wardrobeOf, type Rip, type Torn } from "../src/map3d/tears";
import { body as laid, room, WHO } from "./dragged";
import file from "../../../tests/fixtures/data/portraits/layered.json";
import plainFile from "../../../tests/fixtures/data/portraits/backed.json";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const FIGURE = file as unknown as Portrait;
const PLAIN = plainFile as unknown as Portrait;
const OWN = wardrobeOf(FIGURE)!;
const KINDS = ["slashing", "piercing", "blunt", "fire", "acid"];
const PARTS = ["head", "torso", ...["left", "right"].flatMap((s) => ["upper_arm", "lower_arm", "hand", "upper_leg", "lower_leg", "foot"].map((p) => `${s}_${p}`))];
const STOOD: FallEntry = [1, "normal", 7, [0, 0], true, [3, 3, 3, 3]];
const [TIGHTS, SKIN] = ["#8a8a92", "#e0b0a0"].map((c) => FIGURE.palette.indexOf(c));

const rip = (kind: string, hp: number, part: string, seed = 5, side = "front"): Rip => [kind, hp, seed, part, side, null];
const torn = (rips: Rip[], more: Partial<Torn> = {}): Torn => ({ rips, tearing: 2, slip: 0, gore: false, bare: [false, false], ...more });
const clothes = (rips: Rip[], more: Partial<Torn> = {}) => new Clothes(OWN, torn(rips, more), "k");
const places = (grid: Uint8Array) => [...grid].flatMap((v, i) => (v ? [i] : []));
const card = (t: Torn | null): Card => ({ ...cardsOf([[0, 0, "k", {}, "", "#7fb2ff", "K"]], [], [], [], true, false, [], { k: "p" })[0], torn: t });
const bytes = (c: HTMLCanvasElement) => [...c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data];
/** How long a hole is and how wide on the whole: along the way it goes the farthest, and its pixels over that. */
function shape(pixels: number[]): [number, number] {
  const at = pixels.map((g) => [g % OWN.W, Math.floor(g / OWN.W)]);
  const [mx, my] = [0, 1].map((k) => at.reduce((s, p) => s + p[k], 0) / at.length);
  const [xx, xy, yy] = at.reduce(([a, b, c], [x, y]) => [a + (x - mx) ** 2, b + (x - mx) * (y - my), c + (y - my) ** 2], [0, 0, 0]);
  const a = Math.atan2(2 * xy, xx - yy) / 2;
  const along = at.map(([x, y]) => (x - mx) * Math.cos(a) + (y - my) * Math.sin(a));
  const long = Math.max(...along) - Math.min(...along) + 1;
  return [long, at.length / long];
}

describe("what a rip tears (torn-clothes)", () => {
  it('Scenario "A slit and a hole": 6 slashing is three times longer than wide, 6 piercing smaller, with a smaller hole behind', () => {
    let whole = 0;
    for (let seed = 0; seed < 60; seed++) {
      const [slit, stab] = ["slashing", "piercing"].map((k) => clothes([rip(k, 6, "torso", seed)]).torn);
      const cut = places(slit[0][0]);
      const [long, wide] = shape(cut);
      // one that runs off the edge of the body is cut short there: as many pixels, so wider (design.md)
      const off = cut.some((g) => [1, -1, OWN.W, -OWN.W].some((d) => !OWN.region[0][g + d]));
      if (!off) whole++;
      expect(long / wide, `seed ${seed}`).toBeGreaterThanOrEqual(off ? 1.5 : 3);
      expect(places(slit[1][0])).toEqual([]);
      const [front, behind] = stab.map((s) => places(s[0]).length);
      expect(front).toBeLessThan(places(slit[0][0]).length);
      expect(behind).toBeGreaterThan(0);
      expect(behind).toBeLessThan(front);
      expect(places(clothes([rip("piercing", 4, "torso", seed)]).torn[1][0])).toEqual([]); // only from 5 HP
    }
    expect(whole).toBeGreaterThan(2);
  });

  it("As many pixels as the table says: HP x 34 x `tearing` x the type's share, where there is cloth enough", () => {
    for (const [kind, share] of [["slashing", 1], ["piercing", 0.4], ["blunt", 0.3], ["fire", 1.5], ["acid", 1.25]] as const) {
      // of the skirt: the widest garment, with nothing else over it
      const n = [1, 2].map((tearing) => places(clothes([rip(kind, 2, "torso", 8)], { tearing }).torn[0][0]).length);
      expect(n[0], kind).toBeGreaterThan(2 * 34 * share * 0.75);
      expect(n[1], kind).toBeLessThanOrEqual(Math.round(2 * 34 * 2 * share * 1.1));
      expect(n[1], kind).toBeGreaterThan(n[0]);
    }
  });

  it('Scenario "Never undressed": 40 rips of 12 HP of all types at `tearing` 3: 40% of each side at most, the innermost none', () => {
    for (let n = 0; n < 6; n++) {
      const rips = Array.from({ length: 40 }, (_, i) => rip(KINDS[i % 5], 12, n % 2 ? "torso" : PARTS[(i * 5 + n) % PARTS.length], 911 * i + n, (i + n) % 3 ? "front" : "back"));
      const c = clothes(rips, { tearing: 3, slip: 3, bare: [true, true] });
      for (const s of [0, 1] as const) {
        const all = OWN.has[s].map((h) => places(h).length);
        const gone = c.torn[s].map((t) => places(t).length);
        expect(gone[0]).toBeLessThanOrEqual(all[0] * MOST);
        expect(gone[1]).toBeLessThanOrEqual(all[1] * MOST);
        expect(gone[2]).toBe(0);
        expect(gone[0]).toBeGreaterThan(all[0] * 0.2);
        for (const v of c.gone(s)) expect(v).toBeLessThanOrEqual(MOST);
      }
    }
  });

  it("The limit holds on the card's own pixels too, whatever comes in", () => {
    const wild = Array.from({ length: 300 }, (_, i) => rip(KINDS[i % 5], 500, "torso", i));
    for (const rips of [wild, wild.map((r) => rip("fire", r[1], "left_upper_leg", r[2])), wild.slice(0, 40)]) {
      const c = clothes(rips, { tearing: 3, bare: [true, true] });
      const now = c.standing();
      const [dress, tights] = OWN.card.cover;
      const over = [...dress].flatMap((v, i) => (v && OWN.card.ink[0][i] >= 0 ? [i] : []));
      const cloth = new Set(["1", "4", "5"].map(Number));
      const edges = new Set([...cloth].flatMap((v) => [v, OWN.edge[v]]));
      expect(over.filter((i) => !edges.has(now[i])).length).toBeLessThanOrEqual(over.length * MOST);
      expect(tights.length).toBe(now.length);
      expect(c.torn[0][2].some((v) => v) || c.torn[1][2].some((v) => v)).toBe(false);
    }
  }, 60_000);

  it('Scenario "It only grows": more HP, or a higher `tearing`, keeps every hole and adds to them', () => {
    for (const kind of KINDS)
      for (const seed of [3, 8, 30]) {
        const at = (hp: number, tearing: number) => new Set(places(clothes([rip(kind, hp, "torso", seed)], { tearing }).torn[0][0]));
        const [three, five, more, ten] = [at(3, 1), at(5, 1), at(5, 1.6), at(9, 1)];
        for (const [less, larger] of [[three, five], [five, more], [five, ten]]) {
          expect([...less].filter((g) => !larger.has(g)), `${kind} ${seed}`).toEqual([]);
          expect(larger.size, `${kind} ${seed}`).toBeGreaterThan(less.size);
        }
      }
  });

  it('Scenario "No layers": the card and the body are drawn as they were', () => {
    const t = torn([rip("slashing", 10, "torso")], { gore: true });
    expect(clothesOf(PLAIN, t, "k")).toBeNull();
    expect(bytes(cardCanvas(card(t), {}, make, { p: PLAIN }))).toEqual(bytes(cardCanvas(card(null), {}, make, { p: PLAIN })));
    const cut = cutOf(PLAIN)!;
    expect(wornCut(cut, clothesOf(PLAIN, t, "k"))).toBe(cut);
    expect(cut.pieces.every((p) => !p.veiled)).toBe(true);
  });

  it('Scenario "Off": with `tearing` 0 the clothes are whole; "Changed later": with 2 the same rip tears them', () => {
    const rips = [rip("slashing", 8, "torso")];
    const off = clothes(rips, { tearing: 0 });
    expect([off.gone(0), off.gone(1)]).toEqual([[0, 0], [0, 0]]);
    expect([...off.standing()]).toEqual([...OWN.card.ink[0]]);
    expect(clothes(rips).gone(0)[0]).toBeGreaterThan(0.02);
  });

  it("A rip is on the part it names: its middle in that part's picture", () => {
    for (const part of PARTS)
      for (const side of ["front", "back"])
        for (const seed of [1, 2, 3, 4]) {
          const s = side === "back" ? 1 : 0;
          const [first] = OWN.order(rip("piercing", 3, part, seed, side), s, 1, seed, 2).near;
          const name = part.replace("hand", "lower_arm").replace("foot", "lower_leg");
          const p = OWN.pieces.find((q) => q.name === name && q.side === s)!;
          const [x, y] = [(first % OWN.W) - 2, Math.floor(first / OWN.W) - 2];
          const near = 14; // across the joint, or off the trunk's bone
          expect(x > p.x - near && x < p.x + p.w + near && y > p.y - near && y < p.y + p.h + near, `${part} ${side} ${seed}`).toBe(true);
          if (part.endsWith("foot")) expect(y).toBeGreaterThanOrEqual(OWN.shoeRow - 3);
        }
  });
});

describe("what shows through (torn-clothes)", () => {
  it('Scenario "Through a dress": a small rip shows the tights, a large one the skin in the middle of them', () => {
    // a fall's pose with the skirt over the thighs
    const cut = cutOf(FIGURE)!;
    const whole = cut.pieces.find((p) => p.garment === 0)!;
    const show = (hp: number) => {
      const c = clothes([rip("fire", hp, "left_upper_leg", 4)]);
      const now = wornCut(cut, c);
      const fall = new Fall(FIGURE.parts!, FIGURE.height, STOOD);
      const d = drawn(now, fall.pose(), fall.nets);
      const was = drawn(cut, fall.pose(), fall.nets);
      return { c, skirt: now.pieces.find((p) => p.garment === 0)!, inks: [...d.ink].filter((v, i) => v !== was.ink[i]) };
    };
    const [small, large] = [show(2), show(9)];
    expect(small.skirt.px.filter((v) => v === HOLE).length).toBeGreaterThan(20);
    expect(small.skirt.inside).toBe(whole.px);
    expect(small.inks).toContain(TIGHTS);
    expect(large.inks).toContain(SKIN);
    // the hole through the tights is in the middle of the one through the dress
    const [dress, tights] = large.c.torn[0];
    expect(places(tights).length).toBeGreaterThan(0);
    expect(places(tights).filter((g) => OWN.has[0][0][g] && !dress[g])).toEqual([]);
    expect(places(tights).length).toBeLessThan(places(dress).length);
  });

  it("A hole with nothing behind it shows the garment's dark inside, and never the floor", () => {
    const cut = cutOf(FIGURE)!;
    const fall = new Fall(FIGURE.parts!, FIGURE.height, STOOD);
    const all = Array.from({ length: 12 }, (_, i) => rip("fire", 12, i % 2 ? "left_upper_leg" : "right_upper_leg", i));
    const [was, now] = [cut, wornCut(cut, clothes(all))].map((c) => drawn(c, fall.pose(), fall.nets));
    expect([...now.ink].flatMap((v, i) => (v < 0 !== was.ink[i] < 0 ? [i] : []))).toEqual([]);
  });

  it('Scenario "White on white": the hole has an edge of a darker colour of the palette', () => {
    const white: Portrait = JSON.parse(JSON.stringify(FIGURE));
    for (const i of [1, 4, 5, 14]) white.palette[i] = ["#fafafa", "#f4f4f8", "#f0f0f0", "#fcfcfc"][i % 4];
    const c = clothesOf(white, torn([rip("slashing", 6, "torso", 5)]), "k")!;
    const px = c.shown(0, "torso")!;
    const p = c.own.pieces.find((q) => q.name === "torso")!;
    const edge = [...px].flatMap((v, i) => (!c.torn[0][0][c.own.of(p, i)] && v !== p.ink[0][i] ? [v] : []));
    expect(edge.length).toBeGreaterThan(8);
    for (const v of edge) {
      expect(v).toBeLessThan(white.palette.length);
      expect(light(c.inks[v])).toBeLessThan(0.85);
    }
  });

  it('Scenario "A punch in the face": blood and darker pixels with the gore on, the clean face with it off', () => {
    const face = (gore: boolean) => clothes([rip("blunt", 4, "head")], { gore }).shown(0, "head")!;
    const clean = OWN.pieces.find((p) => p.name === "head")!.ink[0];
    expect([...face(false)]).toEqual([...clean]);
    const [now, blood] = [face(true), FIGURE.palette.length];
    expect(now.filter((v) => v >= blood && v < blood + 3).length).toBeGreaterThan(5);
    expect([...now].filter((v, i) => v !== clean[i] && v < blood && light(OWN.base[v]) < light(OWN.base[clean[i]])).length).toBeGreaterThan(5);
    // ... and on the card
    const standing = clothes([rip("blunt", 4, "head")], { gore: true }).standing();
    expect(standing.filter((v) => v >= blood).length).toBeGreaterThan(0);
  });

  it("Each kind leaves its mark round its hole with the gore on, none with it off; the blood is the fighter's own", () => {
    for (const kind of KINDS) {
      const [on, off] = [true, false].map((gore) => clothes([rip(kind, 6, "torso")], { gore }));
      expect([...on.torn[0][0]]).toEqual([...off.torn[0][0]]);
      expect([...on.shown(0, "torso")!], kind).not.toEqual([...off.shown(0, "torso")!]);
      expect(Math.max(...off.shown(0, "torso")!)).toBeLessThan(FIGURE.palette.length);
    }
    const oil = new Clothes(OWN, torn([rip("slashing", 6, "torso")], { gore: true }), "k", { mat: "blood", colour: "#1a4fd0" });
    const [ink] = oil.inks.slice(FIGURE.palette.length + 1);
    expect(ink & 255).toBeGreaterThan(ink >> 16);
  });
});

describe("the same tears everywhere (torn-clothes)", () => {
  const slit = torn([rip("slashing", 8, "torso", 5)]);
  const c = clothesOf(FIGURE, slit, "k")!;
  const cut = cutOf(FIGURE)!;

  it('Scenario "Card and body": a slit is on the torso of the card, of each pose of the fall and of the body at rest', () => {
    const now = c.standing();
    const changed = [...now].flatMap((v, i) => (v !== OWN.card.ink[0][i] ? [i] : []));
    expect(changed.length).toBeGreaterThan(20);
    const [neck, pelvis] = ["neck", "pelvis"].map((k) => FIGURE.parts!.pose![k][1]);
    for (const i of changed) expect(Math.floor(i / FIGURE.width)).toBeGreaterThan(neck - 6);
    expect(changed.filter((i) => Math.floor(i / FIGURE.width) < pelvis + 4).length).toBeGreaterThan(changed.length * 0.8);
    for (const t of [0, 0.3, 0.8, Infinity]) {
      const [a, b] = [cut, wornCut(cut, c)].map((of) => new Body(of, STOOD, "k", null, make, true));
      a.draw(t);
      b.draw(t);
      const [was, is] = [bytes(a.canvas), bytes(b.canvas)];
      expect(is.filter((v, i) => i % 4 === 3 && v !== was[i]).length).toBe(0); // the same outline
      expect(is.filter((v, i) => v !== was[i]).length, `${t}`).toBeGreaterThan(100);
      expect(bytes(a.border!)).toEqual(bytes(b.border!));
    }
  });

  it('Scenario "On the back": a rip on the back shows when the body is turned over, and not on the front', () => {
    const behind = wornCut(cut, clothesOf(FIGURE, torn([rip("slashing", 8, "torso", 5, "back")]), "k"));
    const of = (cut_: typeof cut) => new Body(cut_, STOOD, "k", null, make, false);
    const [a, b] = [cut, behind].map((v) => new DragPicture(of(v), make));
    const rag = laid(0, [4, 5], room(true));
    // the fixture's own figure in that place
    const fall = new Fall(FIGURE.parts!, FIGURE.height, STOOD).at(Infinity);
    const own = new (rag.constructor as new (...a: unknown[]) => typeof rag)(fall, [200, 300], rag.room);
    for (const [shows, differs] of [[1, false], [-1, true]] as const) {
      own.shows = shows;
      const [p, q] = [a, b].map((d) => pixelsOf(d.cut, d.paint(own)));
      expect([...p].some((v, i) => v !== q[i])).toBe(differs);
    }
    expect(WHO.length).toBeGreaterThan(0);
  });

  it("A tear stays on its place of the cloth: of the pieces, not of the pose", () => {
    const now = wornCut(cut, c);
    const px = now.pieces.find((p) => p.name === "torso")!.px;
    const body = new Body(now, STOOD, "k", null, make, false);
    body.draw(0.2);
    body.draw(Infinity);
    expect(body.cut.pieces.find((p) => p.name === "torso")!.px).toBe(px);
  });

  it("The card's outline, border and height are those of the whole clothes", () => {
    const [was, now] = [null, torn(Array.from({ length: 20 }, (_, i) => rip(KINDS[i % 5], 9, PARTS[i % PARTS.length], i)), { bare: [true, true] })].map((t) => cardCanvas(card(t), {}, make, { p: FIGURE }));
    expect([now.width, now.height]).toEqual([was.width, was.height]);
    const [a, b] = [bytes(was), bytes(now)];
    expect(b.filter((v, i) => i % 4 === 3 && v !== a[i])).toEqual([]);
    expect(borderCanvas(FIGURE, make).width).toBe(was.width + 16);
  });

  it("A card is made again for another rip, and not for the cell one names; the same rips, the same picture", () => {
    const t = torn([rip("slashing", 6, "torso")]);
    const moved = { ...t, rips: t.rips.map((r) => [...r.slice(0, 5), [3, 4]] as Rip) };
    expect(looksOf(card(moved))).toEqual(looksOf(card(t)));
    expect(looksOf(card(torn([...t.rips, rip("fire", 1, "torso")])))).not.toEqual(looksOf(card(t)));
    expect(looksOf(card(null))).not.toEqual(looksOf(card(t)));
    expect([...clothes(t.rips).standing()]).toEqual([...clothes(t.rips).standing()]);
  });
});
