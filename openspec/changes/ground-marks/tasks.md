## 1. Marks in the state

- [ ] 1.1 Add `marks: tuple[dict, ...] = ()` to `FightState` in `src/fights/engine/state.py`: include it in `_fields()` and copy it through `thaw()`/`freeze()`. The AI's view (`ai_view()`) and the playouts carry `()`.
- [ ] 1.2 Write `state_record()` / `state_from_record()` in `src/fights/engine/session.py`. Write `"marks"` only when there are some, with cells via `R.from_cell()` (and `R.to_cell()` on read). A missing key reads as `()`. `STATE_VERSION` stays 7.
- [ ] 1.3 New module `src/fights/engine/marks.py` (Textual-free):
  - `stain(before, after, outcome, command) -> tuple[dict, ...]` with the kinds and sources of the design's table;
  - the blocking and off-map rule;
  - same-kind replacement on a cell;
  - `MARKS_MAX = 400`;
  - `HEAVY_SHARE`;
  - seeds as `zlib.crc32("{no}:{x}:{y}:{kind}")`;
  - `fiery(state, actor, action)`.
- [ ] 1.4 Call it from one helper in `session.py`, used by `Session._play()`, `Session.upkeep()`, and the `act` and `upkeep` operations of `OPS`, so replay, undo and forks rebuild the marks.
- [ ] 1.5 Tests, in `tests/test_marks.py` and `tests/test_fight_state.py`, one per scenario of "Marks on the ground are kept in the fight state":
  - A bleeding walk
  - Standing and bleeding
  - Not on the bar
  - The cap
- [ ] 1.6 Tests, one per scenario of "What leaves a mark" (use the fixture library's `lob_firebomb`, `throw_firebomb` and molotov, and `ScriptedDice`):
  - A firebomb lobbed into a crowd
  - A thrown firebomb that misses
  - A crit
  - A death
  - Walking while on fire
  - Nothing happened
- [ ] 1.7 Tests, one per scenario of "Marks replay with the fight":
  - Replayed marks
  - Undoing a death
  - An older fight
- [ ] 1.8 Test for the fight-state scenario "Marks are kept" (`tests/test_fight_state.py`).

## 2. Fog in the data

- [ ] 2.1 Add `fog` to `Map` and to `Scenario` in `src/fights/engine/schema.py`: density in (0, 1], optional `#rrggbb` colour, and `false` allowed on a scenario. The grid keeps the map's `fog`.
- [ ] 2.2 Add a `fog_of(grid, scenario)` helper (the scenario wins, `false` clears it) where the fight screen builds its board.
- [ ] 2.3 Tests for the schema and helper scenarios of "Fog on maps and scenarios":
  - A foggy map
  - A clear night on a foggy map
  - Bad density
  - Fog doesn't hide anyone

## 3. Drawing

- [ ] 3.1 `src/fights/present/map/draw.py`:
  - `map_text(..., marks=(), fog=None, fog_phase=0.0)`. `_Cells` takes the newest mark per cell.
  - `draw_cell(..., ground_mark=...)` mixes the mark's colour after the light and unlit dimming, before the overlay.
  - The mark's glyph is the lowest entry of `_ground_content()`.
  - The fog pass goes last in `_cell_look()`, before the callouts, with the selection above it.
  - The defaults draw nothing, so the frozen drawings don't change.
- [ ] 3.2 Tileset `marks` key (`opacity`, `blood`, `scorch`, `glyphs`), read in `src/fights/engine/tilesets.py` with the defaults of the design. Add the checks to `balance.lint_tileset()`.
- [ ] 3.3 Pass the state's marks and the board's fog to `map_text()` from the fight board (`src/fights/present/fight/board.py`): the pane, the expanded map and the placement screen. The editor's painter passes none.
- [ ] 3.4 `src/fights/present/map/state.py`: a fog clock (`FOG_STEP = 0.4`, `FOG_TICK_S = 1`) through the host's timer hook. It runs only while a map with fog is shown, and it redraws on each step.
- [ ] 3.5 Tests, one per scenario of "Marks drawn on the map":
  - Blood on the floor
  - The newest on top
  - A fighter on a stain
  - A bleeding fighter keeps their marker
  - Opacity off
- [ ] 3.6 Tests, one per scenario of "Tilesets style the marks":
  - A lighter stain
  - A bad opacity
- [ ] 3.7 Tests, one per scenario of "Fog drawn over the map":
  - Veiled floor
  - The cursor stays clear
  - A readable fighter
- [ ] 3.8 Tests, one per scenario of "Fog drifts" (`tests/test_map_state.py`, with `ManualTimers`):
  - One step
  - No fog, no timer

## 4. Editor

- [ ] 4.1 The map form's fog fields (density 0 to 1 by 0.05, colour) in `src/fights/present/editor/`. A density of 0 removes the key. The fields have help text, which the manual's field reference needs.
- [ ] 4.2 The scenario form's fog choice ("as the map", "fog", "no fog") and fields.
- [ ] 4.3 Tests, one per scenario of "Fog in the map and scenario forms":
  - A foggy alley
  - A clear night

## 5. Docs and wrap-up

- [ ] 5.1 Manual pages:
  - `docs/manual/map.md`: what marks and fog look like.
  - `docs/manual/maps.md`: the `fog` field, and the tileset `marks` key.
  - `docs/manual/scenarios.md`: the scenario `fog`.
  Then rerun `uv run python docs/manual/generate.py`.
- [ ] 5.2 Add a `ground-marks` recipe to `docs/manual/screenshots.py` (a short fight with a bleed, a crit and a firebomb, on a map with fog), show it in `docs/manual/map.md`, and run `uv run python docs/manual/screenshots.py --only ground-marks`. Existing shots don't change; rerun only any that a diff shows changed.
- [ ] 5.3 `docs/dev/engine.md`: why marks are written by the session and not by `resolve()`, and that both the play path and `OPS` call the helper. `docs/dev/ui.md`: the two new layers in the layer order, and the fog clock as a test hook.
- [ ] 5.4 Add the new test files to `RULES` in `tests/select.py`. Then run `uv run ruff format . && uv run ruff check --fix .` and `uv run python tests/select.py --run` (within the five-minute budget).
