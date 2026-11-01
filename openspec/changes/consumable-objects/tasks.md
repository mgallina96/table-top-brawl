## 1. The record

- [ ] 1.1 `schema.py`: `UseEffect` (`heal` dice, `stamina` non-zero, `remove` conditions, `gives` condition entries
  with `turns` and an optional `check` (`schema.Check`), `hurt` ≥ 1 or `{hp, check}`; at least one key) and `GameObject.use` / `uses` (≥ 1); the validator for tag `consumable` ↔ `use`, `uses`
  needs `use`, with the messages of the objects spec; `Field` descriptions for the generated field reference
- [ ] 1.2 `balance.lint_object()` shows those errors (through the schema); `docs/manual/generate.py` lists the new
  fields
- [ ] 1.3 Tests (`tests/test_objects.py` or the schema tests): Scenarios "A bandage", "Good and bad together", "A use without the
  tag", "An empty use"; the torch and invalid-object ones stay green

## 2. The step and the event

- [ ] 2.1 `dice.ROLLS` gains `use` and `use_check`; `events.ItemUsed(by, on, item, left)` with its `TELL` entry (design Decision 7)
- [ ] 2.2 One healing helper in `resolve.py` shared by `Heal.apply` and the new step (cap, `Healed`, `BackUp`); `heal`'s
  seeded results unchanged
- [ ] 2.3 `steps/objects.py`: `UseHeld` (`kind` "use_held", `targets` self and opponent, `on_hit` / `on_crit`, slot
  16.5, `stage` "own" check "nothing to use in hand", `apply` / `describe` / `expected` / `arrange` as design Decisions
  1b, 3-4; the checks through the same d10 + stat roll as cell effects, `Checked` with `check` "use_check"); its params
  model in `STEP_MODELS`; the registry line; the slot table in `docs/dev/engine.md`
- [ ] 2.4 Tests (`tests/test_steps.py` / a new `tests/test_consumables.py`): Scenarios "Painkillers", "A bandage with a
  use left", "Back on their feet", "A field dressing slows", "Moonshine shrugged off", "Moonshine taken badly", "An adrenaline shot
  can't down you", "Smelling salts clear your head", "Stamina capped", "Stamina taken", "Dropped with what is left",
  "Nothing to use",
  and "A consumable after the heal" (action-resolution); that the ground and the sheet's start never change when a
  held copy is used; `test_steps.py`'s registry checks pass for the new class

## 3. Data

- [ ] 3.1 `data/common/objects/objects.json`: the eight consumables of design Decision 6; `data/common/actions/actions.json`: `use_item`, `use_item_on` (Decision 5)
- [ ] 3.2 Mirror both folders into `.claude/skills/brawl-character/references/common_objects/` and `common_actions/`;
  `references/action_schema.md` gets the `use_held` step and its place in the order
- [ ] 3.3 `tests/fixtures/data/common/`: bandage, painkillers, smelling salts and moonshine objects and the two actions
- [ ] 3.4 Tests: Scenarios "Waking a friend", "Too far to help"; `balance.scenario()` makes both actions legal
  (`test_scenarios_make_every_shipped_action_legal`), with and without a consumable in the pool;
  `tests/test_shipped_data.py` green

## 4. Words, AI, screens

- [ ] 4.1 Narration of `ItemUsed` (no digits, no notice) and of a passed `use_check` ("shrugs off"); tests: Scenarios
  "The last painkillers", "Shrugging it off", "Bandaging a friend"
- [ ] 4.2 AI: check that `use_held`'s expectations are priced on whom they happen to (self or target, ally or foe)
  through the existing `Healed` / `BackUp` / `ConditionRemoved` / `ConditionApplied` / `Damaged` / stamina terms, a
  downside weighted by its check's failure chance; add what is missing. Tests: Scenarios "Painkillers when hurt",
  "Painkillers at full health", "Moonshine for the sturdy", "Not for the enemy"
- [ ] 4.3 Fight screen: "×N" on a held consumable wherever the held object is shown; the details of the two actions
  from `describe()` with the held object. Tests (`tui_fight`): Scenarios "A bandage in hand", "Moonshine's details", "The last one"
- [ ] 4.4 Editor object form: `uses` and the five `use` rows (design Decision 9), only touched fields written.
  Tests (`tui_editor`): Scenarios "A first-aid kit", "A downside with a check", "A use without the tag"; the objects round trip stays byte equal
- [ ] 4.5 `uv run pytest tests/test_frozen_ai.py` — refreeze with `--snapshot-update` (that file only) if it moved

## 5. Docs and finish

- [ ] 5.1 `docs/manual/objects.md`: a "Consumables" section (the `use` record with its benefits, downsides and checks, `uses`,
  the tag, the two actions, the common consumables); `docs/manual/actions.md` / `rules.md` where the step list or recovery actions are described;
  `docs/manual/editor.md`'s object form paragraph
- [ ] 5.2 `uv run python docs/manual/generate.py`; `uv run python docs/manual/screenshots.py --only editor-object` (the
  form gains rows)
- [ ] 5.3 `docs/dev/engine.md` Objects section: the reason the effect lives in the object, that `use_held` changes
  only the actor's held copy, the made-up arrange object, the `use` and `use_check` roll names,
  benefits before downsides
- [ ] 5.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
