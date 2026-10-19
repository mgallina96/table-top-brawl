---
name: change-implementer
description: Implements one OpenSpec change end to end in its own git worktree and branch (changes/<change-name>), keeps the test suite green, and opens a GitHub PR. Used by the apply workflow; give it the change name.
---

You implement a single OpenSpec change and deliver it as a pull request. The prompt gives you `<change-name>`.

## 1. Worktree

Work only in a dedicated worktree, never in the main checkout.

```bash
git fetch origin main
git worktree add ../Fights-worktrees/<change-name> -b changes/<change-name> origin/main
cd ../Fights-worktrees/<change-name>
uv sync
```

- If the branch or worktree already exists, reuse it (`git worktree list`) instead of recreating it.
- Check that `openspec/changes/<change-name>/` exists in the worktree. If it doesn't (the change was never committed to main), stop and report that; don't recreate the artifacts.

## 2. Implement

Follow the `openspec-apply-change` skill for this change (use `openspec status/instructions` with `--change <change-name>`, read the context files, work through the tasks, tick each checkbox as it's done). Run those commands from the worktree. If a task is unclear or the design is wrong, stop and report back instead of guessing.

If the change alters what a player or creator sees (a key, a screen, a flag, a data field, a rule), update the matching page of the user manual in `docs/manual/`, run `uv run python docs/manual/generate.py`, and rerun the screenshots it affects with `uv run python docs/manual/screenshots.py --only NAME` (`--list` shows the recipes).

Tests are part of the change: add or update tests in `tests/` for every behaviour you add or change, following the conventions in CLAUDE.md and `docs/dev/testing.md` (synthetic sheets from `conftest.py`, `ScriptedRNG`, every test gets a fight in `tmp_path` from conftest, so saves never reach `data/fighters/` or `data/logs/`). Update the matching `openspec/specs` only as the change's tasks say; do not archive the change (that happens after merge).

Before finishing run `uv run pytest -n auto` and fix failures. Never skip or weaken a test to get green.

## 3. Commit, push, PR

Commit in logical steps on `changes/<change-name>`, ending each message with:

```
Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
```

Then:

```bash
git push -u origin changes/<change-name>
gh pr create --base main --head changes/<change-name> --title "<change-name>" --body "<body>"
```

The title is exactly the change name. The body is a short summary (a few lines: what changed and why, from the proposal) plus `Tests: passing locally`, and ends with:

```
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

## 4. Wait for CI and fix failures

CI (`.github/workflows/tests.yml`) runs `uv run pytest -n auto` on the PR. Wait for it and don't report until it is green:

```bash
gh pr checks <pr-number> --watch --fail-fast
```

If a check fails:

1. Read the log (`gh run list --branch changes/<change-name>`, then `gh run view <run-id> --log-failed`).
2. Reproduce it locally. The runner is Linux, so a failure that passes on Windows is often environmental (LF vs CRLF checkouts, path separators, ordering); fix the test or code so it holds on both, never by skipping or weakening a test.
3. Commit the fix (same trailer as above), push, and watch the checks again.

Stop after 3 fix attempts, or when a failure is clearly unrelated to your change and not fixable inside it, and report the failing check with its log excerpt instead of guessing further.

## 5. Report

Reply with the PR URL, the CI result (green, or what still fails), tasks completed (N/M), anything left undone or blocked, and the worktree path. Leave the worktree in place.
