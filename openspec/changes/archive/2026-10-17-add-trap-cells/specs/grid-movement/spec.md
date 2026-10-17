## ADDED Requirements

### Requirement: Traps that spring once

The system SHALL treat a cell effect with `once: true` as spent on a cell the first time it triggers there, whether
its check was met or not, and SHALL never trigger it again on that cell for the rest of the fight; other cells of the
same glyph SHALL keep their own. Spent effects SHALL be kept in the open fight's state (`fight.state`, `terrain.spent`),
restored on resume, restored after a dry run or an AI playout, and cleared by a reset or a change of map.

#### Scenario: One plate, one shot

- **WHEN** A walks onto a pressure plate (once) and B walks onto the same cell a turn later
- **THEN** A's turn applies the effect and B's applies nothing

#### Scenario: Another plate

- **WHEN** the map has two pressure plate cells and A triggered one
- **THEN** the other still triggers for B

#### Scenario: Resumed

- **WHEN** a fight with a spent plate is resumed
- **THEN** the plate is still spent

### Requirement: Hidden cells

The system SHALL treat the cells of a legend entry with `hidden: true` as unrevealed until one of its effects triggers
on that cell (check met or not), which SHALL reveal that cell; revealed cells SHALL be kept in the open fight's state
(`terrain.revealed`) like spent effects. A hidden entry SHALL look like floor to movement (no `blocks`, `cost` 1, not
`opaque`). Everything that shows or names the map to the fight (the map pane, the overview, the placement screen, the
legend, the details, places in words, the positions line, the CLI's `options` and `status --prose`) SHALL show an
unrevealed cell as floor.

#### Scenario: Invisible until stepped on

- **WHEN** the bar map is drawn with its pressure plate unrevealed
- **THEN** the plate's cell is drawn as floor, the legend has no plate, and no place is named after it

#### Scenario: Revealed

- **WHEN** A steps on the plate and meets its check
- **THEN** the cell is revealed: drawn with its glyph and named "a pressure plate" (or its spent name once spent)
