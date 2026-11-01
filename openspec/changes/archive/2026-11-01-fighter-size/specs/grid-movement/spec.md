## MODIFIED Requirements

### Requirement: Positions

Each fighter in a scene SHALL have `current_status.position` `[x, y]`, the top-left cell of its footprint
(fighter-size, Size and footprint), every cell of which is on the map and doesn't block. Two living fighters' footprints
SHALL never share a cell. Dead and fled fighters SHALL have no position and occupy no cell. A fighter who dies while
on a cell SHALL keep that cell as `current_status.died_at` `[x, y]`, recorded once when they are buried and never
read by the rules: it blocks nobody, isn't occupied, and counts for no distance, zone of control, flanking or AI
choice. Fled fighters SHALL record no `died_at`. Resetting a sheet SHALL clear its position and its `died_at`.

#### Scenario: Occupied

- **WHEN** a fighter is placed on the cell another living fighter stands on
- **THEN** it is refused ("cell 3,4 is taken by Dario")

#### Scenario: Where they fell

- **WHEN** B, standing at 4,4, falls below −(max HP / 2) and `cleanup()` runs
- **THEN** B has no `position` and `died_at` is `[4, 4]`

#### Scenario: Buried twice

- **WHEN** `cleanup()` runs again on the same scene
- **THEN** B's `died_at` is still `[4, 4]`

#### Scenario: A body is no obstacle

- **WHEN** B died at 4,4 and A, at 3,4, moves to 4,4
- **THEN** the move is legal and A stands on 4,4

#### Scenario: Fled leave no mark

- **WHEN** a fighter flees
- **THEN** they have no `position` and no `died_at`

#### Scenario: Under the cyclops

- **WHEN** a large cyclops stands at 5,5 and a fighter is placed on 6,6
- **THEN** it is refused ("cell 6,6 is taken by Cyclops")

#### Scenario: No room for the cyclops

- **WHEN** a large cyclops is placed at 5,5 and 6,5 is a wall
- **THEN** it is refused ("cell 6,5 blocks (the wall)")

### Requirement: Distance is derived from positions

The distance between two placed fighters SHALL be the Chebyshev distance between the nearest cells of their
footprints (the two ends of a stair are 1 apart). They SHALL be `striking` at distance 1 and `apart` at 2 or more,
unless a clinch relation joins them, which requires distance 1: then they are `clinch`. A fighter who is unplaced,
dead or fled SHALL be `apart` from everyone. The range band SHALL be computed from the fight state each time it is
asked for and SHALL NOT be stored anywhere; every fight SHALL measure it on a map (the fight's own, else the default
arena).

#### Scenario: Diagonal is adjacent

- **WHEN** A stands at 2,2 and B at 3,3
- **THEN** their distance is striking

#### Scenario: Three fighters stay consistent

- **WHEN** A and B are clinched at 2,2 and 3,2 and C stands at 5,2
- **THEN** C is apart from both A and B

#### Scenario: Not placed yet

- **WHEN** A stands at 3,4 and B, who just joined, has no cell
- **THEN** A and B are apart, and no grapple can join them

#### Scenario: Nothing to keep in step

- **WHEN** A at 3,4 and B at 4,4 are striking and B is pushed to 6,4
- **THEN** they are apart, and neither status has a `range` key before or after

#### Scenario: Surrounding the cyclops

- **WHEN** a large cyclops stands at 5,5 and fighters stand at 4,4, 7,5, 5,7 and 7,7
- **THEN** each of them is striking with the cyclops, and a fighter at 8,5 is apart from it

## ADDED Requirements

### Requirement: Room to move for a big fighter

A move of a fighter SHALL be a path of top-left cells whose whole footprint is on the map, walkable and free of other
fighters at every step; a step SHALL cost the highest `cost` among the cells it newly covers. A footprint that would
cross a blocking cell, a cell off the map or another fighter SHALL stop the path there, so a 2×2 fighter can't pass a
gap 1 cell wide. A push or a drag SHALL move the whole footprint and stop at the first step where any of its cells
would block. Zone of control and flanking SHALL count the cells next to any cell of the footprint.

#### Scenario: Too big for the door

- **WHEN** a large cyclops at 2,2 must reach 10,2 and the only way is a 1-cell gap in a wall at 6,3
- **THEN** 10,2 is not reachable for the cyclops, and a medium fighter at 2,2 reaches it through the gap

#### Scenario: Pushing someone big

- **WHEN** a huge fighter shoves a large one 1 cell east and the cell east of its top-right cell is a wall
- **THEN** the large fighter is slammed against the wall and stays where it was

#### Scenario: A small fighter is not slowed by a big one's room

- **WHEN** a medium fighter walks past a large cyclops, keeping 1 cell away from its footprint
- **THEN** the cells it crosses are those of a medium fighter's move, and the cyclops's zone of control applies to them

### Requirement: Terrain under a big fighter

An `enter` effect SHALL apply when any cell of a fighter's footprint newly covers its cell during a move or a forced
move, once per fighter and effect. A `stay` or `shoved` effect and soft ground SHALL apply when any cell of the
footprint is on such a cell, once per fighter. A large or huge fighter SHALL never take a stair link and SHALL never be
placed or moved so that its footprint crosses the edge of a level.

#### Scenario: One foot on the trap

- **WHEN** a large cyclops moves 1 cell east so that its top-right cell enters a spike trap
- **THEN** the trap's effect applies to the cyclops once

#### Scenario: Soft under one corner

- **WHEN** a large cyclops is thrown down and one of its cells is on a mattress (`soft` 2)
- **THEN** the damage is lowered by 2, once

#### Scenario: No stairs for the cyclops

- **WHEN** a large cyclops stands at the foot of a stair
- **THEN** the cell at the stair's other end is not reachable for it

### Requirement: Sight and shots to a big fighter

Line of sight and shot distance between fighters SHALL be measured between their nearest cells that see each other: a
fighter SHALL see a big fighter when any of its cells is in sight, and cover, darkness and high ground SHALL be judged
on that pair.

#### Scenario: Peeking over the crate

- **WHEN** a crate hides the top-left cell of a large cyclops from a shooter but not its top-right cell
- **THEN** the shooter sees the cyclops and the shot distance is measured to the top-right cell
