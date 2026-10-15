## ADDED Requirements

### Requirement: The move is told

When a turn moved the actor, the summary SHALL open with one sentence about it, before the action: "<actor> closes in
on <target>." when the move ended next to the target and started farther away, "<actor> backs away from <target>."
when it ended farther from the target than it started, otherwise "<actor> moves.". It SHALL contain no coordinates
and no digits. The outcome SHALL report `moved` with the start and end cells.

#### Scenario: Closing in

- **WHEN** A moves from 3 cells away to the cell next to B and jabs
- **THEN** the summary starts with "Marco closes in on Dario."

#### Scenario: Standing still

- **WHEN** A doesn't move
- **THEN** the summary has no movement sentence
