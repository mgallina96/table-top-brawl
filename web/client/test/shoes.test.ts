// The shoes that come off (torn-clothes): what a hit knocks off, what works loose in the hand, what is on the foot after, and
// how a loose shoe flies and lies.
import { describe, expect, it } from "vitest";
import type { Portrait } from "../src/map3d/cards";
import { FEET, Fit, flightOf, knocked, settled, SHOE_STEP, Shoes } from "../src/map3d/shoes";
import { Clothes, wardrobeOf, type Rip, type Torn } from "../src/map3d/tears";
import { Hand, type Thing } from "../src/map3d/hand";
import { body, CELL, COLS, grab, room, ROWS, run, STEP } from "./dragged";
import file from "../../../tests/fixtures/data/portraits/layered.json";

const FIGURE = file as unknown as Portrait;
const OWN = wardrobeOf(FIGURE)!;
const rip = (hp: number, part: string, seed: number, side = "front", kind = "slashing", cell: [number, number] | null = [5, 6]): Rip => [kind, hp, seed, part, side, cell];
const clothes = (rips: Rip[], more: Partial<Torn> = {}) => new Clothes(OWN, { rips, tearing: 2, slip: 1, gore: true, bare: [false, false], ...more }, "k");
const [TIGHTS, SKIN, BLACK] = ["#8a8a92", "#e0b0a0", "#18100c"].map((c) => FIGURE.palette.indexOf(c));
/** The pixels torn of the tights on a foot, on a side. */
const foot = (c: Clothes, i: number, side: 0 | 1) => [...c.torn[side][1]].filter((v, g) => v && OWN.foot[g] === i + 1).length;
/** The inks under the shoes' line of a leg. */
const under = (c: Clothes, name: string, side: 0 | 1) => {
  const p = OWN.pieces.find((q) => q.name === name && q.side === side)!;
  return new Set([...(c.shown(side, name) ?? [])].slice((OWN.shoeRow - p.y) * p.w).filter((v) => v >= 0));
};

describe("shoes come off (torn-clothes)", () => {
  it('Scenario "Under the shoe": a cut on the foot tears no tights while the shoe is on, and marks the shoe', () => {
    for (const side of ["front", "back"]) {
      const s = side === "back" ? 1 : 0;
      const c = clothes([1, 2, 3].map((n) => rip(8, "left_foot", n, side)), { slip: 0 });
      expect([foot(c, 0, 0), foot(c, 0, 1)]).toEqual([0, 0]);
      expect([...under(c, "left_lower_leg", s)].some((v) => v >= FIGURE.palette.length)).toBe(true);
      expect(under(c, "left_lower_leg", s).has(BLACK)).toBe(true);
    }
  });

  it('Scenario "After it is off": another cut there tears the tights, front and back, and the skin shows', () => {
    // one that knocks the left shoe off, then the cuts
    const first = Array.from({ length: 400 }, (_, n) => rip(12, "left_foot", n)).find((r) => knocked([r], 1, 1, "k").every((k, i) => !!k === !i))!;
    const alone = clothes([first]);
    expect(alone.bare).toEqual([true, false]);
    expect(foot(alone, 0, 0)).toBe(0); // that one found it on
    // and its marks went with it: only the edge of its hole over the shoe is there
    expect([...under(alone, "left_lower_leg", 0)].filter((v) => v !== TIGHTS && v !== OWN.edge[TIGHTS])).toEqual([]);
    for (const side of ["front", "back"] as const) {
      const c = clothes([first, rip(8, "left_foot", 77, side)], { gore: false });
      const s = side === "back" ? 1 : 0;
      expect(foot(c, 0, s), side).toBeGreaterThan(10);
      expect(under(c, "left_lower_leg", s).has(SKIN), side).toBe(true);
    }
    // on the card too
    const [on, off] = [clothes([], {}), clothes([first, rip(8, "left_foot", 77)], { gore: false })].map((c) => c.standing());
    const place = [...OWN.card.foot].flatMap((v, i) => (v === 1 ? [i] : []));
    expect(place.filter((i) => on[i] === BLACK).length).toBeGreaterThan(5);
    expect(place.filter((i) => off[i] === BLACK)).toEqual([]);
    expect(place.some((i) => off[i] === SKIN)).toBe(true);
  });

  it("A hit's chance: 1.2% for each HP, 6% on that foot or shin, by `shoes_slip` and over the hold; the same rips, the same shoes", () => {
    const share = (part: string, hp: number, slip: number, fit: number) =>
      Array.from({ length: 6000 }, (_, n) => knocked([rip(hp, part, n * 7 + 1)], fit, slip, `f${n}`)[0]).filter(Boolean).length / 6000;
    const near = (got: number, want: number) => expect(Math.abs(got / want - 1), `${got} ${want}`).toBeLessThan(0.25);
    const spread = Math.log(1.3 / 0.7) / 0.6; // the mean of 1 / hold
    near(share("torso", 6, 1, 1), 0.072 * spread);
    near(share("left_foot", 3, 1, 1), 0.18 * spread);
    near(share("left_lower_leg", 3, 1, 1.8), (0.18 * spread) / 1.8);
    near(share("right_foot", 6, 2, 1), 0.144 * spread); // the other foot: as anywhere
    const rips = Array.from({ length: 30 }, (_, n) => rip(6, "torso", n));
    expect(knocked(rips, 1, 1, "k")).toEqual(knocked(rips, 1, 1, "k"));
  });

  it('Scenario "Never": with `shoes_slip` 0 no hit and no drag takes one off', () => {
    const rips = Array.from({ length: 200 }, (_, n) => rip(50, n % 2 ? "left_foot" : "right_foot", n));
    expect(knocked(rips, 1, 0, "k")).toEqual([null, null]);
    const fit = new Fit(1, "k");
    for (let n = 0; n < 5000; n++) expect(fit.feel(0, [n % 2 ? 30 : -30, 0, 0], STEP, 0, 6)).toBe(false);
  });

  /** Body `n` in the hand, in shoes. */
  const held = (n: number, part: string, shoe: number, slip = 1) => {
    const b = body(n, [3, 7.3], room(true));
    grab(b, part);
    const shoes = new Shoes(new Fit(1, `k${n}`), slip);
    shoes.by = shoe;
    return { b, shoes };
  };

  it('Scenario "Dragged by the foot": by its shoe at 3 cells a second, that shoe is off within 2 s', () => {
    for (const [n, i] of [[0, 0], [1, 1], [2, 0]]) {
      const { b, shoes } = held(n, `${FEET[i]}_lower_leg`, i);
      const from = b.hand[0];
      let off = Infinity;
      run(b, 2, (t) => {
        b.goal = [from + 3 * CELL * t, 7.3 * CELL];
        if (shoes.step(b.p, 1 / CELL, STEP, true) && shoes.off[i]) off = Math.min(off, t);
      });
      expect(off, `${n}`).toBeLessThan(2);
    }
  });

  it('Scenario "At rest": lying still, or held up with a still hand, for 10 s: they stay on', () => {
    for (const lifted of [false, true]) {
      const { b, shoes } = held(0, "left_lower_arm", -1);
      if (!lifted) b.release();
      else [b.lifting, b.goal] = [true, [b.hand[0], b.hand[2]]];
      let off = false;
      run(b, 10, () => (off = shoes.step(b.p, 1 / CELL, STEP, lifted) || off));
      expect(off, `${lifted}`).toBe(false);
    }
  }, 60_000);

  it("Shaken off in the hand it lasts as the body's place does; the hand tells whose foot is bare", () => {
    const { b, shoes } = held(0, "left_lower_leg", 0);
    const hand = new Hand();
    const thing: Thing = { key: "k", piece: -1, id: "k", cause: "c", z: 0, unit: 1 / CELL, rag: b, order: 0, blood: null, shoes };
    const at = b.held();
    hand.take(thing, "left_lower_leg", at, false, () => [at[0] / CELL, at[2] / CELL], 0);
    let [now, x, shed] = [0, at[0] / CELL, false];
    for (; now < 3000 && !shed; now += 16) {
      hand.frame(now, () => [(x += 0.05), 7.3]);
      shed = hand.shed;
    }
    expect(shed).toBe(true);
    expect(hand.bare("k")).toEqual([true, false]);
    expect(hand.bare("other")).toEqual([false, false]);
    expect(shoes.off[0]!.still).toBe(false);
    hand.release();
    for (const end = now + 4000; now < end; now += 16) hand.frame(now, () => null);
    expect(shoes.off[0]!.still).toBe(true);
    hand.forget(() => "another fall");
    expect(hand.bare("k")).toEqual([false, false]);
  });
});

describe("a loose shoe (torn-clothes)", () => {
  const where = room();

  it("Off a hit it lies still within 3 s, in or beside the rip's cell, never inside what stands, always at the same place", () => {
    const seen = new Set<string>();
    for (let seed = 0; seed < 300; seed++) {
      const cell: [number, number] = [[1, 1], [3, 4], [8, 6], [11, 1], [6, 3], [14, 8]][seed % 6] as [number, number]; // by a wall, a counter, on a table
      for (const i of [0, 1]) {
        const shoe = flightOf({ rip: 0, seed, cell }, i, where)!;
        let t = 0;
        for (; !shoe.still && t < 5; t += SHOE_STEP) shoe.step(where, SHOE_STEP);
        expect(t).toBeLessThanOrEqual(3 + 2 * SHOE_STEP);
        const [x, y, z] = shoe.at;
        expect(Math.max(Math.abs(Math.floor(x) - cell[0]), Math.abs(Math.floor(z) - cell[1]))).toBeLessThanOrEqual(1);
        const top = where.top(Math.floor(x), Math.floor(z)) / CELL;
        expect(top).toBeLessThan(Infinity);
        expect(y).toBeCloseTo(top, 6);
        expect(settled(flightOf({ rip: 0, seed, cell }, i, where)!, where).at).toEqual(shoe.at);
        seen.add(shoe.at.map((v) => v.toFixed(2)).join());
      }
    }
    expect(seen.size).toBeGreaterThan(500);
    expect([COLS, ROWS]).toEqual([16, 10]);
  });

  it('Scenario "Another day": a rip with no cell leaves no shoe, and the foot is still without it', () => {
    const first = Array.from({ length: 400 }, (_, n) => rip(12, "left_foot", n, "front", "slashing", null)).find((r) => knocked([r], 1, 1, "k").every((k, i) => !!k === !i))!;
    const c = clothes([first]);
    expect(c.bare[0]).toBe(true);
    expect(flightOf(c.knocked[0]!, 0, where)).toBeNull();
  });

  it("It is drawn as it was on the foot, its marks on it", () => {
    const [clean, marked] = [clothes([], {}), clothes([rip(9, "right_foot", 3)], { slip: 0 })].map((c) => c.shoe(1)!);
    expect(new Set([...clean.px].filter((v) => v >= 0))).toEqual(new Set([BLACK]));
    expect([...marked.px].some((v) => v >= FIGURE.palette.length)).toBe(true);
    expect([clean.w, clean.h]).toEqual([14, 10]);
  });

  /** The right shoe with the rows from..to of its picture in the tights' ink, but for a strap at `strap`. */
  const opened = (from: number, to: number, strap = -1) => {
    const figure = structuredClone(FIGURE);
    const parts = figure.parts!;
    const p = parts.pieces.right_lower_leg;
    const [black, tights] = [BLACK, TIGHTS].map((v) => v.toString(32));
    const line = parts.shoes!.from - p.y;
    const paint = (rows: string[]) => rows.map((r, y) => (y >= line + from && y < line + to && y !== line + strap ? r.replaceAll(black, tights) : r));
    p.rows = paint(p.rows);
    const first = parts.layers![0].pieces?.right_lower_leg;
    if (first) parts.layers![0].pieces!.right_lower_leg = paint(first);
    return new Clothes(wardrobeOf(figure)!, { rips: [], tearing: 2, slip: 1, gore: true, bare: [false, true] }, "k").shoe(1)!;
  };

  it('Scenario "An open shoe": it goes without the foot in it, and without a strap that hangs by nothing', () => {
    for (const shoe of [opened(0, 5), opened(0, 5, 1)]) {
      expect(new Set([...shoe.px].filter((v) => v >= 0))).toEqual(new Set([BLACK]));
      expect([shoe.w, shoe.h]).toEqual([14, 5]);
    }
  });

  it("What has the foot's colour down to the toe's end is the shoe's own", () => {
    const shoe = opened(5, 10);
    expect(new Set([...shoe.px].filter((v) => v >= 0))).toEqual(new Set([BLACK, TIGHTS]));
    expect(shoe.h).toBe(10);
  });
});
