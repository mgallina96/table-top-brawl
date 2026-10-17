## ADDED Requirements

### Requirement: Fixed creatures aren't rated

The system SHALL refuse to rate a fixed creature, returning the reason "fixed creatures aren't rated: they don't duel"
instead of a level; the command line SHALL print that reason for it and go on with the others, and the editor's
strength panel SHALL show it.

#### Scenario: Rating the turret

- **WHEN** `rating.py --creature crossbow_turret --creature wolf` runs
- **THEN** it prints the reason for the turret and a level for the wolf, and exits 0
