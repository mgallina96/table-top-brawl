## MODIFIED Requirements

### Requirement: The map pane

The fight screen SHALL show the map with 2 characters per cell: features with their legend glyph, fighters as
2-letter labels colored by side, the actor highlighted, down and unconscious fighters dimmed, the dead on the cell
where they fell (see "The dead on the map"), and a legend naming the features and the sides' colors, as a window on
the map. Under 100 columns the pane SHALL start hidden; `m` SHALL show and focus it, and hide it again when it has the
focus.

#### Scenario: Fighters on the map

- **WHEN** Marco (side bar) stands at 2,3 and Dario (side street) at 5,3
- **THEN** the pane shows "Ma" and "Da" at those cells in two different colors

#### Scenario: A fighter outside the window

- **WHEN** a fighter stands outside the window
- **THEN** their label is not drawn and they are counted under the map

## ADDED Requirements

### Requirement: The dead on the map

The map (`map_text()`: the pane, the expanded map, the placement screen and a dry run's copies) SHALL draw every dead
fighter in the scene on their `current_status.died_at` cell with their `label_of()` label, struck through and dimmed in
grey whatever their side (Rich style `dim strike #9e9e9e`), never reversed or underlined. On a cell, a living fighter SHALL
win over a body, and so SHALL the placement ghost, the empty destination `[]` and the empty away cell `<>`; a body SHALL
win over a ground object (`∘`) and the floor or feature. When two bodies share a cell the later one in the scene order
SHALL be drawn. A `died_at` off the map or on a blocking cell SHALL not be drawn. The legend SHALL have a `dead` entry
(a sample label in the same style), after the sides, whenever at least one body is drawable on the map; the sides list
SHALL keep leaving the dead out. Labels SHALL be given out among every fighter in the scene, the dead included, so a dead fighter and a living
one never show the same label. The overview and the off-screen counts SHALL leave the dead out. Fled fighters SHALL not
be drawn. A map picked in the map picker SHALL clear every fighter's `died_at`; a resume SHALL draw the bodies its
sheets record.

#### Scenario: A body where it fell

- **WHEN** Dario (side street) died at 5,3 and nobody stands there
- **THEN** the map shows "Da" at 5,3 with style `dim strike #9e9e9e` (not the street color), and the legend ends with
  "dead"

#### Scenario: A body is not a downed fighter

- **WHEN** Dario (side street) died at 5,3 and Lucia (side street) is down at 6,3
- **THEN** 6,3 shows "Lu" dimmed in the street color and 5,3 shows "Da" in `dim strike #9e9e9e`

#### Scenario: The living win the cell

- **WHEN** Dario died at 5,3 and Marco now stands on 5,3
- **THEN** 5,3 shows "Ma" in Marco's style and no struck label is drawn

#### Scenario: A body over an object

- **WHEN** Dario died at 5,3, dropping a beer bottle that now lies on 5,3
- **THEN** 5,3 shows Dario's struck label, not `∘`

#### Scenario: No clashing labels

- **WHEN** Wolf died and Wolf 2 is alive
- **THEN** the body is drawn "W1" and the living wolf "W2"

#### Scenario: Not in the overview

- **WHEN** the overview is shown and Dario's body lies at 5,3
- **THEN** that cell is painted as floor

#### Scenario: Back after a resume

- **WHEN** a fight in which Dario died at 5,3 is resumed with `--resume`
- **THEN** the map shows Dario's struck label at 5,3

#### Scenario: A new map clears the bodies

- **WHEN** the sheets come from a fight in which Dario died at 5,3 and a map is picked in the map picker
- **THEN** Dario's sheet has no `died_at` and no body is drawn
