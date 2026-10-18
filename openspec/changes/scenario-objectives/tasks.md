## 0. Before starting

- [x] 0.1 `add-scenarios` and `scenario-editor` are merged and archived; rebase on main

## 1. Records and logic

- [x] 1.1 `schema.Objective`, `Wave`, `Trigger`; `id` on `ScenarioFighter` (design Decision 1)
- [x] 1.2 `objectives.py`: `ScenarioState`, `check_outcome()`, `due_waves()`, default texts (Decision 2)
- [x] 1.3 `lint_scenario()` additions (Decision 4)

## 2. Fight screen

- [x] 2.1 `round_no`, checks after played and skipped turns and at a round's start; fled names recorded (Decision 3)
- [x] 2.2 `bring_wave()`: join or spawn, placement on cell / zone / exit, sides, AI, lethality, narrator line, toast
- [x] 2.3 `finish_scenario()`, `K` (Fight group, `show=False`), the sub-title; `TestKeys`
- [x] 2.4 `fight.settings`: `objectives`, `waves`, `scenario_state`; resume

## 3. Editor and data

- [x] 3.1 The scenario summary lists objectives and waves
- [x] 3.2 The three shipped scenarios get objectives and a wave (Decision 5), lint clean

## 4. Tests

- [x] 4.1 `tests/test_objectives.py`: every objective type met and not met, list order, the default `last_side`, every
  trigger, waves only once, `ScenarioState` round trip
- [x] 4.2 `tests/test_scenarios.py`: every new lint error and the warning
- [x] 4.3 `tests/test_fight.py` (`tests/tui.py` helpers): an outcome ends the fight; `K` goes on; a round wave and an
  `entered` wave arrive placed with their message; the sub-title round; resume restores the state
- [x] 4.4 `uv run pytest -n auto` green; `tests/stress.sh 3` after touching TUI tests

## 5. Docs

- [x] 5.1 CLAUDE.md: objectives, waves, rounds, `K`, `objectives.py` in the engine module list, the settings keys
