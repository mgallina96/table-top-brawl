## MODIFIED Requirements

### Requirement: Hidden cells

The system SHALL treat the cells of a legend entry with `hidden: true` as unrevealed until one of its effects triggers
on that cell (check met or not), which SHALL reveal that cell; revealed cells SHALL be kept in the open fight's state
(`terrain.revealed`) like spent effects. A hidden entry SHALL look like floor to movement (no `blocks`, `cost` 1, not
`opaque`). Everything that shows or names the map to the fight (the map pane, the placement screen, the
legend, the details, places in words, the positions line, the CLI's `options` and `status --prose`) SHALL show an
unrevealed cell as floor.

#### Scenario: Invisible until stepped on

- **WHEN** the bar map is drawn with its pressure plate unrevealed
- **THEN** the plate's cell is drawn as floor, the legend has no plate, and no place is named after it

#### Scenario: Revealed

- **WHEN** A steps on the plate and meets its check
- **THEN** the cell is revealed: drawn with its glyph and named "a pressure plate" (or its spent name once spent)
