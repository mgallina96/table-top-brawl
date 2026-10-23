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
