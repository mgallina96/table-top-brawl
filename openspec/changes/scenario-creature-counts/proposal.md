## Why

A scenario that wants "six women in the entrance" has to write six preset entries with six hand-placed cells, and a
wave that brings six has to repeat its fighter six times. "Attack on the Dragon" is 14 near-identical entries for what
its author describes in one line: start with 6×Woman in the entrance zone, then 6×Woman every 8 rounds. In the editor
each of them is a separate pick and a separate set of fields.

## What Changes

- A preset and a wave fighter accept an optional `count`: that many clones of a creature, written as one entry. A sheet
  is one person, so it takes no count above 1, and neither does a preset with an `id` (objectives name one fighter).
- A preset accepts a `zone` as the alternative to its `at`, as a wave fighter already does. Exactly one of the two is
  required, and a preset with a `count` above 1 needs the zone.
- A preset's zone is only where it starts: it does not become its side's deploy zone, so it needs no side and does not
  change where joiners and exit-less reinforcements arrive.
- The editor's scenario form gets a `count` field for a creature preset or wave fighter, `z` marks a preset's zone, the
  placer shades it, and the entry list says "Woman ×6".
- The lint reports a preset zone too small for those placed in it.
- "Attack on the Dragon" is rewritten with one preset entry and one wave fighter entry. The wave stays at round 11, then
  every 8 rounds, six times.

Existing scenario files stay valid and mean what they mean today.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `scenarios`: the preset's fields (`at` or `zone`, `count`), a wave fighter's `count`, placing presets in a zone and
  its lint.
- `editor`: the scenario form's `count` field, a preset's zone on the placer, the entry list's words.

## Impact

- `src/fights/engine/schema.py` (`_ScenarioEntry`, `ScenarioFighter`), `resolve.py` (`load_scenario()`, one expansion
  function), `playout.py` (`place_in_zones()`), `balance.py` (the lint).
- `src/fights/present/editor/scenarios.py`, `scnform.py` (the presenter both editors draw; no client bundle change).
- `data/settings/modern-city/scenarios/42f1e404-807a-493f-a3a6-e0ebc2f746c5.json` ("Attack on the Dragon").
- `docs/manual/scenarios.md`, `docs/dev/scenarios.md`. No new dependency, no state or save format change.
