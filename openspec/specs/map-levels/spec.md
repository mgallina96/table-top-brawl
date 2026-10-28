# map-levels Specification

## Purpose

Levels (floors) in maps: the map file's `levels`, positions on a level, stairs between levels, falls through open air, and rules that stay within a level. Created by archiving change map-levels-core.

## Requirements

### Requirement: Levels in the map file

A map SHALL accept an optional `levels`: a list of `{name, rows}`, the floors above the map's own `rows` (the ground
level, level 0), level 1 first; every level's rows SHALL have the ground level's width and height and use the map's
legend. The map SHALL accept an optional `ground_name`, the ground level's name in words (default "the ground floor"). A legend entry SHALL accept `open` (open air: nothing to stand on) and `up` (a link to the cell directly
above, on the next level). The map lint SHALL refuse open air on the ground level, an `up` cell on the top level, and
an `up` cell whose cell above is not standable, and SHALL warn about a level no stairs reach. A map without `levels`
SHALL load, play and save exactly as before.

#### Scenario: A loft with a mezzanine

- **WHEN** a map has ground rows and one level "Mezzanine" of the same size, with open air over the middle and an `up`
  stair cell under a standable mezzanine cell
- **THEN** it loads with two levels, and its lint has no error

#### Scenario: A level of the wrong size

- **WHEN** a level has one row fewer than the ground level
- **THEN** the map is refused with a message naming the level

#### Scenario: A stair into a wall

- **WHEN** an `up` cell's cell above is a wall
- **THEN** the lint refuses it, naming the cell

### Requirement: Positions on a level

A cell SHALL be written `[x, y]` on the ground level and `[x, y, z]` on level z, in fight state, scenario files
(`at`, objects' `at`), the CLI (`3,4` or `3,4,1`) and the outcome JSON; a zone SHALL be `[x1, y1, x2, y2]` on the
ground level or `[x1, y1, x2, y2, z]`. A level beyond the map's SHALL be refused where the map is known (scenario lint,
placement, the CLI). Fighters, objects, traps and the dead SHALL keep their level through a save and a resume.

#### Scenario: Placed upstairs

- **WHEN** `fights-resolve --map Loft place A 3,2,1` runs
- **THEN** A stands on the mezzanine at 3,2, and `status A` gives their position as `[3, 2, 1]`

#### Scenario: A ground-level file

- **WHEN** a scenario on a single-level map says `"at": [4, 6]`
- **THEN** it loads and saves as today, with no level written

#### Scenario: Resumed on the mezzanine

- **WHEN** a fight is saved with a fighter on level 1 and an object on level 1, and resumed
- **THEN** both are on level 1 at the same cells

### Requirement: Stairs link levels

Movement and path distance SHALL cross levels only through `up` links, both ways, each link step costing the
destination cell's cost. Walking and placement SHALL never enter or use open air. A move's path and its narration
SHALL say the fighter went up or down the stair (the entry's name).

#### Scenario: Up the stairs

- **WHEN** A on the ground level moves to a mezzanine cell 3 steps from the stair top, with speed enough
- **THEN** A's path goes through the stair cell and up its link, and A ends on the mezzanine

#### Scenario: No shortcut through the air

- **WHEN** the shortest straight line to a ground cell crosses open air on the mezzanine
- **THEN** a fighter on the mezzanine walks down the stairs instead

### Requirement: Rules stay within a level

Melee, range bands, flanking, zone of control, pushes, drags, slides and landings SHALL work within one level: a
fighter on another level SHALL be "apart" and never adjacent, no forced movement SHALL carry anyone to another level
except by a fall, and actions that need sight SHALL not reach another level (until ranged actions across levels
exist).

#### Scenario: Right above

- **WHEN** A on the mezzanine stands at the same x, y as B on the ground level
- **THEN** A and B are apart, and A can't jab B

#### Scenario: No flanking from upstairs

- **WHEN** B's ally stands on the level above, on the cell opposite A
- **THEN** A gets no flanking bonus against B

### Requirement: Falls

When a push (its slide included), a drag or a throw's landing ends a fighter's movement in open air, the system SHALL
drop them to the first standable cell below at the same x and y (the nearest free standable cell on that level when
it is taken), deal 1d6 damage per level fallen (lowered by soft ground), and make them prone unless they pass an AGI
check against 8 + 2 per level beyond the first, with the same roll as cell checks. A forced movement SHALL stop at the
first open-air cell it enters. The outcome SHALL record the fall (from, to, levels, damage, prone) and the narration
SHALL say who fell and where they landed, with no number. A fall SHALL knock down or kill like any damage.

#### Scenario: Shoved off the mezzanine

- **WHEN** B stands by the mezzanine's open edge and A's shove pushes B into the open air above the bar floor
- **THEN** B lands on the bar floor at the same x, y, takes 1d6, and is prone unless d10 + AGI reaches 8

#### Scenario: Two levels down

- **WHEN** B falls from level 2 through open air on level 1 to the ground
- **THEN** B takes 2d6, and the prone check is against 10

#### Scenario: Someone below

- **WHEN** the cell below is taken by another fighter
- **THEN** B lands on the nearest free standable cell of that level

#### Scenario: The AI sees the ledge

- **WHEN** an AI fighter can shove an enemy off the mezzanine edge or along the mezzanine
- **THEN** the shove off the edge has a terrain part for the fall and scores higher

### Requirement: Levels in words

On a map with levels, the map in words and the narration of moves and positions SHALL name the level ("on the
mezzanine"); features SHALL be found per level.

#### Scenario: Where everyone is

- **WHEN** `status --prose` runs with A on the mezzanine and B on the ground level
- **THEN** A's line names the mezzanine and B's names the ground level's name
