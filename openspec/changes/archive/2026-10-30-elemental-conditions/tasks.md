## 1. Tests first (from the delta specs; they fail until the groups below land)

- [x] 1.1 Fixtures under `tests/fixtures/data/`: the common actions `put_out`, `smother`, `throw_firebomb`; the objects
  `torch`, `molotov`, `water bucket`, `poisoned dagger`; the tile `fire` in the fixture tilesets; a map
  `elemental_yard.json` (a name that says what it is for) with burning oil `O` (enter and stay), a puddle `~` (slip, then
  wet), a pond `w` (wet on enter and shoved), a brazier `B` (shoved: 1d6 and burning)
- [x] 1.2 `tests/test_elemental.py` with `make_char` and `ScriptedDice` (no real data, no timed waits):
  - burning: two applications are two instances, 2 HP at the end of the turn with `[2, 4]` becoming `[1, 3]`, a
    `Damaged(cause="burning")`; a downed burning fighter still burns on `upkeep()`; a fresh burn does not tick its timer
    that turn; `put_out` ends every instance, leaves the actor prone, is refused when clinched or not burning;
    `smother` takes burning off a neighbour
  - spread: A burning, clinched with B (AGI 5): `spread` 3 -> total 8 < 9, B catches fire, `ConditionApplied(cause="spread",
    by=A)`; `spread` 4 -> total 9, nothing; two partners roll in `clinch_partners()` order; no clinch, no roll drawn;
    a wet partner is dried instead; a skipped turn (`upkeep`) spreads too
  - cancel: a hit giving `wet` removes two burning instances (`ConditionRemoved(cause="cancel")`, then wet stored for 3);
    `burning` on a wet fighter removes wet and stores no burning (no `ConditionApplied`); the same through a cell effect,
    a thrown `water bucket`, a `torch` swing and a spread; a batch of `wet` and `burning` ends with neither
  - slippery: a wet defender against `trip` is at -1 with the part `slippery`, against a grab at +1, against `tackle` no
    part, against `jab` none; a wet fighter's `cell_check` and `fall_check` carry a `wet` -1; a dry one nothing
  - poisoned: identical to bleeding in damage, stacking and timers with `cause="poisoned"`, nothing else (no put-out)
  - a fire and a bleed on one fighter: two `Damaged` events, `burning` first (table order)
- [x] 1.3 Objects and schema: `inflicts` accepts names and `{cond, min_margin, turns}`, rejects an unknown condition and
  `min_margin` not an integer; a torch hit with margin 1 does not burn, with margin 2 does; a molotov hit burns and
  is used up (and a miss leaves it on the cell); `bleeds` and `sharp` still bleed; extras are `(cond, turns)` pairs
- [x] 1.4 `tests/test_events.py`: every new `Tell` (`caught_fire`, `doused`, `dried`, the two `Damaged` causes, the
  spread `Checked`) exists, its notice has no digit and the events round-trip as JSON; `tests/test_narration.py`:
  the summary of a burning turn says "keeps burning", of a spread "catches fire from", of a douse "is doused and the
  flames go out", of a dry-off "dries ... off instead of catching"; `band()` has `burning_stacks` and `poisoned_stacks`
- [x] 1.5 AI tests (`tests/test_worth.py`, `tests/test_ai_hazards.py`, `tests/test_expect.py`): `trouble()` counts burning
  and poison instances; `put_out` is chosen by a burning fighter with two instances and a free turn, not by one with a
  kill available; a bucket on a burning ally scores above one on a dry ally; a torch on a wet enemy scores as damage only;
  a fire cell is a hazard (`hazard()` above 0) and the AI's path avoids it when another is as short; `smother` is
  never used on an enemy; `expect.condition_facts()` of the cancel rule both ways
- [x] 1.6 Fight screen and editor: the roster line `burning ×2 (2, 3)`, the cell markers (`BURN_BG`, `POISON_BG`; held wins
  over burning, burning over bleeding, bleeding over poison) in `tests/test_fight.py`; the object form has an `inflicts`
  row in `tests/test_editor_records.py` and the object lines (`ui/fight/text.py`, `ui/editor/objects.py`) say "sets them
  alight" / "soaks them" / "poisons them"
- [x] 1.7 `tests/test_shipped_data.py`: the new actions, objects, creature changes and map edits load, lint clean, are
  mirrored in the skill, and `test_scenarios_make_every_shipped_action_legal` passes for the three actions; every
  shipped map's tiles exist in the dark and light tilesets
- [x] 1.8 Old behaviour pinned: the bleeding scenarios, `tests/test_narration_golden.py` and the CLI JSON of a fight
  without the new conditions are unchanged (no digits added, no key lost)

## 2. Vocabulary and engine

- [x] 2.1 `vocab.py`: rows `burning` (0, 0, 4), `wet` (0, 0, 3), `poisoned` (0, 0, 5); `STACKING`, `CANCELS`,
  `SPREAD_DC = 9`, `SLIPPERY`; the module docstring names the new tables
- [x] 2.2 `dice.py`: `ROLLS["spread"]` ("a clinch partner's AGI check against catching fire from a burning fighter, on the
  partner")
- [x] 2.3 `resolve.py`: `instances()` and `bleeds()`; `apply()` returns whether it stored and runs the cancel rule;
  `apply_all()` stacks `STACKING` kinds and returns stored names; `_tick_instances()` (per kind, in table order, cause =
  the condition) replaces `_tick_bleeding()`; `_tick_conditions()` skips `STACKING`; `_spread()` called from `end_turn()`
  after the damage tick and before the timers (`Checked` + `ConditionApplied(cause="spread", by=)`); `BEAT_COND` rows;
  `band()` adds `burning_stacks`, `poisoned_stacks`; `remove_condition()` unchanged (pops all instances)
- [x] 2.4 `slippery_term()` and its two uses: `_defense_roll()` (footing and grip), the `cell_check` in `apply_effect()` and
  the `fall_check` in `fall()` (a `wet` -1 part); `expect.fail_chance()` reads the same term
- [x] 2.5 `events.py`: docstrings of `Damaged` (causes), `ConditionApplied` (cause `spread`), `ConditionRemoved` (cause
  `cancel`) and `Checked` (check `spread`); no new class
- [x] 2.6 `schema.py`: `GameObject.inflicts` (condition entries); `COND_HELP` and the `turns` help say "bleeding, burning
  and poison set that instance. List one twice for two instances"; the object docstring; `check_object()` unchanged
- [x] 2.7 `steps/harm.py` `_held_hit()` returns `(cond, turns)` pairs (`inflicts` through `R.cond_entries(..., margin)`,
  `sharp` and `bleeds` as before, `dazed` as before); `steps/base.py` `StepCtx.extra` is a list of pairs; `R._flush()`
  passes them as they are; the `describe` lines say what the object inflicts
- [x] 2.8 `steps/objects.py`: `break_held` after `throw_held` takes the thrown copy off the ground (design Risks); the
  test of 1.3 covers hit and miss
- [x] 2.9 `balance.py`: `give()` stores a one-instance list for every `STACKING` kind; `OBJECT_TAGS` unchanged (the molotov
  tag is read by an action only, like `shuriken`); `lint_object()` accepts `inflicts`
- [x] 2.10 The selection (`uv run python tests/select.py --run`) green for groups 1-2

## 3. Content (data)

- [x] 3.1 `data/common/actions/actions.json`: `put_out`, `smother`, `throw_firebomb` (design Decisions 5 and 7); mirror to
  `.claude/skills/brawl-character/references/common_actions/actions.json`
- [x] 3.2 `data/common/objects/objects.json`: `torch`, `molotov`, `water bucket`, `poisoned dagger`; mirror to
  `.claude/skills/brawl-character/references/common_objects/objects.json`; `references/action_schema.md` lists the new
  conditions and the `inflicts` field
- [x] 3.3 `data/common/creatures/monsters.json` (`devil`: `hellfire_claw` burns), `creatures.json` (`plague_rat`:
  `dirty_bite` poisons), `people.json` (`kunoichi`: `poison_needle` poisons), design Decision 11
- [x] 3.4 The tile `fire` in the dark and light tilesets, then the maps of design Decision 10: `Warehouse` (burning oil),
  `The Pit` (brazier), `The Bar` (fireplace), `Night Alley`, `Alley Court`, `Rec Center Court`, `Park Square`, `City Park`,
  `The Spike Bridge` (wet). Keep each file's own newlines and indent
- [x] 3.5 `uv run fights-resolve` smoke by hand on `Warehouse` (walk a fighter into the oil) and `The Bar` (shove one into the
  fireplace); `uv run python tests/select.py --run` green; `balance.lint_map()` clean on the edited maps

## 4. AI

- [x] 4.1 `ai.py`: `HARM` rows (`burning` 3.5, `poisoned` 2.0, `wet` 0.5); `trouble()` counts instances of every `STACKING`
  kind; `worth()` keeps a stacking application and counts all instances on a removal (`cond_trouble()` and
  `trouble_of()`)
- [x] 4.2 `expect.py`: `condition_facts()` (the cancel rule both ways), used by `effect_events()` and
  `steps/conditions.Condition.expected`; `steps/harm.Damage.expected` adds the held object's conditions
- [x] 4.3 Check by hand with `explain()` on a burning duelist beside the Alley Court puddle, a wet fighter beside the Pit's
  brazier, and a pair in a clinch with one burning
- [x] 4.4 Refreeze `uv run pytest tests/test_frozen_ai.py --snapshot-update` (that file only, never under `-n`) if it moved,
  and say so in the PR

## 5. Narration

- [x] 5.1 `narration.py`: `TICK_WORDS` for the two new `Damaged` causes, `DOWN_KEEPS`, `REMOVED_TEXT` (`burning`, `wet`),
  the `Tell`s for `ConditionApplied(cause="spread")` and `ConditionRemoved(cause="cancel")`, `_r_removed` records only
  action removals, `_r_checked` maps `spread` to `spread_check`, `FLAG_TEXT` (`caught_fire`, `doused`, `dried`)
- [x] 5.2 The simulation test's no-digits and no-"turn" check passes with fire, water and poison in the scenes
- [x] 5.3 `tests/test_narration_golden.py` not updated (the old words did not change)

## 6. Fight screen and editor

- [x] 6.1 `ui/fight/roster.py`: every `STACKING` kind written as `name ×n (timers)`; `fight.py`'s turn-panel conditions the
  same; `ui/mapview.py`: `BURN_BG`, `POISON_BG` and `marker()` (held, burning, bleeding, poisoned)
- [x] 6.2 `ui/fight/text.py` and `ui/editor/objects.py`: the object lines for `inflicts`; `ui/editor/fields.py`: the object
  form's `inflicts` row (the condition rows widget of the legend dialog, `CondList`, with `min_margin` and `turns`)
- [x] 6.3 Condition pickers (`fields.py`, `steps.py`, `legend.py`) already list `R.CONDITIONS`: check by test that the
  three appear

## 7. Developer docs

- [x] 7.1 `docs/dev/engine.md`: "Conditions and status keys" gets the stacking table, the cancel rule in `apply()` (and that
  every source must go through it), the spread's place in `end_turn()`, and the recipe line "a new
  damage-over-time kind is an entry in `STACKING`"; "the objects": `inflicts`
- [x] 7.2 `docs/dev/ai.md`: `condition_facts()` and the held-object conditions in `Damage.expected`
- [x] 7.3 `docs/dev/narration.md`: the table-driven tick words; `docs/dev/testing.md`: `spread` in the roll table and the
  new fixtures. `tests/test_docs.py` passes (backticked names resolve)

## 8. Manual and generated references

- [x] 8.1 `docs/manual/rules.md`: the condition table (rows `burning`, `wet`, `poisoned`; bleeding's note), a paragraph on
  fire and water (cancel, put out, spread, slippery), "The map's own rules" names fire and water, the common actions
  `put_out`, `smother`, `throw_firebomb` where actions are described
- [x] 8.2 `docs/manual/objects.md` (`inflicts`, the new objects), `maps.md` (the table's terrain cells: Warehouse's burning
  oil, the Pit's and the Bar's fire, the wet cells), `map.md` (the cell details line), `fight-screen.md` (the roster
  example and the marker colours), `creatures.md` (the devil burns, the rat and the kunoichi poison), `editor.md` (the
  object form's fields)
- [x] 8.3 `uv run python docs/manual/generate.py` (object fields, action steps and condition help, event types, keys), then
  `uv run python docs/manual/screenshots.py --only editor-object --only fight`; `tests/test_manual.py` green

## 9. Ratings and wrap-up

- [x] 9.1 `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30` and record the new levels in
  this change (design.md, a "What changed in practice" section); also the devil, plague rat and kunoichi
  (`--creature devil`, `--creature plague_rat`, `--creature kunoichi`)
- [x] 9.2 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze --select complexity src` (no function above
  19: `_tick_instances()`, `_spread()` and `apply()` stay small)
- [x] 9.3 Final selection `uv run python tests/select.py --run`; PR title `elemental-conditions`, saying the AI snapshots were
  refrozen (or that they did not move)
