## Why

Every mosaic effect on the web map does the same grid job on the main thread: raster a field, read it back
(`getImageData`), pick each character in JavaScript, then fill thousands of path shapes. A dragon's breath costs 8 to 21
ms of main-thread time a step, so the flames are throttled to one step every 40 ms; the young marks are redrawn at half
the samples every 80 ms; and the liquid treatments need their reads rationed to four a step. That is exactly a GPU's
kind of work. The user wants the client to use fewer resources where it can, and the room it frees for graphical
additions. A prototype of the flames on WebGL2 (`prototype/`, with `NOTES.md`; run it with
`web/client/node_modules/.bin/vite --config openspec/changes/gpu-mosaic/prototype/vite.config.mjs`) drew the same
characters (99.3% or more of the same kind, mean ink within 1 of 255) for 0.1 ms of JavaScript a frame.

## What Changes

- A shared GPU mosaic: the character picker (full, shade and quadrant blocks, braille dots) as a WebGL2 shader over a
  field texture, using the thresholds of `mosaic.ts`, with no read back and no paths.
- The flames are drawn through it, on every display frame instead of every 40 ms.
- The ground marks are drawn through it: young and settled clusters and the glow, sparks and sheen. Their shapes are
  still drawn on a 2D canvas, then uploaded as a texture, and the result is copied into the images the map's cells
  already paint from, so the map's paint passes stay as they are.
- The liquid treatments (cloud, steam, sizzle) become a GPU pass over their shape's uploaded image: no read back, and
  no ration of reads.
- The Canvas 2D path stays as the fallback: no WebGL2, a software renderer, a shader that won't compile, a lost context,
  or `?gpu=0` in the page's address. What the player sees is the same either way.
- Nothing about the looks, the timings of the marks or the server changes. Fog (not a mosaic) and the liquids' loop
  (already cheap) stay as they are.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `web-mapview`: how the browser draws the mosaic effects (two new requirements: drawn on the GPU where it can, and the
  Canvas 2D fallback). The existing requirements on what they look like stand unchanged.

## Impact

- `web/client/src/`: a new GPU module (context, shaders, the shared mosaic pass), `fire.ts`, `ground.ts`,
  `kit/Map.svelte`; the client bundle rebuilt.
- `web/client/test/`: the new module's tests (a fake GL context in Vitest, which has no WebGL), and `tests/` gets one
  `web`-marked Playwright comparison of the GPU's characters with the canvas's.
- `docs/dev/web.md`. No manual page or screenshot (nothing a player sees changes). No server, wire or Python change.
