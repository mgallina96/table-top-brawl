## 0. Before starting

- [x] 0.1 `add-scenarios` is merged and archived; rebase on main

## 1. Documents

- [x] 1.1 `ScenarioDoc`, `load_scenarios()`, the Scenarios tree group, `select_scenario()`, `--scenarios` (Decision 1)

## 2. Form and placer

- [x] 2.1 Header fields (name, briefing, map, tags) (Decision 2)
- [x] 2.2 `ScenarioPlacer`: the map with presets, slots `S1…`, objects and zones drawn; stand-in sheets that get no HP
  fade or markers
- [x] 2.3 The entry list and the selected entry's fields (side, AI, lethality, label)
- [x] 2.4 Keys (Decision 3): `f` (`PresetPickScreen`), `s`, `o`, Enter/click, `z`, `c`, Delete, undo/redo; refusals in
  the lint's words; `HELP_GROUP` "Scenario"

## 3. Lint, new, copy, save

- [x] 3.1 `scenario_problems()` with the in-memory hooks, debounced; the summary (Decision 4)
- [x] 3.2 New (`NewScenarioScreen`), Copy, ctrl+s (refusing errors, atomic, layout kept), the JSON tab, the quit
  prompt (Decision 5)

## 4. Tests

- [x] 4.1 `tests/test_editor.py` (`tests/tui.py` helpers, copies in `tmp_path`): the tree lists the shipped scenarios;
  add a preset, a slot and an object; move one; a wall refused; a zone for a side; clear; delete; undo/redo; an unsaved
  map edit shows in the lint; ctrl+s refused with an error; round trip byte for byte; new and copy; quit prompt
- [x] 4.2 `uv run pytest -n auto` green; `tests/stress.sh 3` after touching TUI tests

## 5. Docs

- [x] 5.1 CLAUDE.md: scenarios in the editor (the tree, the form, the placer's keys, lint, new/copy/save)
