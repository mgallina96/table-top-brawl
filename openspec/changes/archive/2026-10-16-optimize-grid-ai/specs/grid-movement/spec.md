## ADDED Requirements

### Requirement: Path distance

The system SHALL provide the distance in path steps from any cell to a goal cell, over the cells a fighter may walk
(8 directions, no corner cut between two blocking cells, blocking cells excluded), computed once per map and goal and
reused for the rest of the fight; fighters SHALL NOT block it (they move), and a cell with no path SHALL have no
distance. A dash's and a disengage's default destination SHALL use it (the reachable cell with the fewest path steps
to the target for a dash, the most for a disengage), breaking ties towards the straight line to the target and then by
steps, and an action that gains nothing in path steps SHALL still be refused.

#### Scenario: Around a wall

- **WHEN** a wall crosses the map except for a gap, A stands on one side and B right behind the wall on the other
- **THEN** B's path distance from A is the way through the gap, while their straight-line distance is 2

#### Scenario: Unreachable goal

- **WHEN** the goal is walled in
- **THEN** no cell has a path distance to it and a dash towards it is refused with "nowhere to go closer to <name>"

#### Scenario: The default dash runs along the line

- **WHEN** A at 2,25 uses close_in on B at 47,25 on an open map with no cell given
- **THEN** A ends on a cell of row 25

#### Scenario: One computation per goal

- **WHEN** the distance to the same goal cell is asked twice in a fight
- **THEN** the map is searched once
