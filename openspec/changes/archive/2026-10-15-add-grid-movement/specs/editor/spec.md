## ADDED Requirements

### Requirement: Movement fields in the forms

The action form SHALL have a `move` field (enum: none, dash, disengage) and a `push` field (int), and the sheet and
creature forms a `speed` field (int, empty = the AGI formula, whose value is shown in the help). Clearing them SHALL
remove the key. Lint SHALL report the data-validation errors for them.

#### Scenario: Speed left to the formula

- **WHEN** a sheet with AGI 7 has its speed field cleared
- **THEN** the saved sheet has no `speed` key and the help says the speed is 4
