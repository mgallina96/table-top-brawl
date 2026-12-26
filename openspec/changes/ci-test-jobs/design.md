## Context

Measured:

| What | Where | Time |
|---|---|---|
| Core, 6,683 tests | Mac, 8 cores, some load | 6:04, about 1,800 worker-seconds |
| Browser, 135 tests | same, 3 workers | 3:30, about 1,160 worker-seconds, 709 of them in `tests/test_web_map_3d.py` |
| Full suite, one job | `ubuntu-latest`, 4 workers, 2026-12-26 | 10:50, plus about 30 s of setup |
| Selection with `web`, one job | same, 2026-12-25 | stopped by the budget at 5:09, 5,233 of 6,749 tests done |

GitHub's limits (docs.github.com, read 2026-12-26): 20 jobs at once on the Free plan, 4 CPUs and 16 GB for
`ubuntu-latest` on a public repository, free and unlimited. A cache not read for 7 days is deleted.

The issue pipeline (`tests_passed()` in `.github/issue-pipeline/pipeline.py`) merges when the last check named `pytest`
on the approved commit succeeded, and ignores skipped ones.

## Goals / Non-Goals

**Goals:** a PR's tests done a few minutes after the push, without the Mac; a gate that can't be green when a test
didn't run; no chore to keep the jobs even.

**Non-Goals:** making the slow tests faster; dropping or weakening a test; a finer choice of tests from the paths;
branch protection (it would refuse the direct pushes to `main` that small work uses); auto-merge.

## Decisions

- **The jobs of a run.** `plan` picks them, `tests` runs them as a matrix, `client` runs Vitest, `pytest` sums up,
  `durations` saves the times after a full run on `main`; `lint` stays as it is.

  | Tier | Jobs | Workers in each | Expected test time |
  |---|---|---|---|
  | core | 4 | 4 (`auto`) | about 2 min |
  | web | 5 | 2 | about 2 min |
  | client | 1 | Vitest's own | not measured |
  | slow, full runs only | 2 | 4 (`auto`) | not measured |

  The expected times divide the Mac's worker-seconds evenly, so they are estimates; setup adds under a minute. A `web`
  PR holds up to 11 of the 20 slots at once (4 + 5 + `client` + `lint`), so a second one pushed with it partly queues.
- **The table lives in `tests/select.py`** (`TIERS`: jobs and workers per tier), beside `RULES`. `--jobs` prints the
  matrix as JSON, `--job core:2/4 --run` runs one entry. The workflow holds no number, and any job can be repeated
  locally. `select.py` uses only the standard library, so `plan` needs no `uv sync`.
- **Split by test, with `pytest-split`.** By file can't be even: one file is over half the browser time. Tried here with
  xdist: three groups held 40, 46 and 46 of 132 tests, each test once, in 15.2 to 16.3 s; a group can also record its
  own durations in the same run. `least_duration` is the algorithm. *Not chosen:* our own splitter, more code for the
  same thing.
- **Durations come from a cache, not a file in git.** A full run on `main` (nightly or dispatched) saves them;
  `plan` restores the latest and hands it to the jobs **as an artifact of the run**. Each job must not restore the cache
  itself: if a new one landed in between, two jobs would split differently and a test could run in neither. With no
  cache the split is by count, less even but still complete. *Not chosen:* a committed file, some 7,000 lines that
  someone has to remember to refresh.
- **`pytest` is the gate, and never green by omission.** It runs unless the run was cancelled or `plan` was skipped, and
  passes only if `plan` succeeded and every job it asked for succeeded. GitHub counts a skipped job as passed, and
  skips the dependents of a failed one, so it reads `needs.*.result` itself. `fail-fast` is off: one run shows every
  failure, which the pipeline's fix stage needs too.
- **An unrelated label must not cancel a run.** `labeled` has to stay a trigger, for `full-tests`. Any other label gets
  a concurrency group of its own and skips `plan`, so `pytest` is skipped as well and the pipeline ignores it.
- **`main`: every push has its own run, never cancelled.** Each run compares with `github.event.before`; cancelling one
  would leave its paths untested. If that commit can't be found, everything but `slow` runs. A merge is a push too:
  that run tests the merged result, so a PR needn't be brought up to date before merging.
- **The pipeline's merges aren't tested on `main` until the night.** They use `GITHUB_TOKEN`, whose pushes start no
  workflow. Their PR was green, so this is accepted.
- **The budget** (`BUDGET_S = 300`) applies to each job of a selection and to local runs, by the same code. Full runs
  have none, only the job's time limit. Over it, in order: add a job to the tier in `TIERS`; at the cap, select
  better or make the slowest tests faster. Never raise it. The cap, `MAX_JOBS = 14` for a full run's matrix, leaves room
  under GitHub's 20 for `plan`, `client`, `lint` and an issue-pipeline run.
- **Two workers per browser job.** Four tests (`test_while_the_ai_thinks`, `test_a_dim_cave_and_a_fireball_in_chromium`,
  `test_brighter_flames_drawn_in_chromium`, `test_a_blast_lights_far_in_chromium`) fail under load and pass alone. If
  two workers aren't quiet enough, use one worker and more jobs, within the cap, not a retry.
- **Locally: `--touched`.** The changed `tests/test_*.py` files, plus `tests/test_<module>.py` for each changed module
  that has one; more files can be named after it. Kept this simple on purpose: nearly every test imports the engine, so
  following imports would select everything. `--run` without it still runs the whole selection.
- **Forks.** The workflow uses `pull_request`, never `pull_request_target`: no secret, a read-only token. It declares
  `contents: read` (plus `actions: read` where `plan` asks for the last nightly run) and checks out without keeping
  credentials. A PR's caches can't be read by `main`, and durations are saved only on `main`. What remains is runner
  slots, hence the approval setting. **A fork's green check proves nothing by itself:** the PR carries its own copy of
  the workflow, so the owner reads the diff before merging. The pipeline never merges a fork's PR.

## Risks / Trade-offs

- [Every PR waits for GitHub, and stops when Actions is down] → the whole selection can still be run locally, tier by
  tier with `--job`, and the user can decide to merge on that.
- [A failure only on Linux costs a round trip] → the log names the test and the job, and `--job` repeats it.
- [Durations from full runs overstate the few tests that check every item only with `--full`] → slightly uneven jobs.
- [A test whose id changes between jobs breaks the split] → xdist already refuses that within a job; a test compares the
  union of the groups with the whole.

## Migration Plan

1. The change's own PR runs the new workflow, since a PR uses its own copy: it is the first real test,
   and it merges on its own green `pytest`.
2. After the merge: dispatch the workflow once on `main` to record the first durations, and the user changes the
   approval setting. The `ci` label can be deleted.
3. To go back: revert the PR.

## Open Questions

None. The user chose the gate, the triggers, the runs on `main` and the approval setting on 2026-12-26.

## What changed in practice

- **The times**, in seconds, of the first PR run (51963289424) and of the full suite dispatched on the branch
  (51963288816), both on 2026-12-26 and split by count, with no durations recorded yet. "Tests" is the test step, "job"
  adds the setup.

  | Job | PR: tests | PR: job | Full: tests | Full: job |
  |---|---|---|---|---|
  | plan | | 7 | | 10 |
  | core 1/4 | 102 | 115 | 128 | 140 |
  | core 2/4 | 81 | 96 | 108 | 122 |
  | core 3/4 | 78 | 91 | 84 | 99 |
  | core 4/4 | 115 | 127 | 87 | 102 |
  | web 1/5 | 53 | 88 | 60 | 202 |
  | web 2/5 | 52 | 89 | 50 | 81 |
  | web 3/5 | 73 | 109 | 62 | 94 |
  | web 4/5 | 43 | 91 | 40 | 71 |
  | web 5/5 | 66 | 108 | 45 | 88 |
  | slow 1/2 | | | 106 | 120 |
  | slow 2/2 | | | 125 | 141 |
  | client | not asked for | | | 26 |
  | pytest | | 4 | | 3 |

  `TIERS` stays as designed. The parts held 6,707 core, 135 `web` and 52 `slow` tests, all there are, with none
  skipped; the four tests that fail under load passed in both runs with two workers.
- **`lint` changed a little.** Its own concurrency group is gone, and it skips the labels that start no tests. With the
  group, a label or a second push to `main` would have cancelled the lint job of a run going on, and GitHub would have
  called that whole run cancelled: the issue pipeline merges only after a run that succeeded.
- **`pytest` has `actions: read` too**, to name the failed matrix jobs: `needs` gives one result for the whole matrix.
  The verdict doesn't depend on that call.
- **Merging the durations** counts only what differs from the last record: a job stopped before its end leaves the
  record as it was given, which must not undo the other jobs' new times.
- **`--full` without a job** is now the full suite, not the selection with every item.
- **After the merge.** The full suite dispatched on `main` (51964554933) passed and recorded 6,894 durations. Its test
  steps, in seconds: core 72, 71, 118, 77; web 58, 46, 68, 39, 55; slow 92, 199.
- **The merge's own run on `main` (51964526306) failed** on two browser tests that read the page one frame early:
  `test_the_log_on_the_whole_screen_in_chromium` before the log's lines were painted, `test_sharp_in_chromium` before
  the 3D view placed its name tags. Both had passed in the runs before, and now wait for what they read. They aren't
  among the four that fail under load, so the browser jobs keep two workers.
