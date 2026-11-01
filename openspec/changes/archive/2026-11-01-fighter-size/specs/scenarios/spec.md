## ADDED Requirements

### Requirement: Big fighters in scenarios

A preset's, a slot's and a wave fighter's `at` SHALL be the top-left cell of the fighter's footprint, and the
scenario lint SHALL check every cell of it (off the map, blocking, taken by another entry's footprint). A deploy zone
SHALL place a big fighter on a top-left cell whose whole footprint is in the zone and free. A wave fighter whose cell
is taken SHALL arrive on the nearest top-left cell with a free footprint. The lint SHALL warn when a large or huge
preset or wave fighter can't reach any other fighter's cells from where it starts.

#### Scenario: A cyclops in the alley

- **WHEN** a scenario on a 1-cell-wide alley has a cyclops preset at 3,4 whose cell 4,4 is a wall
- **THEN** the lint has the error "Cyclops: cell 4,4 blocks (the wall)"

#### Scenario: Stuck in the corner

- **WHEN** a cyclops preset starts in a room whose only door is 1 cell wide
- **THEN** the lint warns that the cyclops can't reach anyone from where it starts

#### Scenario: A devil arrives

- **WHEN** a wave brings a devil at 10,5 and 10,5 is taken by a fighter
- **THEN** the devil arrives on the nearest top-left cell whose 2×2 square is free
