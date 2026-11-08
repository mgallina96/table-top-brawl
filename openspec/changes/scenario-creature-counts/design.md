## Context

A scenario's `fighters` are presets with a required `at`; a wave's `fighters` already take `at`, `zone` or neither, and
a wave already repeats with `times` and `every`. So waves only lack a multiplier, and presets lack both the multiplier
and a zone. Scenario data has many readers once loaded: `scenario_setup()`, the difficulty playout, `bring_wave()` in
the fight and in the playout, `fight.settings` (waves are saved as written for a resume), the campaign and world paths.
`scenario_attitudes()` even zips the setup's characters against `sc["fighters"]`, relying on one entry per fighter.

## Goals / Non-Goals

**Goals:** write a count of a creature in a zone once, in the file and the editor; "Attack on the Dragon" becomes two
entries and stays the same fight; no reader downstream of the loader has to learn about counts.

**Non-Goals:** several zones for one entry; counts on slots; open-ended waves (`times` stays required to repeat);
changing how waves are triggered; a limit on the count.

## Decisions

**Expand on read, in one function.** A function (`R.expand_counts(data)`, deep copies, drops `count`) turns each entry
with a `count` into that many plain entries in place of it. `load_scenario()` calls it right after the schema check and
before `_scenario_cells()`; `present/editor/scenarios.py`'s `loaded()` (the difficulty panel's copy of the loader) and
`balance.lint_scenario()` call it too. Everything downstream sees what it sees today: names ("Woman 1".."Woman 6") come
from the existing spawn numbering, `fight.settings` saves plain waves, a resumed fight is untouched, and the positional
zip in `scenario_attitudes()` still holds. The alternative, teaching each `for entry in w["fighters"]` loop about
`count`, spreads the rule over at least five places, and the fight and the playout would have to stay in step by hand.
The editor keeps the raw document, so a file round-trips with its `count`.

**The count lives on `_ScenarioEntry`; the schema refuses what cannot mean anything.** `count` at least 1. Above 1 it is
refused with a `sheet`, with an `id` (`ScenarioFighter`), and on a preset with an `at`, since six on one cell can't
start; a wave fighter with an `at` is allowed because arrival already falls to the nearest free cell. A `count` of 1 is
always valid and means the same as none.

**A preset's zone is not a deploy zone.** `place_in_zones()` writes `zones[e["side"]]`, which is how a slot's zone
becomes where its side deploys and where a side's joiners arrive. If a preset did this, a side with a slot zone would
have it overwritten, a wave with no cell would start arriving in the preset's zone instead of by an exit, and a sideless
preset would crash. So only a slot writes `zones` (a slot has a `label`), and a preset needs no side. Waves already
keep their zones to themselves, so this matches them.

**Placement fills from the centre, big fighters by footprint.** `place_in_zones()` runs after every `at` is placed, in
file order, so presets (first in `placed`) take cells before slots with zones. It keeps "nearest the zone's centre
first" and passes `R.foot(c)` to `nearest_zone_cell()`, with free cells that test the whole footprint
(`R.place_problem()`, as `wave_cell()` does), because a cyclops ×3 is now easy to write. No dice are involved, so seeds
and the frozen AI snapshots don't move. The full-zone `ValueError` stops naming a side, which a preset may not have.

**The lint simulates placement.** After expansion, presets with a zone are placed greedily on a copy of who stands
where, using the same rule, and one with no cell left is an error naming the zone and the entry. Labels of expanded
entries read "Woman 7" and must still map back to the one entry in the editor's problems (`lint_label()`).

**In the editor, one line and no new mode.** `ent-count` is a text field shown for a creature preset or wave fighter
(`entry_lines()`); empty or 1 removes the key, one undo step per change, a bad value is the schema's problem shown as
usual. `z` extends to presets (it pops `at`). Enter on a preset with a count above 1 is refused with a notice to mark a
zone instead, since the move would make the entry invalid. `c` stays as it is: a preset must have a place. `name_of()`
advances the creature's number by the entry's count, so later labels match the fight.

**"Attack on the Dragon" keeps its timing.** The six starting women's cells are exactly the zone `[9, 19, 10, 21]`, so
they take the same six cells, only assigned differently. The wave stays `when: round 11, times 6, every 8`. Five of the
wave's six women had zone `[9, 19, 10, 22]` and one `[9, 19, 10, 21]`, which looks accidental; the single entry uses
the larger.

## Risks / Trade-offs

- [A reader of raw `doc.data` assumes a preset has `at`] → the placer, `cell_problem()` and the entry list must tolerate
  a preset with a zone. Wave fighters already go through the same helpers without one; tests cover selecting and moving.
- [Peaceful places and world encounters load scenarios too] → they all go through `load_scenario()`, so counts expand;
  a preset with a zone is placed by `scenario_setup()`, and any path placing presets by `at` alone needs the same guard
  (the implementer greps `sc["fighters"]`).
- [A very large count makes a slow fight] → the author's choice; the zone lint bounds presets, waves fall back to the
  nearest free cell or an exit as they do today.

## What changed in practice

- `lint_label()` turned out to be used only for the wording of `cell_problem()`, not to attach lint messages to
  entries: the problems are plain text. So nothing has to map "Woman 3" back; the lint's message names the zone, and a
  counted entry's own label is its line in the entry list ("Woman ×6").
- A slot keeps a fallback the design didn't mention: when a zone is narrower than a big slot's footprint, it still
  takes the free cell nearest the centre (as it did), instead of failing as "full". Presets get the strict rule.
- `balance` can't import `playout` at the top (`playout` imports `balance`), so the lint's greedy placement imports it
  locally, as `steps/requires.py` does for `balance`.
- The pre-fight scenario screen tints a preset's zone with its side's colour: a preset in a zone has no cell to draw
  there, and "Attack on the Dragon"'s six women would otherwise vanish from that map.

## Migration Plan

None: new optional fields only, and no save format change. Rollback is reverting the merge and the scenario file.
