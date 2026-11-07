// The frame-time readout (perf.ts): its summary of an episode, and measure() as a plain call while it's off.
import { describe, expect, it } from "vitest";
import { BUDGET_MS, TAIL_MS, add, episodes, lines, measure, motionStarted, perfOn, setPerf, summarise } from "../src/perf";

describe("the frame-time readout", () => {
  it("is off without ?perf, and measure() then only runs its function", () => {
    expect(perfOn).toBe(false);
    let ran = 0;
    expect(measure("marks", () => ++ran)).toBe(1);
    add("marks", 5); // no episode: nothing recorded, nothing thrown
    expect(ran).toBe(1);
  });

  it("summarises an episode: dropped frames over the budget, the worst gaps, the work by name", () => {
    const gaps = [16.7, 16.6, 33.4, 16.7, 50.1, 16.6];
    const ep = summarise("map: 12 frames", 900.4, gaps, { marks: { total: 12.34, max: 9.87, n: 3 } }, [72]);
    expect(ep.frames).toBe(6);
    expect(ep.dropped).toBe(gaps.filter((g) => g > BUDGET_MS).length);
    expect(ep.worst.slice(0, 2)).toEqual([50.1, 33.4]);
    expect(ep.median).toBe(16.7);
    expect(ep.work.marks).toEqual({ total: 12.3, max: 9.9, n: 3 });
    const text = lines(ep).join("\n");
    expect(text).toContain("2 dropped");
    expect(text).toContain("marks");
    expect(text).toContain("long tasks: 72 ms");
  });

  it("records an episode from a play to its tail: the display frames' gaps and the work measured in it", () => {
    let now = 1000;
    const queue: ((t: number) => void)[] = [];
    setPerf(true, (fn) => queue.push(fn), () => now);
    try {
      motionStarted("map: 3 frames", 100);
      const step = (ms: number, work = 0) => {
        now += ms;
        if (work) measure("marks", () => (now += work));
        queue.shift()!(now);
      };
      step(16);
      step(16, 30); // a frame that ran 30 ms of marks: dropped
      while (queue.length) step(16);
      const [ep] = episodes();
      expect(ep.label).toBe("map: 3 frames");
      expect(ep.ms).toBeGreaterThanOrEqual(100 + TAIL_MS);
      expect(ep.dropped).toBe(1);
      expect(ep.work.marks).toEqual({ total: 30, max: 30, n: 1 });
    } finally {
      setPerf(false);
    }
  });
});
