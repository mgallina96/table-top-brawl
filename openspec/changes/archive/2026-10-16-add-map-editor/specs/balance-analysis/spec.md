## ADDED Requirements

### Requirement: Map lint

`balance.lint_map(data, others=(), asked=None)` SHALL return `(errors, warnings)` for a map record without any UI
code. Errors SHALL be every message `schema.Map` gives (what `R.load_map()` refuses). Warnings SHALL be: no cell tagged
`exit`; standable cells that can't be reached by walking (`R.path_steps()`) from the largest group of standable cells,
with their count and the first such cell; a legend glyph no row uses (`.` excepted); a legend entry for `.` that blocks;
a feature tag that no `requires.self_near` / `target_near` in `asked` names and a scene tag that no `requires.env_tag`
names (only when `asked` is given); a `name` one of `others` also has. Untouched shipped maps SHALL have no errors.

#### Scenario: Sealed room

- **WHEN** a 10x10 map has a wall across row 5 from edge to edge
- **THEN** a warning says the cells beyond it can't be reached from the rest, first at the first such cell

#### Scenario: No exit

- **WHEN** the arena's `D` is painted `#`
- **THEN** a warning says the map has no exit and the errors are empty

#### Scenario: Shipped maps

- **WHEN** `maps/arena.json` and `maps/warehouse.json` are linted
- **THEN** neither has errors
