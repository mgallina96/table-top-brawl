## ADDED Requirements

### Requirement: The AI jumps

The AI SHALL list jump moves among a fighter's legal moves: from the take-off cells it considers (the start and the
ends of the free moves it keeps), to aims whose flight crosses open air, a cell with known `enter` effects or a
crossable obstacle, or that save path steps over walking to the same cell. It SHALL value a jump as the expectation
over its landings: the distance check met or missed by each amount (each short landing), the precision check met or
scattered onto each candidate neighbour, each landing scored with the place parts a move ending there gets (terrain,
falls, goal progress) and, for a fall, the fall's damage and prone chance as a shove off a ledge is scored.

#### Scenario: Over the gap to the finish

- **WHEN** a runner (AGI 6, speed 4) with a goal across a one-cell gap of open air on level 1 stands at its edge (a jump of
  length 2, 80% on distance), and the only walking way round is 20 steps through the street
- **THEN** the AI's pick is the jump across the gap

#### Scenario: Not a leap of faith

- **WHEN** a runner (AGI 3, speed 3) stands at a two-cell gap of open air, the jump of length 3 having a 10% distance
  chance (DC 13), and a fire escape leads round in 8 steps
- **THEN** the AI's pick walks towards the fire escape

#### Scenario: Over the plate

- **WHEN** an AI fighter's straight way to an enemy crosses a revealed pressure plate it can jump over
- **THEN** the AI lists the jump, and the jump's value counts no harm from the plate on a met jump

### Requirement: Goals across gaps

The path steps that measure a fighter's progress towards their goal SHALL count a jump: on the fighter's level, from a
standable cell across open air or effect cells to a standable cell up to the fighter's jumping reach away (agility's
reach, not this turn's movement) whose distance check is at least 30% likely, at a cost of its length plus 10 steps for
each failed try a success takes on average ((1 - p) / p, p the distance chance, rounded). The field SHALL be computed
per goal and per those costs. Reach, range, adjacency, zones of control and every other path-step measure SHALL stay as
they were.

#### Scenario: The far roof is near

- **WHEN** a runner with AGI 10 (jumping reach 4, 40% on a jump of length 4) has a goal on a roof across a three-cell
  gap of open air, the walk round being about 30 steps
- **THEN** the runner's path steps to the goal count the gap as 19 steps (4, and 15 for the risk)

#### Scenario: Too wide to count

- **WHEN** the gap is five cells and the runner's jumping reach is 4
- **THEN** the path steps go the walking way round
