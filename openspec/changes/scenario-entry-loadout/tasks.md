## 1. The fields and the status

- [ ] 1.1 `schema.py`: `holding`, `pack` (moved from `ScenarioFighter`) and `worn` on `_ScenarioEntry`; `holding` an object
  record with no `at` and never null, `worn` validated as `_pack` is
- [ ] 1.2 `R.preset_status()`: `worn` as well; None still when the entry has nothing to apply
- [ ] 1.3 Tests: "Armed clones", "Only what's named changes", "Worn from the start", "A bad holding"

## 2. Waves

- [ ] 2.1 `FightLogic.bring_wave()`: the status from `R.preset_status()` passed through `join()` and `spawn_creature()` (an
  optional status on each)
- [ ] 2.2 `Playout.bring_wave()`: that status in the place of `R.fresh_status(c)` when it isn't None
- [ ] 2.3 Tests: "A wave comes armed", "A repeating wave comes armed each time", "A sheet in a wave" (the fight's logic, no
  app if the harness allows), "A simulated wave"

## 3. The lint

- [ ] 3.1 `balance.py`: a loadout checked through `pack_errors()` and `worn_errors()` on the entry's `pack` and `worn` or,
  where it has none, the sheet's or creature's, for presets and wave fighters; no "not for sale" warning on a wave
  fighter; identical messages reported once
- [ ] 3.2 Tests: "Too much to carry", "Armour that isn't", "Said once"; the existing "Stock behind the bar" and "Free
  stock" still pass

## 4. The form

- [ ] 4.1 `present/editor/scenarios.py` and `scnform.py`: the three lines under `count`, shown for `fighters` and
  `wave_fighters`, through `codec.py`'s `holding` and `pack` kinds; their tips in `FIELD_TIPS`; one undo step a change; a
  name that isn't an object writes nothing
- [ ] 4.2 Tests (`tests/present.py`'s harness where it can): "Arming a wave", "A pack by names", "Back to their own", "Not an
  object yet", "One undo", "A personal object kept", "Not for a slot"

## 5. Docs and checks

- [ ] 5.1 `docs/manual/scenarios.md` (the fields, beside the existing `pack` paragraph) and `docs/manual/editor.md` (the
  form); rerun `uv run python docs/manual/generate.py`, and `uv run python docs/manual/screenshots.py --only scenario-placer`
  if the form it shows changes
- [ ] 5.2 `docs/dev/scenarios.md`: `preset_status()` is the one place a loadout becomes a status, the waves' two paths, why
  the lint reports a message once
- [ ] 5.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` within the budget
