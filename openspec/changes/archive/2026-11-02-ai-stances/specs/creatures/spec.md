## ADDED Requirements

### Requirement: A creature's attitude

A creature template SHALL accept an optional `attitude`, one of aggressive, defensive, passive, avoiding, follow
(an unknown value is a lint error), and every instance spawned from it SHALL carry it. The shipped `man` and `woman`
SHALL be `passive`.

#### Scenario: A passive bystander

- **WHEN** the `man` is spawned as "Man 1"
- **THEN** Man 1's sheet has `attitude: passive`
