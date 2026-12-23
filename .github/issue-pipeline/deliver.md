# This stage: deliver

An earlier session finished its work here, but its GitHub token had expired. Change no code. Then:

1. Commit nothing new. `git push origin {BRANCH}`.
2. If `.scratch/pr-body.md` exists and the branch has no open PR, open it:
   `gh pr create --base main --head {BRANCH} --label ci --title TITLE --body-file .scratch/pr-body.md`, the title being the
   OpenSpec change's name, or the issue's title if there is no change.
3. If there is a comment for the issue or the PR in `.scratch/` that isn't in the thread, post it.
