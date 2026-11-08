## Context

The mosaic is `web/client/src/mosaic.ts`: `mosaicOfImage()` takes an RGBA raster (64 x 64 samples a cell, or 32 x 32 at
half) and picks each character (8 across a cell, 4 down) from its quadrants' mean alpha; `drawInked()` fills one path
per ink and alpha. Three things feed it:

- **Flames** (`fire.ts`): every step rasters the tongues, reads them back, picks, fills, on their own canvas over the map
  (`mix-blend-mode: screen`), at most every FIRE_STEP_MS (40 ms).
- **Ground marks** (`ground.ts`): `Ground.compose()` rasters each cluster on a 2D scratch canvas, reads it back and picks.
  Young clusters repeat this every YOUNG_FRAME_MS (80 ms) at half samples. Settled ones are cached as characters and as
  an image per place. The results go on the `under` and `over` canvases, and `MapCanvas.drawCell()` paints each cell's
  slice of them between its background and its glyph.
- **Liquid treatments** (`ground.ts`): one read of the shape's part on the liquid (at most READS_A_STEP a compose), then
  each step moved, grown, blurred and tinted in plain arrays, and picked.

The prototype's `glflames.ts` and `NOTES.md` hold the working flames shaders and the measurements. Its caveats stand:
one machine (Apple M1), the on-screen cadence unconfirmed because the pane was reported hidden, and Canvas 2D's GPU-side
cost not counted.

## Goals / Non-Goals

**Goals:** no read back and no JavaScript picking on any step of the flames, the marks or the treatments; the flames on
every display frame; the same characters as today; a field pass that a new effect can plug into; a fallback that keeps
every browser working.

**Non-Goals:**
- **Splitting the map into stacked canvases.** It is the only way to stop repainting the map's 2D cells for an
  animation, but every repaint path, hit test and pass order would have to be divided up. The marks reach the GPU
  without it. It can come later, on this change's mosaic pass.
- **Fog.** It isn't a mosaic: two tiling textures as pattern fills, with no read back. Moving it would change its look
  or save little.
- **The liquids' loop.** Made once in a worker, then one image filled a step. Little to win.
- **Marks' shapes in shaders.** A large port for only the young clusters' gain: the shapes stay Canvas 2D drawings.
- New looks, finer young marks, or a faster clock for the marks. This is what the room is for, later: the marks keep
  their half samples and 80 ms steps, so nothing changes on screen.

## Decisions

### One mosaic pass, its numbers from mosaic.ts

`web/client/src/gpu.ts` holds the shared pass 2: for each screen pixel, find the cell (from the map's own rounded
edges), the character and its 2 x 4 texels of mip level 2 (a braille dot's 4 x 4 box at full samples; one level up at
half samples), then pick and draw the mark analytically in the character's alpha-weighted mean ink, premultiplied. Its
uniforms are an alpha scale (blood's × 0.92, a treatment's fade), the blocks' and the dots' alpha (`mark_style.opacity`,
DOTS), and the half-sample switch.

The shader source is built from `mosaic.ts`'s FAINT, SOLID, CLEAN and DOT and `icons.ts`'s DOT_R, not retyped, so the
two paths can't drift apart. If eight texel fetches a pixel ever matter, a small pass can write one decision texel a
character.

### Contexts: made late, given back, and at most two a map

A browser allows about 16 live WebGL contexts and silently drops the oldest. So a map makes a context only when it
first has something to draw on it, and gives it back (`WEBGL_lose_context`) when the component goes:

- one for the **flames**, on their visible canvas;
- one **offscreen** for the marks and treatments.

They are created with `failIfMajorPerformanceCaveat: true`, so a software renderer (a VM, a remote desktop) gets the
canvas path instead of a slow GPU path.

### The flames: a second canvas element

A canvas that has given out a `webgl2` context can never give a `2d` one, and the fallback must be able to take over
after a lost context. So the GL flames get a canvas element of their own, placed and blended as the 2D one is and shown
only while the GPU path is active.

`fire.ts` exports its plan (the tongues per cell, today private in `Burning`), so both paths burn the same seeded
tongues. Pass 1 is the prototype's: instanced quads, placement, heat and flicker in the vertex shader from static data,
one clock uniform a frame, clipped by an integer mask of the cells. The GPU path draws on every display frame. The
fallback keeps FIRE_STEP_MS.

### Marks: the 2D shapes uploaded, the characters copied back into the map's images

`Ground.raster()` keeps drawing a cluster's shapes on its 2D scratch and cutting `raised` and `liquid`. Then, instead of
`getImageData` + `mosaicOfImage` + `drawInked`:

1. `texSubImage2D` uploads the scratch as the field, and its mips are built;
2. pass 2 draws the cluster's characters on the offscreen GL canvas;
3. in the same task, `drawImage` copies that box into `under` or `over` (`lighter` for `over`). The same task means no
   `preserveDrawingBuffer` is needed.

`MapCanvas.drawCell()` and its slices don't change. A settled cluster is drawn once into its per-place image, as now; its
cached characters exist only on the fallback path. Young and settled clusters, arrivals, drying, and the raised and
liquid cuts all stay `Ground`'s.

The copy's cost is the one number the prototype didn't measure, so it is the first thing the implementation checks
(see Risks).

### Treatments: a GPU pass over the uploaded shape

A treatment's source (its shape at its landing age, kept on its liquid's cells) is uploaded once as a texture, with no
read back, so READS_A_STEP goes on the GPU path. Each step a field pass draws it moved and grown, blurred by sampling a
mip level (lookOf() gives the numbers, unchanged), tinted, and masked to the liquid's cells (not steam), and pass 2 turns
that into characters. The result is copied as a young cluster's is. The steps stay at YOUNG_FRAME_MS.

### Falling back

`gpu.ts` answers one question per layer: can you draw now? The answer is no when WebGL2 or a context can't be had, when
a shader fails to compile or link (warned once on the console), after `webglcontextlost` (default prevented, until
`webglcontextrestored` rebuilds it), and for the whole page with `?gpu=0` (as `?perf` is read). Each layer then uses
today's code, which stays. Everything is drawn from the clock and the effect's plan, so a flame that loses its context
mid-burn goes on from the same moment on the 2D canvas.

### What the tests can see

Vitest's `@napi-rs/canvas` has no WebGL, so Vitest keeps testing the canvas path (`FireLayer.mosaic`,
`Ground.treatments`) and tests the GPU module's logic through a fake context that records its calls: which path is
chosen, no `getImageData` on a step, the plan's instance data, the shader source holding `mosaic.ts`'s numbers. The
real comparison (the GPU's characters against the canvas's, as the prototype's `__compare()` does) is a `web`-marked
Playwright test, skipped where Chromium isn't installed.

## Risks / Trade-offs

- [Copying the GL canvas into a 2D one may cost more than the marks save on some browsers] → the first task measures
  `measure("marks")` on the lair with `?perf`, GPU against `?gpu=0`. If the copy loses, the marks stay on the canvas
  path, the flames ship, and the design notes why.
- [Only measured on an M1; the user also plays on Windows] → ANGLE on D3D11 is mainstream for WebGL2, and the fallback
  covers failures; the first real-browser check there is the user's.
- [Two paths to keep alike] → the shader takes its numbers from `mosaic.ts`, and the Playwright comparison guards the
  rest.
- [Mip-rounded means can flip a character sitting exactly on a threshold] → seen in the prototype (98.8% or more same
  shade); not visible.
- [GL work moves cost rather than removing it] → true, but off the main thread, and a GPU does it in a few ms. The
  prototype's upper bound was about 12 ms at zoom 3 with two effects at once.

## Migration Plan

None: client only. `?gpu=0` turns it off for a page if it misbehaves.

## What changed in practice

- **The gate of task 3.1 (the marks' copy): measured with the browser pane reported hidden, so not a clean pass.** On
  Dragon's Lair (a replay's fire breath with fresh blood and soot, Apple M1, DPR 2), `measure("marks")` over one episode:
  - GPU: 37.8 ms over 20 composes and 36.1 ms over 19 (about 1.9 ms each), worst 4.1 and 3.4 ms;
  - `?gpu=0`: 172.4 ms over 20 and 185.0 ms over 21 (about 8.7 ms each), worst 36.8 and 32.8 ms.

  The pane's rAF ran at 1 Hz while hidden, so the page's rAF was replaced by a 16 ms timer to get steps at all: these
  are main-thread times of the composes themselves, in a page the compositor wasn't showing, and they don't count work
  deferred to the GPU process on either path. Nothing here says the copy loses, so the marks and the treatments shipped
  on the GPU path; a run with the page visible (`?perf`, GPU against `?gpu=0`) is still owed. If it disagrees, deleting
  `ground.useGpu()` in `kit/Map.svelte` puts the marks and the treatments back on the canvas path and leaves the flames.
- **No blocks' alpha uniform.** A block is drawn at its shade whatever the layer's opacity (`drawInked`, and the pitfall
  in `docs/dev/web.md`), so only the dots take the layer's alpha: the pass has `uDots`, no blocks' uniform.
- **`?gpu=0` and the compare hook.** `compareMosaics` is on `window.__fights` with `?perf` only, built from the two
  paths' own pieces (`plan()`, `mosaicOfImage`, `readPicks`), rather than the prototype's page.
- **The first flame compiles.** The shaders compile at the first flame of a page (about 170 ms on an M1 the first time,
  a long task; the browser's program cache spares the next pages). A parallel compile (`KHR_parallel_shader_compile`)
  would avoid it and isn't done.

## Open Questions

(none)
