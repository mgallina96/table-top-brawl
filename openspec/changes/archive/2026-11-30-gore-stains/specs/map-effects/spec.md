## ADDED Requirements

### Requirement: Blood on cover

The system SHALL add a `stain` mark on a partial-cover cell (its legend entry has `cover`) when a `spray` or `lumps`
mark is added on it or on the cell before it along the mark's `dir`, carrying the spray's `blood` and `gore` and the
round, kept in `fight.state`. A `stain` SHALL never be drawn on the floor; it SHALL only stain the
cover's glyph (gore-effects). A wall without `cover` SHALL get none.

#### Scenario: Shot behind the sandbags

- **WHEN** a fighter standing west of a sandbag cell (cover 2) takes a heavy hit that sprays east
- **THEN** a `stain` mark is added on the sandbag cell with the fighter's blood

#### Scenario: A plain wall

- **WHEN** the same spray points at a wall cell with no `cover`
- **THEN** no `stain` mark is added
