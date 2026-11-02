## MODIFIED Requirements

### Requirement: Path distance

The system SHALL provide the distance from any cell to a goal cell as the cheapest sum of entry costs over the cells a
fighter may walk or cross (8 directions, no corner cut between two blocking cells, blocking cells excluded unless
crossable, the goal never a blocking cell); fighters SHALL NOT block it (they move), and a cell with no path SHALL have
no distance. The search for a goal SHALL go only as far as the cells asked about need (a cell's distance is given once
it is final, and a later question resumes the search where it stopped), and the distances SHALL be the same as those
of a search of the whole map. The searches SHALL be kept for reuse in a cache bounded by the total number of cells
they hold, the least recently used dropped first (never the one being read); a dropped search SHALL be started again
when asked, with the same result. A dash's and a disengage's default destination SHALL use it (the reachable cell
with the lowest distance to the target for a dash, the highest for a disengage), breaking ties towards the straight
line to the target and then by cost, and an action that gains nothing SHALL still be refused.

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

#### Scenario: Round the crowd

- **WHEN** a band of crowd cells (cost 2) lies between A and B with a floor gap one cell longer around it
- **THEN** the path distance goes round through the gap

#### Scenario: Only as far as asked

- **WHEN** on an open 200×200 map the distance from a cell 3 steps away from the goal is asked
- **THEN** it is 3, and the search has reached only cells within a few steps of the goal, not the whole map

#### Scenario: Resumed lookups match the whole search

- **WHEN** on a map with walls, crossable cells and costs, distances to one goal are asked cell by cell in a random
  order
- **THEN** each equals that cell's distance in the finished search, and cells with no path have none

#### Scenario: The cache is bounded by cells

- **WHEN** more fields are asked for than the cells budget holds
- **THEN** the cells held by all fields together stay within the budget, and asking again for a dropped field gives
  the same distances
