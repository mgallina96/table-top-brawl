## ADDED Requirements

### Requirement: Big fighters on the map

The fight map SHALL draw a big fighter on every cell of its footprint in its side's colour, with its label on the
top-left cell, and the cursor on any of its cells SHALL select it as a target. The placement screen SHALL place a big
fighter by its top-left cell, showing the whole footprint under the cursor and refusing a cell with
`place_problem()`'s reason. The move preview SHALL shade the top-left cells a big fighter can reach.

#### Scenario: The cyclops on the map

- **WHEN** a large cyclops stands at 5,5 in a fight
- **THEN** the map draws cells 5,5 to 6,6 in its side's colour with its label at 5,5, and the cursor on 6,6 targets it

#### Scenario: Placing the cyclops

- **WHEN** the placement screen's cursor is on 7,2 for a cyclops and 8,3 is a wall
- **THEN** the footprint is shown refused, and Enter says "cell 8,3 blocks (the wall)"
