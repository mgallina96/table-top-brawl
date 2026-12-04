## 1. The field and its validation

- [x] 1.1 `schema.Action`: `trigger: Literal["death"] | None` with help text; the death-action shape checks (area
      `around`, size 0 allowed only here, no `spread`, no actor steps: reuse `R.ACTOR_STEPS` and `"on": "self"`),
      each failure naming the field or step
- [x] 1.2 The balance lint: a death action in a setting's common actions is reported, naming it
- [x] 1.3 Tests (`tests/test_death_actions.py`): "A valid death action", "Size zero", "Not an area", "Not around",
      "No step on the dead", "Not for everyone"

## 2. Never taken

- [x] 2.1 `why_not()` (base problem) refuses a death action: "only as it dies"
- [x] 2.2 The web fight's action picker leaves death actions out (check any other option list the web builds outside
      the rules)
- [x] 2.3 Balance action figures and `tests/test_shipped_data.py`'s "actions usable" skip death actions (or figure
      them as a plain `around`); `balance.scenario()` needs nothing new unless figures include them
- [x] 2.4 Tests: "Refused", "The AI never picks it"

## 3. Firing

- [x] 3.1 `events.LastAct(who, action)` with its docstring, documented for the manual's generated event list
      (`docs/dev/engine.md` / `docs/dev/narration.md` recipes)
- [x] 3.2 The area path accepts a dead actor whose own cells are in the area (`area_cells()` flag or equivalent),
      `died_at` as fallback, no aim, no precision
- [x] 3.3 `R.fire_death_actions(ev, scene, dice)`: the queue over the turn's `Died` events, fired-once set, each
      death action in action order, attack on stat + `to_hit` only, no attack when nobody is caught (only `always`),
      no cost/requires/charges; called in `close()` and `upkeep_scene()` before `fire_traits()`
- [x] 3.4 Tests: "Killed outright", "Down is not dead", "Dies later", "A chain", "Traits hear the chain", "Burst and
      split", "Nothing changes without death actions"
- [x] 3.5 Tests: "The puddle where it fell", "A ring and the middle", "The blast catches friend and foe", "No penalty
      for being dead", "Walls shield"
- [x] 3.6 Fixture creatures for the tests in `tests/fixtures/data/` (or `make_char` with inline actions), named for
      what they're for

## 4. Words and screens

- [x] 4.1 Narration: a `LastAct` line on the dead fighter before the action's lines ("As it dies, Blobling 1 bursts
      into acid"), no digits, no "turn"; test "The line"
- [x] 4.2 Web: replay a fight with a burst and an explosion (`uv run fights-web --replay DIR`) and check the area,
      the spill and the fiery light show with a dead actor; fix what assumes a living actor
- [x] 4.3 The web editor's action form shows `trigger` (generated from the schema or added by hand)

## 5. Content

- [x] 5.1 `blobling` (`data/settings/base/common/creatures/monsters.json`): an acid burst death action (`around`
      0 or 1, a `spill`, small acid damage)
- [x] 5.2 `siege_mech` (`data/settings/base/common/creatures/machines.json`): an explosion death action (`around` 1
      or 2, fire damage, `burning` on crit)
- [x] 5.3 `tests/test_shipped_data.py` passes on them

## 6. Docs

- [x] 6.1 `docs/manual/actions.md`: a "Death actions" section (the field, what fires it, the area with its own cells,
      the attack, chains, the order before traits and splits); `docs/manual/creatures.md`: a pointer
- [x] 6.2 Rerun `uv run python docs/manual/generate.py` (field and event references); no screenshot changes
- [x] 6.3 `docs/dev/engine.md`: a "Death actions" section next to Traits and Splits: the order and why (traits and
      splits hear chain deaths unchanged), the fired-once set that ends chains, the dead-actor area entry and that
      `why_not()` is bypassed there, not relaxed
- [x] 6.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run` within the
      budget
