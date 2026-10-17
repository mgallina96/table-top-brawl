## ADDED Requirements

### Requirement: The dead are never placed

The system SHALL treat a dead fighter (HP below minus half their max) as having no cell to be given: `needs_cell(c)`
SHALL be true only for a fighter with no position who is not dead, `place()` SHALL refuse a dead fighter with
"<name> is dead" before any cell check, and `set_range()` SHALL raise the same reason, moving nobody, when either
fighter is dead. A dead fighter's `died_at` SHALL stay as it is.

#### Scenario: Placing a corpse

- **WHEN** `place(dario, (3, 4), chars)` is called and Dario is dead with `died_at` [5, 5]
- **THEN** it raises "Dario is dead", Dario still has no position and `died_at` is still [5, 5]

#### Scenario: Who needs a cell

- **WHEN** Marco is placed, Lucia has no position and is down, and Dario has no position and is dead
- **THEN** `needs_cell()` is false for Marco, true for Lucia and false for Dario
