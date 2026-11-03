## ADDED Requirements

### Requirement: An object's value

An object SHALL accept a `value`: a whole number of at least 0, in the setting's currency, per unit for a stackable
object; an object without one SHALL be worth nothing. An object tagged `money` SHALL not have a `value` (lint error).
Every common object of `base` except `money` and the containers SHALL have a value.

#### Scenario: A stack's worth

- **WHEN** a stack of three bandages with `"value": 4` is priced
- **THEN** it is worth 12

#### Scenario: Money has no price

- **WHEN** an object tagged `money` has `"value": 1`
- **THEN** the lint has an error naming it
