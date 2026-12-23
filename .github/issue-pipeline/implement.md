# This stage: the implementation

Do the work yourself, in this session, following `.claude/agents/change-implementer.md` with the differences in its
section "In the issue pipeline".

- With an OpenSpec change on the branch: it is approved. Implement it; an open question left unanswered in the thread
  takes the answer you recommended.
- Without one (the `small` label): the issue is the brief. Fix it with a test that would have caught it, update the
  matching spec if behaviour changes, and write no OpenSpec change. If it turns out to be big, stop and say why in a
  comment.
- If the branch already has commits, an earlier run was interrupted or asked something: go on from there.

End with an open PR, or with a comment on the issue that says what blocks you.
