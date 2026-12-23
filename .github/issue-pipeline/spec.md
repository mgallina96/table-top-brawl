# This stage: the spec

Write, or revise, the OpenSpec change for the issue. No implementation.

1. Read CLAUDE.md, `openspec/config.yaml`, `docs/dev/architecture.md` and the files of the area.
2. If the branch has no change of its own under `openspec/changes/`, create one with the `openspec-propose` skill's flow,
   under a short kebab-case name that says what it does (no issue number). Otherwise revise that one, following
   {OWNER}'s comments since your last one; an answer changes the artifacts, not only the thread.
3. Decide what the code, the specs and the house rules can decide, and record it in `design.md`. Keep as open questions
   only what is {OWNER}'s to choose: behaviour, scope, looks.
4. `openspec validate <name> --strict` passes. Commit and push.
5. Comment on the issue (`gh issue comment {ISSUE} --body-file FILE`, the file in `.scratch/`): what the change does in a
   few lines, a link to its folder on the branch, answers to what was asked, and the open questions, numbered, each
   with the answer you recommend. End by saying to reply to change something, or to add the `spec approved` label to
   start the implementation, which takes your recommendations for whatever is unanswered.

If the issue is small work by CLAUDE.md's rule (a fix, polish, content), write no change: comment that the `small` label
and a reply send it straight to a PR.
