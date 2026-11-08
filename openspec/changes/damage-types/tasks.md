## 1. Vocabulary and schema

- [ ] 1.1 `vocab.py`: `DAMAGE_TYPES`, the physical subset, `DOT_DAMAGE`, generated `resist_<type>` entries in `CONDITIONS`; remove `SOAK_KINDS`
- [ ] 1.2 `schema.py`: a shared extra-part model; `type` and `also` on the damage step; `damage_type` and `damage_also` on objects, holds and cell effects
- [ ] 1.3 `schema.py`: `resistant` and `immune` on sheets, creature templates and `wear`; remove `wear.soak`; `immune` accepts conditions and damage types, refusing `down`, `wounded`, `pinned`, `compelled`
- [ ] 1.4 Spawned creatures carry `resistant` and `immune` onto their sheets

## 2. Rules

- [ ] 2.1 `R.immune_to()` and `R.resistant_to()`: sheet, worn pieces, `resist_*` conditions, with the source for the event; `hit_kind()` returns damage types
- [ ] 2.2 `hurt()` takes parts, merges same-type parts, applies immunity and halving (rounded down, at least 1), emits one `Damaged` with `parts` and a `DamageResisted` per type, returns the amount dealt
- [ ] 2.3 `Damage.apply()` builds parts (bonuses on the first; extras under the `damage` roll name; area rolls kept per part); `_cushion()` takes off physical parts only; remove `soak()`, `soak_parts()`, `soak_total()` and `EV.Soaked`
- [ ] 2.4 Hold damage, cell effects (roll names `hold_damage`, `cell_damage`, soft ground physical only, reported amount from `hurt()`) and falls (`blunt`) go through typed parts
- [ ] 2.5 `_damage_instances()`: typed, timer-parity for resistant, nothing for immune, no `Damaged` at 0
- [ ] 2.6 `apply()` checks immunity first (by name and through `DOT_DAMAGE`), `Resisted` with an optional item; `pass_out()` checks it too; sweep direct `conditions[...]` writes in `resolve.py`; `_spread()` skips an immune partner with no check

## 3. Narration and events

- [ ] 3.1 `events.py`: `Damaged.parts`, `DamageResisted`, optional `Resisted.item`
- [ ] 3.2 `narration.py`: a word per damage type, the `DamageResisted` beats, "<name> cannot be <condition>", beat words for `resist_*`; drop `Soaked`; `present/fight/log.py` and `text.py` follow
- [ ] 3.3 Step descriptions (`describe()`, `query.py` wear and object phrases) show types, extras, resistant and immune

## 4. AI

- [ ] 4.1 `steps/base.py`: a `halved()` distribution helper and part convolution; `Damage.expected()`, `expect.py`'s cell, fall and hold expectations use them
- [ ] 4.2 `condition_facts()` honours sheet and type immunity; `ai.py` scales damage-over-time prices (0.5 resistant, 0 immune), `gear_worth()` drops `GEAR_SOAK` for a resisted-type value, `HARM` prices `resist_*` as a gain

## 5. Editor

- [ ] 5.1 Step form: `type`, `also`
- [ ] 5.2 Object form: `damage_type`, `damage_also`; Wear section loses `soak`, gains `resistant`, `immune` lists damage types
- [ ] 5.3 Hold fields, map legend effects, sheet and creature forms: the new fields

## 6. Data

- [ ] 6.1 Retune the leather jacket, kevlar vest, motorcycle helmet and steel-toe boots in `data/settings/base/common/objects/`; mirror into the skill's `references/common_objects/`
- [ ] 6.2 Type shipped data where the default is wrong: the molotov and fire cells `fire`, shuriken, kunai and spike traps `piercing`, creatures' fire and poison attacks
- [ ] 6.3 Update `tests/fixtures/` (objects and any `soak`), and the `brawl-character` skill's schema notes and `build_character.py`

## 7. Tests (one per Scenario)

- [ ] 7.1 `tests/test_damage_types.py`: every Scenario of `damage-types`, on `ScriptedDice`
- [ ] 7.2 `tests/test_equipment.py`: remove the soak scenarios; add the helmet, the rejected `soak`, the vest against a pistol, the common pieces
- [ ] 7.3 `tests/test_elemental.py` or `test_conditions.py`: the stacking scenarios with fire parts
- [ ] 7.4 `tests/test_summary.py`: the mask in words and no `Soaked` beat
- [ ] 7.5 `tests/test_ai.py`: not poisoning the masked, armour lowers the expected damage, gearing up
- [ ] 7.6 `tests/test_editor.py` or `test_editor_records.py`: a new vest, two hats on a sheet, a burning blade, a resistant creature
- [ ] 7.7 Fix the remaining `soak` and `Soaked` references in the tests; refreeze `tests/test_steps_golden.py` and, if decisions moved, `tests/test_frozen_ai.py` (that file alone, never under `-n`)
- [ ] 7.8 `uv run python tests/select.py --run` green within the budget; `uv run ruff format . && uv run ruff check --fix .`

## 8. Docs

- [ ] 8.1 Manual: `docs/manual/rules.md` (types, resistance, immunity, ticks), `objects.md` (fields, retuned gear), `editor.md`, `maps.md`, `command-line.md`
- [ ] 8.2 Rerun `uv run python docs/manual/generate.py` and `uv run python docs/manual/screenshots.py --only editor-object`, plus any other recipe whose screen shows the Wear section
- [ ] 8.3 `docs/dev/engine.md` (the one mitigation path, why ticks use timer parity, adding a damage type, the soak passage replaced) and `docs/dev/ai.md`
