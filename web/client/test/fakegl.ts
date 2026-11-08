// A fake WebGL2 context for Vitest, which has none (@napi-rs/canvas is 2D only): every call recorded, every object an
// opaque {}, the constants all 1. A canvas that gives it (`glCanvas()`) is a real 2D canvas besides, so it can be drawn
// from. The real pixels are what the `web` Playwright test compares (tests/test_web_gpu.py).
import { createCanvas } from "@napi-rs/canvas";

export interface FakeGl {
  gl: WebGL2RenderingContext;
  calls: [string, unknown[]][];
  /** How many times `name` was called. */
  count(name: string): number;
  fail: { shader: boolean; link: boolean };
  loses: number;
}

const OK_VALUES: Record<string, unknown> = { getShaderInfoLog: "broken", getProgramInfoLog: "broken" };

/** A fresh fake context. */
export function fakeGl(): FakeGl {
  const calls: [string, unknown[]][] = [];
  const fake: FakeGl = {
    calls,
    count: (name) => calls.filter(([n]) => n === name).length,
    fail: { shader: false, link: false },
    loses: 0,
    gl: new Proxy({}, {
      get(_t, name: string) {
        if (/^[A-Z0-9_]+$/.test(name)) return 1;
        return (...args: unknown[]) => {
          calls.push([name, args]);
          if (name.startsWith("create")) return {};
          if (name === "getShaderParameter") return !fake.fail.shader;
          if (name === "getProgramParameter") return !fake.fail.link;
          if (name === "getUniformLocation") return {};
          if (name === "isContextLost") return false;
          if (name === "getExtension") return args[0] === "WEBGL_lose_context" ? { loseContext: () => fake.loses++ } : null;
          return OK_VALUES[name];
        };
      },
    }) as unknown as WebGL2RenderingContext,
  };
  return fake;
}

export interface GlCanvas {
  canvas: HTMLCanvasElement;
  /** The attributes the context was asked for (null: never asked). */
  asked: { attrs: WebGLContextAttributes | undefined } | null;
  fire(name: "webglcontextlost" | "webglcontextrestored"): void;
}

/** A canvas giving out `fake` for "webgl2" (null: none, as a browser with no WebGL2 or a software renderer). */
export function glCanvas(w: number, h: number, fake: FakeGl | null): GlCanvas {
  const c = createCanvas(w, h) as unknown as HTMLCanvasElement & { style: Record<string, string> };
  const two = c.getContext.bind(c) as (t: string, o?: unknown) => unknown;
  const listeners = new Map<string, EventListener[]>();
  const out: GlCanvas = {
    canvas: c,
    asked: null,
    fire(name) {
      const ev = new Event(name, { cancelable: true });
      for (const l of listeners.get(name) ?? []) l(ev);
    },
  };
  c.style = { display: "" };
  c.getContext = ((t: string, o?: WebGLContextAttributes) => {
    if (t !== "webgl2") return two(t, o);
    out.asked = { attrs: o };
    return fake ? fake.gl : null;
  }) as typeof c.getContext;
  c.addEventListener = ((n: string, l: EventListener) => void listeners.set(n, [...(listeners.get(n) ?? []), l])) as typeof c.addEventListener;
  c.removeEventListener = ((n: string, l: EventListener) => void listeners.set(n, (listeners.get(n) ?? []).filter((x) => x !== l))) as typeof c.removeEventListener;
  return out;
}
