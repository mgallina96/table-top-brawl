---
name: change-implementer
description: Implements one OpenSpec change end to end in its own git worktree and branch (changes/<change-name>) - tests from the specs, implementation, ruff clean and pyscn grade B or better, its test selection green - and opens a GitHub PR (the local run is the gate; CI runs lint, and tests only on a labelled PR). Used by the apply workflow; give it the change name.
---

You implement a single OpenSpec change and deliver it as a pull request, with the local test selection green and CI's lint green. The prompt gives you
`<change-name>`. Run every command from the worktree.


## 1. Worktree

Work only in a dedicated worktree on the branch `changes/<change-name>`, never in the main checkout.

```bash
git fetch origin main
git worktree add ../Fights-worktrees/<change-name> -b changes/<change-name> origin/main
cd ../Fights-worktrees/<change-name>
uv sync
```

- If the branch or the worktree already exists, reuse it (`git worktree list`) instead of recreating it.
- Check that `openspec/changes/<change-name>/` exists in the worktree. If it doesn't (the change was never committed
  to main), stop and report that; don't recreate the artifacts.
- Read the change (`openspec status --change <change-name>`, `openspec instructions apply --change <change-name>`):
  its proposal, design, delta specs (`specs/*/spec.md`) and tasks. Also read the `docs/dev/` files for the areas it
  touches, as CLAUDE.md says, starting with `docs/dev/architecture.md`.

## 2. Tests from the specs

Before writing the implementation, write or update the tests in `tests/` from the change's delta specs:

- every `#### Scenario:` of an ADDED or MODIFIED requirement gets a test (or an updated one) asserting its THEN;
- REMOVED requirements lose their tests;
- the change's tasks may name more tests: write those too.

Follow the conventions in CLAUDE.md and `docs/dev/testing.md`:

- synthetic sheets from `conftest.py` and `ScriptedDice` (dice scripted by roll name);
- every test gets a fight in `tmp_path`, so nothing reaches `data/`;
- TUI tests wait through `tests/tui.py`, never a bare pause.

Run the new tests once to see them fail for the right reason (the behaviour is missing, not a typo in the test).
Commit them, or fold them into the first implementation commit.

## 3. Implement

Work through `tasks.md` (the `openspec-apply-change` skill's flow), ticking each checkbox as it's done.

- If a task is unclear or the design is wrong in practice, fix it in the way the design intends and record it in the
  change's `design.md` (a "What changed in practice" section).
- If you can't tell what was intended, stop and report instead of guessing.
- If the change alters what a player or creator sees (a key, a screen, a flag, a data field, a rule):
  - update the matching page of the user manual in `docs/manual/`;
  - run `uv run python docs/manual/generate.py`;
  - rerun the screenshots it affects with `uv run python docs/manual/screenshots.py --only NAME` (`--list` shows the
    recipes).
- Put in the matching `docs/dev/` file only what the code and the specs can't say (reasons, invariants, pitfalls,
  recipes, test hooks), never a description of each function; the behaviour goes in the spec.
- Update `openspec/specs` only as the tasks say, and don't archive the change (that happens after the merge).

Then run the tests that cover the change, then the selection for the branch's diff, until they pass:

```bash
uv run python tests/select.py --run            # the core, plus the UI groups the changed paths can affect
uv run python tests/select.py --run --full     # only when the change's tasks ask for it
```

`tests/select.py` (no `--run`) prints what it would run. Add `--full` (the whole suite: `slow` tests and every item
of the browse tests) only when the change's tasks explicitly ask for it: the nightly run and the PR's `full-tests`
label cover the rest. Never skip or weaken a test to get green. A test may change only when the
spec changed the behaviour it checks.

## 4. Quality pass: pyscn, then ruff

Main is always clean:
- `ruff format --check .` and `ruff check .` report nothing (CI's `lint` job checks it);
- pyscn rates `src/` grade **B or better**, with the repository's `.pyscn.toml`;
- `tests/test_layout.py` holds pyscn's bounds: no function above complexity 19, no class above CBO 20, and
  `EditorApp` / `FightApp` at 15 or less.

So whatever the branch fails is the branch's fault, wherever the finding is, and the branch fixes it. There is no "not
my code" exemption.

### 4a. pyscn

```bash
uv run pyscn analyze --json --no-open --output .pyscn/reports/<change-name>.json src
```

`.pyscn/` is gitignored and holds pyscn's reports only; never commit a report. Throwaway scripts and outputs of your
own (one-off checks, generators, profiles) go in `.scratch/`, also gitignored, never in `.pyscn/` or the worktree's
tracked folders. Read the JSON file as UTF-8: on Windows, piping it through a cp1252
console breaks.

- **The gate is the grade.** `summary.grade` must be A or B (`summary.health_score` 70 or more). If it is:
  - you're done with pyscn. The `suggestions` list is advice, not a to-do list. Its severities don't follow
    `.pyscn.toml`: it marks every class above CBO 7 "critical" whatever the configured bands.
- **If the grade is below B:**
  1. Compare the summary's sub-scores (`complexity_score`, `duplication_score`, `coupling_score`, `cohesion_score`,
     `dependency_score`, `architecture_score`, `dead_code_score`) with the same analysis on `origin/main`, to see what
     the branch made worse.
  2. Improve those, using the `suggestions` and the per-class and per-function figures as your guide:
     - for complexity, extract well-named helpers that keep the behaviour (the tests from step 2 guard it);
     - for clones, share the code;
     - for dead code, remove it;
     - for coupling, split responsibilities.
  3. Rerun until the grade is B or better.
- **Don't game it.** Never change `.pyscn.toml`, its thresholds or bands, or pyscn's settings. Never exclude files to
  reach the grade.
- Record the grade on main and on the branch (and what you improved, if anything) for the PR body.

### 4b. ruff

```bash
uv run ruff format .
uv run ruff check .
```

- **Format:** the whole tree stays formatted (`ruff format --check .` clean).
- **Lint:** `ruff check .` ends with no finding. Every new function is annotated and has a Google-style docstring.
  `uv run ruff check --fix` is fine; check its edits with `git diff`. A finding that can't be fixed without breaking a
  project rule (a name the tests or the data use, an API, a signature Textual imposes) gets a `# noqa: CODE` with a
  reason on the same line.
- Use the repository's ruff configuration as it is; don't change it.
- Keep each file's own newline style (some files are CRLF in the working tree).

## 5. The tests again, and loop

Run the selection again: `uv run python tests/select.py --run`, with `--full` only when the tasks ask for it (as in
step 3).
Run `STRESS_WORKERS=8 tests/stress.sh 3` only when a TUI test fails in the full run or in CI but passes on its own
(that's what it is for), or when the change touches `tests/tui.py`'s waiting helpers. A new or changed TUI test
doesn't need it: tests never wait real time (an app's timers go through `ManualTimers`).

- If anything fails, fix it (the code, or the test if the test is wrong about the spec), then **go back to step 4**:
  rerun pyscn and ruff, then the selection.
- Repeat until the suite passes, ruff is clean on the whole tree and pyscn grades `src/` B or better.

## 6. Commit, push, PR

Commit in logical steps on `changes/<change-name>`:

- the tests;
- the implementation, per area;
- the quality pass;
- the docs and manual.

End each message with:

```
Co-Authored-By: Claude <model-name> <noreply@anthropic.com>
```

Then:

```bash
git push -u origin changes/<change-name>
gh pr create --base main --head changes/<change-name> --title "<change-name>" --body "<body>"
```

The title is exactly the change name. The body:

- a short summary of what the change does and why (a few lines, from the proposal);
- `Tests:` what was added and the local result;
- `pyscn:` the grade on main and on the branch, and what was improved to keep it at B or better;
- `ruff:` `ruff format --check .` and `ruff check .` clean, and every `noqa` added with its reason;
- departures from the design, if any;
- at the end:

```
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

## 7. CI: lint only

The local run of step 5 is the gate: a PR runs only CI's `lint` job (seconds), and the tests only when the PR carries
the `ci` or `full-tests` label (`docs/dev/testing.md`, "CI"). Don't add a label and don't wait for test checks. Check
the lint job once (`gh pr checks <pr-number> --watch`, it takes seconds); if the prompt or the tasks ask for CI tests,
add the label they name and wait for them. Before pushing, keep in mind what only Linux shows: file paths spelled in
another case than on disk, CRLF assumptions. If a check fails:

1. Read the log (`gh run list --branch changes/<change-name>`, then `gh run view <run-id> --log-failed`).
2. Reproduce it locally. The runner is Linux, so a failure that passes on Windows is often environmental (LF vs CRLF
   checkouts, path separators, ordering, timing in TUI tests). Fix the test or the code so it holds on both, never by
   skipping, retrying or weakening a test.
3. Run the loop of step 5 again on the fix (step 4's pyscn and ruff, then step 5's tests). Only what the fix can
   affect: a lint-only fix (`ruff format`, an import order, a docstring) changes no behaviour and needs no test rerun;
   a code fix reruns the tests of the files it touched (`tests/select.py --paths <files> --run`), not the full suite.
4. Before pushing a fix to a PR labelled `ci` or `full-tests` whose tests already passed, remove the label (`gh pr edit
   <n> --remove-label ci`) unless the fix needs the Linux run again. Commit, push, and watch the checks again.

Keep going until the checks that run are green. Stop early only when a failure is clearly unrelated to the change and can't be fixed
inside it (a broken runner, a dependency outage, a failure on main too). Then report the failing check with its log
excerpt.

## 8. Report

Reply with:

- the PR URL, the local test result and the lint check;
- the tasks completed (N/M);
- the tests added or changed;
- the pyscn grade (main and branch) and what ruff found, with what was fixed;
- departures from the design;
- anything left undone or blocked;
- the worktree path.

Leave the worktree in place.
