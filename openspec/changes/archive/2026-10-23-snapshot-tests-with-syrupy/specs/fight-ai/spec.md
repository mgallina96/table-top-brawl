## MODIFIED Requirements

### Requirement: AI changes are tracked by a frozen reference

The system SHALL keep the AI's picks on a fixed set of scenes in syrupy snapshots of `tests/test_frozen_ai.py` (under
`tests/__snapshots__/`), which that test compares against on every test run, so that no change to the AI's decisions goes unnoticed. A change that alters them
on purpose SHALL refreeze the reference (`uv run pytest tests/test_frozen_ai.py --snapshot-update`) in the same commit and SHALL rerun the roster
ratings, recording the levels. Mirror self-play (`tests/bench_quality.py --what versus`) and the timing benchmarks
(`tests/bench_grid.py --check`) MAY be run on demand. A strength threshold, agreement with an earlier AI and unchanged
ratings SHALL NOT be requirements: odd AI behaviour is fixed as it shows up in play.

#### Scenario: An unintended change

- **WHEN** a refactor of `ai.py` changes a pick on one of the frozen scenes
- **THEN** `tests/test_frozen_ai.py` fails

#### Scenario: An intended change

- **WHEN** a change makes the AI pick differently on purpose, with the reference refrozen in its commit and the
  roster ratings recorded, and no mirror duels run
- **THEN** nothing else is required for it to land
