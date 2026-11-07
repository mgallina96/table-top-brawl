## 1. The colour mosaic

- [ ] 1.1 `web/client/src/mosaic.ts`: an RGBA raster (a whole number of characters at `SW` x `SH` samples) to marks
      with their ink, the picker as design.md says (FAINT 0.07, SOLID 0.5, the 0.62 clean edge, DOT 0.2, the four
      levels), empty characters skipped; drawing them per cell on the cell's own rounded edges with `drawMarks()`
      (braille dots at their level's alpha)
- [ ] 1.2 Tests (web/client/test, vitest on @napi-rs/canvas): a solid square is full blocks, a soft edge braille, an
      empty image no marks, a character's ink the mean of its colours

## 2. The ground marks

- [ ] 2.1 `ground.ts`: `Ground.compose()` rasters each run (its box grown by REACH 2 cells, clipped to the grid) at
      64 x 64 samples a cell, opacity 1, `raised` cut there; the run's marks on the under-image at the layer's
      opacity (blood × 0.92); the over-shapes the same, on the over-image; settled runs cached (keys, box, raised),
      young runs rastered every frame; the cache bounded
- [ ] 2.2 Tests: "A pool in characters", "A faint edge in braille", "The same characters at every zoom"; the
      existing ground scenarios ("The same shapes twice", "Hidden under the bar", "Newest on top", "Floor dots
      under, labels over", "Marks at the first draw", "A cone's scorch is a wedge") updated to read the mosaic and
      kept green

## 3. The flames

- [ ] 3.1 `fire.ts`: the tongues into a raster of the burning cells' box at 64 x 64 a cell, then the canvas gets the
      raster scaled at 35% alpha with `blur(0.15 cell)` (none where `filter` is unsupported) and the raster's mosaic
      added; spread, direction, clipping, `glows()`, clearing unchanged
- [ ] 3.2 Tests: "Flames in characters"; the existing fire scenarios ("The fire spreads from the mouth", "Not behind
      the wall", clearing) kept green
- [ ] 3.3 Rebuild the client bundle (`npm run build` in web/client) and commit it

## 4. Docs

- [ ] 4.1 `docs/manual/map.md`: the browser paragraph says the marks and the flames are drawn in characters, as the
      creature figures are (no screenshot recipe shows the browser's map: none to rerun)
- [ ] 4.2 `docs/dev/web.md`: the ground and fire bullets: why a colour mosaic of its own (markOf() is a
      silhouette's), the raster resolution independent of the zoom, the per-run box and cache, the flames rastered
      per frame
- [ ] 4.3 ruff (nothing in Python changes), the client tests (`npm test` in web/client), `tests/select.py --run`
