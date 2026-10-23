## Context

`tests/test_simulation.py` today:

- `fight(chars, seed, max_turns, prefer, seen, grid, around)` clears `R.POOL` and drops two objects on floor cells,
  places everyone (`place_everyone()`: random free cells out of reach, near `around` on big maps), rolls initiative,
  then each turn: skips (upkeep) a fighter who can't act, is compel-stuck or is an idle fixture; otherwise half the
  time moves first to a random reachable cell, lists the legal moves on copies (`legal_options()`), prefers hostile
  ones (80%) and the first preference tier with something legal (90%), sometimes sends a dash to a cell of its own or
  adds a move after the action (`R.splits()`, `R.then_reach()`), asserts `why_not()` agrees, resolves, checks the move
  records, cleans up, removes a fled fighter, and runs the checks. Odd seeds play in `{"wall", "blinding", "open"}`.
- The checks: `check_invariants()` (with `check_parts()`, `check_grid()`, `narrator_text()` which strips names, the
  action's name and prose, and the map's feature names), `check_traps()` (traps only spent and revealed), and inside
  the loop: sheets outside `current_status` unchanged, fixtures never moved, pinned or clinched.
- Tests: duels and brawls on the fixture roster (`paths.DATA` is `tests/fixtures/data/`), synthetic duels, brawls on
  the warehouse, the bar and the content maps, coverage tests (`slow`: terrain reached, the plate sprung, spikes, the
  submission and compulsion rules reached, pack brawls), fights tend to finish, a blade trap.
- `conftest.py`: an autouse, function-scoped `_fight` fixture opens a fight in `tmp_path`; `make_char` writes sheets
  there; `sheet()` builds an in-memory sheet. The engine draws only `rng.randint()` and `rng.random()`.
  `R.TRAPS` (spent/revealed) and `R.POOL` are module state.

## Goals / Non-Goals

**Goals:**

- The invariants as requirements (`fight-invariants`), a contract rather than only test code.
- Failures that shrink to a short fight with simple dice and few moves, reproducible from the printed blob.
- Same coverage of the invariants as the plain seeded brawls; the core tier about as fast as now.

**Non-Goals:**

- Engine changes. A real bug found is fixed in its own change.
- A `RuleBasedStateMachine` for the roster (leave / join): later, if wanted.
- Replacing the coverage tests (they assert that rules are reached, which a property test doesn't).
- TUI tests.

## Decisions

- **Checks moved, not rewritten.** `tests/invariants.py` gets `check_invariants`, `check_parts`, `check_grid`,
  `narrator_text`, `check_traps`, a `check_sheets_unchanged`/fixtures helper and `check_move_records(ev, actor,
  start)` (today inline in `fight()`); `test_simulation.py` imports them. Same assertions, so the seeded tests prove
  the move broke nothing.
- **Dice from hypothesis.** `HypothesisRNG(data)`: `randint(a, b)` is `data.draw(st.integers(a, b))`, `random()` is
  `data.draw(st.floats(0, 1, exclude_max=True))`. Shrinking then minimizes rolls (towards low dice) along with
  choices. A drawn seed doesn't shrink meaningfully, so it isn't used.
- **Moves drawn among the legal ones.** The turn loop is `fight()`'s with every `rng` choice replaced by a draw: move
  first or not and to which reachable cell (sorted, `st.sampled_from`), which legal option (hostile first and the
  preference tier as a drawn boolean, then `st.sampled_from`), a dash's own cell, a move after the action. Legality
  stays the engine's: the loop asserts `why_not()` is None before resolving, as now. Shared code with `fight()`: the
  option listing (`legal_options()` takes a chooser instead of an `rng` for the object and compel target).
- **Scenes in memory.** 2 to 4 fighters: synthetic `conftest.sheet()` sheets with drawn stats (1-10) and the common
  pool, or fixture roster sheets (read, never written; `fresh()`); maps drawn from the fixture maps (the arena most
  often; big maps with an `around` cell as today). No `make_char` (it writes files and is function-scoped); pack
  creatures through `R.creature_sheet()`, the blade trap as in `test_brawls_round_a_blade_trap`.
- **Module state reset per example** inside the test body: `R.POOL`, `R.TRAPS` (a context manager in
  `tests/invariants.py`). The autouse `_fight` fixture stays function-scoped: the property tests don't touch the
  fight folder, so `HealthCheck.function_scoped_fixture` is suppressed for them, with that reason in a comment.
- **Settings.** Profiles registered in `conftest.py`: `dev` (default: random, `deadline=None`) and `ci`
  (`derandomize=True`, `database=None`, `print_blob=True`), selected by `HYPOTHESIS_PROFILE` (the CI workflow sets
  `ci`), so CI runs are deterministic, per the house rule. `max_turns` 60 for property fights (shrinking needs short
  fights); `max_examples` per test chosen so the file adds a few seconds to the core tier; the biased and big-map
  variants carry `slow` with more examples.
- **Proof it works.** Locally, break an invariant on purpose (skip the symmetric range write in `R.set_range`, or let
  a held object keep an unknown field): the property tests must fail and shrink to a fight of a few turns. Reported in
  the PR, not kept.

## Risks / Trade-offs

- [Examples are slower than seeded loops] → short `max_turns`, small `max_examples` in the core tier, the heavy
  variants under `slow`.
- [Health checks on large draws (too much data)] → bounded fighters and turns; `HealthCheck.data_too_large` only if it
  shows up, with a comment.
- [Shrinking reaches states the seeded fights never did, exposing real bugs] → that is the point; each bug gets its
  own change (the PR lists them; a test that finds one is marked `xfail` with the change's name until it lands).
- [Two loops to maintain (`fight()` and the property loop)] → they share the option listing and the checks; once the
  plain seeded brawls are dropped, `fight()` remains only for the coverage tests.

## Open Questions

None (the state machine is a non-goal for now).

## What changed in practice

- **One loop, not two.** Besides the checks, the turn loop itself moved to `tests/invariants.py` as `play(chars, dice,
  choose, ...)`: `dice` rolls (`randint`, `random`), `choose` makes every other decision (`choice`, `chance`,
  `sample`). `fight()` is a thin wrapper (`RandomChooser` over the seed's `random.Random`, calling it in the same
  order as before, so every seed plays the same fight and the coverage tests are unchanged); the property tests pass
  `HypothesisRNG` and `DrawChooser`. The "two loops to maintain" risk is gone. `GRAPPLE`, `COMPELS` and
  `COMPEL_FIRST` moved there too (both files use them); `test_ai_crowd.py` and `test_shipped_data.py` import
  `fresh`, `fight` and `check_invariants` from there.
- `check_invariants()`'s per-fighter part is `check_status()` (same assertions); the symmetric-range and held-object
  asserts gained a message.
- `HealthCheck.too_slow` and `HealthCheck.data_too_large` are suppressed with `function_scoped_fixture`: a whole
  fight is one example, and a few big-map examples overran hypothesis's data budget (reported as invalid, not as
  failures).
- A choice is drawn as an index printed as what it picks (`Pick`, e.g. `close_in -> B`), so a shrunk failure reads
  as a fight.
- `tests/test_invariants.py` covers the spec's scenarios one turn each (and the profiles: the `ci` profile replays
  the same examples, a failure carries the shrunk example and the `@reproduce_failure` blob). "A broken invariant
  shrinks" is the local proof of task 4.1, not a kept test: with `relate()` skipping the symmetric write for clinches,
  `test_fights_on_the_arena_keep_the_invariants` failed and shrank to a three-fighter fight of three turns
  (`close_in`, `close_in`, `tackle`), every die at its lowest, within hypothesis's five-minute shrink budget.
- No engine bug found (the property tests also ran with eight more `--hypothesis-seed` values locally).
