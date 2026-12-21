// Gore in 3D (map-3d-vfx), with no three.js: a fresh gore mark's flying pieces as cubes that leave the struck fighter
// and land where, and when, the floor draws them settled. Every flight comes from the plan the floor draws the mark
// from (ground.ts sprayCone() and sprayDrops(), gore.ts castoffPlan(), stabPlan(), lumpPlan(), splashPlan(),
// splatPlan(), debrisPlan()), so a cube lands on its stain; the 3D floor (Ground.airborne) shows a piece only from
// its landing on. A drop the floor stops at a wall's edge ends where the wall's splash is (map3d/stains.ts
// sprayWalls(): its height on the side), a lump stopped by a wall where its splat is; on a side the scene doesn't
// build, at the wall's foot. Flights run on the clock the floor's marks age on (each mark's `born`).
import * as GO from "../../gore";
import { ASH_ALPHA, BONE_CHIPS, goreInks, ageOf, rng, sprayCone, sprayDrops, type GroundMark, type MarkStyle } from "../../ground";
import type { Facing } from "../solids";
import { lumpWalls, lumpY, sprayWalls, splashY } from "../stains";
import { CUBE, LAUNCH, arcHeight, grains, rgbaOf, type Pieces } from "./arc";

export const LOW_LAUNCH = 0.15; // a splash's and a splat's drops leave this high (they splash off the pool)
export const TUMBLE = 1.5; // a lump turns this many times over its flight
export const LINGER_S = 0.08; // a landed piece lies this long (the floor's young marks step every YOUNG_FRAME_MS)
const TUMBLE_SALT = 0x7b1d; // a lump's tumble: from the mark's seed xor this (the floor's streams untouched)

/** A piece's flight: when it leaves and lands (s from its mark's birth), from where and how high, to where and how high
 * (0: the floor; a wall's splash), its cube's edge, its colour, and its tumble (turns over the flight) about an axis. */
export interface Flight {
  leave: number;
  land: number;
  from: [number, number];
  h0: number;
  to: [number, number];
  h1: number;
  edge: number;
  rgba: [number, number, number, number];
  spin: number;
  axis: number;
}

/** What flightsOf() needs of the map: the gore scene, the marks' look, the node's round, and a side's height (null: a
 * side the scene doesn't build). */
export interface GoreWorld {
  scene: GO.GoreScene;
  style: MarkStyle;
  round: number;
  sideHeight: (cell: [number, number], face: Facing) => number | null;
}

/** The flights of fresh mark `m`, in its plan's order (a cone's drops, then its cut's; lumps after). None for a kind
 * that doesn't fly, or for a gore kind with the gore flag off. */
export function flightsOf(m: GroundMark, w: GoreWorld): Flight[] {
  const { scene } = w;
  const [col, row, kind, seed, dx, dy] = m;
  const f = GO.fieldsOf(m);
  const mat = scene.on && f.gore && f.gore !== "blood" ? f.gore : "";
  const ink = goreInks(w.style, m[9] || undefined, mat, scene.on ? GO.envOf(scene, col, row) : "", ageOf(m, w.round));
  const blood = rgbaOf(ink.blood(0));
  const c: [number, number] = [col + 0.5, row + 0.5];
  const out: Flight[] = [];
  const fly = (leave: number, land: number, from: [number, number], h0: number, to: [number, number], size: number, rgba = blood, h1 = 0) =>
    out.push({ leave, land, from, h0, to, h1, edge: grains(size), rgba, spin: 0, axis: 0 });
  if (kind === "spray") {
    if (!scene.on) {
      const { at, origin } = sprayDrops(rng(seed), c, [dx, dy]);
      for (const [x, y, , ry] of at(1)) fly(0, GO.CONE_LAND_S, origin, LAUNCH, [x, y], 2 * ry);
      return out;
    }
    const cone = sprayCone(m, scene);
    const { at, origin } = sprayDrops(rng(cone.seed), cone.c, cone.dir, cone.big, scene.raised);
    const walls = new Map(sprayWalls(m, scene).map((s) => [s.d.i, s]));
    const rgba: [number, number, number, number] = mat === "ash" ? [blood[0], blood[1], blood[2], ASH_ALPHA] : blood;
    const drops = at(1);
    drops.slice(0, mat === "bone" ? BONE_CHIPS : drops.length).forEach(([x, y, , ry], i) => {
      const wall = walls.get(i);
      const height = wall ? w.sideHeight(wall.d.cell, wall.d.face) : null;
      fly(0, GO.CONE_LAND_S, origin, LAUNCH, [x, y], 2 * (mat === "bone" ? ry * 0.4 : ry), rgba, wall && height !== null ? splashY(wall, height) : 0);
    });
    if (mat === "bone" || (f.cut !== "slash" && f.cut !== "stab")) return out;
    const dir: [number, number] = [dx, dy];
    const target = GO.targetOf(c, dir, scene.raised);
    const heavy = GO.heavyScale(f.share, GO.capsOf(scene));
    if (f.cut === "slash") {
      GO.castoffPlan(rng(seed), target, dir, heavy).swooshes.forEach((drops, k) => {
        for (const d of drops) fly(0, GO.swooshLand(k, d), target, LAUNCH, [d.x, d.y], 2 * d.r);
      });
    } else {
      const from = GO.spurtFrom(target, dir);
      for (const spurt of GO.stabPlan(rng(seed), target, dir, heavy).spurts) for (const d of spurt) fly(d.t, d.t + GO.SPURT_FLIGHT_S, from, LAUNCH, [d.x, d.y], 2 * d.r);
    }
    return out;
  }
  if (!scene.on) return out;
  if (kind === "lumps") {
    const { lumps } = GO.lumpPlan(rng(seed), c, [dx, dy], f.over ?? GO.LUMP_SHARE, GO.capsOf(scene));
    const walls = new Map(lumpWalls(m, scene).map((wl) => [wl.j, wl]));
    const tumble = rng(seed ^ TUMBLE_SALT);
    const rgba = rgbaOf(GO.LUMP_INK[mat] ?? ink.blood(0));
    lumps.forEach((l, j) => {
      const wall = walls.get(j);
      const height = wall ? w.sideHeight(wall.edge.cell, wall.edge.face) : null;
      const [to, h1]: [[number, number], number] = wall ? [[wall.x, wall.z], height !== null ? lumpY(wall, height) : 0] : [[l.x, l.y], 0];
      out.push({ leave: 0, land: GO.LUMP_FLIGHT_S, from: c, h0: LAUNCH, to, h1, edge: grains(l.r), rgba, spin: TUMBLE * (tumble() < 0.5 ? -1 : 1), axis: tumble() * Math.PI * 2 });
    });
  } else if (kind === "splash") {
    const { o, drops } = GO.splashPlan(rng(seed), c);
    for (const d of drops) fly(0, GO.SPLASH_LAND_S, o, LOW_LAUNCH, GO.splashAt(o, d, 1), 2 * d[2]);
  } else if (kind === "splat") {
    const { o, spikes } = GO.splatPlan(rng(seed), c);
    for (const [a, l] of spikes) fly(0, GO.SPLAT_LAND_S, o, LOW_LAUNCH, GO.splatTip(o, a, l), 2 * GO.SPLAT_TIP);
  } else if (kind === "debris") {
    const { light, dark, bits } = GO.debrisPlan(rng(seed), c, f.tone);
    for (const [x, y, bw, bh, d] of bits) fly(0, GO.DEBRIS_LAND_S, c, LAUNCH, [x + bw / 2, y + bh / 2], Math.max(bw, bh), rgbaOf(`rgb(${(d ? dark : light).join(",")})`));
  }
  return out;
}

/** The flights of a mark born at `born` (ms) at `now` (ms, the same clock) into `out`: a piece from its leaving to
 * LINGER_S past its landing (lying on the floor, or on its wall, by then). Returns how many are in the air. */
export function writeFlights(flights: readonly Flight[], born: number, now: number, out: Pieces): number {
  const t = (now - born) / 1000;
  let flying = 0;
  for (const fl of flights) {
    if (t < fl.leave || t >= fl.land + LINGER_S) continue;
    const k = Math.min(1, (t - fl.leave) / Math.max(1e-6, fl.land - fl.leave));
    const [x, z] = [fl.from[0] + (fl.to[0] - fl.from[0]) * k, fl.from[1] + (fl.to[1] - fl.from[1]) * k];
    const d = Math.hypot(fl.to[0] - fl.from[0], fl.to[1] - fl.from[1]);
    const y = arcHeight(fl.h0, d, k, fl.h1) + (fl.h1 > 0 ? 0 : fl.edge / 2 * k);
    if (k < 1) flying++;
    const [r, g, b, a] = fl.rgba;
    out.push(CUBE, x, y, z, fl.edge, fl.edge, fl.edge, r, g, b, a, fl.spin * Math.PI * 2 * k, fl.axis);
  }
  return flying;
}

/** When the last of `flights` has landed and lain its LINGER_S (s from its mark's birth); 0 for none. */
export const flightsEnd = (flights: readonly Flight[]): number => Math.max(0, ...flights.map((f) => f.land + LINGER_S));
