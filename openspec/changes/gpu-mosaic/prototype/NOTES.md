# WebGL2 flames: prototype notes (2026-11-08)

Run it from the repository's root:

    web/client/node_modules/.bin/vite --config openspec/changes/gpu-mosaic/prototype/vite.config.mjs

Then open http://localhost:5198. Left panel: today's `FireLayer`, imported unchanged. Right panel: `glflames.ts`.
Both burn the same seeded tongues, because the GL panel reads FireLayer's plan. Scenes: a size-5 dragon cone (35 cells),
a 2-radius burst (25 cells), and both at once. Zoom 1 to 3. `window.__compare()`, `__bench(sweeps)` and `__snap(zoom, t)`
are the instruments; `shots/` holds the snapshots and `bench.json`.

## Verdict

**The GL path can run every display frame at full resolution, and it looks the same.** On the main thread it costs
0.1 ms a frame against 8 to 13 ms mean (14 to 21 ms peak) for today's step. The throttle to FIRE_STEP_MS would go away.

## Do they match?

Compared character by character against `FireLayer.mosaic`, at every 60 ms of the burn, with both effects burning:

| | range over the burn, up to t=660 |
|---|---|
| same kind (none / block / dots), of all characters either drew | 99.3 to 100% |
| exactly the same quadrants or dots | 93.1 to 99.0% |
| same shade level, of those of the same kind | 98.8 to 100% |
| mean ink difference per channel | 0.3 to 0.8 out of 255 |

At t=720 only 5 characters are left (one differs), so percentages mean nothing there. By eye, `shots/z{1,3}-t350-both.png`
are near-identical at all three zooms.

What differs, all small: level-2 mips are rounded to 8 bits where JS sums exact samples, so a box right on a threshold
can flip; the glow is eight taps of mip 3 rather than a true Gaussian; a dot's edge uses an analytic coverage ramp rather
than Skia's.

## Cost per frame (Apple M1, ANGLE Metal, DPR 2)

Each cell is mean / peak in ms over the effect's life, taken from the median of 5 sweeps at each time.

| zoom, scene | canvas px | Canvas 2D step, JS | GL submit, JS | GPU timer: field + mips | GPU timer: mosaic | GL submit + wait |
|---|---|---|---|---|---|---|
| 1 cone | 576x396 | 7.7 / 13.9 | 0.02 / 0.1 | 0.75 / 2.7 | 0.61 / 1.8 | 4.3 / 6.7 |
| 1 burst | 576x396 | 8.1 / 15.0 | 0.06 / 0.1 | 0.62 / 3.2 | 0.61 / 1.4 | 4.4 / 8.2 |
| 1 both | 576x396 | 12.1 / 19.3 | 0.03 / 0.1 | 1.12 / 3.1 | 0.61 / 1.9 | 5.0 / 7.0 |
| 2 cone | 1152x792 | 9.5 / 13.7 | 0.05 / 0.1 | 0.28 / 1.0 | 0.71 / 1.6 | 5.2 / 7.4 |
| 2 burst | 1152x792 | 8.5 / 15.9 | 0.04 / 0.1 | 0.56 / 2.3 | 0.69 / 1.8 | 4.9 / 7.6 |
| 2 both | 1152x792 | 13.2 / 20.8 | 0.04 / 0.1 | 0.96 / 3.0 | 0.68 / 2.1 | 6.0 / 11.8 |
| 3 cone | 1728x1188 | 9.7 / 13.8 | 0.05 / 0.1 | 0.64 / 2.9 | 0.84 / 1.5 | 5.9 / 8.9 |
| 3 burst | 1728x1188 | 8.8 / 12.2 | 0.05 / 0.1 | 0.60 / 3.0 | 0.74 / 2.7 | 6.2 / 9.8 |
| 3 both | 1728x1188 | 13.0 / 20.2 | 0.02 / 0.1 | 1.13 / 3.3 | 0.83 / 1.2 | 7.6 / 13.5 |

A whole step drawn on every display frame for 2 s, with both effects near their peak:

| | frames | interval p50 / p95 | over 20 ms | JS work, median |
|---|---|---|---|---|
| zoom 1, Canvas 2D | 119 | 16.7 / 16.8 | 1 | 12.2 ms |
| zoom 1, GL | 120 | 16.7 / 17.4 | 0 | 0.1 ms |
| zoom 3, Canvas 2D | 119 | 16.7 / 17.1 | 1 | 12.4 ms |
| zoom 3, GL | 120 | 16.7 / 17.4 | 0 | 0.1 ms |

### How far to trust these

- **The app reported the browser pane as hidden during the runs**, though the page said `visible` and rAF ran at 60 Hz.
  The cadence table therefore shows that frames were scheduled and submitted, not that they were seen on screen. Rerun
  `__bench()` with the page visible for a final figure.
- **The GPU timers probably read low.** Going from zoom 1 to 3 is 9x the pixels, yet the mosaic timer barely moves, while
  submit + wait does grow. M1 is a tile-based GPU, and per-pass timing there is approximate. Read the timer as a lower
  bound.
- **Submit + wait is an upper bound.** It includes a synchronous readback whose floor was 1.9 ms median and 5.7 ms at p90
  (a clear and a one-pixel read at zoom 3). The GPU's real cost is somewhere between the two: a few ms typically, under
  about 12 ms in the worst case measured (zoom 3, both effects).
- **Canvas 2D's figure is JS time only.** Its path fills and blur are deferred to the GPU process and aren't counted. My
  attempt to flush them (`createImageBitmap` of one pixel, 0.2 to 0.5 ms) almost certainly doesn't wait for them, so it
  is left out of the table. Today's true cost is higher than shown.
- Canvas 2D also held 60 fps at 12 ms a step, but on an otherwise idle page. In the app that 12 ms competes with the
  map's compose and everything else on the main thread, which is the real argument for moving it.
- This is one machine. Other GPUs, and browsers without WebGL2, are untested.

## How it works, and what shipping it would need

- Pass 1 is instanced quads: 5 a cell (the cell's glow and 4 tongues). Placement, heat and flicker are in the vertex
  shader from static per-tongue data, so a frame sets one clock uniform. Clipping is an integer mask of cells with one
  bit per effect. Additive blending on RGBA8 saturates as `lighter` does.
- Level 2 of the mips is exactly one 4x4 box, a braille dot's, so a character is 2x4 texels. The mean of premultiplied
  RGB over the mean alpha is the alpha-weighted ink.
- Pass 2 repeats the pick for each pixel of a character (8 fetches). If that ever matters, a small pass could write one
  decision texel per character and pass 2 would read one fetch.
- To ship: port `plan()` or export it (the prototype reaches into FireLayer's private `burning`); handle a lost WebGL
  context and a Canvas 2D fallback; keep `FireLayer.mosaic` or replace what the tests read from it (Vitest's
  `@napi-rs/canvas` has no WebGL); size the box to the lit effects, as FireLayer does.

## Using the same pass 2 elsewhere

**Ground marks.** The picker carries over with an alpha-scale uniform (`BLOOD_OPACITY`) and the half-sample mode (read one
mip higher). The input is the work:
- Cheapest: keep `Ground`'s Canvas 2D rasters and upload them with `texSubImage2D` instead of `getImageData` +
  `mosaicOfImage` + `drawInked` (`ground.ts:724`). Porting the shapes to shaders is a much larger job, and settled
  clusters are already cached, so only young clusters would gain.
- The layer problem: `MapCanvas.drawCell()` paints one cell at a time on one 2D canvas: background, FLOOR glyph, `under`
  slice, fallen bodies, a SOLID cell's background again, other glyphs, `over` slice (`lighter`), figures, paths, TOP
  cells. Marks sit in the middle of that, so a separate GL canvas can't simply be stacked.

Two ways through:
1. **No split (do this first).** A WebGL canvas is a `CanvasImageSource`, so it can be the `under` and `over` images that
   `slice()` draws. `grid.ts`'s passes stay as they are, and the readback and JS picking go away. The GL draw and the
   `drawImage` must happen in the same task (or use `preserveDrawingBuffer`). The map's own repaint cost stays, and this
   copy's cost is unmeasured.
2. **A real split.** Canvases in order: 2D (backgrounds, FLOOR glyphs), GL (`under`, liquids), 2D with a transparent
   background (bodies, SOLID backgrounds, other glyphs), GL or `plus-lighter` (`over`), 2D (figures, paths, TOP). Every
   repaint path (`repaintSome()`, `paintBoxes()`), hit-testing and the per-cell pass order would have to be divided among
   them, and the light's order against glyphs kept. This is the only way to stop repainting the 2D map for an animation,
   but it is a large change.

**Liquids.** Same split question: a bare liquid cell's loop goes in place of its glyph, over its own background. The
`liquid-surfaces` design makes a repeating loop once, off the main thread, so its per-frame cost should already be small.
GL has less to win here. Decide after that change lands and its cost is known; a procedural field with a WATER/LAVA cell
mask would fit pass 1 and 2 directly.

**Fog.** It needs no layer split (it has its own canvas over the map's, like the flames), but **it is not a mosaic today**:
`fog.ts` drifts two pre-blurred tiling textures over a haze, with no characters and no readback. Pass 2 would change how
fog looks, which is a design choice rather than a speed-up. A plain GL port of the textures is possible but saves little,
since it is already pattern fills.

**Order I'd go in:** flames (their own canvas, the clear win), then young marks through option 1. Leave the split until
something needs every frame on the map itself.
