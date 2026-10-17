## ADDED Requirements

### Requirement: Fixed creatures don't keep a fight going

The fight screen SHALL count only non-fixed fighters when deciding that a fight is over (fewer than two alive, or
nobody standing) and when refusing to start; fixed fighters SHALL take their turns as usual, SHALL NOT be offered for
leaving in the roster, and SHALL be shown as "fixed" in the status table.

#### Scenario: The last one standing

- **WHEN** Marco, Dario and a blade trap fight and Dario dies
- **THEN** the fight is over, though the trap is still standing

#### Scenario: Not a second fighter

- **WHEN** a fight is started with one sheet and `--creature blade_trap`
- **THEN** it exits with "need at least two characters"

#### Scenario: Can't leave

- **WHEN** the roster is opened with a crossbow turret in the fight
- **THEN** the turret isn't offered for leaving
