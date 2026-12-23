Read `design.md` first, then `web/client/src/map3d/scene.ts` whole, `solids.ts`, `moves.ts`, `Map3D.svelte`, and in
`Map.svelte` `sceneData`, `paintFrame()`, `framesOn()` and `startEffects()`; `docs/dev/web.md` "The 3D view" for the
pitfalls. Browser tests open the fight as `test_web_map_3d.three_d()` does, on the fixture `two_level_loft.json`.

## 1. The split (no change to the picture)

- [ ] 1.1 `map3d/level.ts`: `Level3D`, a `THREE.Group` with what is drawn from one level's fields, moved out of
      `Scene3D` as it is: the floor (grid, canvas, texture, owed boxes, `stepFloor()`), `Ground`, `LiquidLayer`,
      `LightLayer`, `FogLayer`, the solids, the stains, `Vfx` with its meshes, the embers, the shots, the cracks
- [ ] 1.2 `Scene3D` keeps the renderer, the camera, the cards, the labels, the picking, the outline, the transition and
      its sheet, and drives one `Level3D`; the hooks keep their names and values
- [ ] 1.3 The vitest suite, `tests/test_map_3d.py` and `tests/test_web_map_3d.py` pass with no test edited; commit

## 2. The wire (host)

- [ ] 2.1 `present/map/layers.py` `solid_field()`: `open` and `up` in the level's cells (part of the cached value)
- [ ] 2.2 `shot_effects()`: `to_level` when the shot ends on another level than its own, `to` then in that level's cells
- [ ] 2.3 Tests (`tests/test_map_3d.py`): "The holes on the wire"; the wire half of "A bottle thrown down"; a map with
      one level has both lists empty

## 3. The stacking (client, pure)

- [ ] 3.1 `map3d/levels.ts`: `STOREY`, `heightOf(level, shown)`, which levels are drawn, `floorQuads()` (rows of cells
      without the open ones), `slabEdges()`, `stairQuads()`, `overhead()` (open air or floor over a cell up to the
      level shown), the turn's clock (220 ms, 50 ms a frame at most)
- [ ] 3.2 `solids.ts`: `buildSolids()` takes the cells with a drawn floor above: raised to `STOREY`, never cut
- [ ] 3.3 `moves.ts`: a card's place has a level; `motionOf()` reads every level's frames; the fall's ease, the stair's
      even climb, no hop across levels
- [ ] 3.4 Tests (`web/client/test/levels.test.ts`, `moves.test.ts`): "A hole in the floor", "Walls up to the floor", "A
      counter under the mezzanine", "Off the mezzanine", "Up the stairs", "A stair with its top cut away", "A stair to a
      level drawn"

## 4. The levels in the scene

- [ ] 4.1 `Map.svelte`: a `SceneData` for each level that is in, and the one shown; a level's data is made again only
      when its node changed; `Map3D` and `Scene3D.set()` take them all; patches, frames and effects go to their own
      level (`paintFrame()`, `startEffects()`), not only the one shown
- [ ] 4.2 `Scene3D`: a `Level3D` for each level at or below the one shown, at its height; the first drawings one a display
      frame, the level shown first; the levels below at 0.8 of their light; hooks `levels`, `floorDraws`
- [ ] 4.3 The cards from every level's `living` and `lying`, lit by their own level's light
- [ ] 4.4 One `Gpu` for the marks and one for the light, shared by the levels; the floors at 2 device pixels with three
      or more levels; `MAX_VFX` over all levels
- [ ] 4.5 The ghosts and their lines (`ghosts`), the silhouettes (`silhouettes`)
- [ ] 4.6 Shots between levels
- [ ] 4.7 The turn to another level, ended by a press
- [ ] 4.8 Picking by the nearest hit on any level drawn; `onCell` with the level's own origin; the outline on that level
- [ ] 4.9 The transition: the fold on every level, the fades, the sheet over the holes
- [ ] 4.10 Browser tests (`tests/test_web_map_3d.py`), several scenarios to one page where they follow each other: "The
      bar under the mezzanine", "On the ground", "One level", "Someone upstairs", "A click through a ghost", "Behind the
      edge of the gap", "Under the mezzanine", "Up a level", "A press on the way", "A bottle thrown down" (the flight),
      "A fighter below", "The floor of the mezzanine", "The handoff over a gap", "Only the floor that changed", "Five
      levels" (a map made in `tmp_path`)
- [ ] 4.11 Rebuild the committed bundle

## 5. By eye

- [ ] 5.1 Screenshots of the Mezzanine Bar, the Rooftops, Club Nocturne and the Tower, on each level; tune `STOREY`, the
      opacities and the 0.8; put the final numbers in the spec

## 6. Docs

- [ ] 6.1 `docs/manual/map.md`: "Levels" and "The 3D view and the tactical view" (the stack, the ghosts, the
      silhouettes, clicking through a gap); a `map-3d-levels` recipe in `docs/manual/screenshots.py` on the Mezzanine Bar,
      run with `--only map-3d-levels`
- [ ] 6.2 `docs/dev/web.md`: the level shown is `y = 0`, why the floor's texture keeps the dimmed cells, the shared
      `Gpu`, the cards outside the levels, the new hooks
- [ ] 6.3 `uv run python tests/select.py --run`, ruff, the vitest suite
