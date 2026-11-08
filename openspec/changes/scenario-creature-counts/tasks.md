## 1. Data and loading

- [ ] 1.1 `schema.py`: `count` on `_ScenarioEntry` (at least 1); `ScenarioFighter.at` optional with `zone`, exactly one of the two; the refusals of a `count` above 1 (sheet, id, preset `at`)
- [ ] 1.2 `resolve.py`: `expand_counts()` (one function, deep copies, drops `count`), called by `load_scenario()` before `_scenario_cells()`
- [ ] 1.3 `present/editor/scenarios.py`: `loaded()` expands too, so the difficulty panel rates the same fight
- [ ] 1.4 Grep `sc["fighters"]` and every reader of a preset's `at` (setup, playout, peace, world, campaign): none assumes one is present

## 2. Placement

- [ ] 2.1 `playout.place_in_zones()`: only a slot writes the side's deploy zone; footprints for big fighters; a full-zone message that needs no side
- [ ] 2.2 The playout places zone presets through it, the same as `scenario_setup()`

## 3. Lint

- [ ] 3.1 `balance.lint_scenario()` on expanded entries: a preset's zone checked (off the map, blocking) and no `at` assumed in the presets' checks
- [ ] 3.2 A zone with no room left for a preset placed in it is an error (placed greedily by the fight's rule), and problems of an expanded entry still map to the one entry in the editor (`lint_label()`)

## 4. Editor

- [ ] 4.1 `ent-count` field in `entry_lines()`, `entry_field()`, `scnform.py` and `FIELD_TIPS`
- [ ] 4.2 `z` on a preset; Enter refused on a preset with a `count` above 1; the placer's layers shade a preset's zone; `cell_problem()` and the entry list tolerate a preset with no `at`
- [ ] 4.3 The entry list's "×" words and `name_of()` numbering by count

## 5. Content

- [ ] 5.1 Rewrite "Attack on the Dragon" with one preset entry (`zone` `[9, 19, 10, 21]`, `count` 6) and one wave fighter (`zone` `[9, 19, 10, 22]`, `count` 6), the wave still round 11, `times` 6, `every` 8; check it loads and lints clean and that its expansion matches the old file's fighters (cells apart)

## 6. Tests (one per Scenario)

- [ ] 6.1 `scenarios`: Scenario files (a preset with a cell and a zone, with neither); A count of creatures (six women in one entry, a wave of six twice, a count of a sheet, with an id, on one cell, of one); Presets in a zone (filling a zone, big fighters, not a deploy zone, a slot's zone is kept, the playout agrees, a zone too small)
- [ ] 6.2 `editor`: a zone for a preset, moving a counted preset; A count in the scenario form (six guard dogs, back to one, not for a sheet, the next label, a count needs a zone), in the presenter harness where possible
- [ ] 6.3 `tests/select.py --run` within the budget, ruff

## 7. Docs

- [ ] 7.1 `docs/manual/scenarios.md`: presets' `zone` and `count`, a wave fighter's `count`, the editor's field, the new lint messages; rerun `docs/manual/generate.py`, and `docs/manual/screenshots.py --only scenario-placer` if that shot's fields visibly change
- [ ] 7.2 `docs/dev/scenarios.md`: counts expand on read and why; a preset's zone is not a deploy zone and why
