## Why

A scenario can now say "6×Woman in the entrance", but all six come with what the creature template gives them. To arm
them, an author has to make a new creature for each loadout, or hand-write a preset's `pack` in the JSON, and a wave's
reinforcements can't have one at all. What a scenario's fighters carry belongs to the scenario, and should be editable
in its form.

## What Changes

- A preset and a wave fighter accept three optional fields, each replacing that part of what the sheet or creature
  starts with, and each left at its default when absent:
  - `holding`: one object record, in hand;
  - `pack`: a list of object records (a preset already has this; a wave fighter gains it);
  - `worn`: a list of equipment records.
- Every clone of a `count` entry gets its own copy.
- A wave's fighters arrive with their loadout, in the fight and in simulated fights (ratings, the difficulty panel).
- The scenario lint checks a loadout as it checks a sheet's starting one, and says a repeated problem once rather than
  once per clone.
- The scenario form shows `holding`, `pack` and `worn` for a preset or a wave fighter, using the same fields the sheet
  editor has (common objects by name). Empty means the sheet's or creature's own.

Existing scenario files stay valid and mean what they mean today. "Attack on the Dragon" isn't changed.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `scenarios`: a scenario fighter's loadout (a new requirement beside "A preset's pack", which stands).
- `editor`: the loadout's fields in the scenario form (a new requirement).

## Impact

- `src/fights/engine/schema.py` (`_ScenarioEntry`), `resolve.py` (`preset_status()`), `playout.py` and
  `src/fights/present/fight/logic.py` (both `bring_wave()`), `balance.py` (the lint).
- `src/fights/present/editor/scenarios.py`, `scnform.py` (the presenter both editors draw; no client bundle change).
- `docs/manual/scenarios.md`, `docs/manual/editor.md`, `docs/dev/scenarios.md`; the `scenario-placer` screenshot if the
  form it shows changes. No state or save format change.
