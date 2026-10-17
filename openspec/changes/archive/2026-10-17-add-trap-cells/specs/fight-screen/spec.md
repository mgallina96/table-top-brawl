## ADDED Requirements

### Requirement: Traps on the fight screen

The fight screen SHALL draw an unrevealed hidden cell as floor everywhere (the pane, the expanded map, the overview,
the placement screen), leave it out of the legend and the details, and draw it with its glyph once revealed. A dry run
SHALL leave spent and revealed traps as they were, and choosing a map in the picker SHALL clear them.

#### Scenario: Nothing to see

- **WHEN** a fight on the bar map starts
- **THEN** no character of the pane, the legend or the details shows the pressure plate

#### Scenario: A dry run onto the plate

- **WHEN** a dry run moves A onto the plate
- **THEN** after it the plate is still unrevealed and unspent
