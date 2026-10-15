## ADDED Requirements

### Requirement: Positional fields

`requires.self_near` and `requires.target_near` SHALL be non-empty lists of snake_case tags. An action's `drag` SHALL
be an integer ≥ 1 and its `charge` a boolean. A ground object's `at` SHALL be two integers ≥ 0, and object templates
SHALL not carry `at`. A map's optional `tags` SHALL be a list of snake_case scene tags. An object's `range_mod` keys
SHALL be range words or `far`.

#### Scenario: Bad near

- **WHEN** an action has `requires.target_near: "wall"`
- **THEN** it is rejected with "requires.target_near must be a list of tags"

#### Scenario: Template with a cell

- **WHEN** a common object template has `at`
- **THEN** it is rejected with "templates can't have 'at'"
