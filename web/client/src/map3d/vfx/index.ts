// The 3D view's effects planner (map-3d-vfx), with no three.js: the scene hands it a motion's effects (start()), the
// burning tiles (standing()) and the fresh gore marks (marks()); it makes each one's plan once, from the flat layer's
// own plan maker, and writes every piece of them at a display frame into a Pieces pool (write()), in plan order, the
// ended plans dropped. drop() is a key cutting the motion short: the motion's effects go, the burning tiles and the
// marks (the world's, not the motion's) stay.
import { planAcid, PUFF, SPRAY, type AcidEffect, type PlannedAcid } from "../../acid";
import { planBurst, type BurstEffect, type Planned } from "../../bursts";
import { lasts, plan, planStanding, type Burning, type FireEffect } from "../../fire";
import type { Arrival } from "../../ground";
import type { ShotEffect } from "../../shots";
import type { Pieces } from "./arc";
import { writeAcid } from "./acid";
import { burstOver, crackAlpha, writeDust } from "./dust";
import { writeFlames } from "./flames";
import { flightsEnd, flightsOf, writeFlights, type Flight, type GoreWorld } from "./gore";
import { writeTrail } from "./shots";

/** A motion's effect as it comes in a `play` (fire.ts FireEffect, bursts.ts, acid.ts and shots.ts take their own). */
export type Effect = FireEffect | BurstEffect | AcidEffect | ShotEffect;

/** A crack showing: its plan and its opacity now. */
export interface CrackAt {
  plan: Planned;
  alpha: number;
}

/** What a write() drew: how many gore pieces are in the air, the cracks showing. */
export interface Written {
  airborne: number;
  cracks: CrackAt[];
}

const SEEN_MAX = 4096; // the marks remembered as planned (a mark is planned once)

/** The effects of the 3D view, planned once and written into a pool at each display frame. */
export class Vfx {
  private fires: Burning[] = [];
  private standingPlan: Burning | null = null;
  private standingKey = "[]";
  private bursts: Planned[] = [];
  private acid: PlannedAcid[] = [];
  private shots: { effect: ShotEffect; start: number }[] = [];
  private flights: { born: number; flights: Flight[]; ends: number }[] = [];
  private seen = new Set<string>(); // the marks planned: `kind:seed@col,row|born`

  /** The motion's effects, each from `t0 + at` (ms on the effect clock): every kind's plan made now. */
  start(effects: readonly Effect[], t0: number): void {
    for (const e of effects) {
      const at = t0 + (e.at ?? 0);
      if (e.kind === "fire" && (e as FireEffect).cells?.length) this.fires.push(plan(e as FireEffect, at));
      else if ((e.kind === "dust" || e.kind === "crack") && Array.isArray((e as BurstEffect).cell)) this.bursts.push(planBurst(e as BurstEffect, at));
      else if ((e.kind === SPRAY && Array.isArray((e as AcidEffect).cells)) || (e.kind === PUFF && Array.isArray((e as AcidEffect).cell))) this.acid.push(planAcid(e as AcidEffect, at));
      else if (e.kind === "shot" && Array.isArray((e as ShotEffect).from) && Array.isArray((e as ShotEffect).to)) this.shots.push({ effect: e as ShotEffect, start: at });
    }
  }

  /** The cells whose tile burns (the node's `flames`), burning from `now` (effect clock) until they change. */
  standing(cells: [number, number][], now: number): void {
    const key = JSON.stringify(cells);
    if (key === this.standingKey) return;
    this.standingKey = key;
    this.standingPlan = cells.length ? planStanding(cells, now) : null;
  }

  /** The fresh marks (Ground.arrivals()): each one not planned yet gets its flights (none for most kinds). */
  marks(arrivals: readonly Arrival[], world: GoreWorld): void {
    for (const { mark, born } of arrivals) {
      const key = `${mark[2]}:${mark[3]}@${mark[0]},${mark[1]}|${born}`;
      if (this.seen.has(key)) continue;
      if (this.seen.size >= SEEN_MAX) this.seen.clear();
      this.seen.add(key);
      const flights = flightsOf(mark, world);
      if (flights.length) this.flights.push({ born, flights, ends: born + flightsEnd(flights) * 1000 });
    }
  }

  /** The motion's effects gone at once (a key cut it short); the burning tiles and the marks' flights stay. */
  drop(): void {
    this.fires = [];
    this.bursts = [];
    this.acid = [];
    this.shots = [];
  }

  /** The shots' trails gone (a turn to another level hands them out again, map-3d-levels). */
  dropShots(): void {
    this.shots = [];
  }

  /** Whether anything but the burning tiles moves at `now` (effect clock) and `wall` (the marks' clock). */
  lively(now: number, wall: number): boolean {
    return this.fires.length + this.bursts.length + this.acid.length + this.shots.length > 0 || this.flights.some((f) => wall < f.ends);
  }

  /** Whether tiles burn. */
  get burning(): boolean {
    return this.standingPlan !== null;
  }

  /** Every piece at `now` (effect clock; the marks' flights at `wall`, their clock) into `out`, emptied first, in
   * plan order: the fires, the burning tiles, the bursts, the acid, the shots' trails, the marks' flights. */
  write(now: number, wall: number, out: Pieces): Written {
    out.reset();
    this.fires = this.fires.filter((b) => now < b.start + lasts(b.effect));
    this.bursts = this.bursts.filter((p) => !burstOver(p, now));
    this.acid = this.acid.filter((p) => now < p.start + p.ends);
    this.shots = this.shots.filter((s) => now <= s.start + s.effect.ms);
    this.flights = this.flights.filter((f) => wall < f.ends);
    for (const b of this.fires) writeFlames(b, now, out);
    if (this.standingPlan) writeFlames(this.standingPlan, now, out);
    const cracks: CrackAt[] = [];
    for (const p of this.bursts) {
      writeDust(p, now, out);
      const alpha = crackAlpha(p, now);
      if (alpha !== null) cracks.push({ plan: p, alpha });
    }
    for (const p of this.acid) writeAcid(p, now, out);
    for (const s of this.shots) writeTrail(s.effect, now - s.start, out);
    let airborne = 0;
    for (const f of this.flights) airborne += writeFlights(f.flights, f.born, wall, out);
    return { airborne, cracks };
  }
}
