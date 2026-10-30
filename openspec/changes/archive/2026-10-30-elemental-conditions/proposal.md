## Why

The game has one damage-over-time condition, `bleeding`, and its mechanics are written for it alone: `R.bleeds()`,
`apply()`'s `if cond == "bleeding"`, `apply_all()`'s bleeding list, `_tick_bleeding()`, `ai.trouble()`'s `len(timer)` for
bleeding, the roster's `bleeding ×n`, `band()`'s `bleeding_stacks`, `mapview.marker()`. Fights have fire in them (the
Pit's braziers, the Bar's fireplace, the devil's "hellfire claw") and water (puddles, ponds, the stream), poison (the
kunoichi's "poison needle", the plague rat), and nothing in the rules says what fire or water or poison does to a
fighter. Fire and water should answer each other, and fire should be a danger that a fighter can act against.

## What Changes

- **Three conditions** in `vocab.CONDITIONS`:
  - `burning` (0/0, 4 turns): like bleeding (each application is its own instance with its own timer, 1 HP per instance
    at the end of the bearer's own turn, the timers then tick), plus:
    it can be **put out** (a new common action `put_out`, "stop, drop and roll", costs 2 stamina, ends all instances,
    leaves the actor prone, not while clinched; `smother` beats out a neighbour's flames) and it **spreads in a clinch**
    (at the end of a burning fighter's turn each clinch partner rolls the new named roll `spread`: d10 + AGI against
    `SPREAD_DC` 9, and catches fire on a miss).
  - `wet` (0/0, 3 turns): **cancels burning both ways** in the one `apply()` path every source goes through:
    getting wet removes every burning instance; catching fire while wet removes `wet` and gives no burning. Wet is
    **slippery**: -1 to defend against an action that would put you on the ground or push you, +1 against an action
    that would grab you, and -1 on the AGI checks of cell effects and falls.
  - `poisoned` (0/0, 5 turns): bleeding under its own name, timers and damage cause; nothing else.
- **One table for the damage-over-time kinds** (`vocab.STACKING = bleeding, burning, poisoned`), so the engine, the
  AI, the roster and the record stop naming bleeding: `R.instances(c, cond)` (with `R.bleeds()` kept), one
  `_tick_instances()`, `Damaged(cause=cond)`, `band()`'s `burning_stacks` and `poisoned_stacks`.
- **Objects can inflict conditions**: a new object field `inflicts` (condition entries as in a `condition` step,
  `min_margin` and `turns` allowed; `bleeds: true` stays as it is). A hit with the held object applies them with the
  object's damage, the way a sharp object makes bleeding today.
- **Events and words**: `Damaged` causes `burning` and `poisoned`; `ConditionApplied(cause="spread", by=...)`;
  `ConditionRemoved(cause="cancel")`; the `Checked` of a spread roll; `BEAT_COND`, `REMOVED_TEXT`, the flags and the
  notices without digits ("catches fire", "the flames go out", "dries off").
- **The AI**: `HARM` for the three, instances counted for all stacking kinds, the removal of burning counted in full,
  the cancel rule seen by `expected()` (so a bucket or a puddle is worth something against a burning fighter and a
  torch is worth nothing against a wet one), held-object conditions counted in `Damage.expected`. Fire cells are
  avoided through the existing hazard judgement.
- **Shipped content** (the author chose terrain, objects and a few creatures):
  - terrain: a new tile `fire` (dark and light tilesets); `burning oil` cells on `Warehouse`; the `Pit`'s braziers and
    the `Bar`'s fireplace set a shoved fighter alight; puddles, ponds and the stream make you wet on six maps;
  - objects: `torch`, `molotov`, `water bucket`, `poisoned dagger`, and three common actions `put_out`, `smother`,
    `throw_firebomb`;
  - creatures: the devil's hellfire claw burns, the plague rat's dirty bite and the kunoichi's poison needle poison.
- **Editor and manual**: the object form gets an `inflicts` row; condition pickers already list `CONDITIONS`; the rules
  page's condition table, the objects, maps, fight screen and creatures pages, and the generated references follow.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `action-resolution`: the three conditions, stacking kinds, the cancel rule, spread, slippery, `put_out` and `smother`.
- `objects`: the `inflicts` field and the common fire, water and poison objects.
- `data-validation`: the object record accepts `inflicts`.
- `grid-movement`: fire and water cells on the shipped maps.
- `narration-output`: causes, flags and notices of the new conditions, stacks in the band.
- `fight-invariants`: every stacking condition is a list of timers.
- `fight-ai`: HARM, instances, cancel in `expected()`, held-object conditions.
- `balance-analysis`: `scenario()` arranges stacking conditions.
- `fight-screen`: the roster and the markers.
- `editor`: the object form's `inflicts` row.
- `creatures`: the shipped creatures that burn and poison.
- `user-docs`: the manual pages and generated sections.

## Impact

- `src/fights/engine/vocab.py` (`CONDITIONS`, `STACKING`, `CANCELS`, `SPREAD_DC`, `SLIPPERY`), `dice.py` (`ROLLS["spread"]`),
  `resolve.py` (`apply()`, `apply_all()`, `instances()`, `bleeds()`, `_tick_bleeding()` becomes `_tick_instances()`,
  `_spread()`, `slippery_term()`, `_defense_roll()`, `apply_effect()`, `fall()`, `band()`, `BEAT_COND`),
  `schema.py` (`GameObject.inflicts`, `COND_HELP` and the `turns` help), `events.py` (docstrings, `Damaged` causes),
  `narration.py` (`TICK_WORDS`, `REMOVED_TEXT`, `DOWN_KEEPS`, the new Tells, `_r_checked`, `FLAG_TEXT`),
  `steps/harm.py` (`_held_hit()`, `Damage.expected`), `steps/conditions.py` (`Condition.expected`), `steps/base.py`
  (`StepCtx.extra` as pairs), `expect.py` (`condition_facts()`, `effect_events()`), `ai.py` (`HARM`, `trouble()`,
  `trouble_of()`), `balance.py` (`give()`).
- `src/fights/ui/fight/roster.py`, `src/fights/fight.py` (the turn panel's conditions), `src/fights/ui/mapview.py`
  (`marker()`), `src/fights/ui/fight/text.py` and `src/fights/ui/editor/objects.py` (the object lines), `fields.py`.
- `data/common/actions/actions.json`, `data/common/objects/objects.json` and their skill mirror, `data/common/creatures/
  monsters.json`, `people.json`, `creatures.json`, six maps, the dark and light tilesets in `data/tiles/`.
- `tests/fixtures/data/` (the actions, objects, a fire-and-water map, the `fire` tile), new `tests/test_elemental.py`.
- `docs/dev/engine.md`, `ai.md`, `narration.md`, `testing.md`; `docs/manual/rules.md`, `objects.md`, `maps.md`, `map.md`,
  `fight-screen.md`, `creatures.md`, `editor.md`, `actions.md` and `command-line.md` (generated parts).
- The AI's decisions change on purpose (`HARM`, `Damage.expected`): refreeze `tests/test_frozen_ai.py` if it moves and
  rerun the roster ratings.
