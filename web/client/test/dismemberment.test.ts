// What a kill takes off (dismemberment): how the parts fly (the solver alone), their raw ends and their blood, on the
// fixtures' figures. The look was settled by eye on the prototype (openspec: dismemberment, prototype/dismemberment.html).
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import { BLOOD, type StainLook } from "../src/bloodied";
import type { MakeCanvas } from "../src/ground";
import { DRY, SIDE } from "../src/map3d/bleeding";
import { bledAt, Body, cutOf, fallAt, type Picture } from "../src/map3d/bodies";
import type { Portrait } from "../src/map3d/cards";
import { hang, NET } from "../src/map3d/garments";
import { CELL, Fall, FLOOR, FOOT, HALF, LONGEST, partsOff, type FallEntry, type LostEntry, type Parts } from "../src/map3d/ragdoll";
import file from "../../../tests/fixtures/data/portraits/jointed.json";
import skirtedFile from "../../../tests/fixtures/data/portraits/skirted.json";

const FIGURE = file as unknown as Portrait;
const PARTS = FIGURE.parts as Parts;
const SKIRTED = (skirtedFile as unknown as Portrait).parts as Parts;
type Way = [number, number];
type Room = FallEntry[5];
const WAYS: Way[] = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]];
const ALL: Room = [3, 3, 3, 3];
const LIMBS = ["left_upper_arm", "right_upper_arm", "left_lower_arm", "right_lower_arm", "left_upper_leg", "right_upper_leg", "left_lower_leg", "right_lower_leg"];
const LONG = 120_000; // many falls: slow beside others
const seeds = (n: number) => Array.from({ length: n }, (_, i) => i * 104729 + 7);
const slashed = (over: number, ...parts: string[]): LostEntry => ["slashing", over, parts];
const fall = (entry: FallEntry, lost: LostEntry | null) => new Fall(PARTS, FIGURE.height, entry, lost);

describe("the parts fly (dismemberment)", () => {
  it.each([["standing", true], ["lying", false]] as const)('Scenario "Thrown by the overkill": an arm further at 1.5 and at 2, and no further at 4; the body the same (%s)', (_, stood) => {
    const far = new Map<number, number[]>([1, 1.5, 2, 4].map((over) => [over, []]));
    const ends = new Map<number, unknown[]>([1, 1.5, 2, 4].map((over) => [over, []]));
    for (const seed of seeds(100)) {
      const bodies = new Set<string>();
      for (const over of far.keys()) {
        const f = fall([1, "heavy", seed, [1, 0], stood, ALL], slashed(over, "right_upper_arm")).at(3);
        const [x, y] = f.centre(f.loose[0]);
        const stump = f.points[f.loose[0].stump];
        far.get(over)!.push(Math.hypot(x - stump.x, y - stump.y) / CELL);
        ends.get(over)!.push(f.loose[0].keys.map((k) => [f.points[k].x, f.points[k].y]));
        const own = Object.entries(f.points).filter(([k]) => !f.loose[0].keys.includes(k));
        bodies.add(JSON.stringify([own.map(([k, q]) => [k, q.x, q.y]), f.carry]));
      }
      expect(bodies.size).toBe(1);
    }
    const [slow, mid, fast] = [1, 1.5, 2].map((over) => far.get(over)!.sort((a, b) => a - b)[50]);
    expect(mid).toBeGreaterThan(slow * 1.2);
    expect(fast).toBeGreaterThan(mid * 1.2);
    expect(ends.get(4)).toEqual(ends.get(2));
  }, LONG);

  describe('Scenario "Held together": each part and `half`, along the eight ways, throws of 1 and 2, with all the room and none ahead', () => {
    /** Where the points are on the map, in cells from their cell's middle: [west, north, east, south], the furthest. */
    const reach = (f: Fall) => {
      const sin = Math.sin((20 + 70 * f.tip) * (Math.PI / 180));
      const all = Object.values(f.points).map(({ x, y }) => [x / CELL, (f.flat ? y - FLOOR / 2 : FOOT + f.carry - (FLOOR - y) * sin) / CELL]);
      return [Math.max(...all.map(([x]) => -x)), Math.max(...all.map(([, y]) => -y)), Math.max(...all.map(([x]) => x)), Math.max(...all.map(([, y]) => y))];
    };
    const cuts = [...LIMBS, "head", HALF].map((part) => [part]).concat([[HALF, "head", "left_upper_leg"], ["left_upper_arm", "left_lower_arm", "right_upper_leg", "right_lower_leg"]]);

    it.each([["standing", true], ["lying", false]] as const)("from %s", (_, stood) => {
      let [past, stretch, late, short, up] = [0, 0, 0, 0, 0];
      for (const [i, seed] of seeds(20).entries())
        for (const way of WAYS)
          for (const parts of cuts) {
            // the two throws with each of the two rooms, in turn
            const over = 1 + (i % 2);
            const ahead = i % 4 < 2 ? 3 : 0;
            const room: Room = [way[0] < 0 ? ahead : 3, way[1] < 0 ? ahead : 3, way[0] > 0 ? ahead : 3, way[1] > 0 ? ahead : 3];
            const f = fall([way[0] || (i % 2 ? 1 : -1), "heavy", seed, way, stood, room], slashed(over, ...parts));
            const had = reach(f);
            f.at(3);
            past = Math.max(past, ...reach(f).map((v, k) => v - Math.max(room[k] + 0.5, had[k])));
            for (const [a, b, l] of f.bones) stretch = Math.max(stretch, Math.abs(Math.hypot(f.points[a].x - f.points[b].x, f.points[a].y - f.points[b].y) / l - 1));
            late = Math.max(late, f.still ? f.t : Infinity);
            short += parts.length - f.loose.length;
            up = Math.max(up, ...f.loose.map((piece) => f.lift(piece)));
          }
      expect(past).toBeLessThan(0.05);
      expect(stretch).toBeLessThan(0.05);
      expect(late).toBeLessThanOrEqual(LONGEST);
      expect([short, up]).toEqual([0, 0]); // every piece came off, and lies on the floor
    }, LONG);
  });

  it('Scenario "The same twice": in steps of 16 ms and in one of 3 s, the body and every piece', () => {
    for (const stood of [true, false])
      for (const seed of seeds(5)) {
        const make = () => fall([1, "heavy", seed, [1, -1], stood, ALL], slashed(1.7, HALF, "left_lower_leg"));
        const small = make();
        for (let t = 0; t < 3; t += 0.016) small.at(t);
        const once = make().at(3);
        expect([small.pose(), small.points, small.carry]).toEqual([once.pose(), once.points, once.carry]);
      }
  }, LONG);

  it("Half a body is the head and the arms on the chest; what came off it is a piece of its own", () => {
    const f = fall([1, "heavy", 5, [1, 0], true, ALL], slashed(1, HALF, "head"));
    expect(f.loose.map((l) => l.parts.sort())).toEqual([[HALF, "left_lower_arm", "left_upper_arm", "right_lower_arm", "right_upper_arm"], ["head"]]);
    expect(f.points[f.loose[0].stump]).toBe(f.points[f.bone.torso.end]);
    const both = fall([1, "heavy", 5, [1, 0], true, ALL], ["blunt", 3, ["left_lower_arm", "left_upper_arm"]]);
    expect(both.loose.map((l) => l.parts)).toEqual([["left_lower_arm"], ["left_upper_arm"]]);
  });

  it('Scenario "In a skirt": a whole leg comes off as its lower leg, and the skirt hangs whole on both thighs', () => {
    expect(partsOff(SKIRTED, slashed(1, "left_upper_leg"))).toEqual(["left_lower_leg"]);
    expect(partsOff(SKIRTED, ["blunt", 3, ["left_upper_leg", "left_lower_leg", "head"]])).toEqual(["left_lower_leg", "head"]);
    expect(partsOff(PARTS, slashed(1, "left_upper_leg"))).toEqual(["left_upper_leg"]);
    for (const stood of [true, false])
      for (const seed of seeds(20)) {
        const entry: FallEntry = [1, "heavy", seed, [1, 0], stood, ALL];
        const at = (lost: LostEntry) => new Fall(SKIRTED, 96, entry, lost).at(3);
        const [f, lower] = [at(slashed(1, "left_upper_leg")), at(slashed(2, "left_lower_leg"))];
        expect(f.loose.map((l) => l.parts)).toEqual([["left_lower_leg"]]);
        expect(f.nets).toEqual(lower.nets); // the garment's fall is the body's: not the throw's
        const hem = f.nets[0].points.slice(-NET - 1);
        const pose = f.pose();
        const off = [0, 1].map((k) => hem.reduce((s, q) => s + (k ? q.y : q.x) - hang(q, pose, 0)[k], 0) / hem.length);
        expect(Math.hypot(...off)).toBeLessThan(10);
      }
  }, LONG);
});

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const CUT = cutOf(FIGURE)!;
const STOOD: FallEntry = [1, "heavy", 7, [1, 0], true, ALL];
const FLESH = ["#4a0a0a", "#7a1212", "#9c1c18", "#6a0d0d"];
const BONE = ["#e0d3b4", "#b89a80"];
const body = (lost: LostEntry | null, look: StainLook = BLOOD, entry = STOOD, cut = CUT) => new Body(cut, entry, "k", null, make, false, lost, look);

/** How many pixels of each colour, "#rrggbb", a canvas has. */
function counts(canvas: HTMLCanvasElement): Map<string, number> {
  const { data } = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height);
  const out = new Map<string, number>();
  for (let i = 0; i < data.length; i += 4) {
    if (!data[i + 3]) continue;
    const c = "#" + [0, 1, 2].map((k) => data[i + k].toString(16).padStart(2, "0")).join("");
    out.set(c, (out.get(c) ?? 0) + 1);
  }
  return out;
}
const some = (canvas: HTMLCanvasElement, colours: string[]) => colours.reduce((n, c) => n + (counts(canvas).get(c) ?? 0), 0);
const inked = (canvas: HTMLCanvasElement) => [...counts(canvas).values()].reduce((a, b) => a + b, 0);

describe("the raw ends (dismemberment)", () => {
  it('Scenario "Both sides": flesh and bone on the arm\'s end and the forearm\'s, which is on its piece and not on the body', () => {
    const [cut, whole] = [body(slashed(1.2, "right_lower_arm")), body(null)];
    for (const t of [0, 0.3, Infinity]) {
      [cut, whole].forEach((b) => b.draw(t));
      expect(cut.pieces.map((p) => p.loose!.root)).toEqual(["right_lower_arm"]);
      for (const { canvas } of [cut, ...cut.pieces]) {
        expect(some(canvas, FLESH)).toBeGreaterThan(20);
        expect(some(canvas, BONE)).toBeGreaterThan(0);
      }
    }
    expect(some(whole.canvas, [...FLESH, ...BONE])).toBe(0);
    // the arms out at the start: the body's picture is the whole one but for the forearm
    [cut, whole].forEach((b) => b.draw(0));
    expect(inked(cut.canvas)).toBeLessThan(inked(whole.canvas) - 100);
    expect(whole.pieces).toEqual([]);
    expect(whole.floor).toBeNull();
  });

  it("A blade's edge is clean, a blunt blow's ragged with its bone past it", () => {
    const [clean, torn] = (["slashing", "blunt"] as const).map((harm) => body([harm, 1.2, ["left_lower_leg"]]));
    [clean, torn].forEach((b) => b.draw(0));
    const bones = (b: Body) => some(b.pieces[0].canvas, BONE);
    expect(bones(torn)).toBeGreaterThan(bones(clean));
  });

  it('Scenario "Another material": the ends and the pools have the oil\'s colour, none of the blood\'s reds, no bone', () => {
    const oil: StainLook = { mat: "oil", colour: "#1a4fd0" };
    const b = body(slashed(2.6, HALF, "right_lower_arm"), oil);
    b.draw(Infinity);
    const known = new Set([...FIGURE.palette, "#000000"]);
    for (const { canvas } of [b, ...b.pieces]) {
      const others = [...counts(canvas).keys()].filter((c) => !known.has(c));
      expect(others.length).toBeGreaterThan(1);
      expect(some(canvas, [...FLESH, ...BONE])).toBe(0);
      for (const c of others) expect(parseInt(c.slice(5, 7), 16)).toBeGreaterThan(parseInt(c.slice(1, 3), 16));
    }
    const pools = [...counts(b.floor!).keys()];
    expect(pools.length).toBeGreaterThan(1);
    expect(pools.filter((c) => parseInt(c.slice(1, 3), 16) > parseInt(c.slice(5, 7), 16))).toEqual([]);
  });

  it("No piece is cut by its canvas, whatever comes off, all through the fall", () => {
    const edge = ({ canvas }: Picture) => {
      const [w, h] = [canvas.width, canvas.height];
      const { data } = canvas.getContext("2d")!.getImageData(0, 0, w, h);
      for (let i = 0; i < w * h; i++) if (data[i * 4 + 3] && (i % w < 2 || i % w >= w - 2 || i < 2 * w || i >= (h - 2) * w)) return true;
      return false;
    };
    const skirted = cutOf(skirtedFile as unknown as Portrait)!;
    for (const [i, part] of ["head", HALF, ...LIMBS].entries())
      for (const cut of [CUT, skirted]) {
        const b = body(["slashing", 2, [part]], BLOOD, [1, "heavy", 40 + i, WAYS[i % 8], i % 3 > 0, ALL], cut);
        for (const t of [0, 0.1, 0.25, 0.5, Infinity]) {
          b.draw(t);
          expect(b.pieces.filter(edge)).toEqual([]);
        }
      }
  }, LONG);

  it('Scenario "Flags off": with nothing in `lost`, the body whole in the pose it has on its own', () => {
    const [none, plain] = [body(null), new Body(CUT, STOOD, "k", null, make, false)];
    for (const t of [0, 0.3, Infinity]) {
      [none, plain].forEach((b) => b.draw(t));
      expect(counts(none.canvas)).toEqual(counts(plain.canvas));
    }
  });
});

describe("the parts bleed (dismemberment)", () => {
  const lost = slashed(2.6, "left_upper_arm", "right_lower_leg");
  /** The blood that is only asked for at the times given. */
  const bled = (times: number[], entry = STOOD, off = lost) => {
    const cut = cutOf(FIGURE)!; // its falls are its own: nothing worked out before
    return times.map((t) => {
      const { floor, drops, done } = bledAt(cut, entry, t, off);
      return { floor: floor.slice(), drops: drops.length, done };
    });
  };
  const wet = (floor: Uint8Array) => floor.reduce((n, v) => n + (v ? 1 : 0), 0);

  it('Scenario "Opened again": the pools of a body drawn at rest at once are those it had, and no drop flies', () => {
    const steps = bled(Array.from({ length: 220 }, (_, i) => i * 0.016));
    const [once] = bled([Infinity]);
    expect(once.done && steps.at(-1)!.done).toBe(true);
    expect(once.drops).toBe(0);
    expect(once.floor).toEqual(steps.at(-1)!.floor);
    const b = body(lost);
    b.draw(Infinity);
    expect([b.still, inked(b.floor!)]).toEqual([true, wet(once.floor)]);
  });

  it("Spurts first, then pools that spread, all dry by three seconds; a half's are bigger", () => {
    const [early, later, dry] = bled([0.1, 1.2, DRY + 0.05]);
    expect(early.drops).toBeGreaterThan(5);
    expect(wet(later.floor)).toBeGreaterThan(wet(early.floor));
    expect(wet(dry.floor)).toBeGreaterThan(wet(later.floor));
    expect(dry.done).toBe(true);
    const [[limb], [half]] = [bled([Infinity], STOOD, slashed(1.2, "left_lower_arm")), bled([Infinity], STOOD, slashed(1.2, HALF))];
    expect(wet(half.floor)).toBeGreaterThan(1.5 * wet(limb.floor));
  });

  it("No blood goes behind a solid cell the entry tells of", () => {
    const [{ floor }] = bled([Infinity], [1, "heavy", 7, [1, 0], true, [3, 3, 0, 3]]);
    const side = Math.ceil(SIDE / 2 + CELL / 2 + 3); // half a dab past it, at most
    let past = 0;
    floor.forEach((v, i) => (past += v && i % SIDE > side ? 1 : 0));
    expect(past).toBe(0);
    expect(wet(floor)).toBeGreaterThan(300);
  });

  it("The body's own fall is what it is with another throw", () => {
    const at = (over: number) => fallAt(CUT, STOOD, Infinity, slashed(over, "head")).points.pelvis;
    expect(at(1)).toEqual(at(2));
  });
});
