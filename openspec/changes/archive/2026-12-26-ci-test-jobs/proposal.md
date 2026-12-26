## Why

The gate is `tests/select.py --run` on the user's Mac, within five minutes. `fighter-garments` couldn't pass it: three
runs were stopped at 5:21 to 5:30 with nothing wrong in the change. The repository is public now, so GitHub's standard
runners are free, and the same tests split over parallel jobs should finish in about the time of the slowest job.

## What Changes

- **The merge gate moves to CI** (the user's decision). A PR is merged when its `pytest` check is green on its head
  commit. The full local selection is no longer required.
- **Every PR runs its selection**, with no label. `full-tests` still asks for the full suite; `ci` loses its meaning.
- **The selection is split into parallel jobs**: core in 4, browser in 5, the web client's Vitest tests in 1 (they run
  in no gate today). Full runs add 2 for `slow`. Jobs are evened out by recorded test durations, which full runs on
  `main` refresh by themselves.
- **One job named `pytest` sums them up**, so the issue pipeline's merge rule keeps working as it is.
- **A push to `main` runs its selection too**, after the fact: small work still goes straight to `main`, and a failure
  is fixed by another commit.
- **Locally, only the touched test files run**: `tests/select.py --touched --run`, plus the files the author names.
- **`BUDGET_S` stays 300** and now bounds each job as well as a local run. A tier that doesn't fit gets another job, up
  to a cap, before anything else.
- **In CI a missing Chromium fails** the browser tests. Today they skip, which would now read as a green gate.
- **Forks**: the test workflow keeps no secret and a read-only token, and the user makes runs from every outsider wait
  for approval.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `test-suite`: when the tests run, how they are split, what gates a merge, the budget, and runs from forks.

`issue-pipeline` keeps its requirements: it already merges on the last `pytest` job of the approved commit.

## Impact

- `.github/workflows/tests.yml`, rewritten; `tests/select.py`, `tests/conftest.py`, `tests/test_select.py`.
- A new dev dependency, `pytest-split`.
- The rules that name the gate, the labels or the budget: `CLAUDE.md`, `openspec/config.yaml`,
  `.claude/agents/change-implementer.md`, `docs/dev/testing.md`, `README.md`, and the pipeline's `deliver.md`.
- One repository setting, changed by the user.
- Nothing a player or creator sees.
