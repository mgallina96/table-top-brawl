## 1. The tile field and the data

- [ ] 1.1 `wet: Literal["water", "oil"] | None` on the tile model in `src/fights/engine/schema.py` (display only, as
      `liquid`), a tile with both `liquid` and `wet` rejected; the error names `wet` and its values
- [ ] 1.2 The light and dark tilesets (`data/settings/base/tiles/`): `puddle` gains `"wet": "water"`; a new
      `oil_spill` tile (`"~ "`, `fg` `#8a6a20` light / `#c09040` dark, `"wet": "oil"`)
- [ ] 1.3 The legend entry's optional `under` (a tile name) in the schema, and the map lint's warnings: a tile the
      tileset lacks, `under` on an entry whose tile has no `wet`, `under` naming a wet or liquid tile
- [ ] 1.4 The shipped maps (grep `"tile": "puddle"`): the oil slicks and spills use `oil_spill` (the Grocery Store's
      "a spill of cooking oil", "an oil slick", "a slick of oil"); every wet entry names its `under` (the floor it lies
      on in that map: asphalt, gravel, the planks' tile, tiled floor); the Grocery Store's meltwater split in two, the
      freezer's cells (12,3) and (13,3) a new entry `"under": "court_floor"`, the rest `"under": "floor"`
- [ ] 1.5 The editor's tile form offers `wet` (unset, water, oil) as it offers `liquid` (`present/editor/tileform.py`,
      the choices beside `MP.LIQUID_CHOICES`), and its legend form `under` beside `tile`
- [ ] 1.6 Tests, data-validation's scenarios: "A wet tile", "An unknown wet surface", "Wet and liquid at once", "A
      floor that isn't there", "A floor under a dry entry" (the validation's and the lint's tests), "The shipped wet
      tiles" (`tests/test_shipped_data.py`)

## 2. The server

- [ ] 2.1 `layers.wet_cells()` as `liquid_cells()` (`{water, oil}`, the window and SPILL round it, shifted), the
      layers' `wet` key, `kit.Map.wet`, and `tree.map_fields()` sending it with the other layers
- [ ] 2.2 The floor under a wet cell for a layers client (`map_text(floor_flag=)`, `draw._cell_look()`): the tile its
      legend entry names in `under`, else the tileset's `floor`; its background, checker and variant glyph, the FLOOR
      flag when bare
- [ ] 2.3 Tests: "The grocery store's puddles on the wire", "Not for an old client", "A puddle on asphalt", "Across
      two floors, one surface", "No floor named" (`tests/test_web_mapview.py`, on test-owned maps and tilesets in tmp_path or
      `tests/fixtures/data/`, never `data/`)

## 3. The client: the film

- [ ] 3.1 `web/client/src/wet.ts`: the field (the prototype's `field.ts`: occupancy with the quintic fade, the fbm edge,
      seeded by liquid and position), the film's raster at half samples over the wet cells' box and its
      `mosaicOfImage()` characters (water inked from the tile's `fg`, oil amber with the still thin-film bands),
      cached by the wet cells, the window and the colours; no clock
- [ ] 3.2 The wet tiles' `fg` reach the client (with the `wet` field: `{water: {cells, fg}, oil: {cells, fg}}`, or the
      node's `mark_style`; pick one and keep 2.1's test in step)
- [ ] 3.3 `Map.svelte` wiring: the film drawn on the marks' under-image over the stains, composited at 0.32, before the
      glyphs; redrawn only when its cache key changes
- [ ] 3.4 Tests (`web/client/test/wet.test.ts`): "The floor shows through", "One puddle, not squares", "Still", "Oil
      looks different"

## 4. The client: stains on a wet surface

- [ ] 4.1 `ground.ts`: `setWet()` beside `setLiquid()`; a shape reaching the film is cut along the film's soft mask
      (not its cells) and its part on the film treated (the prototype's `stains.ts`: bloom on water, bead on oil, the
      inks per tileset in design.md), stepped every YOUNG_FRAME_MS while young, then settled into the cluster cache
      and the baked floor; drawn at `k = 1` at once for a mark there at the first draw; noise seeded by the mark's seed
- [ ] 4.2 Wet cells never get the deep liquids' treatments (clouds, steam, sizzles) and the pool-to-water sources
      (gore-effects) stay on `liquid` water only
- [ ] 4.3 Tests (`web/client/test/ground.test.ts`): "Blood blooms in the meltwater", "Blood beads on the oil", "The
      same after a reload", "Cut along the edge"
- [ ] 4.4 Build the bundle (`npm run build` in `web/client`) and commit it

## 5. Docs and the gate

- [ ] 5.1 `docs/dev/web.md`: the wet surfaces (the field, the floor under a wet cell, the film's place in the passes,
      the treatments settling in the caches)
- [ ] 5.2 The manual: `docs/manual/maps.md` (the tile's `wet` field, `oil_spill`, the legend entry's `under`), `docs/manual/map.md` (puddles and
      oil in the browser, stains blooming and beading), `docs/manual/editor.md` (the tile form's `wet`, the legend form's `under`); rerun
      `docs/manual/generate.py` if its references change; no screenshot shows the web map, so none to rerun
- [ ] 5.3 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green within the
      budget; the client's `npx vitest run`
