## ADDED Requirements

### Requirement: Snapshot tests use syrupy

Tests that compare a computed value with a stored reference SHALL use syrupy snapshots (the JSON extension, stored
under `tests/__snapshots__/`), and a snapshot SHALL be updated only on purpose, with `--snapshot-update` limited to the
test file whose reference changes. Exact expected text that is itself specified (summaries, beats, messages) SHALL stay
an explicit assertion.

#### Scenario: A failing snapshot

- **WHEN** a snapshot test's value differs from its snapshot
- **THEN** it fails with a diff of the two values

#### Scenario: An intended change

- **WHEN** `uv run pytest tests/test_frozen_ai.py --snapshot-update` runs after an intended AI change
- **THEN** only that test's snapshots are rewritten
