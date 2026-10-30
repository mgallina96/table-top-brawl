## MODIFIED Requirements

### Requirement: Conditions are well-formed

The engine SHALL keep conditions well-formed: every condition is a known one, each of `bleeding`, `burning` and `poisoned` is a non-empty list of
positive turn timers, every other timer is a positive integer or empty (until removed), and a `compelled` character
carries a compulsion spec naming at least one category or action, whose compeller is a fighter's id or nobody and
whose forced target is nobody or the id of a character in the scene.

#### Scenario: Wet and burning never together

- **WHEN** a character gets `wet` and `burning` by any source
- **THEN** their conditions never hold both

#### Scenario: Two bleeding wounds

- **WHEN** a character gets bleeding twice
- **THEN** its bleeding condition is a list of two positive timers
