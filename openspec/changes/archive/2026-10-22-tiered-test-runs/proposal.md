## Why

The full suite has grown to 2556 tests and about 38 minutes of test time. That's 6.5 minutes of wall time with 16
local workers, and 14–22 minutes on CI's runner for this private repo. Measured on 2026-10-22:

| Area | Test time | Share |
|---|---|---|
| Editor UI tests (`test_editor*.py`) | ~21 min | 55% |
| Fight-screen UI tests (`test_fight.py` and the other files that run `FightApp`) | ~9 min | 22% |
| Slow statistical and exhaustive tests (crowd seeds, simulations, the rating ladder, search) | ~6.5 min | 17% |
| Everything else (about 2000 engine, CLI, layout and data tests) | ~2 min | ~5% |

Four "browsing every X changes nothing" editor tests take 3 minutes between them, one of them 90 s. 407 tests take
1 s or more, for 89% of the time. Locally the run is 6.5 minutes where the work would fit in about 2.5, because
xdist's default scheduling leaves the long tests to finish last on a few workers.

Every PR pays for all of it, whatever it touches: a data-only or docs-only PR waits as long as an engine change. As
the work moves to writing content, that's most PRs.

## What Changes

- **Cheaper runs, same coverage.**
  - pytest-xdist runs with `--dist worksteal` (an idle worker takes queued tests from a busy one) everywhere the suite
    runs with `-n`: CI, the docs, the implementer.
  - The "browsing every action / character / map / scenario changes nothing" tests and the legend browse test check a
    fixed sample of their items by default. With `--full` they check every item.
- **Tests are tagged by kind:**
  - `tui_editor`: the test runs `EditorApp`;
  - `tui_fight`: the test runs `FightApp`, or another app or screen of the fight screen;
  - `slow`: statistical or exhaustive tests over a few seconds (simulation brawls, the ladder rating, the extra crowd
    seeds, search crowds).

  A guard enforces the UI markers: a test that starts an app without the matching marker fails, naming the marker it
  needs.
- **What each run includes.** A script, `tests/select.py`, turns a list of changed paths into the pytest selection.
  It is tested, and CI and the implementer both use it. Every PR runs:
  - **always**, the core: everything that isn't `tui_*` or `slow`. That's about 2 minutes of test time, and it
    includes the data validity checks and the manual checks;
  - **the editor UI tests** when the PR touches the editor or what it shows: `editor.py`, `ui/editor_*`, the engine's
    `schema`, `balance`, `tilesets`, `vocab` and `paths`, the editor tests, or the shared test machinery;
  - **the fight-screen UI tests** when it touches the fight screen or the engine behind it: `fight.py`,
    `ui/fight_*`, `ui/mapview.py`, the engine's `resolve`, `ai`, `objectives`, `schema`, `vocab`, `tilesets` and
    `paths`, the fight tests, or the shared test machinery;
  - **both** for any other `src/` file, or for `pyproject.toml` and `uv.lock`, which is the safe default.

  Data-only and docs-only PRs run the core only.
- **The full suite** (`pytest -n auto --dist worksteal --full`: every marker, every item) runs:
  - nightly on `main`, but only when `main` has a commit the last nightly run didn't test; a quiet night ends at once;
  - on manual dispatch;
  - on a PR labelled `full-tests`.

  Nothing runs on a push to `main`. A failure is seen the night after the change, even when the PR's selection didn't
  include the failing test.
- **The implementer** runs `tests/select.py` on its branch's diff instead of the whole suite. It adds `--full` when the
  change touches the engine's rules or the AI, or when its tasks ask for it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `test-suite`: test markers and their guard, the selection by changed paths, sampled exhaustive tests, and the full
  runs.

## Impact

- `pyproject.toml`: the markers, and the `--full` option through `tests/conftest.py`.
- `tests/conftest.py`: the marker guard and `--full`.
- Test files: markers added (module-level `pytestmark` where a whole file is UI or slow, and per class or test
  elsewhere). The browse tests are sampled. Assertions are unchanged.
- `tests/select.py` (new) and `tests/test_select.py` (new).
- `.github/workflows/tests.yml`: the PR job runs the selection, or the full suite with the `full-tests` label; a
  nightly full-run job that skips when nothing changed, plus dispatch; `--dist worksteal`. The lint job is unchanged.
- `.claude/agents/change-implementer.md`, CLAUDE.md, `docs/dev/testing.md`, `openspec/config.yaml`: how to run the
  tests.
