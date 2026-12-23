# issue-pipeline Specification

## Purpose
Take a GitHub issue from the `to do` label to a merged pull request with Claude in GitHub Actions, stopping for the
owner's word on the spec and on the pull request.

## Requirements
### Requirement: The labels and the owner's replies choose the stage

The router SHALL start a stage only for the repository owner's labels, comments and reviews, and for test runs of the
pipeline's own branches (`changes/issue-<number>`, never a fork's). On an open issue labelled `to do` without an open
pull request, adding `to do` or `spec approved`, or commenting, starts the implementation if the issue has `small` or
`spec approved`, the spec otherwise.

#### Scenario: A new issue

- **WHEN** the owner adds `to do` to an open issue
- **THEN** the spec stage starts

#### Scenario: A small issue

- **WHEN** the owner adds `to do` to an issue that has `small`
- **THEN** the implementation starts, with no spec

#### Scenario: An issue with a pull request

- **WHEN** the owner comments on an issue whose pull request is open
- **THEN** nothing starts

### Requirement: Only trusted words reach Claude

Claude SHALL be given the issue and, of its thread and the pull request's, only the owner's and its own comments. An
issue by someone else that was edited or renamed after the owner's `to do` SHALL stop the stage with a comment.

#### Scenario: A stranger's comment

- **WHEN** another account comments on the issue
- **THEN** the comment isn't in Claude's notes

#### Scenario: An issue edited after the label

- **WHEN** someone else's issue is edited after the owner labelled it `to do`
- **THEN** the stage stops and asks the owner to read it again

### Requirement: Failed tests are fixed a few times

A failed test run on the pull request's head SHALL start the fix stage, up to three times since the owner's last review;
after that a comment SHALL ask the owner.

#### Scenario: The fourth failure

- **WHEN** a fourth test run fails since the owner's last review
- **THEN** no fix starts and the pull request gets a comment

### Requirement: The merge needs the approval and the tests on the same commit

The finish stage SHALL merge a pull request only when the owner's last verdict approves its head commit and the last
`pytest` job that ran there passed. It SHALL first try the merge and the archive locally; a conflict starts the fix
stage, an archive that is refused stops the merge. After the merge it SHALL archive the change on `main` and close
the issue.

#### Scenario: A push after the approval

- **WHEN** a commit is pushed after the owner approved
- **THEN** the pull request isn't merged until it is approved again

#### Scenario: The tests were skipped

- **WHEN** the only `pytest` job on the head commit was skipped
- **THEN** the pull request isn't merged
