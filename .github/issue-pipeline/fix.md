# This stage: fix the pull request

PR #{PR} is open and needs work. Read all there is, then fix what isn't dealt with yet:

- `.scratch/issue/reviews.md`: {OWNER}'s reviews and comments. Do what the latest "changes requested" asks.
- `.scratch/issue/ci-failure.log`, if it exists: the failed tests on the PR's last commit.
- `git fetch origin main && git merge origin/main`: resolve the conflicts, if any.

Follow the rules of `.claude/agents/change-implementer.md`, with the differences in its section "In the issue pipeline":
fix the code, not the test, unless the test is wrong about the spec; keep the change's specs and tasks true to what
you did; run what the fix can affect, then ruff. Commit, push, and comment on the PR (`gh pr comment {PR}`) with what you
changed, and what you didn't and why.
