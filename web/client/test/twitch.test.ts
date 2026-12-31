// What the bodies do by themselves (map-3d-ragdoll): the spine, the twitches and the stirs, on the parts of three portraits
// (drag_bodies.json) and, drawn, on the fixtures' figures. Their look was settled by eye on the prototype (openspec:
// twitching-bodies, prototype/); these are its measures.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { Body, cutOf, drawn, fallOf, type Cut } from "../src/map3d/bodies";
import { bodyRows, cardsOf, type Portrait } from "../src/map3d/cards";
import { BONES, CELL, Fall, FLOOR, FOOT, HALF, type FallEntry, type LostEntry } from "../src/map3d/ragdoll";
import { bent, SPINE, unbent, type Bends, type Bent } from "../src/map3d/spine";
import { clearOf, Mover, SHOULDER_MOST, SPINE_MOST, Twitch, TWITCH, type State, type TwitchEntry } from "../src/map3d/twitch";
import type { MakeCanvas } from "../src/ground";
import { WHO } from "./dragged";
import jointedFile from "../../../tests/fixtures/data/portraits/jointed.json";
import skirtedFile from "../../../tests/fixtures/data/portraits/skirted.json";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const [JOINTED, SKIRTED] = [jointedFile, skirtedFile] as unknown as Portrait[];
const FREE: FallEntry[5] = [3, 3, 3, 3];
const LIMBS = Object.keys(BONES).filter((name) => name !== "torso");
const SIDES = ["left", "right"];
const force = (share: number) => (share < 0.15 ? "light" : share >= 0.4 ? "heavy" : "normal");
const stood = (share: number, seed: number, room = FREE, side = 1): FallEntry => [side, force(share), seed, [side, 0], true, room];
const rested = new Map<string, Fall>();
/** Body `n` of WHO at rest, thrown standing by a blow of that share. */
function lies(n: number, share: number, seed: number): Fall {
  const [id, who] = [`${n},${force(share)},${seed}`, WHO[n % WHO.length]];
  if (!rested.has(id)) rested.set(id, new Fall(who.parts, who.height - who.raised, stood(share, seed)).at(Infinity));
  return rested.get(id)!;
}
const mover = (state: State, share: number, seed: number, fall = lies(seed, share, seed)) => new Mover(state, seed, share, fall, { curve: share });
const widest = (a: Bends, b: Bends) => Math.max(...Object.keys(a).map((name) => Math.abs(a[name] - (b[name] ?? 0))));
const far = (a: Bent["points"], b: Bent["points"]) => Math.max(...Object.keys(a).map((k) => Math.hypot(a[k].x - b[k].x, a[k].y - b[k].y)));

/** The sizes of a mosaic's connected shapes, the largest first. */
function shapes(ink: Int8Array, w: number): number[] {
  const seen = new Uint8Array(ink.length);
  const sizes: number[] = [];
  ink.forEach((v, i) => {
    if (v < 0 || seen[i]) return;
    const todo = [i];
    seen[i] = 1;
    for (let k = 0; k < todo.length; k++)
      for (const d of [-1, 1, -w, w, -w - 1, -w + 1, w - 1, w + 1])
        if (ink[todo[k] + d] >= 0 && !seen[todo[k] + d]) {
          seen[todo[k] + d] = 1;
          todo.push(todo[k] + d);
        }
    sizes.push(todo.length);
  });
  return sizes.sort((a, b) => b - a);
}
const pictured = (cut: Cut, { pose, nets, torso }: Bent) => drawn(cut, pose, nets, torso);

describe("the spine (map-3d-ragdoll)", () => {
  it('Scenario "A curved back": the chest turned against the hips, alike for a seed, by 18 degrees at the most; one shape', () => {
    for (const portrait of [JOINTED, SKIRTED]) {
      const cut = cutOf(portrait)!;
      for (let seed = 1; seed < 9; seed++) {
        const fall = fallOf(cut, stood(0.8, seed), null).at(Infinity);
        const bends = mover("dead", 0.8, seed, fall).at(0);
        const all = SPINE.reduce((sum, name) => sum + bends[name], 0);
        expect(Math.abs(all)).toBeGreaterThan(1);
        expect(SPINE.reduce((sum, name) => sum + Math.abs(bends[name]), 0)).toBeLessThanOrEqual(TWITCH.curve);
        expect(mover("dead", 0.8, seed, fall).at(0)).toEqual(bends);
        const curved = bent(fall, bends);
        const way = ([c, s]: number[]) => Math.atan2(s, c) * (180 / Math.PI);
        expect((((way(curved.ways[HALF]) - way(curved.ways.torso) - all + 540) % 360) + 360) % 360).toBeCloseTo(180, 6);
        const [whole, ...bits] = shapes(pictured(cut, curved).ink, cut.w);
        expect(whole).toBeGreaterThan(1000);
        expect(bits.reduce((a, b) => a + b, 0)).toBeLessThanOrEqual(2); // a sample or two of an edge, as without a spine
      }
    }
    // a quarter of it with no damage, and none at the start
    const none = mover("awake", 0, 3);
    expect(SPINE.reduce((sum, name) => sum + Math.abs(none.at(0)[name]), 0)).toBeLessThanOrEqual(TWITCH.curve / 4);
    expect(widest(none.falling(0, lies(3, 0, 3)), {})).toBe(0);
    expect(none.falling(1, lies(3, 0, 3))).toEqual(none.at(0));
  });

  it('Scenario "The fall is as it was": bending a pose changes nothing of the fall it is of', () => {
    // the ends themselves are pinned in ragdoll.test.ts
    const cut = cutOf(SKIRTED)!;
    const [fall, alone] = [0, 1].map(() => fallOf(cut, stood(0.8, 5), null));
    const m = mover("out", 0.8, 5, fallOf(cut, stood(0.8, 5), null).at(Infinity));
    for (let t = 0; t < 2.4; t += 0.1) expect(bent(fall.at(t), m.falling(Math.min(1, t), fall)).nets.length).toBe(1);
    bent(fall, m.at(20));
    alone.at(2.4);
    expect(fall.points).toEqual(alone.points);
    expect(fall.nets).toEqual(alone.nets);
  });

  it("With nothing bent it is drawn as the fall has it, to the pixel", () => {
    const cut = cutOf(SKIRTED)!;
    const fall = fallOf(cut, stood(0.8, 5), null).at(Infinity);
    const plain = unbent(fall);
    expect(pictured(cut, bent(fall, {})).ink).toEqual(drawn(cut, plain.pose, plain.nets).ink);
  });

  it('Scenario "Stains on a bent torso": each place of the torso shows the stain it has with the spine straight', () => {
    const cut = cutOf(JOINTED)!;
    const stain = cardsOf([[0, 0, "k", { blood: 0.9 }, undefined, "#7fb2ff", "K"]], [], [], [], true)[0].stain!;
    const body = new Body(cut, stood(0.3, 4), "k", stain, make, false);
    const fall = fallOf(cut, stood(0.3, 4), null).at(Infinity);
    /** The torso's colours: by its pixel, what is seen of it. */
    const seen = (bends: Bends) => {
      const d = pictured(cut, bent(fall, bends));
      const torso = cut.pieces.findIndex((p) => p.name === "torso");
      const p = cut.pieces[torso];
      const out = new Map<number, number>();
      const W = cut.w * cut.scale;
      d.on.forEach((f, i) => {
        if (f < 0 || d.facets[f].piece !== torso) return;
        const [a, b, c, e, g, h] = d.facets[f].back;
        const [x, y] = [(i % W) + 0.5, Math.floor(i / W) + 0.5];
        const [u, v] = [Math.floor(a * x + b * y + c), Math.floor(e * x + g * y + h)];
        if (u >= 0 && v >= 0 && u < p.w && v < p.h) out.set(v * p.w + u, body.stains![torso][(v + 2) * (p.w + 4) + u + 2]);
      });
      return out;
    };
    const [straight, curved] = [seen({}), seen({ waist: 15, back: 15, chest: 15 })];
    const both = [...curved].filter(([at]) => straight.has(at));
    expect(both.length).toBeGreaterThan(400);
    expect(both.filter(([at, colour]) => straight.get(at) !== colour)).toEqual([]);
    expect(both.filter(([, colour]) => colour).length).toBeGreaterThan(20);
  });
});

describe("the downed move (map-3d-ragdoll)", () => {
  it('Scenario "Twitching on": all along a minute, and at its end the thighs, the arms, a shoulder and the spine are elsewhere', () => {
    for (const state of ["out", "awake"] as const) {
      const off: Record<string, number> = {};
      for (const seed of [1, 2, 3, 4]) {
        const m = mover(state, 0.8, seed);
        const start = m.at(0);
        let was = start;
        let [quiet, longest] = [0, 0];
        for (let t = 0.1; t <= 60; t += 0.1) {
          const now = m.at(t);
          quiet = widest(now, was) > 1e-9 ? 0 : quiet + 0.1;
          longest = Math.max(longest, quiet);
          was = now;
        }
        expect(longest).toBeLessThan(6); // the longest pause: 1.6 times the mean
        for (const name in was) off[name] = Math.max(off[name] ?? 0, Math.abs(was[name] - (start[name] ?? 0)));
        for (const part of ["upper_leg", "upper_arm", "shoulder"]) expect(Math.max(...SIDES.map((side) => Math.abs(was[`${side}_${part}`] ?? 0)))).toBeGreaterThan(1);
        expect(Math.max(...SPINE.map((name) => Math.abs(was[name] - start[name])))).toBeGreaterThan(0.5);
      }
      for (const name of [...SPINE, ...LIMBS]) expect(off[name]).toBeGreaterThan(2);
    }
  });

  it('Scenario "Harder hit, stronger twitches": over twice as wide by 0.8 as by 0.1', () => {
    for (const state of ["out", "awake"] as const) {
      const wide = (share: number) => {
        let sum = 0;
        for (let seed = 1; seed <= 10; seed++) {
          const m = mover(state, share, seed, lies(0, 0.8, 1));
          const start = m.at(0);
          let most = 0;
          for (let t = 0; t <= 60; t += 0.05) most = Math.max(most, widest(m.at(t), start));
          sum += most / 10;
        }
        return sum;
      };
      expect(wide(0.8) / wide(0.1)).toBeGreaterThan(2);
    }
  });

  it('Scenario "The same twice": in steps of 16 ms and at once the same pose; another seed, another', () => {
    for (const state of ["dead", "out", "awake"] as const) {
      const [steps, once] = [mover(state, 0.6, 2), mover(state, 0.6, 2)];
      for (let t = 0; t < 20; t += 0.016) steps.at(t);
      expect(steps.at(20)).toEqual(once.at(20));
      expect(mover(state, 0.6, 5, lies(2, 0.6, 2)).at(20)).not.toEqual(once.at(20));
    }
  });

  it('Scenario "Nothing jumps": under 6 degrees in a 120th of a second, no joint past its limit, every limb joined, the hem kept', () => {
    for (const state of ["out", "awake"] as const)
      for (const seed of [1, 2, 3]) {
        const fall = lies(seed, 1, seed);
        const m = mover(state, 1, seed);
        const hem = Math.max(fall.worn.knees, Math.hypot(fall.points.left_knee.x - fall.points.right_knee.x, fall.points.left_knee.y - fall.points.right_knee.y));
        let was = m.at(0);
        let [jump, past, gap, open] = [0, 0, 0, 0];
        for (let i = 1; i <= 40 * 120; i++) {
          const now = m.at(i / 120);
          jump = Math.max(jump, widest(now, was));
          was = now;
          if (i % 12) continue;
          for (const [name, a] of Object.entries(now)) {
            if (SPINE.includes(name)) past = Math.max(past, Math.abs(a) - SPINE_MOST);
            else if (name.endsWith("shoulder")) past = Math.max(past, Math.abs(a) - SHOULDER_MOST);
            else {
              const [from, [low, high]] = [fall.bend(name), fall.limits[name]];
              past = Math.max(past, Math.min(low, from) - from - a, from + a - Math.max(high, from));
            }
          }
          const { pose, points } = bent(fall, now);
          for (const side of SIDES)
            for (const limb of ["arm", "leg"]) {
              // an elbow, a knee is where the upper part ends
              const [[c, s, x, y, jx, jy], low] = [pose[`${side}_upper_${limb}`], pose[`${side}_lower_${limb}`]];
              const [dx, dy] = [low[4] - jx, low[5] - jy];
              const [sx, sy] = [c * dx - s * dy + x, s * dx + c * dy + y];
              gap = Math.max(gap, Math.hypot(sx - low[2], sy - low[3]));
            }
          open = Math.max(open, Math.hypot(points.left_knee.x - points.right_knee.x, points.left_knee.y - points.right_knee.y) - hem);
        }
        expect(jump).toBeLessThan(6);
        expect(past).toBeLessThan(1e-6);
        expect(gap).toBeLessThan(0.05);
        if (fall.worn.knees < Infinity) expect(open).toBeLessThan(0.05);
      }
  });

  it('Scenario "Awake": an awake one never turns a joint faster than 75 degrees a second, an unconscious one does', () => {
    const fastest = (state: State) => {
      let most = 0;
      for (const seed of [1, 2, 3, 4]) {
        const m = mover(state, 0.8, seed);
        for (let i = 1, was = m.at(0); i <= 40 * 60; i++) {
          const now = m.at(i / 60);
          most = Math.max(most, widest(now, was) * 60);
          was = now;
        }
      }
      return most;
    };
    expect(fastest("awake")).toBeLessThan(75);
    expect(fastest("out")).toBeGreaterThan(75);
  });

  it('Scenario "Beside a wall": no joint past the side it is on by over a tenth of a cell, or than the fall left it', () => {
    let free = 0;
    for (const [room, push] of [[[3, 3, 0, 3], [1, 0]], [[0, 3, 3, 0], [-1, 1]], [[3, 0, 3, 3], [1, -1]]] as [FallEntry[5], [number, number]][])
      for (const seed of [1, 2, 3]) {
        const who = WHO[seed % WHO.length];
        const entry: FallEntry = [push[0], "heavy", seed, push, true, room];
        const fall = new Fall(who.parts, who.height - who.raised, entry).at(Infinity);
        const start = mover("out", 1, seed, fall).at(0);
        const m = new Mover("out", seed, 1, fall, { curve: 1, clear: clearOf(fall, room, start) });
        /** How far past the solid sides each joint is, in cells. */
        const past = (bends: Bends) =>
          Object.fromEntries(Object.entries(bent(fall, bends).points).map(([k, q]) => {
            const [x, y] = [q.x / CELL, (FOOT + fall.carry - (FLOOR - q.y)) / CELL];
            const over = [-x, -y, x, y].map((v, i) => (room[i] === 3 ? 0 : v - room[i] - 0.5));
            return [k, Math.max(0, ...over)];
          }));
        const was = past(start);
        for (let t = 0; t <= 60; t += 1 / 12) {
          const now = past(m.at(t));
          for (const k in now) expect(now[k]).toBeLessThanOrEqual(Math.max(0.1, was[k] + 0.001));
        }
        free += widest(m.at(60), start) > 5 ? 1 : 0;
      }
    expect(free).toBeGreaterThan(5); // ... and it still moves
  });

  it("Another state keeps the pose, and what comes next is that state's", () => {
    const [m, same] = [mover("awake", 0.1, 3), mover("awake", 0.1, 3)];
    for (const q of [m, same]) q.at(20);
    m.turn("out", 0.9);
    expect(m.at(20)).toEqual(same.at(20));
    let fastest = 0;
    for (let t = 20, was = m.at(20); t < 50; t += 1 / 60) {
      const now = m.at(t);
      fastest = Math.max(fastest, widest(now, was) * 60);
      was = now;
    }
    expect(fastest).toBeGreaterThan(75);
  });
});

describe("the last twitches of the dead (map-3d-ragdoll)", () => {
  it('Scenario "Then still": the last ends by 1.5, 3 and 5.5 s, later for a harder blow, and nothing moves after', () => {
    const ends = [0.1, 0.35, 0.8].map((share) => {
      let last = 0;
      for (const seed of [1, 2, 3, 4]) {
        const m = mover("dead", share, seed);
        let was = m.at(0);
        for (let i = 1; i <= 60 * 30; i++) {
          const now = m.at(i / 30);
          if (widest(now, was) > 1e-9) last = Math.max(last, i / 30);
          was = now;
        }
        expect(mover("dead", share, seed).at(Infinity)).toEqual(was);
        if (share > 0.3) expect(widest(was, m.at(Infinity))).toBe(0);
      }
      return last;
    });
    [1.5, 3, 5.5].forEach((most, i) => expect(ends[i]).toBeLessThanOrEqual(most));
    expect(ends[0]).toBeGreaterThan(0.3);
    expect([ends[1] > ends[0], ends[2] > ends[1]]).toEqual([true, true]);
  });

  const LOST: [string, string[]][] = [["an arm", ["left_upper_arm"]], ["a leg", ["right_lower_leg"]], ["the head", ["head"]], ["half", [HALF, "left_lower_leg"]]];
  it.each(LOST)('Scenario "A lost arm": what came off (%s) stays, the rest moves', (_, parts) => {
    const cut = cutOf(JOINTED)!;
    const lost: LostEntry = ["slashing", 1.5, parts];
    const fall = fallOf(cut, stood(1, 6), lost).at(Infinity);
    const m = mover("dead", 1, 6, fall);
    const [start, end] = [bent(fall, m.at(0)), bent(fall, m.at(Infinity))];
    const off = new Set(fall.loose.flatMap((l) => l.keys));
    // to the rounding of the turns they are worked out through, which differs by platform
    for (const k of off) expect(Math.hypot(end.points[k].x - fall.points[k].x, end.points[k].y - fall.points[k].y)).toBeLessThan(1e-9);
    for (const l of fall.loose) for (const name of l.parts) end.pose[name].forEach((v, i) => expect(v).toBeCloseTo(fall.pose()[name][i], 9));
    expect(far(start.points, end.points)).toBeGreaterThan(2);
    if (parts.includes(HALF)) expect([end.torso, SPINE.some((name) => m.at(Infinity)[name])]).toEqual([null, false]);
  });
});

describe("killed where they lay (map-3d-ragdoll)", () => {
  const FIRST = stood(0.5, 9);
  /** A minute of `how` on the ground, then killed there by a blow that takes `parts` off: the first body and the second. */
  const twice = (portrait: Portrait, how: TwitchEntry, parts: string[]) => {
    const cut = cutOf(portrait)!;
    const then: FallEntry = [1, "heavy", 9, [0, 1], false, FREE, FIRST];
    const lost: LostEntry | null = parts.length ? ["slashing", 1.5, parts] : null;
    const first = new Twitch(FIRST, "null", () => fallOf(cut, FIRST, null), how, null, 0, 0);
    const before = first.pose(fallOf(cut, FIRST, null).at(Infinity), 60_000);
    const fall = fallOf(cut, then, lost);
    const second = new Twitch(then, JSON.stringify(lost), (whole) => fallOf(cut, then, whole ? null : lost), ["dead", 0.8, 0.5], first.left, 0, 60_000);
    return { cut, before, fall, second, was: fallOf(cut, FIRST, null).at(Infinity) };
  };
  const south = (f: Fall) => (f.flat ? -FLOOR / 2 : FOOT + f.carry - FLOOR); // from the card's plane to the map's rows

  it.each([["whole", []], ["with an arm off", ["left_upper_arm"]], ["with a shin off", ["right_lower_leg"]], ["cut in half", [HALF]]])(
    'Scenario "Killed after a minute on the ground": %s, each joint is where it was, and goes on from there', (_, parts) => {
      for (const portrait of [JOINTED, SKIRTED]) {
        const { before, fall, second, was } = twice(portrait, ["out", 0.5], parts as string[]);
        expect(far(before.points, was.points)).toBeGreaterThan(5); // it had moved
        const now = second.pose(fall, 60_000);
        const down = south(fall) - south(was);
        for (const [k, q] of Object.entries(before.points)) expect(Math.hypot(now.points[k].x - q.x, now.points[k].y + down - q.y)).toBeLessThan(1);
        for (const l of fall.loose) for (const k of l.keys) if (k.endsWith(":cut")) {
          const joint = before.points[BONES[k.slice(0, -4)].joint];
          expect(Math.hypot(now.points[k].x - joint.x, now.points[k].y + down - joint.y)).toBeLessThan(1);
        }
        // no jump on the way to its rest, nor as its own movements begin
        let at = now;
        for (let t = 1 / 60; !fall.still; t += 1 / 60) {
          const next = second.pose(fall.at(t), 60_000 + t * 1000);
          if (parts.length === 0) expect(far(next.points, at.points)).toBeLessThan(12);
          at = next;
        }
        expect(widest(second.left, {})).toBeGreaterThan(3); // the bends stay
      }
    });

  it("A body stays within its canvas after minutes of it, and killed then", () => {
    let near = Infinity;
    for (const portrait of [JOINTED, SKIRTED]) {
      const cut = cutOf(portrait)!;
      for (let seed = 1; seed < 25; seed++) {
        const entry: FallEntry = [seed % 2 ? 1 : -1, "heavy", seed, [seed % 2 ? 1 : -1, 0], true, FREE];
        const fall = fallOf(cut, entry, null).at(Infinity);
        const m = mover("out", 1, seed, fall);
        for (let t = 0; t < 180; t += 10)
          for (const { x, y } of Object.values(bent(fall, m.at(t)).points)) {
            const [X, Y] = [cut.ox + x * cut.size, cut.oy + (y - FLOOR) * cut.size];
            near = Math.min(near, X, Y, cut.w - X, cut.h - Y);
          }
      }
    }
    expect(near).toBeGreaterThan(8); // a hand past the wrist's point, the rim and the border
  });
});
