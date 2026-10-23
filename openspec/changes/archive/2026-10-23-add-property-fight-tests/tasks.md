## 1. Setup

- [x] 1.1 `uv add --dev hypothesis`
- [x] 1.2 Register the `dev` and `ci` profiles in `tests/conftest.py` (`HYPOTHESIS_PROFILE`, default `dev`); set
  `HYPOTHESIS_PROFILE=ci` in `.github/workflows/tests.yml` for every job that runs pytest
- [x] 1.3 Move the checks to `tests/invariants.py` unchanged: `check_invariants`, `check_parts`, `check_grid`,
  `narrator_text`, `check_traps`, plus the inline ones of `fight()` as helpers (`check_sheets_unchanged`, fixtures
  never moved, `check_move_records`, the fled checks); `test_simulation.py` imports them and still passes
- [x] 1.4 A per-example reset context manager for `R.POOL` and `R.TRAPS` in `tests/invariants.py`
- [x] 1.5 `legal_options()` takes a chooser for the picked-up object and the compel target (the seeded loop passes
  `rng.choice`, the property loop a draw), shared from `tests/invariants.py`

## 2. Strategies (tests/test_properties.py)

- [x] 2.1 `HypothesisRNG(data)`: `randint` and `random` drawn from `st.data()`
- [x] 2.2 A scene strategy: 2 to 4 fighters, synthetic (`conftest.sheet()`, drawn stats 1-10) or fixture roster
  sheets (read only), a fixture map (the arena most often; big maps with an `around` cell), placements out of reach,
  two objects on floor cells, scene tags from `{wall, blinding, open}`
- [x] 2.3 The turn loop: `fight()`'s with every random choice drawn (move first and where, the option with the hostile
  and tier preferences, a dash's own cell, a move after the action), skipped turns through `upkeep()`, `cleanup()`
  after each, fled fighters removed, `max_turns` 60, every check from `tests/invariants.py` after every turn
- [x] 2.4 Suppress `HealthCheck.function_scoped_fixture` (the autouse `_fight` fixture; the tests never touch the
  fight folder), with that reason in a comment

## 3. Property tests

- [x] 3.1 Random fights on the arena with synthetic and roster fighters (core tier)
- [x] 3.2 Fights on maps with terrain and traps: the bar, the pit arena (core tier, few examples; more under `slow`)
- [x] 3.3 Grapple-biased fight (the `GRAPPLE` tiers), compel-biased fight (`COMPELS`, `COMPEL_FIRST`), pack fight with
  spawned creatures (`R.creature_sheet()`), a blade-trap fight (`slow` where they exceed a few seconds)
- [x] 3.4 `max_examples` tuned so the core tier grows by a few seconds at most (`uv run pytest -n auto -m "not
  tui_editor and not tui_fight and not slow"`, before and after, recorded in the PR)

## 4. Prove and trim

- [x] 4.1 Break an invariant on purpose locally (skip the symmetric range write in `R.set_range`, or leave an unknown
  field on a held object) and check the failure shrinks to a few turns; revert; report it in the PR
- [x] 4.2 Drop the plain seeded brawls the property tests cover (`test_random_duel_*`, `test_random_brawl_*`); keep
  the coverage tests (terrain reached, the plate sprung, spikes, submission and compulsion rules reached, pack brawls,
  fights tend to finish, the blade trap, feature names removed)
- [x] 4.3 Any real engine bug found: an `xfail` test naming it, listed in the PR, no fix in this change

## 5. Docs and checks

- [x] 5.1 `docs/dev/testing.md`: `tests/invariants.py`, `tests/test_properties.py`, the profiles, how to replay a
  shrunk failure (`@reproduce_failure`, `HYPOTHESIS_PROFILE`)
- [x] 5.2 `tests/select.py` maps the new files if its groups need it (`tests/test_select.py` passes)
- [x] 5.3 `uv run python tests/select.py --run`; ruff format/check clean
