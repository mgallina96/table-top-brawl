## 1. Map file and grid

- [x] 1.1 `schema.py`: `Map.levels` (`{name, rows}`, same size as `rows`), `LegendEntry.open` / `.up`; `Position` 2 or 3 ints (z ≥ 0), `Zone` 4 or 5.
- [x] 1.2 `grid_of()`: stacked bands with blocking, opaque separator rows; `grid["levels"]`, `grid["level_names"]`, `open_cells`, `links`; `grid["h"]` stays one level's height; `R.to_cell()` / `R.from_cell()`.
- [x] 1.3 Audit every `grid["h"]` user and row loop (placement, `place_pool`, `spots`, `start_cell`, auto-placement, `known_cells`, features): no separator cell is ever offered; a test walks them on a two-level map.
- [x] 1.4 Map lint (`balance.py`): open air on the ground, `up` on the top level, `up` under a non-standable cell (errors); a level no stairs reach (warning).

## 2. Movement, falls, rules

- [x] 2.1 Links in `_bfs`, `_cheapest_first`, `_straightest_way`, `path_steps`, `reachable`, `move_path`, `then_cells`; walking and placement never enter open air.
- [x] 2.2 Falls from push (and slide), drag, landing: `fall()`, `FALL_DIE`, `FALL_DC` 8, `FALL_DC_STEP` 2, soft ground, `ev["fell"]`, narration.
- [x] 2.3 Trap state keys with the level on leveled maps (`spent` `[x, y, z, i]`, `revealed` `[x, y, z]`), unchanged on single-level maps.
- [x] 2.4 AI: the hazard part values a fall (expected damage and prone chance); nothing else beyond what the engine gives.

## 3. Boundaries

- [x] 3.1 `fight.state` / `fight.settings` zones, scenario `at` / `zone` / objects / objectives / waves, CLI parse and print (`3,4,1`), the outcome JSON's cell fields: all through `to_cell` / `from_cell`; the level validated where the map is known.
- [x] 3.2 `objectives.in_rect` and `fight.py`'s zone helpers read the level.
- [x] 3.3 Narration and the map in words name the level.

## 4. Tests, docs, checks

- [x] 4.1 Fixture `tests/fixtures/data/maps/two_level_loft.json` (ground, mezzanine with open air and an edge, a stair) and a scenario on it; tests for every scenario of the spec, plus: the CLI on the two-level map prints levels in every cell field above ground; a save and resume keeps levels; single-level files byte-identical through a load and save.
- [x] 4.2 AI snapshots: expected unchanged (single-level); if they move, explain why in the PR and refreeze.
- [x] 4.3 `docs/dev/grid.md` (stacked bands, conversion, links, falls), `docs/manual/maps.md` (levels, `open`, `up`), `docs/manual/scenarios.md`, `docs/manual/command-line.md`; `uv run python docs/manual/generate.py`.
- [x] 4.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), `uv run python tests/select.py --run`; `tests/bench_grid.py --check` once to see the cost on single-level maps (not a gate).
