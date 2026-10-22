## 1. Before

- [ ] 1.1 Record in the design: `uv run pytest -n auto --durations=0` (wall time, test time, the per-file times), and
  the last five CI durations from `gh run list`.

## 2. Markers and the guard

- [ ] 2.1 `pyproject.toml`: the three markers and `--strict-markers` (decision 1).
- [ ] 2.2 The guard in `tests/conftest.py` (decision 2), and a test of it: an unmarked test that starts `EditorApp`
  fails with the marker's name, and a marked one passes. Use `pytester`, or a direct call of the wrapper.
- [ ] 2.3 Mark every UI test, and run `uv run pytest -n auto --dist worksteal` until the guard reports nothing.
- [ ] 2.4 Mark the `slow` tests (decision 1). List them in `docs/dev/testing.md`.

## 3. Sampled browsing

- [ ] 3.1 `--full` and the `full` fixture.
- [ ] 3.2 The five browse tests take the sample without `--full` (decision 3). Record their default and full times.

## 4. Selection

- [ ] 4.1 `tests/select.py` (decision 4).
- [ ] 4.2 `tests/test_select.py`: the spec's scenarios, the every-module coverage check, `pyproject.toml` / `uv.lock`
  selecting both groups, and deleted paths.

## 5. CI

- [ ] 5.1 `.github/workflows/tests.yml`: the PR job with the selection and the `full-tests` label, the nightly `full`
  job with its "anything changed?" step and dispatch, no `push` trigger, and the concurrency groups (decision 5). Lint
  is unchanged.
- [ ] 5.2a Test the "anything changed?" step by dispatch where possible. A `workflow_dispatch` input such as
  `as_schedule: true` takes the scheduled path, so the skip can be seen once without waiting for the night: run it on
  `main`'s head right after a full run of the same head, and see that it skips.
- [ ] 5.2 On the PR: check that the selection CI ran matches `tests/select.py --print` for the PR's paths. Then add the
  `full-tests` label once to see the full job run green on the PR. Report both durations.

## 6. Docs

- [ ] 6.1 `.claude/agents/change-implementer.md` (steps 3 and 5), CLAUDE.md (the testing sentence),
  `docs/dev/testing.md` and `openspec/config.yaml` (decision 6).

## 7. Checks

- [ ] 7.1 `uv run pytest -n auto --dist worksteal --full` green, with the wall time recorded against the before
  figure. `tests/stress.sh 3` (the markers touch every TUI file, but the waits don't change, so it's only needed if
  something fails intermittently).
- [ ] 7.2 `uv run ruff format --check .` and `uv run ruff check .` clean (`tests/select.py` is a script under
  `tests/`, which ruff excludes, but keep it tidy); `uv run pyscn analyze src` grade B or better.
