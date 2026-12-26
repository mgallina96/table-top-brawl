## 1. The selection

- [x] 1.1 `uv add --dev pytest-split`
- [x] 1.2 `tests/select.py`: a `client` group (`web/client/`, `tests/fixtures/data/portraits/`), never part of a pytest expression; a base that can't be found selects everything but `slow`
- [x] 1.3 `TIERS` and `MAX_JOBS`; `--jobs [--full]` prints the matrix and whether `client` runs, as JSON; `--job TIER:K/N --run` runs one job with the tier's workers, `--durations-path` and optionally `--store-durations`
- [x] 1.4 The budget on every selection job and local run, none with `--full`; its message names the order of remedies (a job, `RULES`, faster tests)
- [x] 1.5 `--touched [FILES] [--run]`; with nothing touched it says so and exits 0
- [x] 1.6 `tests/conftest.py`: with `FIGHTS_REQUIRE_CHROMIUM=1`, no Chromium fails the browser tests instead of skipping them
- [x] 1.7 Rewrite the module's docstring

## 2. The workflow

- [x] 2.1 `plan` (plain `python3`, no `uv sync`): the matrix, the nightly skip, the durations restored from the cache and uploaded as the run's artifact (an empty record when there is none)
- [x] 2.2 `tests` (the matrix, `fail-fast: false`, Chromium installed only for `web`) and `client` (`npm ci && npm test`), each with a time limit
- [x] 2.3 `pytest`, the sum, as the design has it; its summary names the jobs that failed
- [x] 2.4 `durations`: after a full run on `main`, merge the jobs' records over the last ones and save the cache
- [x] 2.5 The triggers (`push` on `main`), the concurrency groups, the permissions, `persist-credentials: false`

## 3. Tests

- [x] 3.1 `tests/test_select.py`: one test per scenario of the delta spec, on the functions, or on the workflow's text where only GitHub can run it; drop or rewrite the tests of the old `pytest` and `full` jobs
- [x] 3.2 The union of a tier's groups equals the tier, no test twice, with and without durations (a few files, `--collect-only`)
- [x] 3.3 The browser fixture with `FIGHTS_REQUIRE_CHROMIUM=1` and no browser fails; without the variable it skips

## 4. Rules and docs

- [x] 4.1 `CLAUDE.md`: Commands, "Rules that bite" (the gate, the budget), "Development workflow" (small work: the touched files, push, then look at the run on `main`; a PR: merged on a green `pytest`)
- [x] 4.2 `openspec/config.yaml`: the budget and gate rules, "merged as soon as the local run passes"
- [x] 4.3 `.claude/agents/change-implementer.md`: the description; step 3 (`--touched --run`, and `npm test` when the client changed); step 7 (find the run of the pushed commit, wait for its `pytest` job, fix and push until it is green, merge with `--match-head-commit`); step 8; the cloud section (it waits too, and its merge call passes `sha`); the pipeline section (no `ci` label, no budget exception, still no waiting and no merging)
- [x] 4.4 `.github/issue-pipeline/deliver.md`: no `--label ci`
- [x] 4.5 `docs/dev/testing.md`: tiers and jobs, the budget, CI, the pipeline's setup (no `ci` label); why durations travel as an artifact, why `pytest` reads the results itself, what a fork's check is worth
- [x] 4.6 `README.md`'s tests line and the `slow` marker's text in `pyproject.toml`, if they no longer hold

## 5. On GitHub

- [x] 5.1 `uv run ruff format . && uv run ruff check --fix .` and `uv run python tests/select.py --touched --run`
- [ ] 5.2 Open the PR. Look at each job's time and at the four tests that fail under load; adjust `TIERS` within the cap. Record the times in this change's design ("What changed in practice")
- [ ] 5.3 Dispatch the workflow on the branch (`gh workflow run tests.yml --ref changes/ci-test-jobs`): the full suite passes
- [ ] 5.4 Merge on a green `pytest`, then dispatch once on `main` and check that the next run splits by durations

## 6. The user's step

- [ ] 6.1 Settings, Actions, General, "Approval for running fork pull request workflows from contributors": "Require approval for all external contributors". The implementer only reminds the user
