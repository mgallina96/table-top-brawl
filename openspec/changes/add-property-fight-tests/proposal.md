## Why

`tests/test_simulation.py` plays random legal fights from fixed seeds and checks the engine's state invariants after
every turn. When one fails, the failing fight is whatever that seed produced, often dozens of turns long, and hard to
read back. Property-based tests (hypothesis) would find the same breakages and shrink them to the shortest fight
with the simplest dice.

## What Changes

- Write down the invariants the engine guarantees after every turn as a spec (`fight-invariants`): what
  `check_invariants()` asserts today, plus the narrator summary rules and "only `current_status` changes".
- Add `hypothesis` as a dev dependency.
- New hypothesis tests: a strategy for the scene (fighters, stats, starting ranges, scene tags) and a turn-by-turn
  choice among the legal moves (`why_not()` still decides legality), with the dice drawn from hypothesis so a
  failure shrinks.
- Hypothesis versions of the grapple-, compel- and pack-biased brawls.
- Optionally a `RuleBasedStateMachine` for act / upkeep / leave / join (the roster rules without the TUI).
- Keep the seeded tests until the hypothesis ones are shown to catch what they catch; then drop the duplicates.

## Capabilities

### New Capabilities

- `fight-invariants`: the state invariants every turn of a fight keeps (ranges, pins, holds, conditions, HP and
  stamina bounds, compulsions, held objects, the narrator summary), and how they are checked.

### Modified Capabilities

None

## Impact

- `pyproject.toml` / `uv.lock`: `hypothesis` in the dev group.
- `tests/test_simulation.py` (or a new `tests/test_properties.py`): `check_invariants()` shared, new strategies.
- Suite time: `max_examples` chosen so `uv run pytest -n auto` stays around today's ~50 s.
- `CLAUDE.md` tests paragraph.
