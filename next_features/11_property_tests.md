# 11. Property-based fight tests (hypothesis)

## Current state

`tests/test_simulation.py` plays random legal fights with fixed seeds (`range(40)`, `range(20)`, ...) and runs
`check_invariants()` after every turn (symmetric ranges, pins imply clinch, holds imply clinch, ...). Biased
variants exist for grapples, compulsions and packs. When one fails, the failing fight is whatever that seed
produced, often dozens of turns long, and reading it back is slow.

## Approach

Add `hypothesis` as a dev dependency and write the random fights as hypothesis tests:

- A strategy for the fight: number of fighters, synthetic stats (via `make_char`), starting ranges, scene tags,
  and a list of choices (which legal action, which target, which pool object) drawn turn by turn with
  `st.data()`. Legal moves still come from `why_not()`, so hypothesis only picks among them.
- The RNG: draw the d10s from hypothesis too (a `ScriptedRNG`-like object fed by `data.draw(st.integers(1, 10))`
  inside `randint`), so a failure shrinks to the fewest turns and the simplest rolls.
- Keep `check_invariants()` as is; it becomes the property.
- Optionally a `RuleBasedStateMachine` (`hypothesis.stateful`) with rules for act / upkeep / leave / join, which
  would also cover the roster logic in `FightApp.leave()` / `join()` without the TUI.

Keep the existing seeded tests at first and compare: if the hypothesis version finds what they find (break an
invariant on purpose to check), drop the seeded duplicates to save time.

## Pitfalls

- Fixture scope: `make_char` and `tmp_path` are function-scoped and hypothesis runs many examples per test.
  Build sheets as dicts in memory (no files needed for `resolve()`), or use `@settings(suppress_health_check=...)`
  knowingly.
- Module globals (`R.POOL`, `R._COMMON*`) must be reset per example, not only per test.
- Set `max_examples` and `deadline=None` (some fights are long); keep the suite's run time about where it is.
- The narrator `summary` check (no digits, no "turn") should run on every turn, as now.

## Tests

The feature is tests. Done when the grapple, compel and pack brawls each have a hypothesis version and a
deliberately broken invariant is caught and shrunk to a short fight.
