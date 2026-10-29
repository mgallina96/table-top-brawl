## MODIFIED Requirements

### Requirement: Everything else through the engine

The system SHALL measure damage, conditions, flags, healing, stamina, chance to down a fresh defender, uses to
down, submission uses to lock and a compulsion's chance and expected obeyed turns with a fixed-seed Monte Carlo
of the action through the engine, every run resolving the same scenario state (which it never changes). An action
the engine fails on SHALL be reported as blocked with the error, not crash.

#### Scenario: Repeatable

- **WHEN** the same action is analysed twice with the same matchup
- **THEN** the figures are identical

#### Scenario: Nothing to restore

- **WHEN** `swing_object` is analysed with 200 runs
- **THEN** the scenario's state has the same ground and statuses before and after, and no fight file is written
