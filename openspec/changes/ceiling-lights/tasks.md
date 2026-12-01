## 1. The map file

- [x] 1.1 `schema.py`: a `CeilingLight` model (`kind` `fire`|`lamp`, `light` LightRadius, `color` LightColour,
      `blink` bool, a lamp's only), `MapCeiling` (`rows`, `legend`, glyphs as `MapAreas`'), `Map.ceiling` and
      `Level.ceiling` (rows); the rows' size (`_layer_rows()`), unknown glyphs, a level's ceiling without the map's
      legend
- [x] 1.2 Tests, "The ceiling layer in a map file": "A lamp on the ceiling", "A blinking fire", "A glyph the ceiling
      doesn't know", "The wrong size", "A light upstairs" (the schema's tests)

## 2. The rules

- [x] 2.1 `resolve.load_map()`: each ceiling light into `grid["light_cells"]` (the larger N where a cell already has
      one), and `grid["ceiling_lights"]` `[(cell, N, colour, kind)]` (`fire`, `steady`, `blink`); levels' ceilings on
      their level's band; nothing else of the grid changed
- [x] 2.2 Tests: "Walk under the lamp", "No shadow from a lamp", "Lit by the ceiling", "Blinking still lights", "On
      its own level" (test-owned maps in tmp_path)

## 3. The picture

- [x] 3.1 `draw.light_map()`: the ceiling lights as light cells of their N and colour; no glyph
- [x] 3.2 `layers.light_field()`: the ceiling lights of the level shown in `lights` with their kind; its cache key
      unchanged in meaning (the grid's id covers them)
- [x] 3.3 `web/client/src/light.ts`: `LightKind` gains `blink`; `flicker("blink", seed, t)` as the spec says (seeded
      slots of 0.5 s, about one in six failing, dark spells of 0.1 to 1.2 s with one to three stutter flashes, a ±0.02
      hum when on); `flickers()` true for it
- [x] 3.4 Tests: "In the browser's lights", "Nothing marks the fixture" (`tests/test_web_mapview.py`, and the
      terminal's `light_map()`); "Dark now and then", "Each lamp its own" (`web/client/test/light.test.ts`)
- [x] 3.5 Build the bundle (`npm run build` in `web/client`) and commit it

## 4. The editor

- [x] 4.1 `present/editor/layers.py` and the map form: the `ceiling` layer in `LAYERS`, painted from the ceiling
      legend on the level shown (`.` erases); the ceiling glyphs drawn over the map in their colours only while the
      layer is shown
- [x] 4.2 The ceiling legend panel (as the areas' legend panel): list, new (first free glyph `a`-`z`), edit kind,
      radius, colour, blink (disabled for a fire), delete
- [x] 4.3 Saving drops an empty `ceiling` (and the levels'); a map that never had one saves as before
- [x] 4.4 Tests, "The ceiling layer in the map editor": "Hang a lamp", "Shown only on its layer", "Nothing left"
      (the editor presenter's harness, `tests/present.py`)

## 5. The grocery store

- [x] 5.1 `data/settings/modern-city/maps/8bee649b-61ad-46f4-98e3-576a92efa81d.json`: the eight `L` cells to `.`,
      the `L` legend entry removed, a `ceiling` with `{"L": {"kind": "lamp", "light": 6, "color": "#f4f8ff"}}` over
      those cells; the `l` end-cap lights kept; the map's scenarios (grep its id) lint clean
- [x] 5.2 Test: "The aisle is open" (`tests/test_shipped_data.py`)

## 6. Docs and the gate

- [x] 6.1 `docs/dev/`: where lights come from (legend, tile, ceiling) in the light section of `docs/dev/web.md` and
      the engine doc that covers `light_cells` (`docs/dev/engine.md` or the map doc)
- [x] 6.2 The manual: `docs/manual/maps.md` (the ceiling layer, its fields, an example), `docs/manual/editor.md`
      (painting the ceiling layer, its legend panel); rerun `docs/manual/generate.py` if its references change; rerun
      the map editor's screenshot recipes only if one shows the painter's layer choice
- [x] 6.3 `uv run ruff format . && uv run ruff check --fix .` from the repo root; `uv run python tests/select.py
      --run` green within the budget; the client's `npx vitest run`
