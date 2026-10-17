## ADDED Requirements

### Requirement: The path of a move

The system SHALL move a fighter to a destination along a path that is, among the ways of least cost, the one entering
the fewest cells with known `enter` effects, and among those the one deviating least from the straight line between
start and destination (the sum, over the cells entered, of the squared cross product of the destination's and the
cell's offsets from the start), remaining ties broken by the search's fixed direction order. Which cells are reachable
and at what cost SHALL NOT change. Free moves, dashes, disengages, flee walks and drags SHALL use it, and the outcome's
recorded path SHALL be that path.

#### Scenario: Along the row

- **WHEN** A on the bar map dashes from 4,8 to 10,8 with nothing in the way
- **THEN** the path is 5,8, 6,8, 7,8, 8,8, 9,8, 10,8

#### Scenario: A diagonal

- **WHEN** A moves from 2,2 to 5,5 on open floor
- **THEN** the path is 3,3, 4,4, 5,5

#### Scenario: Hazards still come first

- **WHEN** the straight way crosses broken glass and an equally cheap way doesn't
- **THEN** the path avoids the glass

#### Scenario: Nothing else changes

- **WHEN** the frozen AI cases and the roster rating are run
- **THEN** their results are identical to before
