## ADDED Requirements

### Requirement: Map records

A map SHALL have a non-empty `name`, non-empty `rows` of equal length, and a `legend` mapping single-character glyphs
to `{name, tags, blocks?}` (name non-empty, tags snake_case, blocks a boolean, default false). Every glyph used in a
row SHALL be in the legend, except `.` (floor). Unknown keys SHALL be rejected. The shipped `maps/*.json` SHALL
validate (`tests/test_data.py`).

#### Scenario: Ragged rows

- **WHEN** a map has rows of length 10 and 9
- **THEN** it is rejected with "rows must all have the same length"

### Requirement: Movement fields

An action's `move` SHALL be `dash` or `disengage`, and its `push` an integer ≥ 1. An action SHALL NOT have both
`move` and `push`, nor `move` together with `set_range`. A sheet's or creature template's `speed` SHALL be an integer
≥ 1. A status's `position` SHALL be a list of two integers ≥ 0, or absent.

#### Scenario: Bad move

- **WHEN** an action has `move: "teleport"`
- **THEN** it is rejected with "move must be one of dash, disengage"

#### Scenario: Two kinds of movement

- **WHEN** an action has `move: "dash"` and `set_range: "striking"`
- **THEN** it is rejected with "move and set_range can't be combined"
