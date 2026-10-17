## ADDED Requirements

### Requirement: The dead are not placed at the start

When a fight starts, the fighters to place (on the placement screen, by auto-placement and by `--place`) SHALL be the
ones with no cell who are not dead; a dead sheet SHALL keep no cell, SHALL not appear in the "On <map>:" log line, and
SHALL be drawn as a body on its `died_at` cell when that fits the map. `--place NAME=X,Y` naming a dead fighter SHALL
exit with "<name> is dead".

#### Scenario: A resumed fight with a dead fighter

- **WHEN** a fight is resumed with Marco and Lucia unplaced and Dario dead with `died_at` [5, 5] on the arena
- **THEN** the placement screen lists Marco and Lucia only, Dario has no cell after the start, the map draws Dario's
  body at 5,5 and the log line names only Marco and Lucia

#### Scenario: Auto-placement skips the dead

- **WHEN** the same fight starts with `--auto-place`
- **THEN** Marco and Lucia get cells and Dario does not
