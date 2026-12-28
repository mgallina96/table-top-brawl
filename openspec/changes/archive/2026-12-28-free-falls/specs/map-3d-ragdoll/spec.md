## MODIFIED Requirements

### Requirement: A fall is recorded

The session SHALL keep, in the status of a fighter who lies after a turn (prone, down, unconscious, asleep or dead), `fell`. Its
`side` is written when they start lying and kept while they lie: 1 to the right, -1 to the left, away from the turn's actor by
column; 1 when they share the column, are the actor themselves or there is none. On their death it SHALL also get
`force` (by the share of their max HP that turn took: under 0.15 `light`, from 0.4 `heavy`, else `normal`), `stood`
(they were not lying before the turn), `room` (the cells free to the west, the north, the east and the south of the
one they died on, before the first that is solid, open air or off the map, on their level: 0 to 3 each) and `push`, the way from the actor to them as the signs of the columns' and the
rows' difference (`[0, 0]` with no other actor). No rule and no AI decision SHALL read it. It SHALL be saved with the
fight, go with an undo, be dropped when the fighter gets up or lives again standing, and be the same when the fight's
commands are replayed. A lying fighter SHALL lie to this side on every screen that turns one.

#### Scenario: Killed standing by a heavy blow

- **WHEN** A at (4, 4) kills B, standing at (5, 4), with a blow that takes half of B's max HP
- **THEN** B's status has `fell` `{"side": 1, "force": "heavy", "stood": true, "push": [1, 0]}` and its `room`

#### Scenario: Knocked down, then killed

- **WHEN** A, west of B, knocks B down, then C, south-east of B, kills them with a blow of a tenth of their max HP
- **THEN** after the first turn B's `fell` is `{"side": 1}`, and after the second it has the same side, `light`, `stood`
  false and the push `[-1, -1]`

#### Scenario: The room beside a wall

- **WHEN** B dies with a wall right to the east, another two cells to the north, open air three cells to the west and
  nothing within three cells to the south
- **THEN** B's `fell` has the `room` `[2, 1, 0, 3]`, also after the wall to the east is destroyed

#### Scenario: Bleeding to death on the ground

- **WHEN** a fighter lying down dies at the end of their own turn
- **THEN** their `fell` keeps its side and has the push `[0, 0]`

#### Scenario: Up again

- **WHEN** a fighter who was knocked down stands up
- **THEN** their status has no `fell`

#### Scenario: Saved, undone and replayed

- **WHEN** a fight with a knockdown to the left and a death is saved and opened again, or its commands are replayed
- **THEN** both `fell` are the same and both still lie to the same sides; after an undo of the death's turn that
  fighter's `fell` is what it was before it

### Requirement: Falls sent with the map

The map node of a `layers` session SHALL carry `falls`: `[side, force, seed, push, stood, room]` by fighter id, for each body in
`lying` whose `fell` has a `force` and whose portrait has parts; `push`, `stood` and `room` are as recorded, `room` being `[3, 3, 3, 3]` for a save without it; `seed` is a
whole number made from the fighter's id and the cell they died on. It SHALL be held back while a motion plays, as
`lying` is.

#### Scenario: Who is in it

- **WHEN** the map shows four bodies: one with parts killed standing, one with parts killed lying, one whose portrait
  has no parts and one from a save with no `fell`, and a fighter with parts who lies alive
- **THEN** `falls` has only the first two, each with its push and room, the first alone as `stood`, and it is the same after the fight is opened
  again

#### Scenario: After the blow

- **WHEN** a killing blow's motion plays
- **THEN** the client gets `falls` with `lying`, in the patch at the motion's end

### Requirement: The fall

A fall SHALL be worked out by the client from the parts, the side, the force, the seed, the push, `stood` and the room alone, in fixed steps: the
same inputs give the same pose at the same time, whatever the frames drawn. The parts SHALL stay joined at their joints,
and turn only within each joint's limits, a limit the starting pose is past being widened to hold it; the body SHALL be at rest at most 2.2 s after it starts.
- **From standing** (`stood`): the figure starts in the portrait's pose, its knees give way, and it is thrown to its
  side and carried up or down the map along the push, harder with more force, staying above the floor's line. With a push straight up or down it
  still goes to its side by half as much; with `[0, 0]` it goes to its side alone. Nothing SHALL pull it back against the blow.
- **From lying** (not `stood`): the figure starts as the tipped card shows it, turned a quarter to its side, already flat, with no
  weight in its plane. The body is jolted along the push, harder with more force, bends round it and goes limp, each
  arm and leg sliding to a place of its own; with a push of `[0, 0]` it only goes limp.

No part of a body SHALL end past the room on a side by more than a twentieth of a cell, but where the figure already reached further before the
blow; one tipped against a solid cell to the north SHALL slide down it, its feet going out.

#### Scenario: The same twice

- **WHEN** a fall is worked out in steps of 16 ms and again in one of 3 s
- **THEN** both end in exactly the same pose, and another seed ends in another

#### Scenario: Held together

- **WHEN** falls from standing and from lying, to both sides, of each force, with twenty seeds each, are followed to their end
- **THEN** every bone keeps its length within 5%, no joint is more than 10 degrees past its limit at rest, no point of
  one from standing is under the floor's line, and all are at rest by 2.2 s

#### Scenario: Away from the blow

- **WHEN** those falls end
- **THEN** in every one from standing the head has moved to the fall's side of where it stood, and in every one from
  lying with a push the body's middle has moved along the push, at most half a cell

#### Scenario: Along the push

- **WHEN** heavy falls from standing, with twenty seeds each and all the room, have the pushes `[1, 0]`, `[0, -1]` and `[0, 1]`
- **THEN** the body's middle ends, at the median, 0.8 to 1.2 cells east of its cell's middle with the first, and over
  half a cell north and south of it with the others

#### Scenario: Never back

- **WHEN** a heavy fall from standing with the push `[1, 0]` is followed to its end
- **THEN** the foot's place on the floor under the card never moves west

#### Scenario: Against a wall

- **WHEN** falls from standing and from lying along each of the eight ways, with twenty seeds each, have a room of 0, and
  then of 1, on the sides they are thrown to
- **THEN** no part ends past the solid cell's side by more than a twentieth of a cell, every bone keeps its length within
  5%, and all are at rest by 2.2 s

#### Scenario: Limp with no blow

- **WHEN** a fall from lying has the push `[0, 0]`
- **THEN** its end pose is not the one it starts in, and its middle is within a tenth of a cell of where it was

#### Scenario: A pose past a limit

- **WHEN** a portrait's `stand` bends an elbow 150 degrees, its limit being 130, and the fall's first 50 ms are worked out
- **THEN** the elbow is within 20 degrees of where it started, and that bend is within its limit

#### Scenario: Unchanged without garments

- **WHEN** a portrait of 96 rows whose parts have no garments falls with a given side, force, seed and push
- **THEN** its end pose is the one it had before garments existed

### Requirement: The ragdoll in 3D

In the 3D view, a fighter in `falls` whom the client had drawn standing SHALL collapse on their card when they enter
`lying`: the card tips from its lean back onto the floor about its foot while the body falls in its plane, and the body
lies where the fall leaves it, on its cell or beside it. One whom the client had drawn lying alive SHALL go limp where they lie, their card flat
throughout, when they enter `falls`. The mosaic SHALL be drawn again for each pose on the portrait's own pixel size, in the
palette's colours alone, over the black rim. The pose at rest SHALL be the body from then on, and nothing more is drawn
for it. A body the client had not drawn alive just before SHALL be drawn at rest at once, in the same pose. A frame that comes
late SHALL draw the pose of its own time.

#### Scenario: A death seen

- **WHEN** a fighter with parts is killed standing, in 3D
- **THEN** after the motion's last frame their card's picture changes from frame to frame as it tips, then stays, flat on
  the floor, where the fall left it

#### Scenario: Killed while down

- **WHEN** a fighter with parts, knocked down on an earlier turn, is killed in 3D
- **THEN** after the motion's last frame the body jolts and goes limp on the floor, never standing up or tipping again,
  and stays in the pose it ends in

#### Scenario: Opened again

- **WHEN** the page is loaded again after that death
- **THEN** the body is drawn at once in the same pose, with no fall

#### Scenario: No parts

- **WHEN** a fighter with no portrait, or a portrait with no parts, is killed standing, and another while lying
- **THEN** the first's card tips over whole and the second's stays as it lies, as before

#### Scenario: A knockdown

- **WHEN** a fighter with parts is knocked down alive
- **THEN** their card tips over whole, and turns back up when they stand

#### Scenario: Only the palette

- **WHEN** a pose is drawn with no soil
- **THEN** every pixel is a palette colour, the rim's black or nothing

### Requirement: A fallen body is a card

A fallen body SHALL take the light, the shade, the fog and the levels as any lying card does. In the side overlay it SHALL have the portrait's border round its shape as it lies, and no ring
and no name tag. A click on its ink SHALL be a click on the cell they died on, wherever it lies, unless a living fighter's card is
under the mouse too: theirs comes first.

#### Scenario: The border of a body

- **WHEN** the side overlay shows with a fallen body on the map
- **THEN** the border follows the body's shape as it lies, not the standing portrait's

#### Scenario: A click on a body

- **WHEN** the mouse clicks an arm that lies over the next cell
- **THEN** the cell sent is the body's

#### Scenario: Someone stands over it

- **WHEN** a body lies over the next cell, a living fighter stands there, and the mouse clicks that fighter
- **THEN** the cell sent is the living fighter's

