Read `design.md` first, then the prototype on the branch `worktree-map-3d-proto` (`web/client/proto3d/main.ts`,
`looks.ts`; `git show worktree-map-3d-proto:web/client/proto3d/main.ts`): its approach is kept, its code is not.
Tests that touch `settings.json` point the data root at `tmp_path`, never at `tests/fixtures/data/`.

## 1. The tile fields and the flag

- [x] 1.1 `engine/schema.py` `Tile`: optional `height` (0 to 3), `inset` (0 to 0.45), `face` (`brick`, `stone`,
      `plank`, `rib`, `cone`, `felt`, `plain`); `inset` or `face` without `height` rejected; the docstring's "display
      only" list
- [x] 1.2 `present/editor/maps.py`: the three in `TILE_KEYS` and `TILE_HELP`, `face` a choice list (`SELECTS` in
      `tileform.py`); `uv run python schemas/generate.py`
- [x] 1.3 `engine/settings.py`: `map_3d()` (by `_flag()`) and `set_flag(key, value, data=None)` (the file's other keys
      kept, the file made when missing); `schemas/settings.json`: `map_3d`
- [x] 1.4 Tests: "A standing tile", "Too tall", "An unknown face", "A face with no height" (`tests/test_schema.py` or
      the tileset tests); "A taller counter" (the editor on the harness); "Left out", "Written, the rest kept"

## 2. The node's new fields

- [x] 2.1 `present/map/draw.py`: `map_text(..., bare=True)`: no fighters, bodies or figures, each standing cell drawn
      as its entry's `under` tile, else the tileset's `floor`; the rest as `map_text()` draws it
- [x] 2.2 `present/map/layers.py`: `solid_field(grid, tileset, window, shift)` (`shapes` and `cells`: the tile's
      `height`, `inset`, `face`, else the rules' wall or low block), cached as `light_field()` is; `floor` from 2.1 cut
      into cells
- [x] 2.3 `present/kit.py` `Map`: `view3d`, `floor`, `solids`; `web/tree.py` `map_fields()` sends them, and the
      `cells` op's diff covers `floor` (whole with a view, then the cells that changed)
- [x] 2.4 The fight screen: `3` "3D view" in the Map group of `present/fight/keys.py`; the board flips `view3d`,
      writes `map_3d` with `set_flag()`; `FightSetup` opens with `settings.map_3d()`; only the fight screen's map sets
      `view3d`
- [x] 2.5 Tests: "Switching on and off", "Remembered" (harness); "The floor under a fighter", "The floor under a wall"
      (a fixture map with walls), "A cursor move patches the floor" (`tests/test_kit_maps.py` or the host's patch
      tests); "A wall by the rules", "A flat tile that blocks" (`solid_field()` on a fixture tileset)

## 3. The client's scene

- [x] 3.1 `cd web/client && npm i three` (and `@types/three` if the build wants it); the bundle stays one script
- [x] 3.2 `src/map3d/solids.ts`: `solids` into the tops' and sides' quads (positions, uvs, light places, shades):
      joins by height, insets on free edges only, the cut (at least 0.8 tall, the north cell not as tall: 0.28);
      no three.js import
- [x] 3.3 `src/map3d/faces.ts` (the seven 64 px patterns on one canvas), `src/map3d/cards.ts` (a fighter's canvas
      from `mosaicOf()` / `drawMarks()` with the rim, the person shape, the name tag; the lean), `src/map3d/pick.ts`
      (a cell to its text place: `offset` plus the column times `cw`, the row)
- [x] 3.4 `src/map3d/scene.ts`: the camera (26 degrees, tilted 38, fitted to the window), the floor texture
      (`MapCanvas` on `floor` at 3 device pixels a character, with the `Ground`, liquid, wet, spill and path images as
      `Map.svelte` composes them), the standing cells (two draw calls), the shader (multiply, then screen, read on the
      floor; at least 0.75 for a cell giving light or burning, 0.5 for a card; `NoColorSpace`), `LightLayer` on its
      own canvases at 16 px a cell, the halos, the fog planes, the cards (`living`, `lying`, `figures`), textures sent
      again only when their canvas changed
- [x] 3.5 `src/map3d/Map3D.svelte`, mounted by `kit/Map.svelte` over its canvases when `view3d`, the detail view
      (`cw` 2), no motion playing and the renderer can draw (the `Gpu.can()` rules); else the flat map and the label
      "3D needs WebGL2"; hidden while a motion plays, shown again at `played`; disposed with the map
- [x] 3.6 The mouse in 3D: a ray to the cards (ink only), the standing cells, then the floor; the messages as the flat
      map sends them, at the cell's text place; `leave` off the cells
- [x] 3.7 `npm run build` (the committed bundle in `src/fights/web/static/`); `npm test`
- [x] 3.8 Client tests (vitest, `web/client/test/`): "A row of tables", "A lamp in a wall", "The arena's south wall"
      (`solids.ts`); "A click on a cell" (`pick.ts`, and the host's cell from that place in a Python test); "Two
      fighters and a dragon", "A body" (the cards built for a node: their sizes, tags, lying)

## 4. In the browser

- [x] 4.1 Browser tests (`web`, skipped when the renderer can't draw, as `test_web_mapview.py` skips the GPU mosaic):
      "The overview stays flat", "The window after a pan", "A lamp's light on a wall" (pixels of the scene at known
      places: expose a test hook on the 3D canvas's dataset, as the light layer's), "A foggy alley", "A click on a
      fighter's card", "A turn played in 3D"
- [x] 4.2 "No GPU" (`?gpu=0`: runs everywhere)
- [x] 4.3 `uv run python tests/select.py --run` within the five-minute budget (add `RULES` for `web/client/src/map3d/`
      and the new fields if the selection misses them)

## 5. Content and docs

- [x] 5.1 The shipped tilesets (`data/settings/base/tiles/`): `height`, `inset`, `face` on the standing tiles, from
      the prototype's `looks.ts` table (walls 1.15, counters 0.5, tables 0.38, pool tables 0.42, speakers 1.0, ...);
      content, so no test pins it
- [x] 5.2 The manual: `docs/manual/map.md` (the 3D view: the key, what shows, motions on the flat map for now, WebGL2),
      `docs/manual/maps.md` and `docs/manual/editor.md` (the tile fields); `uv run python docs/manual/generate.py`
      (the keys and the field references); a screenshot recipe `map-3d` in `docs/manual/screenshots.py` (the Dive Bar
      in 3D; it needs a Chromium that draws WebGL2: launch with the GPU flags the prototype's `shoot.py` used, and say
      so when it can't), and `uv run python docs/manual/screenshots.py --only map-3d`
- [x] 5.3 `docs/dev/web.md`: a "3D view (web-map-3d)" section: the window is the host's, the floor is a second set of
      cells, the textures are the flat layers' canvases, the light at 16 px a cell, colours as display values, the
      pitfalls found
- [x] 5.4 `uv run ruff format . && uv run ruff check --fix .`
