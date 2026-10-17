## ADDED Requirements

### Requirement: The fight keeps a stall clock

The fight screen SHALL keep one stall clock per fight, noted after every turn (the user's, the AI's and skipped ones),
not saved (a resumed fight starts it fresh), pass its quiet rounds to every AI suggestion (the `i` key and auto turns),
show the stalling part in the AI's explanation, and log once "The fight has stalled (N rounds): idle moves cost more"
when the pressure starts and whenever it grows by a step.

#### Scenario: The log says so

- **WHEN** every fighter covers up for two full rounds
- **THEN** the log has "The fight has stalled (2 rounds): idle moves cost more"

#### Scenario: A resume starts fresh

- **WHEN** a stalled fight is resumed
- **THEN** its clock starts at zero
