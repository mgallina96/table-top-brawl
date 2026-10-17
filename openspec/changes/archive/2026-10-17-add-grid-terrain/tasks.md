## 0. Before starting

- [x] 0.1 `deeper-ai-search` is merged and archived; rebase on main; read its design's Results (rollout depth chosen)

## 1. Schema and lint

- [x] 1.1 `schema.LegendEntry`: `cost` (strict int >= 1), `opaque` (bool), `effects` (`CellEffect`: `when`, `check
  {stat, dc}`, `conditions`, `damage`, `text` without digits, at least one of conditions or damage)
- [x] 1.2 `balance.lint_map()` warnings: a crossable cell that can't be crossed, `stay` on a blocking cell, `enter`
  on a cell nobody can enter; `map_regions()` counts crossable cells as walkable links

## 2. Engine

- [x] 2.1 `cost(grid, cell)`, `crossable(grid, cell)`, `opaque(grid, cell)`
- [x] 2.2 `reachable()` as a cheapest-first search with costs; crossable cells passable, never an end cell; the corner
  rule treats crossable as blocking; zone of control "one cell"; `move_cells()` and `default_destination()` on top
- [x] 2.3 `path_steps()` weighted (still cached per map and goal)
- [x] 2.4 `sees(a, b, grid)` (two Bresenham lines, either clear; diagonal pinch; cached per map); `why_not_free()`
  refuses opponent actions at distance >= 2 (not `move`, not `closing()`) with "can't see <name>"
- [x] 2.5 Cell effects at the end of `resolve()` (enter, shoved, stay; once per effect per fighter per turn; the dead
  skipped; check d10 then damage dice; before `end_turn()`); `upkeep()` applies `stay`; `ev["terrain"]` and flags;
  the cells entered are recorded by `move_to()`, `push()`, drags and landings during the turn
- [x] 2.6 `conftest.ScriptedRNG` docstring and CLAUDE.md: where terrain dice are drawn

## 3. Narration

- [x] 3.1 `place_of()` considers only seen instances (cell, neighbour or `sees()`); `open` when none
- [x] 3.2 Terrain sentences (text, or conditions plus "is hurt by"); the `climb` row in `describe_move()`
- [x] 3.3 The simulation's no-digits check covers terrain sentences and runs on `maps/bar.json`

## 4. Screens

- [x] 4.1 `mapview.legend_text()`: "(slow N)", "(climb N)"
- [x] 4.2 Details after "Moves to X,Y": the effects the path enters or ends on (`R.reachable()` with a path, or the
  cells of the cheapest path to the destination)
- [x] 4.3 Editor `LegendRow`: cost Input, three-state opaque; effects in the summary; untouched fields kept

## 5. AI

- [x] 5.1 `exposure()`: a ranged threat counts only with `sees()`
- [x] 5.2 The expected cost of a destination's `enter`/`stay` effects lowers its score: in `place_score()` if
  `deeper-ai-search` shipped rollouts with depth >= 1, else in `value()`; record which in design.md
- [x] 5.3 `tests/bench_grid.py`: a terrain scene (the bar map, 6 and 12 fighters); `--check` no worse than main
- [x] 5.4 A mirror-fight check that terrain awareness isn't weaker than ignoring it (`bench_quality --what versus`,
  the hazard term on/off, on the bar map)

## 6. Data

- [x] 6.1 `maps/bar.json` (24×16: walls, the bar crossable, tables, chairs, broken glass, a crowd, a window, a
  fireplace, two doors); lints clean; connected

## 7. Tests

- [x] 7.1 New `tests/test_terrain.py`:
  - **cost:** reachable with costs, a crossable table, no end on it, the corner rule, zone of control one cell,
    weighted path distance;
  - **sight:** symmetric on the bar map, through a window, blocked by a crowd, throw/shoot/taunt refused with
    "can't see", dash not checked;
  - **effects:** enter (with and without a check), once per turn, shoved, stay including skipped turns, the dead
    skipped, the dice order with `ScriptedRNG`, legality unaffected
- [x] 7.2 `tests/test_schema.py` / `test_map_lint.py`: the new fields and messages, the lint warnings
- [x] 7.3 `tests/test_narration.py`: places only name seen features, terrain sentences, climbs over
- [x] 7.4 `tests/test_fight.py` / `test_viewport.py`: the legend marks, the details line (using `tests/tui.py`
  helpers)
- [x] 7.5 `tests/test_editor.py`: cost and opaque fields, untouched fields kept
- [x] 7.6 `tests/test_ai_grid.py`: exposure behind a crowd, glass avoided, a move to see the target suggested
- [x] 7.7 `tests/test_frozen_ai.py` unchanged (no terrain on the arena); `uv run pytest -n auto` green

## 8. Docs

- [x] 8.1 CLAUDE.md: **Grid** (cost, crossable, `sees()`, effects and when they apply), the action legality note
  ("can't see"), **The map in words** (seen features, terrain sentences), the map editor and fight screen bits, the
  tests paragraph (`test_terrain.py`, the dice order)
