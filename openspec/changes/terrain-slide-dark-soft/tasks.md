## 1. Schema and engine

- [ ] 1.1 `schema.py`: `LegendEntry.slide: bool = False`, `LegendEntry.soft: Literal[1, 2] | None`, `Map.dark: bool = False`; `cell_kind` and the grid index carry them.
- [ ] 1.2 Slide in `push()` (`SLIDE_MAX = 3`), shared with ai-hazard-shoves' `shove_cells()`; `ev["slid"]`.
- [ ] 1.3 `lit_cells(grid)` cached per map; `_defense_side()` "in the dark" (+2, `DARK_DEFENSE`) on dark maps for the actions cover applies to; record `dark`.
- [ ] 1.4 Soft: damage lowered after the hit moves (`cushioned`), and soft cells' `shoved` effect damage in `apply_effect`.
- [ ] 1.5 Narration: skids, cushioned, in the dark (names only; the simulation test's no-digits check passes).
- [ ] 1.6 Tests (fixture maps under `tests/fixtures/data/maps/`, e.g. `slide_floor.json`, `dark_room.json`, `soft_mat.json`): every grid-movement scenario of the delta spec.

## 2. AI

- [ ] 2.1 Slides through `shove_cells()`; darkness in `_engage()` and exposure like cover; soft landing in `_harm_damage`.
- [ ] 2.2 Tests: the fight-ai scenarios of the delta spec.
- [ ] 2.3 Refreeze `tests/test_frozen_ai.py --snapshot-update` (that file only, not under -n) in the behaviour commit; rerun `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30` and record the levels.

## 3. Lint, drawing, editor

- [ ] 3.1 `balance.py` map lint warnings: slide on blocking, soft where nothing lands, dark with no light.
- [ ] 3.2 `mapview.py`: `light_map()` from `lit_cells()`, unlit cells dimmed on a dark map, push preview with the slide, `terrain_mark` mentions slide / soft / dark.
- [ ] 3.3 `ui/editor/maps.py`: "dark" on the map form; "slide" and "soft" in the legend entry panel; defaults not written; tests (`tui_editor`) for the editor scenarios.

## 4. Data, docs, checks

- [ ] 4.1 Data: Rec Center Court floor slides; Iron Gym mat soft 2, ropes soft 1; Club Nocturne and Old Attic dark, lights checked for symmetry and coverage; lint clean; a short AI-vs-AI smoke run per map (both sides win across seeds).
- [ ] 4.2 Manual: `docs/manual/maps.md` (the three fields), `docs/manual/editor.md`; `uv run python docs/manual/generate.py`; a screenshot of a dark map if the manual shows one (`docs/manual/screenshots.py --only NAME`).
- [ ] 4.3 `docs/dev/grid.md` (slide, darkness, soft), `docs/dev/ai.md`, `docs/dev/map-drawing.md` (lit cells, dimming).
- [ ] 4.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), `uv run python tests/select.py --run`.
