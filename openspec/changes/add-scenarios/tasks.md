## 1. Records and loading

- [ ] 1.1 `schema.Scenario`, `ScenarioFighter`, `ScenarioObject`, `Slot` (design Decision 1); `schema.scenario_error()`
- [ ] 1.2 `R.SCENARIOS_PATH`, `R.resolve_scenario_path()`, `R.load_scenario()`, `R.scenario_catalog()` (Decision 2)
- [ ] 1.3 `balance.lint_scenario()` with its hooks (Decision 2)

## 2. Fight screen

- [ ] 2.1 `--scenario`, `--scenarios`, `--fighters` and the refusals (Decision 3); `scenario_setup()`
- [ ] 2.2 `ScenarioApp`: `ScenarioPickScreen` (list, preview) and `SlotScreen` (a sheet per slot, taken names refused,
  nothing written on quit); `HELP_GROUP`s for their bindings
- [ ] 2.3 `FightApp(..., intro=)`: "Scenario: <name>" and the briefing first in the log; `scenario` in
  `fight.settings` and the sub-title

## 3. Data

- [ ] 3.1 `scenarios/dogs_in_the_alley.json`, `wolves_in_the_park.json`, `death_match.json` (Decision 4), lint clean

## 4. Tests

- [ ] 4.1 `tests/test_scenarios.py`: schema messages (sheet and creature, `at` and `zone`), path resolution, every lint
  error and warning, the catalog with a broken file, `scenario_setup()` (cells, spawned names, objects on cells,
  sides/auto/lethality, command-line overrides, zones)
- [ ] 4.2 `tests/test_data.py`: every shipped scenario lints with no errors and no warnings
- [ ] 4.3 `tests/test_fight.py` (`tests/tui.py` helpers): a scenario fight starts placed with the intro lines; the
  picker's preview and a broken file refused; the slot screen (fill, taken name, quit writes nothing); the refusals;
  resume restores without the scenario file; `TestKeys` still passes
- [ ] 4.4 `uv run pytest -n auto` green; the frozen drawing and `test_frozen_ai.py` unchanged

## 5. Docs

- [ ] 5.1 CLAUDE.md: scenario files, `lint_scenario()`, `--scenario`/`--scenarios`/`--fighters`, the picker and slot
  screens, `scenario` in the settings, the shipped scenarios
