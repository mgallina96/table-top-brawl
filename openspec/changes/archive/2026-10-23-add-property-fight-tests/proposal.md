## Why

`tests/test_simulation.py` plays random legal fights from fixed seeds (on the arena, the warehouse, the bar and the
content maps, plus grapple-, compel- and pack-biased brawls and a blade-trap fight) and checks the engine's
invariants after every turn. When one fails, the failing fight is whatever that seed produced, often dozens of turns
on a big map, and hard to read back. Property-based tests (hypothesis) find the same breakages and shrink them to
the shortest fight with the simplest dice and moves.

## What Changes

- Write down, as a spec (`fight-invariants`), what `test_simulation.py` checks after every turn today: the grid
  (positions are the truth, distinct floor cells, the range cache derived from them, clinched pairs adjacent, the dead
  off the map with `died_at`, objects on floor cells), ranges symmetric, pins and holds inside a clinch, HP / stamina
  / down / unconscious / wounded consistent, conditions well-formed, compulsions carrying their spec, held objects in
  the object shape, every roll's parts adding up, traps only ever spent and revealed, fixed creatures never moved,
  pinned or clinched, move records matching where the actor ends, a fled fighter out of the scene, the narrator
  summary engine-free, and nothing outside `current_status` changing.
- Add `hypothesis` as a dev dependency, with a deterministic profile for CI.
- Move the per-turn checks into a module both test files import (`tests/invariants.py`), unchanged.
- New hypothesis tests (`tests/test_properties.py`): a scene strategy (2 to 4 in-memory fighters from synthetic stats
  and the fixture roster, a fixture map, placements, objects on the ground, scene tags), a turn loop that draws among
  the legal moves (a move first, a dash's own cell, a move after the action, as `fight()` does; `why_not()` still
  decides legality) and dice drawn from hypothesis, so a failure shrinks. Biased variants: grapple, compulsion, pack
  of spawned creatures, a fixed trap.
- Keep the seeded tests that check coverage (flags seen, terrain reached, traps sprung, fights finish); drop the plain
  seeded brawls the property tests replace, once shown to catch the same breakages.

## Capabilities

### New Capabilities

- `fight-invariants`: the invariants every turn of a fight keeps, and that they are checked after every turn of
  random fights.

### Modified Capabilities

- `test-suite`: property-based fight tests (hypothesis) with a deterministic CI profile, in the core tier.

## Impact

- `pyproject.toml` / `uv.lock`: `hypothesis` in the dev group. `.hypothesis/` is already gitignored.
- `tests/invariants.py` (new, from `test_simulation.py`), `tests/test_properties.py` (new), `tests/test_simulation.py`
  (imports the checks, loses the duplicates), `tests/conftest.py` (profile registration), `tests/select.py` only if
  the new files need a group.
- Suite time: the core tier stays about where it is (about 35 s with 16 workers); heavier variants carry `slow`.
- `docs/dev/testing.md` (what each test file covers, reproducing a shrunk failure).
- No engine change. A real bug a property test finds is fixed in its own change.
