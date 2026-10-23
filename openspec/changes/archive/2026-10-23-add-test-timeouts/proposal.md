## Why

Nothing bounds how long a test may run. A TUI test whose `until()` never comes true, or an AI loop that stops
terminating, hangs the run: locally until someone notices, in CI until GitHub's 6-hour job limit, with no hint of
where it was stuck. A per-test timeout turns a hang into a failure with the stack of every thread.

## What Changes

- Add `pytest-timeout` as a dev dependency, with a default per-test timeout in `pyproject.toml`
  (`[tool.pytest.ini_options]`) and the `thread` method (works on Windows and under xdist, dumps every thread's stack).
- The few tests that legitimately run longer (`slow` statistical ones, if any exceed the default) carry
  `@pytest.mark.timeout(N)` with a comment saying why.
- A job-level `timeout-minutes` on every CI job, as a backstop for hangs outside a test (collection, setup, xdist).
- No retry: a timeout is a failure like any other, investigated with `tests/stress.sh` as today.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `test-suite`: a hung test fails after a bounded time with its stack, and CI jobs have a time limit.

## Impact

- `pyproject.toml` / `uv.lock` (dev group, `timeout`, `timeout_method`), possibly a few `slow` tests (marker),
  `.github/workflows/tests.yml` (`timeout-minutes`), `docs/dev/testing.md`.
- No engine or app change.
