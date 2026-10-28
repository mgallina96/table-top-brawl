## ADDED Requirements

### Requirement: Sliding ground

A map legend entry SHALL accept an optional `slide` (default false). When a push moves a fighter and they end a step on
a sliding cell, the system SHALL move them one more cell in the same direction, again while each cell they reach is
sliding, at most 3 cells beyond the push's own distance; the slide SHALL stop at a cell that isn't sliding (they stop
on it), before a blocking cell (they are slammed into it, as a push ends against a blocking cell today) or before a
fighter. Every cell the slide passes or stops on SHALL run its `shoved` effects as a push's cells do. A move, a drag
and a throw's landing SHALL not slide. The narration SHALL say the fighter skids across the cell's name, with no
number.

#### Scenario: Across the court

- **WHEN** a shove pushes a fighter one cell onto a polished floor (`slide: true`) with two more polished cells and then
  a plain cell behind
- **THEN** they end on the plain cell, three cells further than without the slide

#### Scenario: Into the ropes

- **WHEN** the slide reaches a cell next to the ring ropes (blocking, with a `shoved` effect)
- **THEN** they stop next to the ropes and the ropes' `shoved` effect applies to them

#### Scenario: The cap

- **WHEN** a push starts a slide over six sliding cells in a row
- **THEN** they move at most 3 cells beyond the push

#### Scenario: Walking is unchanged

- **WHEN** a fighter walks across sliding cells
- **THEN** they move as on plain floor

### Requirement: Darkness

A map SHALL accept an optional `dark` (default false). The system SHALL compute the map's lit cells from its legend's
lights: a cell is lit when it is within a light's radius (`light`, in cells) of a cell holding that light and the
light's cell sees it (line of sight as for actions); tilesets' lights SHALL never count. On a dark map, an opponent
action used from 2 or more cells away that is neither a movement action nor a closing one (the actions cover applies
to) against a defender on an unlit cell SHALL add 2 to the defense roll, as `["in the dark", 2]` in its parts and
`dark: true` in the record, next to any cover. Melee and neighbours SHALL be unaffected. On a map that isn't dark,
lights SHALL change nothing but the drawing.

#### Scenario: A bottle into the dark

- **WHEN** on a dark map A throws a bottle from 4 cells away at B, who stands on a cell no light reaches
- **THEN** B's defense parts include `["in the dark", 2]`

#### Scenario: Under the bulb

- **WHEN** B stands within the bulb's radius and in its sight
- **THEN** no darkness part applies

#### Scenario: Behind the chimney

- **WHEN** B is within the bulb's radius but the chimney blocks the bulb's sight of B's cell
- **THEN** B's cell is unlit and the darkness part applies

#### Scenario: Close in the dark

- **WHEN** A jabs B on an unlit cell of a dark map
- **THEN** no darkness part applies

#### Scenario: A lit map

- **WHEN** a map without `dark` has lights and B stands far from them
- **THEN** no darkness part applies

### Requirement: Soft ground

A map legend entry SHALL accept an optional `soft`, 1 or 2. When a hit throws, drags or pushes its target and the
target ends the action on a soft cell, or the hit leaves the target prone on a soft cell, the system SHALL lower the
hit's damage by the cell's `soft` (never below 0), and record it as `cushioned` (the cell's name). A soft cell's own
`shoved` effects SHALL deal their damage lowered by its `soft` the same way. The narration SHALL say the cell takes
the sting out, with no number.

#### Scenario: Thrown onto the mat

- **WHEN** a throw that would deal 5 damage lands its target on a mat with `soft: 2`
- **THEN** the target takes 3, and the record has `cushioned` naming the mat

#### Scenario: Padded ropes

- **WHEN** a fighter is shoved into ring ropes with `soft: 1` whose `shoved` effect deals 1d4
- **THEN** the effect's damage is the roll less 1, never below 0

#### Scenario: Struck while standing on it

- **WHEN** a jab hits a fighter standing on the mat and doesn't knock them down
- **THEN** the damage is not lowered
