// A dragged body drawn (map-3d-drag): the fixtures' jointed and skirted figures, moved by the solver, on a real canvas; the
// coat of a body of the approved prototype.
import { createCanvas } from "@napi-rs/canvas";
import { describe, expect, it, vi } from "vitest";
import type { MakeCanvas } from "../src/ground";
import { Body, cutOf, fallAt } from "../src/map3d/bodies";
import { cardsOf, PORTRAIT_PX, type Portrait } from "../src/map3d/cards";
import { Rag } from "../src/map3d/drag";
import { DragPicture } from "../src/map3d/dragpicture";
import { OUT } from "../src/map3d/wounds";
import { NET } from "../src/map3d/garments";
import type { FallEntry, LostEntry } from "../src/map3d/ragdoll";
import { body, CELL, FLOOR, goal, grab, rests, room, run } from "./dragged";
import jointedFile from "../../../tests/fixtures/data/portraits/jointed.json";
import skirtedFile from "../../../tests/fixtures/data/portraits/skirted.json";

vi.setConfig({ testTimeout: 60_000 });

const make: MakeCanvas = (w, h) => createCanvas(w, h) as unknown as HTMLCanvasElement;
const [JOINTED, SKIRTED] = [jointedFile, skirtedFile] as unknown as Portrait[];
const LAY: FallEntry = [1, "normal", 8, [1, 0], true, [3, 3, 3, 3]];
const SOIL = cardsOf([[0, 0, "k", { blood: 0.5 }, "", "#7fb2ff", "K"]], [], [], [], true)[0].stain!;

/** A figure's body, the solver's and drawn, near the counter of the room. */
function lying(figure: Portrait, lost: LostEntry | null = null, stain: typeof SOIL | null = null) {
  const whole = cutOf(figure)!;
  const of = new Body(whole, LAY, "k", stain, make, true, lost);
  const fall = fallAt(whole, LAY, Infinity, lost);
  const rag = new Rag(fall, [6 * CELL, 5.4 * CELL + fall.carry - FLOOR], room());
  return { of, rag, drawn: new DragPicture(of, make) };
}
/** Its canvas's pixels: 0xRRGGBB, -1 nothing. */
function pixels(c: HTMLCanvasElement): Int32Array {
  const data = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
  return Int32Array.from({ length: data.length / 4 }, (_, i) => (data[4 * i + 3] ? (data[4 * i] << 16) + (data[4 * i + 1] << 8) + data[4 * i + 2] : -1));
}
/** `look` at a body as it lies, lifted, swung, and at rest over the counter. */
function through(rag: Rag, look: (when: string) => void): void {
  look("lying");
  grab(rag, "left_lower_arm");
  rag.lifting = true;
  goal(rag, 6, 5);
  run(rag, 1.5);
  look("lifted");
  goal(rag, 4, 4);
  run(rag, 0.4);
  look("swinging");
  run(rag, 2);
  rests(rag);
  expect(Math.max(...rag.pts.map((q) => q.y))).toBeGreaterThan(0.6 * CELL);
  look("at rest");
}

describe("a dragged body is drawn (map-3d-drag)", () => {
  it('Scenario "Only the palette": lifted, swinging and over a counter, on the mosaic\'s own pixels', () => {
    for (const figure of [JOINTED, SKIRTED]) {
      const known = new Set([...figure.palette.map((c) => parseInt(c.slice(1), 16)), 0, -1]);
      const { rag, drawn } = lying(figure);
      through(rag, (when) => {
        drawn.paint(rag);
        const [all, W] = [pixels(drawn.canvas), drawn.canvas.width];
        expect(all.filter((c) => c >= 0).length, when).toBeGreaterThan(2000);
        expect([...new Set(all)].filter((c) => !known.has(c)), when).toEqual([]);
        expect(all.findIndex((c, i) => c !== all[i - (i % PORTRAIT_PX) - W * (Math.floor(i / W) % PORTRAIT_PX)]), when).toBe(-1);
        expect(pixels(drawn.border!).filter((c) => c >= 0).length, when).toBeGreaterThan(all.filter((c) => c >= 0).length);
      });
    }
  });

  it("Its first picture is the pose it showed: about as much ink of each colour as the fall's own", () => {
    for (const figure of [JOINTED, SKIRTED]) {
      const { of, rag, drawn } = lying(figure);
      of.draw(Infinity);
      drawn.paint(rag);
      const count = (c: HTMLCanvasElement) => {
        const n = new Map<number, number>();
        for (const v of pixels(c)) if (v > 0) n.set(v, (n.get(v) ?? 0) + 1);
        return n;
      };
      const [was, now] = [count(of.canvas), count(drawn.canvas)];
      const total = [...was.values()].reduce((a, b) => a + b, 0);
      let off = 0;
      for (const k of new Set([...was.keys(), ...now.keys()])) off += Math.abs((was.get(k) ?? 0) - (now.get(k) ?? 0));
      expect(off / total).toBeLessThan(0.25); // not none: it is drawn at the camera's tilt, the fall's in the floor's plane
    }
  });

  it('Scenario "Stained": each stained place of a part the same before, during and after', () => {
    const { of, rag, drawn } = lying(JOINTED, null, SOIL);
    const clean = new DragPicture(new Body(cutOf(JOINTED)!, LAY, "k", null, make, false), make);
    expect(of.stains!.some((s) => s.some((v) => v > 0))).toBe(true);
    const seen = new Map<string, number>(); // a place of a piece: its stain
    let [again, stained] = [0, 0];
    through(rag, () => {
      const d = drawn.paint(rag);
      clean.paint(rag);
      const [now, bare, { cut }] = [pixels(drawn.canvas), pixels(clean.canvas), drawn];
      const [W, side] = [cut.w * cut.scale, drawn.canvas.width];
      const step = W / side; // a canvas's pixel, in samples
      for (let i = 0; i < now.length; i++) {
        const [X, Y] = [Math.floor(((i % side) + 0.5) * step), Math.floor((Math.floor(i / side) + 0.5) * step)];
        const f = d.on[Y * W + X];
        if (f < 0 || now[i] < 0) continue;
        const { piece, back } = d.facets[f];
        const p = cut.pieces[piece];
        const [u, v] = [Math.floor(back[0] * (X + 0.5) + back[1] * (Y + 0.5) + back[2]), Math.floor(back[3] * (X + 0.5) + back[4] * (Y + 0.5) + back[5])];
        if (u < 0 || v < 0 || u >= p.w || v >= p.h) continue;
        const stain = of.stains![piece][(v + OUT) * (p.w + 2 * OUT) + u + OUT];
        if (now[i] === bare[i]) continue;
        stained++;
        const k = `${piece}:${u},${v}`;
        if (seen.has(k)) again++;
        expect(now[i]).toBe(stain - 1);
        seen.set(k, now[i]);
      }
    });
    expect([stained > 200, again > 50]).toEqual([true, true]);
  });

  it('Scenario "A coat with crossing legs": the hem\'s left end never right of its right end', () => {
    const b = body(1, [6, 5], room(true)); // Marie-Claire Girardot's: a closed coat
    expect(b.nets.map(({ garment }) => garment.closed)).toContain(true);
    grab(b, "left_upper_leg");
    b.lifting = true;
    goal(b, 6, 5);
    const least: number[] = [];
    let crossed = 0;
    const look = () => {
      const { ex } = b.frames().hips;
      const across = (q: { x: number; y: number; z: number }) => q.x * ex[0] + q.y * ex[1] + q.z * ex[2];
      crossed += Number(across(b.p.left_ankle) > across(b.p.right_ankle) !== across(b.p.left_hip) > across(b.p.right_hip));
      for (const { garment, points } of b.nets) if (garment.closed) least.push(across(points[points.length - 1]) - across(points[points.length - 1 - NET]));
    };
    for (const x of [11, 5, 10, 6]) {
      goal(b, x, 5);
      run(b, 0.7, look, 4);
    }
    expect(crossed).toBeGreaterThan(10);
    expect(Math.min(...least)).toBeGreaterThan(0);
  });
});
