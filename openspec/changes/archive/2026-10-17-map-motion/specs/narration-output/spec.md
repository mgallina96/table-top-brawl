## ADDED Requirements

### Requirement: Paths and lines in the outcome

The outcome record SHALL include, when the turn has them, the cells a mover walked (`moved.path`, start excluded), a
pushed defender's `pushed_from` / `pushed_to`, a thrown defender's `landed_from`, and the cells of a throw's or ranged
action's line (`line`); the narrator's summary SHALL NOT read them and SHALL be unchanged by them.

#### Scenario: The summary doesn't change

- **WHEN** a turn's outcome with and without those keys is summarised
- **THEN** both summaries are identical
