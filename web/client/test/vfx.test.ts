// The 3D view's effects as mosaic pieces (map-3d-vfx): the planner and the pieces it writes at a time, with no GL
// (vfx/ has no three.js). One test a scenario of the "Effects in 3D", "Flames in 3D", "Gore flies in 3D", "Dust and
// cracks in 3D", "Acid in 3D" and "Shots trail in 3D" requirements; the meshes on a GPU are the `web` Playwright
// tests' (tests/test_web_map_3d.py).
import { describe, expect, it } from "vitest";
import { planAcid, type AcidEffect } from "../src/acid";
import { planBurst, speckAt, type BurstEffect } from "../src/bursts";
import { FLAME_STOPS, plan, type FireEffect } from "../src/fire";
import * as GO from "../src/gore";
import { Ground, rng, sprayCone, sprayDrops, type GroundMark } from "../src/ground";
import { buildSolids, type Shape } from "../src/map3d/solids";
import { builtSides, sideKey, splashY, sprayWalls } from "../src/map3d/stains";
import { CUBE, GLOW, GRAIN, LAUNCH, MAX_VFX, Pieces, SPECK, TONGUE, TRAIL, arcHeight, rgbaOf } from "../src/map3d/vfx/arc";
import { MOUTH_HEIGHT, writeAcid } from "../src/map3d/vfx/acid";
import { CRACK_HEIGHT, DUST_RISE, crackAlpha, writeDust } from "../src/map3d/vfx/dust";
import { ATLAS_FRAMES, ATLAS_H, ATLAS_W, flameAtlas, tongueTop, writeFlames } from "../src/map3d/vfx/flames";
import { LINGER_S, flightsOf, writeFlights, type GoreWorld } from "../src/map3d/vfx/gore";
import { Vfx } from "../src/map3d/vfx/index";
import { SHOT_HEIGHT, SHOT_TRAIL, writeTrail } from "../src/map3d/vfx/shots";
import type { ShotEffect } from "../src/shots";

const STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
const NOWHERE = () => null;
const world = (on = true, raised: [number, number][] = [], sideHeight: GoreWorld["sideHeight"] = NOWHERE): GoreWorld => ({ scene: GO.sceneOf(on, raised, [], [], []), style: STYLE, round: 1, sideHeight });
const mark = (col: number, row: number, kind: string, seed: number, dir: [number, number] = [0, 0], gore: GO.GoreFields = {}): GroundMark => [col, row, kind, seed, dir[0], dir[1], -1, -1, 1, "", gore];

const FIREBOMB: FireEffect = { at: 0, kind: "fire", origin: [10, 5], cells: [[10, 5], [9, 5], [11, 5], [10, 4], [10, 6]], aim: null }; // prettier-ignore
const SPRAY_ACID: AcidEffect = { at: 0, kind: "acid", origin: [2, 2], cells: [[4, 2], [5, 2]], aim: [5, 2], ms: 450 };

/** The pieces `write` puts in a fresh pool. */
function drawn(write: (out: Pieces) => void): Pieces {
  const out = new Pieces();
  write(out);
  return out;
}

/** The tongues and glows of `b` on cell `cell` (their place's cell). */
const onCell = (list: number[][], cell: [number, number]) => list.filter(([x, , z]) => Math.floor(x) === cell[0] && Math.floor(z) === cell[1]);

describe("Effects in 3D", () => {
  it("The same for every viewer: two planners given the same firebomb, acid spray and fresh spray write the same pieces", () => {
    const spray = mark(6, 6, "spray", 4242, [1, 0]);
    const pieces = [0, 1].map(() => {
      const v = new Vfx();
      v.start([FIREBOMB, SPRAY_ACID], 0);
      v.marks([{ mark: spray, born: 0 }], world());
      const out = new Pieces();
      v.write(200, 200, out);
      return out;
    });
    for (const kind of [TONGUE, GLOW, CUBE, SPECK, TRAIL]) expect(pieces[0].all(kind)).toEqual(pieces[1].all(kind));
    expect(pieces[0].total).toBeGreaterThan(0);
    expect(pieces[0].counts[TONGUE]).toBeGreaterThan(0);
    expect(pieces[0].counts[SPECK]).toBeGreaterThan(0);
  });

  it("Ended by a key: after drop() nothing of the firebomb or the spray is written", () => {
    const v = new Vfx();
    v.start([FIREBOMB, SPRAY_ACID], 0);
    expect(drawn((o) => v.write(150, 150, o)).total).toBeGreaterThan(0);
    v.drop();
    const after = drawn((o) => v.write(160, 160, o));
    expect(after.total).toBe(0);
    expect(v.lively(160, 160)).toBe(false);
  });

  it("Past the cap: 9000 pieces asked, MAX_VFX written, the first in plan order", () => {
    // 200 fires of 9 cells each: 1800 burning cells of a glow and four tongues at 200 ms, 9000 pieces
    const fires: FireEffect[] = Array.from({ length: 200 }, (_, i) => {
      const [ox, oy] = [(i % 20) * 3 + 1, Math.floor(i / 20) * 3 + 1];
      const cells: [number, number][] = [];
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) cells.push([ox + dx, oy + dy]);
      return { at: 0, kind: "fire", origin: [ox, oy], cells, aim: null };
    });
    const v = new Vfx();
    v.start(fires, 0);
    const out = drawn((o) => v.write(200, 200, o));
    expect(out.asked).toBe(9000);
    expect(out.total).toBe(MAX_VFX);
    // the same as the first fires written alone, in their order, up to the cap
    const first = new Pieces();
    for (const b of fires.map((f) => plan(f, 0))) writeFlames(b, 200, first);
    expect(out.all(TONGUE)).toEqual(first.all(TONGUE));
    const lastCell = out.get(GLOW, out.counts[GLOW] - 1);
    expect(lastCell.slice(0, 3)).toEqual(first.get(GLOW, out.counts[GLOW] - 1).slice(0, 3));
  });
});

describe("Flames in 3D", () => {
  it("The front reaches a cell: (10,5) burns at 30 ms and (11,5) not; (11,5)'s tongues 0.6 to 1.2 tall at 169 ms; none from 520 ms", () => {
    const b = plan(FIREBOMB, 0);
    const at = (t: number) => drawn((o) => writeFlames(b, t, o));
    const early = at(30);
    expect(onCell(early.all(TONGUE), [10, 5])).toHaveLength(4);
    expect(onCell(early.all(TONGUE), [11, 5])).toHaveLength(0);
    const peak = onCell(at(169).all(TONGUE), [11, 5]);
    expect(peak).toHaveLength(4);
    for (const p of peak) expect(p[4]).toBeGreaterThanOrEqual(0.6), expect(p[4]).toBeLessThanOrEqual(1.2);
    for (const t of [520, 600, 900]) {
      const late = at(t);
      expect(onCell(late.all(TONGUE), [11, 5])).toHaveLength(0);
      expect(onCell(late.all(GLOW), [11, 5])).toHaveLength(0);
    }
  });

  it("Only the area: every tongue's base and every glow lies within (4,4) or (5,4), never on the wall at (6,4)", () => {
    const b = plan({ at: 0, kind: "fire", origin: [4, 4], cells: [[4, 4], [5, 4]], aim: [6, 4] }, 0);
    for (let t = 0; t <= 600; t += 7) {
      const out = drawn((o) => writeFlames(b, t, o));
      for (const p of [...out.all(TONGUE), ...out.all(GLOW)]) {
        expect([4, 5]).toContain(Math.floor(p[0]));
        expect(Math.floor(p[2])).toBe(4);
      }
    }
  });

  it("Leaning with the breath: a cone from (2,5) at (8,5): every tongue's top east of its base", () => {
    const cells: [number, number][] = [3, 4, 5, 6, 7, 8].flatMap((x) => [[x, 4], [x, 5], [x, 6]] as [number, number][]);
    const b = plan({ at: 0, kind: "fire", origin: [2, 5], cells, aim: [8, 5] }, 0);
    let seen = 0;
    for (let t = 0; t <= 900; t += 13)
      for (const p of drawn((o) => writeFlames(b, t, o)).all(TONGUE)) {
        expect(tongueTop(p)[0]).toBeGreaterThan(p[0]);
        seen++;
      }
    expect(seen).toBeGreaterThan(0);
  });

  it("A burning tile: (3,7) has four upright tongues at a heat between 0.44 and 1 at any time, after a key too", () => {
    const v = new Vfx();
    v.standing([[3, 7]], 0);
    v.start([FIREBOMB], 0);
    for (const t of [0, 50, 333, 1000, 5000, 12345]) {
      if (t === 1000) v.drop(); // a key cut a motion short
      const tongues = onCell(drawn((o) => v.write(t, t, o)).all(TONGUE), [3, 7]);
      expect(tongues).toHaveLength(4);
      for (const p of tongues) {
        expect(p[11]).toBe(0); // no lean
        expect(p[5]).toBeGreaterThanOrEqual(0.44);
        expect(p[5]).toBeLessThanOrEqual(1);
      }
    }
  });

  it("The flame atlas: ATLAS_FRAMES frames of blocks in the flat flames' colours, the pale core and the dark tip among them", () => {
    const { data, width, height } = flameAtlas();
    expect([width, height]).toEqual([ATLAS_FRAMES * ATLAS_W, ATLAS_H]);
    const colours: number[][] = [];
    for (let i = 0; i < data.length; i += 4) if (data[i + 3]) colours.push([data[i], data[i + 1], data[i + 2]]);
    const near = (stop: number) => colours.some((c) => c.every((v, j) => Math.abs(v - FLAME_STOPS[stop][j + 1]) <= 24));
    expect(near(0)).toBe(true); // the pale core
    expect(near(3)).toBe(true); // the dark red tip
    for (let i = 3; i < data.length; i += 4) expect([0, 255]).toContain(data[i]); // whole blocks, no soft edge
  });
});

describe("Gore flies in 3D", () => {
  /** The cubes of `m`'s flights at `ms` after its birth. */
  const cubesAt = (flights: ReturnType<typeof flightsOf>, ms: number) => drawn((o) => writeFlights(flights, 0, ms, o)).all(CUBE);

  it("A stab's spurts: leave 0.12 ahead at 0.8 up at 0, 170 and 340 ms, land 300 ms later 0.3 to 0.8 ahead, where the floor draws them", () => {
    const m = mark(6, 4, "spray", 777, [1, 0], { cut: "stab" });
    const flights = flightsOf(m, world());
    const target = GO.targetOf([6.5, 4.5], [1, 0], new Set());
    const { spurts } = GO.stabPlan(rng(777), target, [1, 0], GO.heavyScale(undefined));
    const spurtFlights = flights.filter((f) => f.from[0] === target[0] + 0.12 && f.from[1] === target[1]);
    expect(spurtFlights).toHaveLength(spurts.flat().length);
    expect(new Set(spurtFlights.map((f) => Math.round(f.leave * 1000)))).toEqual(new Set([0, 170, 340]));
    spurtFlights.forEach((f, i) => {
      const d = spurts.flat()[i];
      expect(f.h0).toBe(LAUNCH);
      expect(f.land - f.leave).toBeCloseTo(GO.SPURT_FLIGHT_S);
      expect(f.to).toEqual([d.x, d.y]); // where the floor draws it settled
      expect(f.to[0] - target[0]).toBeGreaterThanOrEqual(0.3);
      expect(f.to[0] - target[0]).toBeLessThanOrEqual(0.8);
      const leaving = drawn((o) => writeFlights([f], 0, f.leave * 1000, o)).get(CUBE, 0);
      expect(leaving[0]).toBeCloseTo(target[0] + 0.12);
      expect(leaving[1]).toBeCloseTo(LAUNCH);
      const landed = drawn((o) => writeFlights([f], 0, f.land * 1000, o)).get(CUBE, 0);
      expect(landed[0]).toBeCloseTo(d.x);
      expect(landed[2]).toBeCloseTo(d.y);
      expect(landed[1]).toBeCloseTo(f.edge / 2); // lying on the floor
      expect(drawn((o) => writeFlights([f], 0, f.leave * 1000 - 1, o)).total).toBe(0); // not before it leaves
    });
  });

  it("Overkill lumps: 7 cubes leave the cell's centre, tumble and land at 400 ms on lumpPlan()'s places; none flies after", () => {
    let seed = 1;
    while (rng(seed)() >= 0.01) seed++; // u = 2 r() - 1 of the mark's seed: about -1
    const m = mark(8, 8, "lumps", seed, [0, 1], { over: 1.2 });
    const flights = flightsOf(m, world());
    const { lumps } = GO.lumpPlan(rng(seed), [8.5, 8.5], [0, 1], 1.2);
    expect(flights).toHaveLength(7);
    expect(lumps).toHaveLength(7);
    flights.forEach((f, i) => {
      expect(f.from).toEqual([8.5, 8.5]);
      expect(f.land).toBe(GO.LUMP_FLIGHT_S);
      expect(f.to).toEqual([lumps[i].x, lumps[i].y]);
      expect(Math.hypot(f.to[0] - 8.5, f.to[1] - 8.5)).toBeGreaterThanOrEqual(0.55);
      expect(Math.hypot(f.to[0] - 8.5, f.to[1] - 8.5)).toBeLessThanOrEqual(1.3);
      expect(Math.abs(f.spin)).toBe(1.5);
    });
    const mid = cubesAt(flights, 200);
    expect(mid.some((p) => p[10] !== 0)).toBe(true); // tumbling
    const out = new Pieces();
    expect(writeFlights(flights, 0, 399, out)).toBe(7);
    out.reset();
    expect(writeFlights(flights, 0, 400, out)).toBe(0);
    expect(cubesAt(flights, 400).map((p) => [p[0], p[2]])).toEqual(lumps.map((l) => [expect.closeTo(l.x), expect.closeTo(l.y)]));
    expect(cubesAt(flights, 400 + LINGER_S * 1000 + 1)).toHaveLength(0);
  });

  it("A slash's cast-off: each swoosh drop lands at its sweep's time, all by 0.24 s, on castoffPlan()'s places", () => {
    const m = mark(6, 4, "spray", 99, [0, 1], { cut: "slash", share: 0.25 });
    const flights = flightsOf(m, world());
    const target = GO.targetOf([6.5, 4.5], [0, 1], new Set());
    const { swooshes, splats } = GO.castoffPlan(rng(99), target, [0, 1], 1);
    expect(splats).toHaveLength(3);
    const swoosh = flights.filter((f) => f.from[0] === target[0] && f.from[1] === target[1]);
    const drops = swooshes.flatMap((ds, k) => ds.map((d) => ({ d, k })));
    expect(swoosh).toHaveLength(drops.length);
    swoosh.forEach((f, i) => {
      expect(f.land).toBeCloseTo(GO.swooshLand(drops[i].k, drops[i].d));
      expect(f.land).toBeLessThanOrEqual(0.24);
      expect(f.to).toEqual([drops[i].d.x, drops[i].d.y]);
    });
  });

  it("Bone, not blood: a bone spray's cubes are bone's fresh colour, nine at most", () => {
    const m = mark(6, 4, "spray", 321, [1, 0], { gore: "bone", over: 1 });
    const flights = flightsOf(m, world());
    expect(flights.length).toBeGreaterThan(0);
    expect(flights.length).toBeLessThanOrEqual(9);
    const bone = GO.MATERIALS.bone[0].map((v) => v / 255);
    for (const f of flights) expect(f.rgba.slice(0, 3)).toEqual(bone.map((v) => expect.closeTo(v, 5)));
  });

  it("Blood against the wall: a stopped drop ends on the shared edge (at its splash on a built side, else at its foot), never past it", () => {
    // the target on (5,3), the spray pointing east at the wall on (6,3)
    const WALL: Shape = [1.15, 0, "brick", "#9e9e9e", "#202326"];
    const rows = Array.from({ length: 8 }, (_, r) => Array.from({ length: 10 }, (_, c) => (c === 6 && r === 3 ? 1 : 0)));
    const sides = builtSides(buildSolids({ at: [0, 0], shapes: [WALL], cells: rows }).sides, [WALL]);
    const height = (cell: [number, number], face: "n" | "s" | "e" | "w") => sides.get(sideKey(cell[0], cell[1], face))?.height ?? null;
    const m = mark(5, 3, "spray", 4242, [1, 0], { share: 1.5 });
    for (const [w, built] of [[world(true, [[6, 3]], height), true], [world(true, [[6, 3]]), false]] as const) {
      const walls = sprayWalls(m, w.scene);
      expect(walls.length).toBeGreaterThan(0);
      const flights = flightsOf(m, w);
      for (const s of walls) {
        const f = flights[s.d.i];
        expect(f.to).toEqual([s.d.x, s.d.y]);
        expect(f.to[0]).toBeCloseTo(6, 1); // on the edge
        expect(f.h1).toBe(built ? splashY(s, 1.15) : 0);
      }
      // the cubes on the wall's row never past its west edge (x 6)
      for (let ms = 0; ms <= 400; ms += 5) for (const p of cubesAt(flights, ms)) if (p[2] >= 3 && p[2] < 4) expect(p[0]).toBeLessThanOrEqual(6 + 1e-6);
    }
  });

  it("An old mark: a spray there at the first draw, or before fresh_from, makes no flight", () => {
    const spray = mark(6, 6, "spray", 4242, [1, 0]);
    const g = new Ground();
    g.airborne = true;
    g.setGore(GO.sceneOf(true, [], [], [], []));
    g.update([spray], STYLE, 0); // the first draw
    expect(g.arrivals()).toEqual([]);
    const later = mark(7, 6, "spray", 99, [1, 0]);
    g.update([spray, later], STYLE, 500, 2); // fresh_from past both
    expect(g.arrivals()).toEqual([]);
    const v = new Vfx();
    v.marks(g.arrivals(), world());
    expect(drawn((o) => v.write(600, 600, o)).total).toBe(0);
    g.update([spray, later, mark(8, 6, "spray", 5, [1, 0])], STYLE, 700, 2); // a fresh one: it flies
    expect(g.arrivals().map((a) => [a.mark[3], a.born])).toEqual([[5, 700]]);
  });

  it("Gore off: a fresh spray's cone drops fly and land, the lumps make nothing", () => {
    const spray = mark(6, 6, "spray", 4242, [1, 0]);
    const off = world(false);
    const flights = flightsOf(spray, off);
    const { at, origin } = sprayDrops(rng(4242), [6.5, 6.5], [1, 0]);
    expect(flights.map((f) => f.to)).toEqual(at(1).map(([x, y]) => [x, y]));
    for (const f of flights) expect([f.from, f.land]).toEqual([origin, GO.CONE_LAND_S]);
    expect(flightsOf(mark(6, 6, "lumps", 5, [0, 1], { over: 1 }), off)).toEqual([]);
    expect(sprayCone(spray, off.scene).seed).toBe(4242);
  });
});

describe("Dust and cracks in 3D", () => {
  it("Shoved into the wall: 14 specks and 4 chips going west, the specks rising, the chips down at their life, nothing from 1200 ms", () => {
    const p = planBurst({ at: 0, kind: "dust", cell: [6, 2], dir: [1, 0] } as BurstEffect, 0);
    const start = drawn((o) => writeDust(p, 0, o));
    expect(start.counts[SPECK]).toBe(14);
    expect(start.counts[CUBE]).toBe(4);
    const later = drawn((o) => writeDust(p, 300, o));
    start.all(SPECK).forEach((s, i) => {
      const l = later.get(SPECK, i);
      expect(l[0]).toBeLessThan(s[0]); // west
      expect(l[1]).toBeGreaterThan(s[1]); // rising
      expect(l[1]).toBeLessThanOrEqual(DUST_RISE);
    });
    start.all(CUBE).forEach((c, i) => expect(later.get(CUBE, i)[0]).toBeLessThan(c[0]));
    for (const s of p.specks.filter((x) => x.chip)) {
      const out = drawn((o) => writeDust({ ...p, specks: [s] }, s.life - 0.01, o));
      const [x, y, z] = out.get(CUBE, 0);
      const [ex, ez] = speckAt(s, s.life);
      expect([x, z]).toEqual([expect.closeTo(ex, 3), expect.closeTo(ez, 3)]);
      expect(y).toBeLessThan(0.05); // on the floor
    }
    expect(drawn((o) => writeDust(p, 1200, o)).total).toBe(0);
  });

  it("A squeeze: a crack shows its fade over its cell until 400 ms, the square CRACK_HEIGHT up", () => {
    const p = planBurst({ at: 0, kind: "crack", cell: [3, 2], dir: null } as BurstEffect, 0);
    expect(p.lines).toHaveLength(6);
    expect(crackAlpha(p, 0)).toBe(1);
    expect(crackAlpha(p, 200)).toBeCloseTo(0.5);
    expect(crackAlpha(p, 400)).toBeNull();
    expect(CRACK_HEIGHT).toBe(0.8);
    const v = new Vfx();
    v.start([{ at: 0, kind: "crack", cell: [3, 2], dir: null } as BurstEffect], 0);
    expect(v.write(100, 100, new Pieces()).cracks.map((c) => c.plan.effect.cell)).toEqual([[3, 2]]);
    expect(v.write(400, 400, new Pieces()).cracks).toEqual([]);
  });
});

describe("Acid in 3D", () => {
  it("The spray: 14 droplets, each nowhere before it leaves, at 0.9 up by the mouth as it leaves, on the floor at its `to` once landed", () => {
    const p = planAcid(SPRAY_ACID, 0);
    expect(p.drops).toHaveLength(14);
    for (const d of p.drops) {
      const one = { ...p, drops: [d] };
      expect(drawn((o) => writeAcid(one, d.leave - 1, o)).total).toBe(0);
      const leaving = drawn((o) => writeAcid(one, d.leave, o)).all(SPECK).at(-1)!;
      expect(leaving[1]).toBeCloseTo(MOUTH_HEIGHT);
      expect(Math.hypot(leaving[0] - 2.9, leaving[2] - 2.5)).toBeLessThan(0.1);
      const landed = drawn((o) => writeAcid(one, d.land, o)).get(CUBE, 0);
      expect([landed[0], landed[2]]).toEqual([expect.closeTo(d.to[0]), expect.closeTo(d.to[1])]);
      expect(landed[1]).toBeLessThan(0.02);
      expect(landed[4]).toBeLessThan(0.01); // a flat blot
      expect(landed[6]).toBeCloseTo(156 / 255);
    }
    expect(drawn((o) => writeAcid(p, 900, o)).total).toBe(0);
    for (const s of drawn((o) => writeAcid(p, 100, o)).all(SPECK)) expect(s[3] * GRAIN).toBeCloseTo(Math.round(s[3] * GRAIN)); // whole grains
  });

  it("A burn: 14 pale green specks rise from the cell, each higher at 300 ms than at 100 ms while it lives, none from 700 ms", () => {
    const p = planAcid({ at: 0, kind: "acid_puff", cell: [3, 3] }, 0);
    expect(p.specks).toHaveLength(14);
    const [a, b] = [100, 300].map((t) => drawn((o) => writeAcid(p, t, o)));
    expect(a.counts[SPECK]).toBe(14);
    expect(a.counts[CUBE]).toBe(1); // the green flush, for its first 260 ms
    expect(b.counts[CUBE]).toBe(0);
    const fizz = rgbaOf("206,240,140");
    p.specks.forEach((s, i) => {
      expect(a.get(SPECK, i).slice(6, 9)).toEqual(fizz.slice(0, 3).map((v) => expect.closeTo(v, 6)));
      if (s.life <= 300) return;
      const j = p.specks.slice(0, i).filter((x) => x.life > 300).length;
      expect(b.get(SPECK, j)[1]).toBeGreaterThan(a.get(SPECK, i)[1]);
    });
    expect(drawn((o) => writeAcid(p, 700, o)).total).toBe(0);
  });
});

describe("Shots trail in 3D", () => {
  it("A thrown knife: at 150 ms the trail's specks lie 0.7 up on the line between x 4.3 and 5.5; nothing from 300 ms", () => {
    const knife: ShotEffect = { at: 0, kind: "shot", from: [2, 2], to: [8, 2], ms: 300, glyph: "/", colour: "#c0c0c0" };
    const trail = drawn((o) => writeTrail(knife, 150, o)).all(TRAIL);
    expect(trail).toHaveLength(SHOT_TRAIL);
    for (const [x, y, z] of trail) {
      expect(y).toBeCloseTo(SHOT_HEIGHT, 6);
      expect(z).toBeCloseTo(2.5);
      expect(x).toBeGreaterThanOrEqual(4.3 - 1e-9);
      expect(x).toBeLessThanOrEqual(5.5 + 1e-9);
    }
    expect(trail.map((p) => p[9])).toEqual([...trail.map((p) => p[9])].sort((a, b) => b - a)); // fading from the head back
    const v = new Vfx();
    v.start([knife], 0);
    expect(drawn((o) => v.write(150, 150, o)).counts[TRAIL]).toBe(SHOT_TRAIL);
    expect(drawn((o) => v.write(301, 301, o)).total).toBe(0);
  });

  it("The arc: from its height, ARC x its distance over the line at its middle, down at its end", () => {
    expect(arcHeight(0.8, 1, 0)).toBe(0.8);
    expect(arcHeight(0.8, 1, 1)).toBe(0);
    expect(arcHeight(0, 2, 0.5)).toBeCloseTo(0.7);
  });
});
