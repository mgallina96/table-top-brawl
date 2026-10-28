## MODIFIED Requirements

### Requirement: Rules stay within a level

Melee, range bands, flanking, zone of control, pushes, drags, slides and landings SHALL work within one level: a
fighter on another level SHALL be "apart" and never adjacent, and no forced movement SHALL carry anyone to another
level except by a fall. Actions that need sight SHALL reach another level only as "Sight and range across levels"
allows. Lights SHALL light only their own level, and the map in words SHALL name only features on the fighter's level.

#### Scenario: Right above

- **WHEN** A on the mezzanine stands at the same x, y as B on the ground level
- **THEN** A and B are apart, and A can't jab B

#### Scenario: No flanking from upstairs

- **WHEN** B's ally stands on the level above, on the cell opposite A
- **THEN** A gets no flanking bonus against B

#### Scenario: A lamp by the floor's edge

- **WHEN** a lamp on the ground level stands two cells from where the mezzanine's rows begin in the map's layout
- **THEN** no mezzanine cell is lit by it

### Requirement: Falls

When a push (its slide included), a drag or a throw's landing ends a fighter's movement in open air, the system SHALL
drop them level by level at the same x and y while the cell below is open air, and land them on the first level whose
cell is not open air: on that cell when they can stand on it and it is free, else on the nearest free standable cell of
that level, nearest by walking steps from that cell (from its standable neighbours when it can't be stood on), then by
distance, then top-left first; a blocking obstacle on that level (a table, a counter, a wall) SHALL stop the fall there
and its `shoved` effects SHALL apply to the faller as if they were slammed into it. The fall SHALL deal 1d6 damage per
level fallen (lowered by soft ground) and make them prone unless they pass an AGI check against 8 + 2 per level beyond
the first, with the same roll as cell checks. A forced movement SHALL stop at the first open-air cell it enters. The
outcome SHALL record the fall (from, to, levels, damage, prone, and the obstacle when there is one) and the narration
SHALL say who fell and where they landed, with no number. A fall SHALL knock down or kill like any damage. The map
lint SHALL warn about open air above a cell that can't be stood on.

#### Scenario: Shoved off the mezzanine

- **WHEN** B stands by the mezzanine's open edge and A's shove pushes B into the open air above the bar floor
- **THEN** B lands on the bar floor at the same x, y, takes 1d6, and is prone unless d10 + AGI reaches 8

#### Scenario: Two levels down

- **WHEN** B falls from level 2 through open air on level 1 to the ground
- **THEN** B takes 2d6, and the prone check is against 10

#### Scenario: Someone below

- **WHEN** the cell below is taken by another fighter
- **THEN** B lands on the nearest free standable cell of that level

#### Scenario: Onto the counter

- **WHEN** B falls from the mezzanine through open air above the bar counter (blocking, with a `shoved` effect)
- **THEN** B lands on a free cell beside the counter on the edge's side, takes 1d6 and the counter's `shoved` effect

#### Scenario: Not into the next room

- **WHEN** the cell below the open air is a wall between two rooms, and the nearest free cells by distance are one in
  each room
- **THEN** B lands in the room reachable by walking from the cells beside the wall under the edge, the nearer by steps

#### Scenario: Stopped on the middle level

- **WHEN** B falls from level 2 through open air, and level 1's cell below is a table
- **THEN** B lands beside the table on level 1 after a one-level fall, and never reaches the ground

#### Scenario: The AI sees the ledge

- **WHEN** an AI fighter can shove an enemy off the mezzanine edge or along the mezzanine
- **THEN** the shove off the edge has a terrain part for the fall and scores higher

#### Scenario: Lint

- **WHEN** a map has open air directly above a wall
- **THEN** the lint warns about it, naming the cell

## ADDED Requirements

### Requirement: Sight and range across levels

A fighter SHALL see a cell on another level when the line between them, taken in three dimensions (each fighter's eye
at the middle of their level's height), passes through open air wherever it crosses a level's floor, and is not
blocked by an opaque cell of the level it is passing through; cells under solid floor SHALL be out of sight from above
unless the line comes in past the floor's edge. Across levels, the distance for range SHALL be the horizontal distance
(the larger of the x and y differences) plus 1 per level of difference; a throw SHALL be refused beyond the throw range
by that distance, and an object's far modifier SHALL use it. Every action that needs sight at range today SHALL be
usable across levels when the target is seen and in range.

#### Scenario: A bottle down from the mezzanine

- **WHEN** A on the mezzanine, by its open edge, throws a bottle at B on the ground 3 cells away horizontally and in
  sight through the open air
- **THEN** the throw is legal, and its distance is 4

#### Scenario: Under the balcony

- **WHEN** B stands on the ground under the mezzanine's solid floor, away from its edge
- **THEN** A on the mezzanine can't see B, and the throw is refused with "can't see B"

#### Scenario: Too far

- **WHEN** the horizontal distance is 6 and B is one level below
- **THEN** the throw is refused as too far (7 is beyond the throw range)

### Requirement: High ground

An action used across levels SHALL get, on the attack roll, `["from above", 1]` when the attacker's level is higher
than the defender's, and `["from below", -1]` when it is lower, recorded in the outcome as `high_ground` (`above` or
`below`). The narration SHALL say the action came down from or went up at the level, with no number.

#### Scenario: Throwing down

- **WHEN** A on the mezzanine throws at B on the ground
- **THEN** A's attack parts include `["from above", 1]` and the summary says A threw down from the mezzanine

#### Scenario: Throwing up

- **WHEN** B on the ground throws back at A on the mezzanine
- **THEN** B's attack parts include `["from below", -1]`

#### Scenario: Same level

- **WHEN** A and B are on the same level
- **THEN** no high-ground part applies

### Requirement: Cover across levels

Cover SHALL apply to an action across levels when the line crosses, on the defender's level, a cell with cover next to
the defender and not next to the attacker's cell on that level; the highest value counts, as for cover on one level.

#### Scenario: Behind the railing

- **WHEN** B on the mezzanine stands behind its railing (cover 1) and A throws at B from the ground through the open air
- **THEN** B's defense parts include `["behind the railing", 1]`, and A's attack parts `["from below", -1]`
