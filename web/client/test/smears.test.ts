// The blood of the dragged bodies (map-3d-smears): what they carry, lay and wipe, by the prototype's own checks on the game's solver and
// marks. How it is drawn: smearviews.test.ts.
import { describe, expect, it } from "vitest";
import { AGED, type GroundMark } from "../src/ground";
import { STEP, type V } from "../src/map3d/drag";
import { Hand, type Thing } from "../src/map3d/hand";
import { FILM, LevelSmears, SMEAR, type Stage } from "../src/map3d/smears";
import type { LostEntry } from "../src/map3d/ragdoll";
import { CELL } from "./dragged";
import { ALL, COUNTER, PX, columns, fresh, grab, laid, load, make, pixels, pool, run, slide, solids, stage, sum, total, world } from "./smeared";

describe("the blood a dragged body carries", () => {
  it("leads out of its own pool, which has less where the body passed", () => {
    const o = world(stage({ ground: [pool(4, 4), pool(4, 5, 0, 6), pool(3, 5, 0, 7)] }), { own: 0 });
    const before = o.level.poolsIn(ALL);
    grab(o);
    slide(o, 7, 3);
    expect(total(columns(o).slice(6))).toBeGreaterThan(20);
    expect(o.level.poolsIn([3, 4, 5, 6])).toBeLessThan(before * 0.95);
    expect(o.level.wipes).toBeGreaterThan(0);
  });

  it("lays nothing of a clean body on a clean floor", () => {
    const o = world(stage(), { own: 0 });
    grab(o);
    slide(o, 6, 3);
    expect([laid(o), o.level.rev]).toEqual([0, 0]);
  });

  it("goes on in another's blood, in its ink", () => {
    const green = (c: number, r: number, seed: number) => pool(c, r, 0, seed, "#3a7a1e");
    const o = world(stage({ ground: [green(6, 4, 1), green(6, 5, 2), green(7, 4, 3), green(7, 5, 4)] }), { own: 0 });
    grab(o);
    slide(o, 9, 4);
    const past = [...pixels(o)].filter((p) => p.x > 9 * PX);
    expect(past.length).toBeGreaterThan(10);
    expect(past.every((p) => p.ink[1] > p.ink[0])).toBe(true);
  });

  it("is spent going to and fro, and lays no more when taken again", () => {
    const o = world(stage());
    grab(o);
    const after: number[] = [];
    for (let i = 0; i < 20; i++) {
      slide(o, i % 2 ? -2 : 2, 0.7);
      after.push(laid(o));
    }
    expect(load(o)).toBe(0);
    expect(after[19]).toBe(after[10]);
    o.rag.release();
    run(o, 1.5);
    grab(o);
    slide(o, 4, 1.5);
    expect(laid(o)).toBe(after[19]);
  });

  it("is none of bones, dragged through their own chips", () => {
    const o = world(stage({ ground: [pool(4, 5, 0, 5, "", { gore: "bone" }), pool(5, 5, 0, 6, "", { gore: "bone" })] }), { look: { mat: "bone" } });
    grab(o);
    slide(o, 6, 3);
    expect([laid(o), o.level.wipes]).toEqual([0, 0]);
  });

  it("starts on the parts that are bloody alone", () => {
    const o = world(stage(), { own: 0.5, stained: new Set(["torso"]) });
    expect([...o.b!.parts.values()].filter((q) => q.load).map((q) => [q.name, q.load])).toEqual([["torso", 0.5]]);
  });
});

describe("wiped pools", () => {
  const four = [pool(6, 4, 0, 1), pool(6, 5, 0, 2), pool(7, 4, 0, 3), pool(7, 5, 0, 4)];

  it("are used up, down to a thin stain, and make no blood", () => {
    const o = world(stage({ ground: four }), { own: 0 });
    const wipe = o.level.wipe.bind(o.level);
    let kept = 0;
    let touched = false;
    o.level.wipe = (...a) => {
      const got = wipe(...a);
      if (got) touched = true;
      kept += got?.kept ?? 0;
      return got;
    };
    const first = o.level.poolsIn(ALL);
    grab(o);
    const [lay, left]: [number[], number[]] = [[], [first]];
    for (let i = 0; i < 10; i++) {
      const was = laid(o);
      touched = false;
      slide(o, i % 2 ? -8 : 8, 1.2);
      left.push(o.level.poolsIn(ALL));
      lay.push(laid(o) - was);
      if (touched) expect(left[i + 1]).toBeLessThan(left[i]);
    }
    expect(first - left[10]).toBeCloseTo(kept, 0); // what it lost is what the body took: the rest is pushed about
    expect(Math.max(...lay.slice(-2))).toBeLessThan(Math.max(...lay) * 0.2);
    // where there was more than a thin stain there still is one
    const whole = fresh(o.at);
    let thinnest = 1;
    for (let y = 4 * PX; y < 6 * PX; y++) for (let x = 6 * PX; x < 8 * PX; x++) if (whole.poolAt(x, y) > FILM) thinnest = Math.min(thinnest, o.level.poolAt(x, y));
    expect(thinnest).toBeGreaterThan(FILM - 0.001);
    expect(thinnest).toBeLessThan(FILM + 0.1);
  });

  it("are pushed along by a body that has room for no more", () => {
    const o = world(stage({ ground: four }));
    const past = () => o.level.poolsIn([9, 3, 14, 7]);
    grab(o);
    const free = SMEAR.lasts;
    SMEAR.lasts = 1e9; // it stays soaked
    try {
      const [all, was] = [o.level.poolsIn(ALL), past()];
      slide(o, 9, 3);
      expect(past()).toBeGreaterThan(was + 2);
      expect(o.level.poolsIn(ALL)).toBeCloseTo(all, 0);
    } finally {
      SMEAR.lasts = free;
    }
  });

  it("show a mark made after whole", () => {
    const o = world(stage({ ground: four }), { own: 0 });
    grab(o);
    slide(o, 9, 2);
    const wiped = o.level.poolsIn([6, 4, 7, 5]);
    const more = pool(6, 5, 1, 9);
    const alone = fresh(stage({ ground: [more], round: 1 }));
    o.level.set({ ...o.at, ground: [...four, more], round: 1 });
    expect(o.level.poolsIn([6, 4, 7, 5])).toBeGreaterThan(wiped);
    for (let y = 5 * PX; y < 6 * PX; y++) for (let x = 6 * PX; x < 7 * PX; x++) expect(o.level.poolAt(x, y)).toBeGreaterThanOrEqual(alone.poolAt(x, y) - 0.01);
  });
});

describe("smears on the floor", () => {
  it("fade, break into lines along the way, and stop", () => {
    const o = world(stage(), { key: "b" });
    grab(o, "right_lower_leg");
    slide(o, 10, 5);
    run(o, 1);
    const all = columns(o, "b");
    const first = all.findIndex((v) => v > 60) + 1; // the first cell it crossed whole
    expect(all[first]).toBeGreaterThan(all[first + 2]);
    expect(all.slice(-4, -1)).toEqual([0, 0, 0]);
    // clean lines along the way at its thin end: rows with nothing between rows with some
    const rows = new Set([...pixels(o)].filter((p) => Math.floor(p.x / PX) === first + 3).map((p) => p.y));
    expect(Math.max(...rows) - Math.min(...rows) + 1).toBeGreaterThan(rows.size);
  });

  it("have no gap however fast", () => {
    const o = world(stage());
    grab(o);
    slide(o, 3, 0.3);
    run(o, 0.3);
    const at = new Set([...pixels(o)].map((p) => p.x));
    const [lo, hi] = [Math.min(...at), Math.max(...at)];
    expect(hi - lo).toBeGreaterThan(3 * PX);
    for (let x = lo; x <= hi; x++) expect(at.has(x)).toBe(true);
  });

  it("go on from a stump", () => {
    const far = (lost?: LostEntry) => {
      const o = world(stage(), { lost });
      grab(o);
      slide(o, 10, 5);
      return Math.max(...[...pixels(o)].map((p) => p.x));
    };
    expect(far(["cut", 5, ["right_lower_leg"]])).toBeGreaterThan(far() + PX);
  });

  it("are not laid on water", () => {
    const water: [number, number][] = [5, 6].flatMap((c) => [3, 4, 5, 6, 7].map((r): [number, number] => [c, r]));
    const o = world(stage({ liquid: { water, lava: [] } as unknown as Stage["liquid"] }));
    grab(o);
    slide(o, 8, 3);
    const all = columns(o);
    expect(all.slice(5, 7)).toEqual([0, 0]);
    expect(all[4]).toBeGreaterThan(0);
  });
});

describe("drips from a lifted body", () => {
  it("fall slower and slower, a dozen to a load", () => {
    const o = world(stage(), { own: 1, stained: new Set(["torso"]), at: [6, 5] });
    for (const q of o.b!.parts.values()) if (q.name !== "torso") q.load = 0;
    grab(o, "torso");
    o.rag.lifting = true;
    o.b!.parts.get("torso")!.load = 0;
    run(o, 1);
    o.b!.parts.get("torso")!.load = 1;
    const at: number[] = [];
    let was = o.level.drops.length;
    run(o, 20, (t) => {
      const now = o.level.drops.length;
      if (now > was) at.push(t);
      was = now;
    });
    expect(at.length).toBeGreaterThanOrEqual(11);
    expect(at.length).toBeLessThanOrEqual(13);
    expect(at.at(-1)! - at.at(-2)!).toBeGreaterThan(at[1] - at[0]);
    expect(at.at(-1)).toBeLessThan(15);
  });

  it("leave their spots on the table under it", () => {
    const table: [number, number, number][] = [5, 6, 7, 8].flatMap((c) => [3, 4, 5, 6].map((r): [number, number, number] => [c, r, 0.5]));
    const o = world(stage({ solids: solids(table) }), { own: 0, at: [7, 5] });
    grab(o, "torso");
    o.rag.lifting = true;
    run(o, 1);
    o.b!.parts.get("torso")!.load = 1;
    run(o, 6);
    expect(sum(o.level.of("a").tops)).toBeGreaterThan(5);
    expect(laid(o)).toBe(0);
  });
});

describe("prints where a body lands", () => {
  const dropped = (up: number) => {
    const o = world(stage(), { own: 0, at: [6, 5] });
    grab(o, "torso");
    o.rag.lifting = true;
    run(o, up);
    for (const q of o.b!.parts.values()) q.load = 1;
    o.rag.release();
    let thrown = 0;
    let most = 0;
    run(o, 4, () => {
      thrown += Math.max(0, o.level.drops.length - most);
      most = o.level.drops.length;
    });
    return { o, thrown };
  };

  it("are bigger from higher, with drops thrown round them, and none come at rest", () => {
    const [low, high] = [dropped(0.17), dropped(1.32)];
    expect(laid(high.o)).toBeGreaterThan(laid(low.o));
    expect(high.thrown).toBeGreaterThan(low.thrown);
    for (const { o } of [low, high]) {
      expect(o.rag.awake).toBe(false);
      const was = laid(o);
      run(o, 1);
      expect(laid(o)).toBe(was);
    }
  });
});

describe("blood on what a body hits", () => {
  it("lies on a counter's top, inside its edges, and goes with it", () => {
    const counter = [3, 4].flatMap((c) => [3, 4].map((r): [number, number, number, number] => [c, r, COUNTER, 0.06]));
    const o = world(stage({ solids: solids(counter) }), { at: [2, 6] });
    grab(o);
    o.rag.lifting = true;
    run(o, 1);
    slide(o, 1, 1, -2.6);
    run(o, 0.6);
    o.rag.release();
    run(o, 1);
    grab(o);
    slide(o, 0, 1.5, 3);
    const { tops } = o.level.of("a");
    expect(sum(tops)).toBeGreaterThan(5);
    for (const [id, tile] of tops) {
      const [c, r] = [id % 4096, Math.floor(id / 4096)];
      expect([3, 4]).toContain(c);
      expect([3, 4]).toContain(r);
      // the counter's outer edges are bare
      for (let i = 0; i < PX; i++) {
        if (c === 3) expect(tile.much[i * PX]).toBe(0);
        if (c === 4) expect(tile.much[i * PX + PX - 1]).toBe(0);
        if (r === 3) expect(tile.much[i]).toBe(0);
      }
    }
    const floor = [...pixels(o)].length;
    o.level.set({ ...o.at, solids: solids() });
    expect(o.level.holds[1]).toBe(0);
    expect([...o.level.of("a").sides.keys()].filter((k) => /^[34],[34],/.test(k))).toEqual([]);
    expect([...pixels(o)].length).toBe(floor);
    expect([...pixels(o)].filter((p) => p.x >= 48 && p.x < 80 && p.y >= 48 && p.y < 80)).toEqual([]);
  });

  it("prints the side of the wall it is thrown at, and runs down", () => {
    const o = world(stage(), { at: [11, 7] });
    grab(o);
    o.rag.lifting = true;
    run(o, 1.2);
    let hit = Infinity;
    const dab = o.level.dab.bind(o.level);
    o.level.dab = (of, p, ...rest) => {
      if (p.side && hit === Infinity) hit = p.tall - p.y / PX;
      dab(of, p, ...rest);
    };
    slide(o, 2.6, 0.32);
    o.rag.release();
    for (let i = 0; i < 200 && hit === Infinity; i++) run(o, STEP);
    const [side, tile] = [...o.level.of("a").sides][0];
    const print = Array.from(tile.much, (v, i) => (v ? 1.15 - Math.floor(i / PX) / PX : 0)).filter((v) => v);
    expect(Math.min(...print.map((y) => Math.abs(y - hit)))).toBeLessThan(0.1);
    const low = Math.min(...print);
    run(o, 4);
    expect(new Set([...o.level.of("a").sides.keys()].map((k) => k.split(",")[2]))).toEqual(new Set(["w"]));
    const after = Math.min(...[...o.level.of("a").sides.values()].flatMap((t) => Array.from(t.much, (v, i) => (v ? 1.15 - Math.floor(i / PX) / PX : 9))));
    expect(after).toBeLessThan(low);
    expect(side.endsWith(",w")).toBe(true);
  });
});

describe("how long the smears stay", () => {
  const two = [pool(6, 4, 0, 1), pool(6, 5, 0, 2), pool(7, 5, 0, 3)];

  it("go with the body's entry, what it wiped back, the other's as it was", () => {
    const s = stage({ ground: two });
    const a = world(s, { key: "a", at: [3, 5] });
    grab(a);
    slide(a, 6, 2);
    const only = a.level.floor(ALL)!;
    const b = world(s, { key: "b", at: [3, 5] }, a.level);
    grab(b);
    slide(b, 8, 2);
    a.level.forget("b");
    const now = a.level.floor(ALL)!;
    expect(now.much).toEqual(only.much);
    for (let i = 0; i < now.ground.length; i++) expect(now.ground[i] + now.pushed[i]).toBeCloseTo(only.ground[i] + only.pushed[i], 4);
    a.level.forget("a");
    expect([a.level.floor(ALL), a.level.holds]).toEqual([null, [0, 0, 0]]);
    expect(a.level.poolsIn(ALL)).toBeCloseTo(fresh(s).poolsIn(ALL), 3);
  });

  it("age as the marks do", () => {
    const o = world(stage({ round: 3 }));
    grab(o);
    slide(o, 4, 1);
    const [fresh] = pixels(o);
    o.level.set({ ...o.at, round: 9 });
    const [old] = pixels(o);
    old.ink.forEach((v, k) => expect(v).toBeCloseTo(fresh.ink[k] + (AGED[k] - fresh.ink[k]) * 0.5, 1));
  });

  it("are none with the gore off, and those there go", () => {
    const o = world(stage({ ground: two }));
    grab(o);
    slide(o, 6, 1);
    o.level.set({ ...o.at, gore: false });
    expect([o.level.floor(ALL), o.level.holds, o.level.wipes]).toEqual([null, [0, 0, 0], 0]);
    // the body still in the hand goes on, bleeding nothing
    slide(o, 3, 1);
    o.rag.lifting = true;
    run(o, 1);
    o.rag.release();
    run(o, 2);
    expect([o.level.floor(ALL), o.level.holds, o.level.wipes, o.level.drops.length]).toEqual([null, [0, 0, 0], 0, 0]);
  });
});

describe("the hand", () => {
  it("steps a body's blood after the body, which moves exactly as without", () => {
    const paths = [true, false].map((blood) => {
      const o = world(stage({ ground: [pool(6, 5)] }), { blood });
      grab(o);
      o.rag.lifting = true;
      slide(o, 4, 1.5);
      o.rag.release();
      run(o, 2);
      return JSON.stringify(o.rag.pts.map((q): V => [q.x, q.y, q.z]));
    });
    expect(paths[0]).toBe(paths[1]);
  });

  it("forgets the blood with the body", () => {
    const hand = new Hand();
    const o = world(stage(), {}, new LevelSmears(make));
    let gone = "";
    hand.smears.forget = (key) => void (gone = key);
    (hand as unknown as { things: Map<string, Thing> }).things.set("a", { key: "a", piece: null, id: "a", cause: "x", z: 0, unit: 1 / CELL, rag: o.rag, order: 0, blood: o.b } as unknown as Thing);
    hand.forget(() => null);
    expect(gone).toBe("a");
  });
});
