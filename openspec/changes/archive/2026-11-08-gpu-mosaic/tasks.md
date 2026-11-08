## 1. The shared GPU mosaic

- [x] 1.1 `web/client/src/gpu.ts`: the context (made late, `failIfMajorPerformanceCaveat`, `?gpu=0`, lost and restored
  handling, given back with `WEBGL_lose_context`, one console warning for a shader that fails); "can you draw now?"
- [x] 1.2 The mosaic pass from the prototype's `glflames.ts` pass 2: field texture and mips, the map's rounded cell edges,
  the picker from `mosaic.ts`'s and `icons.ts`'s constants, premultiplied output, uniforms for alpha scale, blocks' and
  dots' alpha, half samples
- [x] 1.3 Tests (`web/client/test/gpu.test.ts`, a fake GL context): "The same numbers in the shader", "No context before
  it's needed", "Contexts given back", "No WebGL2", "A software renderer", "A shader that won't compile", "Turned off by
  hand"

## 2. The flames

- [x] 2.1 `fire.ts`: export the plan (the tongues per cell, today's private `Burning`) so both paths burn the same
  tongues; the prototype's pass 1 (instanced quads, one clock uniform, the integer cell mask, the box sized to the lit
  effects) and the glow (taps of mip 3, GLOW_ALPHA)
- [x] 2.2 `kit/Map.svelte`: a canvas element of their own for the GL flames (placed and blended as the 2D one, shown only
  while the GPU path is active); a step on every display frame there, FIRE_STEP_MS kept on the canvas path
- [x] 2.3 Tests: "Flames with no read back", "The context lost mid-burn", "The context comes back" (fake context);
  `fire.test.ts` stays on the canvas path

## 3. Measure the copy, then the marks

- [x] 3.1 Before the rest of this group: a spike drawing young clusters through the mosaic pass and copying them into
  `under`, measured with `?perf` (`measure("marks")`) on Dragon's Lair with fresh blood and a breath, GPU against
  `?gpu=0`, with the page visible. If the GPU path costs more, stop this group and group 4, ship the flames, and say so
  in `design.md` under "What changed in practice"
- [x] 3.2 `ground.ts`: `Ground.raster()` uploads its scratch (cut on raised and liquid cells as now) in the place of
  `getImageData`, `mosaicOfImage` and `drawInked`; young clusters' and over-images' characters copied in the same task
  into `under` and `over`; a settled cluster drawn once into its per-place image; the cached characters kept for the
  canvas path only
- [x] 3.3 Tests: "A young mark with no read back", "A settled mark drawn once" (fake context); `ground.test.ts` stays on
  the canvas path

## 4. The treatments

- [x] 4.1 `ground.ts`: a treatment's source uploaded once, a field pass per step from `lookOf()`'s numbers (moved, grown,
  blurred by mip level, tinted, masked to its liquid's cells except steam), then the mosaic pass and the copy;
  READS_A_STEP for the canvas path only
- [x] 4.2 Test: "A treatment with no read back" (fake context)

## 5. The comparison, docs and checks

- [x] 5.1 A `web`-marked Playwright test for "The same characters as the canvas" (the prototype's `__compare()`; skipped
  where Chromium isn't installed), and run it, or the comparison by hand in the browser pane if Chromium can't start
- [x] 5.2 Rebuild the committed client bundle
- [x] 5.3 `docs/dev/web.md`: why the pass exists and where a new effect plugs in, the contexts' limit, the same-task copy,
  why the GL flames have their own canvas element, the two paths and `?gpu=0`, what the tests can and can't see; no
  manual page or screenshot (nothing a player sees changes)
- [x] 5.4 The client's lint and tests, then `uv run python tests/select.py --run` within the budget
