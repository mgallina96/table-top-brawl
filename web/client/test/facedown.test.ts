// The falls that end face down (map-3d-ragdoll, "Face up or face down"): which ones, the turn over, the picture and the hand.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it } from "vitest";
import type { MakeCanvas } from "../src/ground";
import { spotOf } from "../src/map3d/bleeding";
import { Body, cutOf } from "../src/map3d/bodies";
import type { Portrait } from "../src/map3d/cards";
import { Rag } from "../src/map3d/drag";
import { DragPicture, onMosaic } from "../src/map3d/dragpicture";
import { CELL, Fall, faceDown, FLOOR, FOOT, type FallEntry, type LostEntry, type Parts } from "../src/map3d/ragdoll";
import backedFile from "../../../tests/fixtures/data/portraits/backed.json";
import jointedFile from "../../../tests/fixtures/data/portraits/jointed.json";
import { room, run } from "./dragged";

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const [BACKED, JOINTED] = [backedFile, jointedFile] as unknown as Portrait[];
const PARTS = BACKED.parts as Parts;
const TALL = BACKED.height - (BACKED.raised ?? 0);
const ALL: FallEntry[5] = [3, 3, 3, 3];
const stood = (seed: number, side = 1, room = ALL, force = "normal"): FallEntry => [side, force, seed, [side, 0], true, room];
const downs = (n: number): number[] => Array.from({ length: 400 }, (_, i) => i).filter((s) => faceDown(PARTS, stood(s))).slice(0, n);
const placed = (f: Fall) => Object.entries(f.points).map(([k, { x, y }]) => f.place(x, y, f.pieceOf(k)));

describe("face up or face down (map-3d-ragdoll)", () => {
  it('Scenario "Half of them": by the seed, whatever the force and the side; never without a back', () => {
    const seeds = Array.from({ length: 2000 }, (_, i) => i * 104729 + 7);
    const share = seeds.filter((s) => faceDown(PARTS, stood(s))).length / seeds.length;
    expect(share).toBeGreaterThan(0.46);
    expect(share).toBeLessThan(0.54);
    for (const s of seeds.slice(0, 50)) {
      expect(faceDown(PARTS, stood(s, -1, ALL, "heavy"))).toBe(faceDown(PARTS, stood(s)));
      expect(faceDown(JOINTED.parts as Parts, stood(s))).toBe(false);
    }
  });

  it('Scenario "Killed face down": it goes on from there, on the same side; one killed lying on its card isn\'t turned', () => {
    const [seed] = downs(1);
    const first = stood(seed);
    const then: FallEntry = [1, "normal", seed, [-1, 0], false, ALL, first];
    const [a, b] = [new Fall(PARTS, TALL, first).at(Infinity), new Fall(PARTS, TALL, then)];
    expect([a.shows, b.shows]).toEqual([-1, -1]);
    const south = FOOT + a.carry - FLOOR / 2;
    placed(b).forEach(([x, y], i) => {
      expect(x).toBeCloseTo(placed(a)[i][0], 6);
      expect(y).toBeCloseTo(placed(a)[i][1] + south, 6);
    });
    const was = b.place(...b.middle())[0];
    b.at(Infinity);
    expect(b.place(...b.middle())[0]).toBeLessThan(was); // along the push
    expect(new Fall(PARTS, TALL, [1, "normal", seed, [1, 0], false, ALL]).shows).toBe(1);
  });

  it('Scenario "The turn over": from the pose they stood in, once, never jumping, to the side of the blow and inside the room', () => {
    for (const lost of [null, ["slashing", 1, ["left_lower_arm"]], ["slashing", 3, ["half"]]] as (LostEntry | null)[])
      for (const seed of downs(20))
        for (const side of [1, -1]) {
          const f = new Fall(PARTS, TALL, stood(seed, side, side > 0 ? [3, 3, 0, 3] : [0, 3, 3, 3]), lost);
          let was = placed(f);
          Object.values(f.points).forEach(({ x, y }, i) => {
            expect(was[i][0]).toBeCloseTo(x, 6);
            expect(was[i][1]).toBeCloseTo(y, 6);
          });
          const head = was[Object.keys(f.points).indexOf("top")][0];
          let [turns, shows, jump, under]: [number, number, number, number] = [0, f.shows, 0, 0];
          expect(shows).toBe(1);
          while (!f.still) {
            f.at(f.t + 1 / 240);
            const now = placed(f);
            now.forEach(([x, y], i) => (jump = Math.max(jump, Math.hypot(x - was[i][0], y - was[i][1]))));
            if (f.shows !== shows) [turns, shows] = [turns + 1, f.shows];
            Object.keys(f.points).forEach((k, i) => f.pieceOf(k) || (under = Math.max(under, now[i][1] - FLOOR)));
            was = now;
          }
          expect([turns, f.shows]).toEqual([1, -1]);
          expect(jump).toBeLessThan(12);
          expect(under).toBeLessThan(0.01);
          expect((was[Object.keys(f.points).indexOf("top")][0] - head) * side).toBeGreaterThan(lost ? -Infinity : 0);
          for (const [x] of was) expect(x * side).toBeLessThan(0.55 * CELL);
          for (const k of Object.keys(f.points)) expect(spotOf(f, k)[0] * side).toBeLessThan(0.55 * CELL);
        }
  });

  it('Scenario "Its back shows": the front\'s picture at the start, the back\'s hair at rest, and the hand takes it as it lies', () => {
    const ink = (c: HTMLCanvasElement) => {
      const { data } = c.getContext("2d")!.getImageData(0, 0, c.width, c.height);
      const [n, sum] = [new Map<number, number>(), [0, 0, 0]];
      for (let i = 0; i < data.length; i += 4)
        if (data[i + 3]) {
          const v = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2];
          n.set(v, (n.get(v) ?? 0) + 1);
          [sum[0], sum[1], sum[2]] = [sum[0] + ((i / 4) % c.width), sum[1] + Math.floor(i / 4 / c.width), sum[2] + 1];
        }
      return { n, x: sum[0] / sum[2], y: sum[1] / sum[2], many: sum[2] };
    };
    const cut = cutOf(BACKED)!;
    const hair = cut.inks[cut.back!.pieces.find((p) => p.hair)!.px.find((v) => v >= 0)!];
    for (const seed of downs(6)) {
      const [body, up] = [new Body(cut, stood(seed), "k", null, make, false), new Body({ ...cut, back: null, portrait: { ...BACKED, parts: { ...PARTS, back: undefined } }, falls: new Map() }, stood(seed), "k", null, make, false)];
      for (const b of [body, up]) b.draw(0);
      expect(ink(body.canvas)).toEqual(ink(up.canvas));
      body.draw(Infinity);
      const lies = ink(body.canvas);
      expect(lies.n.get(hair) ?? 0).toBeGreaterThan(0);
      const fall = new Fall(PARTS, TALL, stood(seed)).at(Infinity);
      const at: [number, number] = [6 * CELL, 5.4 * CELL + fall.carry - FLOOR];
      const rag = new Rag(fall, at, room());
      expect([rag.shows, rag.axesNow()[2][1] < -0.9]).toEqual([-1, true]);
      const taken = new DragPicture(body, make);
      taken.paint(rag);
      const drawn = ink(taken.canvas);
      expect(Math.abs(drawn.many / lies.many - Math.cos((38 * Math.PI) / 180))).toBeLessThan(0.12); // seen aslant
      // its pelvis is where the camera saw it on the card
      const [x, y] = fall.place(fall.points.pelvis.x, fall.points.pelvis.y);
      const [a, b] = [onMosaic(taken.cut, [x + at[0], 3, y + at[1]]), onMosaic(taken.cut, [rag.p.pelvis.x, rag.p.pelvis.y, rag.p.pelvis.z])];
      expect(Math.hypot(a[0] - b[0], a[1] - b[1])).toBeLessThan(0.01);
      rag.take("left_lower_arm", [rag.p.left_wrist.x, rag.p.left_wrist.y, rag.p.left_wrist.z]);
      rag.release();
      const before = Math.max(...rag.pts.map((q) => q.y));
      run(rag, 3);
      expect(rag.shows).toBe(-1);
      expect(rag.axesNow()[2][1]).toBeLessThan(-0.7); // an arm under it may prop it up a little
      expect(Math.max(...rag.pts.map((q) => q.y))).toBeLessThan(before + 12);
    }
  });
});
