## MODIFIED Requirements

### Requirement: Map records

A map SHALL have a non-empty `name`, non-empty `rows` of equal length, and a `legend` mapping single-character glyphs
to `{name, tags, blocks?}` (name non-empty, tags snake_case, blocks a boolean, default false). Every glyph used in a
row SHALL be in the legend, except `.` (floor). At least one cell SHALL not block. Unknown keys SHALL be rejected. The
shipped `maps/*.json` SHALL validate (`tests/test_data.py`).

#### Scenario: Ragged rows

- **WHEN** a map has rows of length 10 and 9
- **THEN** it is rejected with "rows must all have the same length"

#### Scenario: Nowhere to stand

- **WHEN** a map's rows are all `#` and `#` blocks
- **THEN** it is rejected with "the map has no cell to stand on"
