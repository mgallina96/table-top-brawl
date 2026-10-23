## Context

The suite runs in tiers (`tests/select.py --run`: the core, about 2100 tests in 35 s with 16 workers, plus UI groups;
`--full`: about 2600 tests in 3 minutes), in parallel with xdist, on Windows locally and Ubuntu in CI. TUI tests wait
through `tests/tui.py` (`until()`, `settled()`), which can wait forever if the condition never holds. CI's
`.github/workflows/tests.yml` has three jobs (`pytest`, `full`, `lint`) and no `timeout-minutes`.

## Goals / Non-Goals

**Goals:** a hang fails fast with a stack; CI never burns hours; no false timeouts on a loaded machine.

**Non-Goals:** speeding tests up; retries; timeouts inside the apps.

## Decisions

- **Default per test from measurements.** Run the full suite once with `--durations=30` (16 workers, as the docs
  measure it) and set the default to about 5× the slowest non-`slow` test, rounded up, and at least 60 s (a loaded
  laptop running `-n auto` is much slower than an idle one). Expected: 60–120 s. `slow` tests above a fifth of the
  default get their own `@pytest.mark.timeout(N)` (about 5× their duration), with a comment.
- **`timeout_method = "thread"`.** `signal` doesn't exist on Windows; `thread` dumps all stacks and ends the process,
  which xdist reports as a crashed worker naming the test, and replaces. Accepted: the run keeps going.
- **`timeout_func_only` stays false**, so a hung fixture (an app's startup) counts too.
- **CI backstop.** `timeout-minutes`: `pytest` 30 (a PR's selection, or the full suite with the label), `full` 45,
  `lint` 10. Generous against today's 3-minute full run; they only matter if a hang escapes the per-test timeout.
- **Rejected:** a timeout only in CI (hangs hurt locally too); `--timeout` on command lines (the config is shared by
  every entry point: `select.py`, `stress.sh`, direct runs).

## Risks / Trade-offs

- [A slow machine trips a timeout that isn't a hang] → the default is several times the slowest test; a timeout is
  investigated with `tests/stress.sh` like any intermittent failure, never retried.
- [The thread method ends the worker] → xdist restarts it; the report names the test and holds the stacks.

## Open Questions

None.

## Results

Measured 2026-10-23 on the author's laptop, `uv run pytest -n auto --dist worksteal --full --durations=40`, 16 workers,
nothing else running: 2659 passed, 1 xfailed in 181 s. The slowest calls (setups were all under 1 s):

| Test | s | Kind |
|---|---|---|
| `test_editor.py::test_browsing_every_action_changes_nothing` | 81.4 | browse, every item with `--full` |
| `test_editor.py::test_browsing_the_legend_changes_nothing` | 40.3 | browse |
| `test_editor.py::test_browsing_every_scenario_changes_nothing` | 26.8 | browse |
| `test_editor.py::test_terrain_fields_untouched_are_kept` | 21.8 | ordinary (tui_editor) |
| `test_editor.py::test_the_warehouse_window_follows_the_cursor` | 21.3 | ordinary |
| `test_editor_tilesets.py::test_tile_deletes_refused_and_done` | 20.7 | ordinary |
| `test_rating.py::test_the_ladder_rates_itself` | 20.0 | `slow` |
| `test_simulation.py::test_compel_heavy_brawls_reach_the_compulsion_rules` | 19.2 | `slow` |
| `test_editor_rules.py::test_the_fireplace_round_trip` | 18.2 | ordinary |
| `test_simulation.py::test_grapple_heavy_brawls_reach_the_submission_rules` | 17.0 | `slow` |
| `test_ai_crowd.py::test_twenty_wolves_against_six_people_do_not_stall[1]` | 15.3 | `slow` |
| `test_editor.py::test_browsing_every_character_changes_nothing` | 14.0 | browse |

CI (GitHub's `ubuntu-latest`) runs 2 xdist workers: the last nightly full run took 1087 s (18 min), about 2200
worker-seconds against about 2900 here, so a test on CI takes about as long as on a loaded laptop and the local
figures size the per-test timeout for both.

- **Default `timeout = 120`**: 5x the slowest ordinary test (21.8 s), rounded up.
- **Markers**: the browse tests above a fifth of the default (24 s) carry their own, 5x their duration:
  `test_browsing_every_action_changes_nothing` 420, `test_browsing_the_legend_changes_nothing` 240,
  `test_browsing_every_scenario_changes_nothing` 180. No `slow` test is above 24 s, so none needed one.
- **Job limits**: `pytest` **45** minutes, not 30: PR #55's selection with both UI groups took 16 min 37 s and the
  full suite with the `full-tests` label takes about 18 min on the runner, so 30 would leave well under 2x, and the
  suite grows (property tests are on the way). 45 is about 2.5x today's longest run and still far from GitHub's
  6 hours. `full` 45 (the same suite), `lint` 10 (it takes about 15 s).

## What changed in practice

- **The browse tests are not `slow`, but long with `--full`.** The design sized the default on the slowest
  non-`slow` test, which would have been the action browse at 81 s (a 400 s default). They get markers instead, like
  the long `slow` tests the design had in mind, and the default comes from the slowest ordinary test.
- **Stacks under xdist.** pytest-timeout writes its dump to pytest's terminal writer, which in an xdist worker is the
  worker's stdout, owned by execnet: the dump was lost and only "worker 'gw0' crashed while running ..." showed. A
  small plugin, `tests/timeout_dump.py` (its `pytest_configure` imported by `conftest.py`), points the writer of a
  worker at the stderr it had when configured (the main process's, as pytest's faulthandler uses), so the "Timeout"
  block and every thread's stack show in the console and the CI log just before the crash report. Checked on
  Windows: alone (the run stops at the timeout, as the thread method does) and under `-n auto` (the stacks, the crash
  report naming the test, the other test passes). `tests/test_timeouts.py` keeps that check in the suite.
