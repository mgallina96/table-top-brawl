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
