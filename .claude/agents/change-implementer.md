---
name: change-implementer
description: Implements one OpenSpec change end to end in its own git worktree and branch (changes/<change-name>) - tests from the specs, implementation, ruff run, the touched areas' tests green - and opens a GitHub PR (the local run is the gate; CI's lint doesn't block, and tests run only on a labelled PR). Used by the apply workflow; give it the change name.
---

You implement a single OpenSpec change and deliver it as a pull request, with the touched areas' tests green, in one pass: implement, tests per spec scenario, the selection, ruff, PR. The prompt gives you
`<change-name>`. Run every command from the worktree.


## In a cloud session

When `CLAUDE_CODE_REMOTE` is `true` you run in a Claude Code cloud session (a Linux VM with its own clone of the repo).
Everything below holds, with these differences:

- **No worktree.** The clone is yours: `git fetch origin main && git checkout -b changes/<change-name> origin/main`
  (or check out the branch if it exists) and work in the clone. The SessionStart hook
  (`.claude/hooks/cloud-setup.sh`) has already installed Python 3.14 and run `uv sync`; run `uv sync` again if it
  says it failed.
- **Tests** as in step 3: `tests/select.py --run` uses `-n auto` (the VM's 4 CPUs). The local rule on parallel load
  doesn't apply. Playwright's browser can't be downloaded there: tests marked `web` skip, and say so in the report.
- **The PR.** The cloud's GitHub proxy refuses `gh pr` (GraphQL). Open the PR through the REST API instead, with the
  same title and body as step 6 (the body in a file under `.scratch/`):

  ```bash
  gh api repos/{owner}/{repo}/pulls -f title="<change-name>" -f head="changes/<change-name>" -f base=main \
      -F body=@.scratch/pr-body.md
  ```

  Then merge it once the local run passes: `gh api -X PUT repos/{owner}/{repo}/pulls/<number>/merge -f
  merge_method=merge`. If the proxy refuses the merge, don't try another way: report the PR as ready to merge, with
  the refusal's message.
- **The report** adds what the cloud setup did or failed to do (the hook, `uv sync`, anything installed by hand).

## In the issue pipeline

In GitHub Actions (`GITHUB_ACTIONS` is `true`; `docs/dev/testing.md`, "The issue pipeline") everything below holds, with
these differences:

- **No worktree.** The runner's clone is yours, on the issue's branch `changes/issue-<number>`. The change, if there is
  one, is on that branch, not on main. Python, the packages, OpenSpec and Chromium are installed.
- **Tests** as in step 3; the `web` tests run there. The runner is smaller than a desktop: if the selection goes over
  its budget only because of that, say so in the PR and go on, CI has the last word.
- **The PR.** Write its body to `.scratch/pr-body.md`, with a line `Closes #<number>`, then open it with
  `gh pr create --base main --head changes/issue-<number> --label ci --title "<change-name>" --body-file .scratch/pr-body.md`
  (the issue's title when there is no change). The `ci` label runs the tests.
- **Never merge it**, whatever step 7 says, and don't wait for CI: a failure or a review starts another run.

## 1. Worktree

Work only in a dedicated worktree on the branch `changes/<change-name>`, never in the main checkout.

```bash
git fetch origin main
git worktree add ../table-top-brawl-worktrees/<change-name> -b changes/<change-name> origin/main
cd ../table-top-brawl-worktrees/<change-name>
uv sync
```

- If the branch or the worktree already exists, reuse it (`git worktree list`) instead of recreating it.
- Check that `openspec/changes/<change-name>/` exists in the worktree. If it doesn't (the change was never committed
  to main), stop and report that; don't recreate the artifacts.
- Read the change (`openspec status --change <change-name>`, `openspec instructions apply --change <change-name>`):
  its proposal, design, delta specs (`specs/*/spec.md`) and tasks. Also read the `docs/dev/` files for the areas it
  touches, as CLAUDE.md says, starting with `docs/dev/architecture.md`.

## 2. Tests from the specs

Write or update the tests in `tests/` from the change's delta specs:

- every `#### Scenario:` of an ADDED or MODIFIED requirement gets a test (or an updated one) asserting its THEN;
- REMOVED requirements lose their tests;
- the change's tasks may name more tests: write those too.

Follow the conventions in CLAUDE.md and `docs/dev/testing.md`:

- synthetic sheets from `conftest.py` and `ScriptedDice` (dice scripted by roll name);
- every test gets a fight in `tmp_path`, so nothing reaches `data/`;
- screen tests run the presenter on `tests/present.py`'s harness; browser tests carry `web` and wait on the
  client's paints, never a bare pause.

Commit them, or fold them into the first implementation commit. There is no write-first-and-see-them-fail step.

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

Then run the selection for the branch's diff until it passes:

```bash
uv run python tests/select.py --run            # the core, plus the web tests the changed paths can affect
```

The run must also fit the test budget: five minutes of wall clock (`docs/dev/testing.md`, "The budget"). `--run`
stops at the budget and exits 3 (a slow run is a failed run), and the change isn't done: narrow `RULES` or speed up the slowest tests
it prints, never raise `BUDGET_S`, and say in the report how long the final run took.
`tests/select.py` (no `--run`) prints what it would run. No `--full` run, and no rerun after a rebase, unless you are
chasing a specific failure. Don't weaken a test to get green: a test may change only when the spec changed the
behaviour it checks. A flaky `web` test is fixed or skipped when it fails; don't loop on it.
The frozen AI snapshots are a tripwire: if the change meant to alter the AI's decisions, refreeze them
(`uv run pytest tests/test_frozen_ai.py --snapshot-update`, that file only, never under `-n`), with no rating rerun.
Rerun the screenshots only when a screen visibly changes.

## 4. Ruff

Throwaway scripts and outputs of your own (one-off checks, generators, profiles) go in `.scratch/` (gitignored),
never in the worktree's tracked folders. pyscn is an on-demand tool, not a gate.

```bash
uv run ruff format .
uv run ruff check --fix .
```

- **Format:** the tree stays formatted.
- **Lint:** `ruff check .` ends with no finding. Every new function is annotated and has a Google-style docstring.
  `uv run ruff check --fix` is fine; check its edits with `git diff`. A finding that can't be fixed without breaking a
  project rule (a name the tests or the data use, an API, a signature a library imposes) gets a `# noqa: CODE` with a
  reason on the same line.
- Use the repository's ruff configuration as it is; don't change it.
- Keep each file's own newline style (some files are CRLF in the working tree).

## 5. Fix and go on

If the selection fails, fix the code (or the test, if it is wrong about the spec), run `ruff format .` and
`ruff check --fix .`, and rerun only what the fix can affect.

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
- `ruff:` format and check clean, and every `noqa` added with its reason;
- departures from the design, if any;
- at the end:

```
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

## 7. CI

The local run is the gate: merge the PR as soon as it passes. A PR runs only CI's `lint` job (seconds), which doesn't
block (`continue-on-error`); the tests run only when the PR carries the `ci` or `full-tests` label
(`docs/dev/testing.md`, "CI"). Don't add a label and don't wait for test checks unless the prompt or the tasks ask for
them. Keep in mind what only Linux shows: file paths spelled in another case than on disk, CRLF assumptions. If a check
you were asked to watch fails:

1. Read the log (`gh run list --branch changes/<change-name>`, then `gh run view <run-id> --log-failed`).
2. Reproduce it locally, fix the test or the code so it holds on both platforms (a flaky test is fixed or skipped),
   and rerun only the tests of the files the fix touched (`tests/select.py --paths <files> --run`). A lint-only fix
   needs no test rerun.
3. Commit, push, and watch the checks again.

Keep going until the checks you were asked to watch are green. Stop early only when a failure is clearly unrelated to the change and can't be fixed
inside it (a broken runner, a dependency outage, a failure on main too). Then report the failing check with its log
excerpt.

## 8. Report

Reply with:

- the PR URL, the local test result and the lint check;
- the tasks completed (N/M);
- the tests added or changed;
- what ruff found, with what was fixed;
- departures from the design;
- anything left undone or blocked;
- the worktree path.

Leave the worktree in place.
