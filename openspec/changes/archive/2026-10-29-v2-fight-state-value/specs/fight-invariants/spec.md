## MODIFIED Requirements

### Requirement: Only the fight state changes

The engine SHALL change no definition (sheet, common action, object or creature, map) when resolving actions,
skipping turns and cleaning up, and SHALL change no state it is given: every change SHALL be in the state it returns.

#### Scenario: A whole fight

- **WHEN** a fight is played to its end
- **THEN** every sheet is as it was before the first turn, and after every turn the state the turn was played on is
  equal to a deep copy taken before it
