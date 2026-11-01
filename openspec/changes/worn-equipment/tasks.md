## 0. Before starting

- [ ] 0.1 `character-inventory` is merged into main (the pack, `item`, `pack_load()`, `PackDropped`, state version 6);
  branch from the main that has it

## 1. Record, status and state

- [ ] 1.1 `schema.py`: `Wear` (slot, stats, soak, mods, immune, resist; at least one effect; allowed conditions) and
  `GameObject.wear`, the `equipment` tag rule, no `wear` with `use`; the status's `worn` list; `Field` descriptions
- [ ] 1.2 `pack_load()` counts `worn`; `balance.lint_sheet()` checks the starting `worn` (not equipment, slots,
  accessories, load); `STATE_VERSION` 7 and the 6 → 7 migration (`worn: []`)
- [ ] 1.3 Tests (a new `tests/test_equipment.py`): Scenarios "A helmet", "Gear without the tag", "Immune to being down",
  "Dressed for the fight", "Two helmets", "A version-6 fight resumed"

## 2. Effects in the rules

- [ ] 2.1 `Fighter["stats"]` with worn bonuses, clamped, computed only when `worn` isn't empty and cached per status
  identity; `R.base_stats()` (design Decision 3). Tests: Scenarios "A heavy vest", "A lucky charm and the nerve"; no
  existing test changes
- [ ] 2.2 The hit's kind and `_soak()` after `_cushion()` and in falls, `Soaked` with its `TELL` entry (Decision 4).
  Tests: Scenarios "A jacket against a knife", "A vest against a pistol", "Still bleeding", "Boots on the landing"
- [ ] 2.3 `worn_parts()` in the attack roll and `_defense_roll()` (Decision 5). Tests: Scenarios "Brass knuckles",
  "Gloves for the grab"
- [ ] 2.4 `R.apply(..., dice=)`: immunity and the `gear_check` resist roll (`dice.ROLLS`), `Resisted` with its `TELL`
  entry; every rule call site passes its dice; a test sweeps the rule modules for `apply(` calls without `dice=`
  (Decision 6). Tests: Scenarios "A gas mask in the smoke", "A helmet against the daze", "Gas on the cell"
- [ ] 2.5 The steps golden snapshot changes only by the new fixture actions; same seed, same outcome with nothing worn

## 3. Actions, death, data

- [ ] 3.1 `steps/objects.py`: `Wear` and `TakeOff` (slot 14.7; `uses` `"item"`; which list each reads), `ItemWorn` /
  `ItemTakenOff`; the death drop of `worn` in `settle()` into `PackDropped`. Tests: Scenarios "Helmet on", "Slot
  taken", "Disarmed but dressed", "Killed in a jacket"
- [ ] 3.2 `data/common/objects/objects.json`: the eight pieces (Decision 10); `data/common/actions/actions.json`: `wear`,
  `take_off`; mirror both into the skill's references; `action_schema.md` and the skill's sheet docs (`worn`)
- [ ] 3.3 `tests/fixtures/data/common/`: the leather jacket, the motorcycle helmet, the gas mask and the two actions;
  `balance.scenario()` arranges `wear` and `take_off` (a piece in the pack / worn)
- [ ] 3.4 Tests: Scenario "The common pieces"; `test_scenarios_make_every_shipped_action_legal`;
  `tests/test_shipped_data.py` green

## 4. Words, AI, screens

- [ ] 4.1 Narration of `Soaked`, `Resisted`, `ItemWorn`, `ItemTakenOff`; tests: Scenarios "The jacket in words", "The
  mask in words"
- [ ] 4.2 AI: soak in expected damage, condition facts through immunity and resistance, `gear_worth()` and the `wear`
  move (Decision 9). Tests: Scenarios "Not poisoning the masked", "Armour lowers the expected damage", "Gearing up"
- [ ] 4.3 `uv run pytest tests/test_frozen_ai.py` — refreeze with `--snapshot-update` (that file only) if it moved
- [ ] 4.4 Fight screen: "wearing: ..." on the fighter's line and details, the pieces in the roll parts, the pick lists
  for `wear` and `take_off`. Tests (`tui_fight`): Scenarios "Dressed on the line", "Knuckles in the odds"
- [ ] 4.5 Editor: the object form's Wear section, the sheet form's `worn` list. Tests (`tui_editor`): Scenarios "A new
  vest", "Two hats on a sheet"; the object and sheet round trips stay byte equal

## 5. Docs and finish

- [ ] 5.1 `docs/manual/objects.md`: an Equipment section (the `wear` record, slots, soak kinds, mods, immunity and
  resistance, the two actions, the common pieces); `characters.md` (a sheet's `worn`), `rules.md` (soak after soft
  ground, gear parts in rolls, immunity), `fight-screen.md` (the wearing line), `editor.md` (the Wear section)
- [ ] 5.2 `uv run python docs/manual/generate.py`; `uv run python docs/manual/screenshots.py --only editor-object` (the
  Wear section); `--only editor-strength` if the sheet form's visible rows change
- [ ] 5.3 `docs/dev/engine.md`: stats through the `Fighter` view (one source, `base_stats()` for the sheet's own),
  `apply()` needs `dice` for resistance, the hit's kind for soak, why `worn` is beside `pack` and not a flag in it
- [ ] 5.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
