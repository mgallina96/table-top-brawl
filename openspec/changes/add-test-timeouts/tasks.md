## 1. Measure

- [x] 1.1 `uv run pytest -n auto --dist worksteal --full --durations=30` (one run, nothing else running suites at the
  same time); record the slowest tests, `slow` and not, in this change's design.md under "Results"

## 2. Configure

- [x] 2.1 `uv add --dev pytest-timeout`
- [x] 2.2 `[tool.pytest.ini_options]`: `timeout` (about 5× the slowest non-`slow` test, at least 60 s) and
  `timeout_method = "thread"`
- [x] 2.3 `@pytest.mark.timeout(N)` with a reason comment on any test above a fifth of the default
- [x] 2.4 `.github/workflows/tests.yml`: `timeout-minutes` on `pytest` (30; 45 chosen, see design.md "Results"), `full` (45), `lint` (10)

## 3. Check

- [x] 3.1 A throwaway test that sleeps past the timeout fails with the thread stacks, alone and under `-n auto`
  (not committed; reported in the PR)
- [x] 3.2 `uv run python tests/select.py --run` passes; ruff clean

## 4. Docs

- [x] 4.1 `docs/dev/testing.md`: the timeout, the marker for long tests, what a timeout under xdist looks like, no
  retries
