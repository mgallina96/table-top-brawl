// The map's light (web-dynamic-lighting): its pure parts. The pixels are what the `web` Playwright tests read
// (tests/test_web_light.py).
import { describe, expect, it } from "vitest";
import { FLARE_MS, FIRE_MS, type FireEffect } from "../src/fire";
import {
  AMBIENT_DARK,
  DEFAULT_EFFECT_LIGHT,
  DEFAULT_LOOK,
  FLAME,
  FLAME_LIFE,
  GLOW,
  TINT,
  GAIN,
  KEY,
  MAX_EXPOSURE,
  MIN_EXPOSURE,
  SOFT,
  SOFT_TAPS,
  adapt,
  envelope,
  exposureTarget,
  flicker,
  flickers,
  meterByte,
  meterLevel,
  meterMean,
  lookOf,
  transientsOf,
  type LightKind,
} from "../src/light";

const times = Array.from({ length: 40 }, (_, i) => i * 0.05);

describe("the flicker", () => {
  it("leaves a steady light alone", () => {
    for (const t of times) expect(flicker("steady", 7, t)).toEqual([1, 0]);
  });

  it("varies a fire's brightness and reach", () => {
    const got = times.map((t) => flicker("fire", 7, t));
    expect(new Set(got.map(([i]) => i.toFixed(4))).size).toBeGreaterThan(10);
    expect(new Set(got.map(([, dr]) => dr.toFixed(4))).size).toBeGreaterThan(10);
    for (const [i, dr] of got) {
      expect(i).toBeGreaterThan(0.7);
      expect(i).toBeLessThan(1.3);
      expect(Math.abs(dr)).toBeLessThanOrEqual(0.35);
    }
  });

  it("gives every kind but steady a change, and never a negative brightness", () => {
    for (const kind of ["fire", "lava", "water", "neon_sign", "strobe"] as LightKind[]) {
      const got = Array.from({ length: 400 }, (_, i) => flicker(kind, 3, i * 0.05));
      expect(new Set(got.map(([i]) => i.toFixed(4))).size, kind).toBeGreaterThan(1);
      expect(got.every(([i]) => i >= 0)).toBe(true);
    }
    expect(flicker("water", 3, 1.3)[1]).toBe(0); // water keeps its reach
  });

  it("pulses a strobe three times a second", () => {
    const high = Array.from({ length: 1000 }, (_, i) => flicker("strobe", 1, i / 1000)[0] > 1).filter((h, i, a) => h && !a[i - 1]);
    expect(high.length).toBe(3);
  });
});

/** A blinking lamp's reads every 50 ms for 30 s (the spec's), and its dark spells (runs of dark reads). */
function blinkReads(seed: number): { reads: number[]; dark: number; spells: number } {
  const reads = Array.from({ length: 600 }, (_, k) => flicker("blink", seed, k * 0.05)[0]);
  const isDark = reads.map((i) => i <= 0.05);
  const spells = isDark.filter((d, k) => d && !isDark[k - 1]).length;
  return { reads, dark: isDark.filter(Boolean).length, spells };
}

describe("a blinking lamp (ceiling-lights)", () => {
  it("is dark now and then, else on", () => {
    // Scenario "Dark now and then": 5% to 35% of the reads dark, in four spells or more, every other read on
    for (const seed of [0, 1, 7, 42, 131 * 5 + 17 * 4, 131 * 8 + 17 * 4, 9999]) {
      const { reads, dark, spells } = blinkReads(seed);
      expect(dark, `seed ${seed}`).toBeGreaterThanOrEqual(0.05 * reads.length);
      expect(dark, `seed ${seed}`).toBeLessThanOrEqual(0.35 * reads.length);
      expect(spells, `seed ${seed}`).toBeGreaterThanOrEqual(4);
      for (const i of reads.filter((i) => i > 0.05)) {
        expect(i).toBeGreaterThanOrEqual(0.98);
        expect(i).toBeLessThanOrEqual(1.02);
      }
      expect(flicker("blink", seed, 1.3)[1]).toBe(0); // its reach stays
    }
    expect(flickers("blink")).toBe(true);
  });

  it("blinks on its own rhythm, the same every time", () => {
    // Scenario "Each lamp its own": two seeds' dark reads differ; one seed read again gives the same values
    const darkOf = (seed: number) => blinkReads(seed).reads.map((i) => i <= 0.05);
    expect(darkOf(3)).not.toEqual(darkOf(4));
    expect(blinkReads(3).reads).toEqual(blinkReads(3).reads);
  });
});

describe("a fire effect's light", () => {
  const effect: FireEffect = { at: 100, kind: "fire", origin: [0, 0], cells: [[1, 0], [2, 0], [3, 0]], aim: [4, 0] };

  it("lights each cell as the front reaches it", () => {
    const got = transientsOf(effect, 1000);
    expect(got.map((t) => [t.x, t.y])).toEqual([[1.5, 0.5], [2.5, 0.5], [3.5, 0.5]]);
    expect(got[1].start - got[0].start).toBeCloseTo(got[2].start - got[1].start);
    expect(got[0].start).toBeGreaterThan(1100);
    expect(got.every((t) => t.r === FLAME.r && t.rise === FLAME.rise && t.life === FLAME_LIFE)).toBe(true);
    expect(got[0].peak).toBeCloseTo(Math.min(1.2, 3 / Math.sqrt(3)));
  });

  it("keeps at most FLAME.cells of a large area, and only fire", () => {
    const cells = Array.from({ length: 200 }, (_, i) => [i % 20, Math.floor(i / 20)] as [number, number]);
    const many = transientsOf({ ...effect, cells }, 0);
    expect(many.length).toBeLessThanOrEqual(FLAME.cells);
    expect(many.length).toBeGreaterThan(FLAME.cells / 2);
    expect(many[0].peak).toBeCloseTo(3 / Math.sqrt(many.length));
    expect(transientsOf({ ...effect, kind: "frost" }, 0)).toEqual([]);
  });

  it("rises, then falls to nothing", () => {
    const [t] = transientsOf(effect, 0);
    expect(envelope(t, t.start - 1)).toBe(0);
    expect(envelope(t, t.start + t.rise / 2)).toBeCloseTo(t.peak / 2);
    expect(envelope(t, t.start + t.rise)).toBeCloseTo(t.peak);
    expect(envelope(t, t.start + t.rise + 100)).toBeLessThan(t.peak);
    expect(envelope(t, t.start + t.life + 1)).toBe(0);
    expect(FLAME_LIFE).toBe(FLARE_MS * 1.5);
    expect(FIRE_MS).toBeGreaterThan(FLARE_MS);
  });
});

describe("the eye", () => {
  it("targets the exposure that shows the mean at KEY", () => {
    const mean = 0.05;
    const e = exposureTarget(mean);
    expect(1 - Math.exp(-mean * GAIN * e)).toBeCloseTo(KEY);
  });

  it("stays within its limits", () => {
    expect(exposureTarget(0)).toBe(MAX_EXPOSURE);
    expect(exposureTarget(1e-6)).toBe(MAX_EXPOSURE);
    expect(exposureTarget(1e6)).toBe(MIN_EXPOSURE);
  });

  it("moves toward its target over about a second", () => {
    expect(adapt(1, 3, 0)).toBe(1);
    expect(adapt(1, 3, 0.4)).toBeCloseTo(1 + 2 * (1 - Math.exp(-0.5)));
    let e = 1;
    for (let i = 0; i < 300; i++) e = adapt(e, 3, 1 / 60);
    expect(e).toBeCloseTo(3, 2);
    expect(adapt(1, 3, 100)).toBeLessThan(3); // a long pause moves it at most half a second's worth
  });

  it("closes down fast and opens up slowly", () => {
    expect(adapt(16, 1, 0.15)).toBeCloseTo(16 - 15 * (1 - Math.exp(-1)));
    expect(16 - adapt(16, 1, 0.1)).toBeGreaterThan(adapt(1, 16, 0.1) - 1);
  });
});

describe("the meter", () => {
  it("decodes what it stores", () => {
    for (const level of [0.001, 0.05, 0.5, 2, 30]) expect(meterLevel(meterByte(level)) / level).toBeGreaterThan(0.9);
    expect(meterByte(0)).toBe(0);
    expect(meterLevel(0)).toBe(0);
  });

  it("averages the open samples only", () => {
    const buf = new Uint8Array([meterByte(0.5), 255, 0, 255, meterByte(0.1), 255, 0, 255, meterByte(9), 0, 0, 255, 0, 255, 0, 255]);
    const mean = meterMean(buf);
    expect(mean).toBeCloseTo((meterLevel(meterByte(0.5)) + meterLevel(meterByte(0.1))) / 3);
    expect(meterMean(new Uint8Array([200, 0, 0, 255]))).toBe(0);
  });
});

// lighting-config: the look and the flames' light from the data, the constants only as fallbacks
describe("the look from the data", () => {
  const effect: FireEffect = { at: 0, kind: "fire", origin: [0, 0], cells: [[1, 0], [2, 0], [3, 0], [4, 0]], aim: null };
  const eye = { key: 0.75, min: 0.5, max: 20, open_s: 2, close_s: 0.5 };

  it("targets the eye's own key, within its own limits", () => {
    const mean = 0.05;
    expect(1 - Math.exp(-mean * GAIN * exposureTarget(mean, eye))).toBeCloseTo(0.75);
    expect(exposureTarget(mean, eye)).toBeGreaterThan(exposureTarget(mean));
    expect(exposureTarget(0, eye)).toBe(20);
    expect(exposureTarget(1e6, eye)).toBe(0.5);
  });

  it("moves at the eye's own pace", () => {
    expect(adapt(1, 3, 0.4, eye)).toBeCloseTo(1 + 2 * (1 - Math.exp(-0.2)));
    expect(adapt(3, 1, 0.4, eye)).toBeCloseTo(3 - 2 * (1 - Math.exp(-0.4 / 0.5)));
  });

  it("lights the flames with the effect's brightness, colour and radius", () => {
    const plain = transientsOf(effect, 0);
    const bright = transientsOf({ ...effect, light: { brightness: 2, color: "#0000ff", radius: 4 } }, 0);
    expect(bright[0].peak).toBeCloseTo(2 * plain[0].peak);
    expect(plain[0].peak).toBeCloseTo(Math.min(1.2, 3 / Math.sqrt(4)));
    expect(bright[0].color).toEqual([0, 0, 1]);
    expect(bright.every((t) => t.r === 4 * Math.SQRT2)).toBe(true); // the reach grows with the square root
    const given = transientsOf(effect, 0, { brightness: 0.5 }); // the light as an argument, the rest the shipped one
    expect(given[0].peak).toBeCloseTo(0.5 * plain[0].peak);
    expect(given[0].r).toBeCloseTo(FLAME.r * Math.sqrt(0.5));
  });

  it("falls back to the shipped values", () => {
    const [t] = transientsOf(effect, 0);
    expect(t.r).toBe(FLAME.r);
    expect(t.color[0]).toBeCloseTo(0xff / 255);
    expect(DEFAULT_EFFECT_LIGHT).toEqual({ brightness: 1, color: FLAME.color, radius: FLAME.r });
    expect(lookOf(null)).toEqual({ eye: { key: KEY, min: MIN_EXPOSURE, max: MAX_EXPOSURE, open_s: 0.8, close_s: 0.15 }, ambient: AMBIENT_DARK, glow: GLOW, tint: TINT });
    expect(lookOf({ look: { glow: 0.5, eye: { key: 0.6 } } })).toEqual({ ...DEFAULT_LOOK, glow: 0.5, eye: { ...DEFAULT_LOOK.eye, key: 0.6 } });
    expect(exposureTarget(0.05)).toBe(exposureTarget(0.05, DEFAULT_LOOK.eye));
  });
});

describe("a blast's reach", () => {
  const blast: FireEffect = { at: 0, kind: "fire", origin: [0, 0], cells: [[0, 0]], aim: null, light: { radius: 4, brightness: 9 } };

  it("stretches the curve by the square root of the brightness", () => {
    const [t] = transientsOf(blast, 0);
    expect(t.r).toBe(12); // reach 3.5 x 12 = 42 cells, core 0.6 x 12
    expect(t.peak).toBeCloseTo(Math.min(1.2, 3) * 9);
    const [plain] = transientsOf({ ...blast, light: { radius: 4 } }, 0);
    expect(plain.r).toBe(4); // brightness 1: as before
  });
});

describe("a light's disc (soft shadows)", () => {
  it("A soft edge: nine points, the centre first, within SOFT of it and inside the light's own cell", () => {
    expect(SOFT_TAPS).toHaveLength(9);
    expect(SOFT_TAPS[0]).toEqual([0, 0]);
    for (const [x, y] of SOFT_TAPS) {
      expect(Math.hypot(x, y) * SOFT).toBeLessThanOrEqual(SOFT + 1e-9);
      const [px, py] = [7.5 + x * SOFT, 3.5 + y * SOFT]; // a light at the centre of cell (7, 3)
      expect([Math.floor(px), Math.floor(py)]).toEqual([7, 3]);
    }
  });
});
