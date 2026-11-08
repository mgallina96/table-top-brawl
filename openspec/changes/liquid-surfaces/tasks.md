## 1. Liquid tiles (data and schema)

- [ ] 1.1 `schema.Tile.liquid: Literal["water", "lava"] | None` (display only; its docstring says so); the editor's tile
  fields (`TILE_KEYS` and their help in `src/fights/present/editor/maps.py`) gain `liquid`
- [ ] 1.2 The `dark` and `light` tilesets: `"liquid": "water"` on `water`, and a new `lava` tile (design's table);
  check the ascii tileset's lint warning for the missing `lava` stays a warning (as for its other missing tiles)
- [ ] 1.3 Dragon's Lair's lava fissure and Foundry Floor's slag channel name `"tile": "lava"`; burning oil keeps `fire`
- [ ] 1.4 A fixture tileset or tile in `tests/fixtures/data/` with a liquid water and a lava tile, for the tests below
- [ ] 1.5 Tests: "A liquid tile", "An unknown liquid" (schema), "The shipped liquids" (`tests/test_shipped_data.py`)

## 2. The terminal and the wire (Python)

- [ ] 2.1 `draw.py`: LIQUID_META (its kind) on a bare liquid cell (no content, no stair, not seen from above, its tile
  with `liquid`) under `floor_flag`; `ground_stains()` (or its caller) leaves out a cell whose tile is liquid
- [ ] 2.2 `spans.py`: WATER (512) and LAVA (1024) from the meta, beside FLOOR..TOP
- [ ] 2.3 `layers.ground_layers()`: `liquid` (`{"water": [...], "lava": [...]}`, the window and one cell round, the tile
  map_text() picks, whatever is on the cell); the kit `Map` node carries it; an old client gets none
- [ ] 2.4 Tests: "Blood in the pond", "Water that isn't liquid" (map-effects); "Water on the wire", "Lava on the wire",
  "Burning oil isn't liquid", "No liquids for an old client" (web-mapview, through the host or `ground_layers()` and
  `spans.cells()`)

## 3. The liquids' loop (client)

- [ ] 3.1 `web/client/src/liquid.ts`: the tiling noise (a value noise whose lattice wraps at LOOP_CELLS = 8 cells, its
  scales chosen so the periods are whole numbers, octaves at x2 and x4), the cross-faded time loop, the water and lava
  fields of the prototype's "A" looks (`prototype/main.ts`'s `waterAt()` and `lavaAt()`, with WP's defaults and
  ripple colour 0.2; one possible bubble a cell at 0.35), rastered at half the samples into marks with a tone (four
  steps) instead of an ink; LIQUID_FRAMES 24, LIQUID_LOOP_MS 3000
- [ ] 3.2 The shore: foam strips per side and corner (8), looping along their edge
- [ ] 3.3 `liquid.worker.ts` (imported `?worker&inline`): makes a kind's loop and strips, posts them back; a synchronous
  build where no Worker exists; cached per kind for the tab
- [ ] 3.4 The paint: inks from each cell's own background and foreground (design's rules, quantized to 24 levels a
  channel); per frame one Path2D per (ink, alpha) over the flagged cells, built lazily, kept until the flagged cells,
  their colours or the cell size change; the strips on sides and corners bordering no water
- [ ] 3.5 `grid.ts`: a WATER or LAVA cell's loop in the FLOOR glyph's pass (its glyph not drawn once the loop is there)
- [ ] 3.6 `kit/Map.svelte`: the liquid clock (a step when the frame index changes, paintBoxes() of the flagged cells,
  paused while hidden, stopped with no flagged cell), apart from the young marks' clock; no `matchMedia`
- [ ] 3.7 Tests (`web/client/test/liquid.test.ts`): "It ripples", "A seamless loop", "Tiles without a seam", "Its own
  colours", "A lit pond", "Foam on the bank", "Paused while hidden", "Before the loop arrives"; "A body in the water"
  on the Python side (no flag on the body's cell)

## 4. Marks meeting liquids (client)

- [ ] 4.1 `ground.ts`: Ground.compose() takes the node's `liquid`; the under-image cut on raised and liquid cells, the
  over-image on liquid cells
- [ ] 4.2 The treatments (`prototype/marks.ts`): per arriving mark and liquid kind its shape's box touches, a cloud,
  steam or a sizzle (the spec's table), its source read back once at the landing age at a quarter of the samples (at
  most four reads a step), then worked in arrays every young step and drawn with the run's under-image at DOTS 1.8
- [ ] 4.3 Tests (`web/client/test/ground.test.ts`): "Not on the river", "No sparks on the lava", "Shown later, still
  clean", "Blood in the river", "A spray from the bank", "Fire over the water", "Blood on the lava", "A bottle on the
  lava", "Not fresh, not dissolved"

## 5. Docs, bundle and checks

- [ ] 5.1 Rebuild the committed client bundle
- [ ] 5.2 `docs/manual/maps.md` (Tiles and tilesets: `liquid`, the `lava` tile), `docs/manual/map.md` (Marks on the
  ground: none on liquids, the browser's clouds and steam; Tiles: the moving water and lava in the browser),
  `docs/manual/editor.md` (Tilesets: the `liquid` field); rerun `uv run python docs/manual/generate.py` and
  `uv run python docs/manual/screenshots.py --only tileset-editor`
- [ ] 5.3 `docs/dev/web.md`: a "Liquids" entry (why the flags and the `liquid` field differ, the tiling loop and its
  worker, tones instead of inks, paths per frame, the separate clock) and the marks' cut and treatments (read once,
  arrays after, reads spread); the pitfall that the prototype's per-map raster froze the tab
- [ ] 5.4 `uv run ruff format . && uv run ruff check --fix .`, the client's lint and tests, then
  `uv run python tests/select.py --run` within the budget
