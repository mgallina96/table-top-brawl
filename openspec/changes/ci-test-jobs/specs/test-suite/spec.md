## MODIFIED Requirements

### Requirement: The tests a change needs are chosen from its paths

`tests/select.py` SHALL turn a list of changed paths (by default the diff of the current branch against `origin/main`)
into a selection:
- always the core (`not web and not slow`);
- plus `web` when a path is under `src/fights/web/`, `src/fights/present/` or `web/client/`, is
  `docs/manual/screenshots.py`, a `tests/test_web_*` file, or shared test machinery (`tests/conftest.py`,
  `tests/present.py`, `tests/fixtures/`), or is `pyproject.toml` or `uv.lock`;
- plus `client`, the web client's Vitest tests, when a path is under `web/client/` or
  `tests/fixtures/data/portraits/`;
- never `slow`, which only full runs include.

Paths under `data/`, `docs/` (but `docs/manual/screenshots.py`), `openspec/` and `.claude/`, and the engine's modules,
SHALL add nothing beyond the core. When the commit to compare with can't be found, the selection SHALL be everything
but `slow`. With `--run` it SHALL run the selection's pytest tests with `-n auto --dist worksteal`. The rules SHALL live
in one table in `tests/select.py`, and `tests/test_select.py` SHALL check them.

#### Scenario: A data-only change

- **WHEN** the changed paths are `data/scenarios/death_match_copy.json` and `data/fighters/aida_grassi.json`
- **THEN** the selection is the core only

#### Scenario: An editor form change

- **WHEN** the changed path is `src/fights/present/editor/maps.py`
- **THEN** the selection is the core plus `web`

#### Scenario: A new module

- **WHEN** the changed path is `src/fights/present/something_new.py`
- **THEN** the selection is the core plus `web`

#### Scenario: An engine change

- **WHEN** the changed path is `src/fights/engine/resolve.py`
- **THEN** the selection is the core only

#### Scenario: The client

- **WHEN** the changed path is `web/client/src/App.svelte`
- **THEN** the selection is the core plus `web` and `client`

#### Scenario: An unknown base

- **WHEN** the commit to compare with isn't in the repository
- **THEN** the selection is the core plus `web` and `client`

### Requirement: Pull requests run the selection, full runs catch the rest

The CI workflow SHALL run, on every pull request and on every push to `main`, the selection `tests/select.py` makes for
the changed paths: a pull request's against its base branch, a push's against the commit `main` was at before it. A
pull request labelled `full-tests` SHALL run the full suite instead (`--full`, every marker, and the client's tests);
adding any other label SHALL neither start nor cancel a test run. A new push to a pull request SHALL cancel its earlier
run; a run on `main` SHALL never be cancelled by a later one. The full suite SHALL also run nightly on `main`, but only
when `main` has a commit the last scheduled full run didn't test (whatever that run's result), and on manual dispatch,
always. Jobs with `web` tests SHALL install Playwright's Chromium, and in CI a browser test that finds no Chromium SHALL
fail instead of skipping. The lint job SHALL keep `continue-on-error: true`, so a finding never blocks a merge.

#### Scenario: A docs-only pull request

- **WHEN** a PR changes only `docs/manual/playing.md`
- **THEN** its jobs run the core only, and none of the `web`, `client` or slow tests

#### Scenario: A pull request without a label

- **WHEN** a PR is opened with no label
- **THEN** its selection runs

#### Scenario: Another label

- **WHEN** the label `visuals` is added to a PR whose tests are running
- **THEN** those tests go on, and no other test run starts

#### Scenario: After the merge

- **WHEN** a PR is merged into `main` by its owner
- **THEN** the selection for the merged paths runs on `main`

#### Scenario: Two quick pushes to main

- **WHEN** a second commit is pushed to `main` while the first one's tests run
- **THEN** both runs end, each on its own paths

#### Scenario: No browser in CI

- **WHEN** a `web` test runs in CI and Chromium doesn't start
- **THEN** the test fails, saying why

#### Scenario: A night with changes

- **WHEN** the nightly run starts and `main` has moved since the last scheduled full run
- **THEN** the full suite runs on `main`'s head, the `web` tests in Chromium included

#### Scenario: A quiet night

- **WHEN** the nightly run starts and `main`'s head is the commit the last scheduled full run tested
- **THEN** the run ends at once without running tests, and says so

## ADDED Requirements

### Requirement: A run's tests are split into even parallel jobs

CI SHALL run each tier (core, `web`, `slow`) as several parallel jobs that together run every test of the tier exactly
once. The number of jobs and of pytest workers per tier SHALL be one table in `tests/select.py`, with at most 14 pytest
jobs in a full run. The tests SHALL be shared out by their recorded durations, or by count when there are none. Every
job of a run SHALL use the same record. Full runs on `main` SHALL refresh the record, with nothing to commit. One failing
job SHALL NOT stop the others.

#### Scenario: The parts make the whole

- **WHEN** the core is split into 4 jobs
- **THEN** every core test is in exactly one of them, with recorded durations and without

#### Scenario: One heavy file

- **WHEN** one file's tests take over half of the `web` tier's recorded time
- **THEN** its tests are spread over several jobs

#### Scenario: A job repeated by hand

- **WHEN** `uv run python tests/select.py --job core:2/4 --run` runs
- **THEN** it runs only that part of the core, with the tier's number of workers

#### Scenario: Too many jobs

- **WHEN** the table asks for more than 14 pytest jobs in a full run
- **THEN** `tests/test_select.py` fails

### Requirement: One check gates a merge

The workflow SHALL end in one job named `pytest` that passes only when every test job the run asked for passed, and a
pull request SHALL be merged only when that job passed on its head commit. A failed, cancelled or missing job SHALL make
it fail, never be skipped. No local run of the full selection is required before a push or a merge.

#### Scenario: One part fails

- **WHEN** one of the 5 `web` jobs fails and every other job passes
- **THEN** `pytest` fails and names the failed job

#### Scenario: The jobs couldn't be chosen

- **WHEN** the job that chooses the others fails, so none of them starts
- **THEN** `pytest` fails

#### Scenario: A tier that isn't needed

- **WHEN** an engine change needs no `client` job and its core jobs pass
- **THEN** `pytest` passes

### Requirement: The touched test files run locally

`tests/select.py --touched --run` SHALL run the changed `tests/test_*.py` files, `tests/test_<module>.py` for each
changed module of that name where the file exists, and any test file named after it, without the `slow` tests. With
nothing to run it SHALL say so and succeed.

#### Scenario: A module and its test file

- **WHEN** the changed paths are `src/fights/engine/resolve.py` and `tests/test_cli.py`
- **THEN** `tests/test_resolve.py` and `tests/test_cli.py` run

#### Scenario: Nothing touched

- **WHEN** the only changed path is `docs/dev/web.md`
- **THEN** no test runs and the exit status is 0

### Requirement: Every selection run has a five-minute budget

Each CI job of a selection, and each local run of `tests/select.py --run`, SHALL finish its tests within 300 seconds
(`BUDGET_S`). A run past it SHALL be stopped and count as failed (exit 3), printing its slowest tests and what to do:
first another job for the tier, then a better selection or faster tests, never a larger budget. Full runs SHALL have no
budget, only their jobs' time limits.

#### Scenario: A job over the budget

- **WHEN** a core job is still running tests after 300 seconds
- **THEN** it is stopped, exits 3, and `pytest` fails

#### Scenario: A slow night

- **WHEN** a job of the nightly full run takes 320 seconds and its tests pass
- **THEN** it passes

### Requirement: Runs for outsiders' pull requests hold nothing of value

The test workflow SHALL use no secret, SHALL ask for read permissions only, and SHALL NOT be started by
`pull_request_target`. Its checkouts SHALL NOT keep credentials, and recorded durations SHALL be saved only by runs on
`main`.

#### Scenario: A pull request from a fork

- **WHEN** a fork's PR changes the tests to print the environment and push a commit
- **THEN** no secret is there to print, and the push is refused

#### Scenario: A write permission is added

- **WHEN** a job of `tests.yml` asks for `contents: write`
- **THEN** `tests/test_select.py` fails
