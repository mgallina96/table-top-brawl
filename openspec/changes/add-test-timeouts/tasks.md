## 1. Measure

- [ ] 1.1 `uv run pytest -n auto --dist worksteal --full --durations=30` (one run, nothing else running suites at the
  same time); record the slowest tests, `slow` and not, in this change's design.md under "Results"

## 2. Configure

- [ ] 2.1 `uv add --dev pytest-timeout`
- [ ] 2.2 `[tool.pytest.ini_options]`: `timeout` (about 5× the slowest non-`slow` test, at least 60 s) and
  `timeout_method = "thread"`
- [ ] 2.3 `@pytest.mark.timeout(N)` with a reason comment on any test above a fifth of the default
- [ ] 2.4 `.github/workflows/tests.yml`: `timeout-minutes` on `pytest` (30), `full` (45), `lint` (10)

## 3. Check

- [ ] 3.1 A throwaway test that sleeps past the timeout fails with the thread stacks, alone and under `-n auto`
  (not committed; reported in the PR)
- [ ] 3.2 `uv run python tests/select.py --run` passes; ruff clean

## 4. Docs

- [ ] 4.1 `docs/dev/testing.md`: the timeout, the marker for long tests, what a timeout under xdist looks like, no
  retries
