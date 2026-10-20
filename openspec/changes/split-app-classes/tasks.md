## 1. Before

- [x] 1.1 Record in the design: `uv run pyscn analyze --json --no-open --output .pyscn/reports/before.json src` (grade,
  coupling score, every class above 7 with its CBO), and `uv run pytest -n 4` passing (count).

## 2. Editor

- [x] 2.1 `ui/editor_tree.py`: the tree and its owner nodes (`add_owner_node`, `fill_owner`, `cursor_to`, the
  highlight handlers). Selection itself stays on the app.
- [x] 2.2 `ui/editor_maps.py`: the map area (compose from `_compose_map_form`, the painter, palette, legend rows and
  `_legend_*`, size and resize, summary and status, new / copy / delete map, map JSON).
- [x] 2.3 `ui/editor_scenarios.py`: the scenario area (form, placer, entries, objectives, waves, zones, undo and
  redo, summary and status, new / copy).
- [x] 2.4 `ui/editor_tiles.py`: the tileset area joins `TilesetForm` (tile list, fields, rules, new / copy / rename /
  delete tile and tileset).
- [x] 2.5 `ui/editor_objects.py`: the object area.
- [x] 2.6 `ui/editor_records.py`: the action, fighter and creature forms (`FieldRow`, char fields, matchup, rating and
  stats workers, new / copy / delete fighter and creature).
- [x] 2.7 `EditorApp` keeps selection, the JSON view, dirty and save, the New / Copy / Delete dispatch and quit.
  `app.maps`, `app.scenarios`, `app.tilesets`, `app.objects`, `app.records` and `app.tree` exposed. Each step is
  one commit with `uv run pytest -n 4 tests/test_editor*.py` green and only call sites changed.

## 3. Fight screen

- [x] 3.1 `ui/fight_map.py`: the map pane (refresh, overlays, marks, rulers, `describe_cell`, `map_pick`, `map_clear`).
- [x] 3.2 `ui/fight_log.py`: the log and the strip.
- [x] 3.3 `ui/fight_roster.py`: the roster panel (its rows and conditions; join, leave and spawn stay with the turn
  flow if they need it).
- [x] 3.4 `ui/fight_actions.py`: actions, targets, compel and pool selectors, the detail panel.
- [x] 3.5 `ui/fight_auto.py`: the auto-play controller.
- [x] 3.6 The layout arithmetic as a helper. `FightApp` keeps start and placement, the turn flow, the scenario tick
  and waves, and the settings. Each step is one commit with the fight TUI tests green and only call sites changed.

## 4. The bound

- [x] 4.1 `tests/test_layout.py::test_class_coupling_bound`: pyscn CBO of `src/`. No class above 20; `EditorApp` and
  `FightApp` at 15 or less. Skipped without pyscn.
- [x] 4.2 Split a sub-widget out of any area class that lands above 20.

## 5. Checks

- [x] 5.1 `uv run ruff format --check .` and `uv run ruff check .` clean. pyscn: still no function above 19, no new
  easy clone group.
- [x] 5.2 `tests/stress.sh`: the worker count from `STRESS_WORKERS` (default 16), noted in `docs/dev/testing.md`.
  `uv run pytest -n 4` green, run alone, then `STRESS_WORKERS=4 tests/stress.sh 3` clean.
- [x] 5.3 `uv run python docs/manual/screenshots.py` on an idle machine, then `git diff --exit-code docs/manual/images/`:
  no change. Update `screenshots.py`'s `Do` steps for the new call sites first.
- [x] 5.4 `git diff --exit-code origin/main -- data/ tests/frozen_ai.json`: untouched.
- [x] 5.5 Rerun pyscn on `src/` and record the after figures in the design (grade, coupling score, every class above
  7).

## 6. Docs

- [x] 6.1 `docs/dev/editor.md` and `docs/dev/fight-screen.md`: which module holds which area, the `app.<area>`
  accessors, and the table of classes above 7 with their reasons.
- [x] 6.2 `docs/dev/testing.md`: tests reach an area through `app.<area>`. CLAUDE.md: the module map line and a rule
  that bites ("no class above CBO 20; the apps at 15").
- [x] 6.3 `openspec/changes/legend-entry-panel/` (if still open): its design and tasks name the map area's module and
  methods.
