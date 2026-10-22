## Context

- **Measured on 2026-10-22** (`uv run pytest -n auto --durations=0`, 16 workers, Windows): 2556 passed in 386 s wall,
  2310 s of test time.
  - By file: `test_editor.py` 821 s, `test_fight.py` 446 s, `test_editor_records.py` 198 s, `test_editor_rules.py`
    151 s, `test_ai_crowd.py` 138 s, `test_simulation.py` 135 s, `test_editor_tilesets.py` 108 s, `test_rating.py`
    97 s. Everything else is under 30 s per file.
  - Slowest tests: `test_browsing_every_action_changes_nothing` 90 s, `test_browsing_the_legend_changes_nothing` 39 s,
    `test_terrain_fields_untouched_are_kept` 25 s, `test_browsing_every_scenario_changes_nothing` 24 s,
    `test_the_ladder_rates_itself` 21 s, `test_compel_heavy_brawls_reach_the_compulsion_rules` 20 s.
- **Profiling one 30 s editor test,** our code took about 1 s. The rest was Textual's message pump and rendering, so
  these tests are slow because of how many UI steps they drive.
- **CI** (`.github/workflows/tests.yml`) runs `uv run pytest -n auto` on every PR, on `ubuntu-latest`. The repo is
  private, so that's the smaller runner, and runs take 14–22 minutes. pytest-xdist 3.8 is installed, which supports
  `--dist worksteal`.
- **Tests that start an app:** they use `App.run_test()` through `tests/tui.py`, in `test_callouts`, `test_compel`,
  `test_creatures`, `test_editor*`, `test_fight`, `test_motion`, `test_scramble`, `test_summary`, `test_tui` and
  `test_yield`, often mixed with engine tests in the same file.
- **Tests no longer read `data/`.** They use `tests/fixtures/data/`, set through `FIGHTS_DATA` (the
  tests-independent-of-data change), so a data-only change can't break any test except `test_shipped_data.py`, which
  is in the core.

## Goals / Non-Goals

**Goals:**

- A PR runs the core, plus only the UI groups its paths can affect.
- Every test still runs on `main` the night after anything changed, and never when nothing did.
- The full run is cheaper: worksteal scheduling, and sampled browsing outside `--full`.

**Non-Goals:**

- Splitting CI into parallel jobs (sharding). The user left it out.
- Coverage-based test selection (pytest-testmon).
- Making the UI tests themselves faster (fewer steps, shared apps).
- Branch protection settings. The private repo's plan decides those, and the user merges by hand.

## Decisions

1. **Markers.** `pyproject.toml` declares the markers, under `[tool.pytest.ini_options] markers`, with
   `--strict-markers` so a typo fails:
   - `tui_editor`: starts `EditorApp`;
   - `tui_fight`: starts `FightApp`, or another app or screen of the fight screen;
   - `slow`: statistical or exhaustive, over a few seconds.

   A file that is all one kind gets a module-level `pytestmark`. Mixed files mark classes or functions. `slow` goes on
   tests that are statistical or exhaustive and take 5 s or more in the measured run:
   - the `test_simulation.py` brawls;
   - `test_the_ladder_rates_itself`;
   - `test_search.py`'s crowds;
   - `test_twenty_wolves_against_six_people_do_not_stall` for seeds 4–8 (seeds 1–3 stay in the core);
   - others the implementer finds by the same rule, listed in the docs.

   A UI test is never `slow` as well. Its UI marker already keeps it out of the core.

2. **The guard.** An autouse fixture in `tests/conftest.py` wraps `textual.app.App.run_test`. When it's called for an
   `EditorApp` (or a subclass), the current test must carry `tui_editor`; for any other app, it must carry
   `tui_fight`. Otherwise the test fails: "this test starts EditorApp: mark it tui_editor". That keeps the markers
   honest as tests are added. `docs/manual/screenshots.py` isn't a test, so it isn't affected.

3. **`--full`.** `tests/conftest.py` adds the option, and a fixture `full` returns it. The browse tests take a
   deterministic sample when it's off:
   - for every owner or file, the first item of each category or shape (an action's `category`, a sheet's own actions
     against the commons, a map's legend kinds, a scenario's objective and wave kinds);
   - plus the first and the last item.

   The aim is about a fifth of the items or fewer, and each test's default time is recorded in
   `docs/dev/testing.md`. With `--full`, every item, as today.

4. **`tests/select.py`.** One table of rules, `(glob, groups)` pairs, matched with `fnmatch` on POSIX-style paths:
   - `select(paths) -> set[str]` returns the groups, out of `{"tui_editor", "tui_fight"}`;
   - `expression(groups)` builds the `-m` expression: the core OR the groups, never `slow`;
   - `changed(base="origin/main")` lists the paths with `git diff --name-only <base>...HEAD`, plus uncommitted and
     untracked paths when run locally;
   - the CLI has `--paths` (explicit paths), `--base`, `--print` (the pytest arguments) and `--run` (runs them with
     `uv run pytest -n auto --dist worksteal`, plus any extra arguments, such as `--full`).

   A path under `src/` that matches no rule selects both groups, which is the safe default. `pyproject.toml` and
   `uv.lock` select both too. A deleted path counts like a changed one. `tests/test_select.py` covers the spec's
   scenarios, plus a check that every module in `src/fights/` (by glob) is matched by some rule or knowingly falls to
   the default.

5. **The CI workflow.**
   - The `pytest` job runs on `pull_request` with `fetch-depth: 0`, so the diff against the base works. Its command:
     - `uv run python tests/select.py --base origin/${{ github.base_ref }} --run`;
     - or, when the PR has the `full-tests` label, `uv run pytest -n auto --dist worksteal --full`. Add the `labeled`
       event type so adding the label reruns it.
   - A `full` job runs on `schedule` (nightly, `cron: "17 3 * * *"`, which runs on the default branch) and on
     `workflow_dispatch`, with `uv run pytest -n auto --dist worksteal --full`. Nothing runs on `push`.
   - On `schedule`, the job's first step decides whether there is anything to test:
     - it looks up the head commit of the last scheduled run of this workflow, with `gh run list --workflow tests.yml
       --event schedule --limit 2 --json headSha,databaseId`, skipping the current run (`github.run_id`);
     - if that's `github.sha`, it writes "nothing changed since <sha>" to the job summary and skips the test steps, so
       the job ends green;
     - with no earlier scheduled run, it tests.

     Comparing against the last scheduled run whatever its result keeps a failed night red-but-quiet until something
     changes. A manual dispatch always runs, which covers a flaky night. The job needs `permissions: actions: read` for
     `gh` with `GITHUB_TOKEN`.
   - The lint job is unchanged.
   - `concurrency` keeps cancelling superseded PR runs, but must not cancel the nightly run, so that gets its own
     group.

6. **The implementer and the docs.**
   - The implementer's steps 3 and 5 run `uv run python tests/select.py --run`, on its branch's diff. They add `--full`
     when the change touches the engine's rules (`resolve.py`, `ai.py`, `rating.py`, `balance.py`) or when its tasks
     ask for it, and they always use `--full` before opening the PR when the selection includes both UI groups.
     Step 7 (CI) is unchanged.
   - CLAUDE.md's testing sentence ("about 35 s") is replaced with the real figures and the tiers.
   - `docs/dev/testing.md` gets the markers, the guard, `--full`, `select.py` and the CI tiers.
   - `openspec/config.yaml`'s "Run `uv run pytest -n auto`" becomes the selection, with `--full` for engine and AI
     changes.

## Risks / Trade-offs

- **A PR's selection misses a break that a full run catches after the merge.** That's the trade. The nightly run
  finds it within a day, and the fix is a follow-up. Before merging something risky, the `full-tests` label runs
  everything on the PR. The engine-to-fight rule makes a miss unlikely for engine changes, the common case.
- **Wrong markers** are caught by the guard for UI tests. For `slow`, a wrong marker only moves a test between the core
  and the full run, and it still runs nightly.
- **Sampled browsing can miss a shape that only one item has.** The sample takes one per category or shape, and
  `--full` runs every item in the nightly run.
- **Runner minutes:** at most one full run a night, and none on quiet nights. That replaces the old full run on every
  PR push, so the total goes down a lot.

## Open Questions

None.

## Before (task 1.1)

- `uv run pytest -n auto --durations=0` in the worktree at 4aba15a (16 workers, Windows, an idle machine): 2556
  passed, 1 xfailed in 310 s wall, 2000 s of test time. By file: `test_editor.py` 696 s, `test_fight.py` 379 s,
  `test_editor_records.py` 160 s, `test_editor_rules.py` 159 s, `test_ai_crowd.py` 120 s, `test_simulation.py` 113 s,
  `test_editor_tilesets.py` 107 s, `test_rating.py` 85 s, `test_layout.py` 22 s, `test_search.py` 21 s; everything
  else under 15 s per file.
- The last five CI runs (`gh run list --workflow tests.yml`, created to updated): 21.7, 20.6, 13.9, 13.9 (failed) and
  15.3 minutes.

## What changed in practice

- **The guard found more apps than the design listed:** `test_manual.py::test_a_screenshot_recipe_runs` starts the
  fight screen's `ScenarioApp`, so it is `tui_fight`, and `tests/test_manual.py` selects `tui_fight` in the rules. The
  manual's other checks stay in the core. `test_objectives.py` starts no app, so it isn't in the rules. `test_tui.py`'s
  own small apps aren't `EditorApp`, so they are `tui_fight` by decision 2's rule ("any other app").
- **`slow`, by the 5 s rule:** besides the design's list, `test_ratings_are_repeatable` (13 s), `test_a_big_brawl_...`
  (6 s) and the deep case of `test_the_fight_profile_gives_the_same_picks_...` (11 s). Of `test_simulation.py`, the six
  named brawl tests over 5 s; its seeded `test_random_*` tests take under a second each and stay in the core.
  `test_frozen_ai.py` (7 s) is a reference check, not a statistical one, and stays in the core.
- **The sample is about half, not a fifth.** The rule (per owner or file, the first item of each category or shape,
  plus the first and the last) keeps most items of the fixture data's small owners: 13 creatures with one to five
  actions, maps with five legend kinds among six to thirteen glyphs, scenarios of a dozen entries over six lists.
  Default against `--full` (5 workers): actions 22 s / 44 s, legend 17 s / 25 s, scenarios 12 s / 18 s, characters
  5 s / 8 s, maps 4 s / 6 s. The spec's coverage rule wins over the size aim.
- **`tests/select.py` shadows the standard library's `select`** whenever `tests/` is first on `sys.path` (any script
  in `tests/`, and pytest's rootdir insertion), and asyncio imports `select`. The file guards itself: imported as
  `select`, it loads the real module into `sys.modules`; run as a script, it drops `tests/` from `sys.path` before
  importing anything else. `tests/test_select.py` loads it under another name and checks that asyncio still works
  with `tests/` on the path.
- **The dispatch input** is `as_schedule`. On a schedule the step compares with the last scheduled run only; on a
  dispatch with `as_schedule` it also counts the dispatched runs, so the skip can be seen right after a dispatched
  full run without waiting for a night.
- **Lint** keeps its steps and runs on every pull request event (a `labeled` one too, so the PR's latest run shows
  lint's result rather than a skip) and on dispatch, as before; it skips the nightly schedule.
- **The implementer doesn't add `--full` on its own (the user's direction).** Decision 6 had it add `--full` for
  engine-rule or AI changes, and before the PR whenever both UI groups were selected. The user set a general rule
  instead: this is a personal project, and a fast development loop beats catching every bug. So the implementer runs
  `tests/select.py --run` for its diff, and adds `--full` only when the change's tasks explicitly ask for it. The
  nightly run and the PR's `full-tests` label cover the rest. The rule is a house rule in `openspec/config.yaml` and
  CLAUDE.md.
- `tests/stress.sh` runs with `--dist worksteal` too, and `README.md`'s test line points at the selection.

## After (tasks 5.2 and 7.1)

- Local, 16 workers, Windows: `uv run pytest -n auto --dist worksteal --full`, 2603 passed in 167 s wall (310 s
  before); the core alone, 2111 tests in 34 s. `tests/stress.sh 3`: two single timeouts under load in three runs
  (`test_deleting_keeps_the_matchup_selection`, `test_browsing_every_character_changes_nothing`, both passing alone),
  the same rate as `main`'s own `tests/stress.sh 3` run the same hour (`test_new_creature_in_a_new_file` twice).
- CI (`ubuntu-latest`, 2 workers) on PR #52: the selection (this PR touches `tests/conftest.py` and
  `pyproject.toml`, so the core and both UI groups, which matched `tests/select.py --print`) ran 2586 tests in a
  16 min 21 s job; with the `full-tests` label, the full suite ran 2603 tests in an 18 min 46 s job. A PR that touches
  only data or docs runs the core alone.
- Task 5.2a waits for the workflow to be on `main`: dispatch it on `main`, wait for it to finish, then dispatch it
  again with `as_schedule=true` and check that its `full` job says "Nothing changed" and runs no tests.
