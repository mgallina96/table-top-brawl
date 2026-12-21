Read `design.md` first, then `web/client/src/map3d/solids.ts`, `scene.ts` (the shader, `setSolids()`, the floor's
`MapCanvas`), `ground.ts` (`sprayDrops()`, `shapes()`, `goreShape()`) and `gore.ts` (`toEdge()`, `lumpPlan()`).
Tests that open a fight in 3D point the data root at `tmp_path` (`test_web_map_3d.three_d()`).

## 1. The scuff mark (engine)

- [ ] 1.1 `engine/marks.py`: `scuff` in `KINDS` and `DIRECTED`; the stainer adds one for a `Pushed` with `blocked`
      over 0 (on its `to`, else the fighter's cell; `dir` from `frm`, else from the pusher's cell) and for a `Slid` (its
      last cell, its last step), only when the cell ahead blocks (diagonal: either orthogonal step); no `blood`, no
      gore fields; the module docstring names it
- [ ] 1.2 Check `draw.ground_stains()` ignores it (not in `MARK_SHARES`) and `layers.ground_layers()` sends its `dir`
      (`MK.DIRECTED`)
- [ ] 1.3 Tests (`tests/test_marks.py`): "Shoved into the wall", "Stopped by a fighter", "Slid into the bar", "Gore
      off", "Not on the floor" (`map_text()` on a fixture map), "Undone" (a session's undo); "On the wire" in
      `tests/test_map_3d.py` (`ground_layers()`'s entry)

## 2. Placement (client, pure)

- [ ] 2.1 `web/client/src/gore.ts`: `edgeOf(x0, y0, x1, y1, raised)`: the stop point and the side crossed (`toEdge()`
      becomes its first values; the floor's drawing unchanged); `lumpPlan()`'s landings usable on their own
- [ ] 2.2 `web/client/src/map3d/stains.ts`: `placeStains(...)` -> `Map<side, Stain[]>` over the sides
      `buildSolids()` builds: the spray drops stopped at an edge (`sprayDrops()` as `goreShape()` calls it, gore on
      only), heights 0.75 − 0.35 × d ±0.08 within 0.08 and the side's height less 0.05, drips (side ≥ 0.8, drop
      radius ≥ 0.08, 0.15 to 0.5 below, ichor × 0.5, oil × 1.5, none for bone and ash); lumps landing in a raised
      cell (0.3 to 0.7); char from scorch (0.3 + 0.4 × k, ragged ±0.08; k as `areaScorch()`, 0.5 lone); etch (0.25);
      acid film (0.12, alpha 0.45 × (0.5 + 0.5 × left ÷ turns)); scuffs (0.35 to 0.75, diagonal x first); in the
      marks' order; extras seeded by `rng(seed ^ WALL_SALT)`; no three.js, no canvas
- [ ] 2.3 Its painting: the slots (`STAIN_PX` 64 a cell, shelves 2048 wide, a 2 px gutter, `STAIN_SLOTS_MAX` 1024),
      each side's stains in the floor's inks (`goreInks()`, `ageOf()`), a slot repainted only when its signature
      changes, fresh sides every `YOUNG_FRAME_MS` until their drips have run (1.5 s)
- [ ] 2.4 Vitest (`web/client/test/stains.test.ts`): "The same on every load", "A side that isn't built", "Blood
      against the wall", "Higher close up", "Gore off", "Running down a wall", "Green blood", "A skeleton's spray",
      "Old blood", "Lumps against the wall", "A firebomb by the wall", "Gore off still chars", "Etched", "A live
      puddle", "Shoved into the wall", "Shoved into a corner"; "The flat map stays as it was" (`ground.ts`
      `shapes()` for the spray and scorch equal with and without the scuff, nothing for the scuff, gore on and off)

## 3. The scene

- [ ] 3.1 `scene.ts`: the stain canvas and its texture (NoColorSpace, mipmaps, the shader's bias); the sides'
      geometry gets `suv` (`(-1, -1)` unstained), rewritten when the slots change without rebuilding the positions;
      the sides' material only gets the `STAINS` define and the `stains` sampler, mixed in before the light
- [ ] 3.2 Placement and painting rerun from `set()` when `ground`, `spills`, `solids`, `raised`, `round`, `gore` or
      the mark style change; the texture uploaded only when a slot was painted
- [ ] 3.3 The 3D floor's `MapCanvas` gets `coverStains(ground, round)` with gore on (as `Map.svelte`), nothing off
- [ ] 3.4 Hooks on the 3D canvas's dataset: `stains` (`sides,slots`), `stainSides` (`x,z,side:count;...` sorted),
      `stainUploads`
- [ ] 3.5 `cd web/client && npm test && npm run build` (the committed bundle in `src/fights/web/static/`)

## 4. In the browser

- [ ] 4.1 Browser tests (`tests/test_web_map_3d.py`, `web`, skipped when the 3D canvas's `mode` isn't `gl`): "Blood
      on the wall in the browser" (a fixture fight with gore on, a scripted crit at a wall: `stainSides` names the
      side, a pixel on it through the `view` hook redder than before the turn); "A quiet map uploads nothing"
      (`stainUploads` steady over a second, `solids`' draw calls unchanged); "Bloody sandbags" and "Off" (the floor
      canvas's cover stains: a hook or a pixel on the sandbags' top, gore on and off)
- [ ] 4.2 `uv run python tests/select.py --run` within the five-minute budget (the paths are under `web/client/` and
      `src/fights/engine/`: RULES already select them)

## 5. Docs

- [ ] 5.1 The manual: `docs/manual/map.md`'s 3D section (walls take blood from sprays with gore on, char from fire,
      etch from acid, a scrape where a fighter was shoved; covers' tops as the flat map's glyphs; only in 3D); a
      screenshot recipe `map-3d-stains` in `docs/manual/screenshots.py` (the Dive Bar in 3D after a scripted crit at a
      wall and a firebomb by it, shot on the GPU as `map-3d`) and `uv run python docs/manual/screenshots.py --only
      map-3d-stains`; `uv run python docs/manual/generate.py` (no key or field changes expected; rerun to check)
- [ ] 5.2 `docs/dev/web.md`'s "3D view (web-map-3d)": the stains are placed from the floor's own geometry (a wall
      splash is a drop the floor stops), the scuff is the one mark made for walls, the stain atlas read through `suv`
      under a define (no draw call, no z-fighting), the hooks; `docs/dev/engine.md`, where the marks are described: the `scuff`
      kind (made for walls, on the floor cell before them, drawn by neither flat map)
- [ ] 5.3 `uv run ruff format . && uv run ruff check --fix .`
