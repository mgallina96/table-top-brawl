## ADDED Requirements

### Requirement: References are ids

The engine SHALL keep every reference to a fighter inside a status an id (fight-state, Fighter ids), after every
resolved action or skipped turn: each `range` key, `pinned_by`, `submission_by`, `submission_hold.by`,
`compelled.by` and `compelled.target` is null or the id of a fighter in the scene or recorded in the fight's state,
never a name that isn't also that fighter's id.

#### Scenario: Random fights with uuid-named sheets

- **WHEN** the random-fight property test runs on copies of its sheets in uuid-named files
- **THEN** every reference in every status is one of the copies' uuids

## MODIFIED Requirements

### Requirement: Conditions are well-formed

The engine SHALL keep conditions well-formed: every condition is a known one, `bleeding` is a non-empty list of
positive turn timers, every other timer is a positive integer or empty (until removed), and a `compelled` character
carries a compulsion spec naming at least one category or action, whose compeller is a fighter's id or nobody and
whose forced target is nobody or the id of a character in the scene.

#### Scenario: Two bleeding wounds

- **WHEN** a character gets bleeding twice
- **THEN** its bleeding condition is a list of two positive timers
