## ADDED Requirements

### Requirement: Positions in prose

`status FILES... --prose` SHALL print the positions line (where everyone is, in words) instead of the JSON state.

#### Scenario: Prose status

- **WHEN** `status a.json b.json --prose` is run
- **THEN** it prints one sentence with a clause per fighter and no digits
