# map-3d-ragdoll Specification

## Purpose
How a death, or being downed, looks in the 3D view for a fighter whose portrait has parts: what the fight records of a fall, how it is sent,
how the body collapses from standing or goes limp on the ground, and the body it leaves, gore and all.
## Requirements
### Requirement: A fall is recorded

The session SHALL keep, in the status of a fighter who lies after a turn (prone, down, unconscious, asleep or dead), `fell`. Its
`side` is written when they start lying and kept while they lie: 1 to the right, -1 to the left, away from the turn's actor by
column; 1 when they share the column, are the actor themselves or there is none. On their death it SHALL also get
`force` (by the share of their max HP that turn took: under 0.15 `light`, from 0.4 `heavy`, else `normal`), `stood`
(they were not lying before the turn), `room` (the cells free to the west, the north, the east and the south of the
one they died on, before the first that is solid, open air or off the map, on their level: 0 to 3 each) and `push`, the way from the actor to them as the signs of the columns' and the
rows' difference (`[0, 0]` with no other actor). A living fighter who stood SHALL get the same keys, and `at`, their cell, when another's turn lays
them down or they fall down, unconscious or asleep on their own; one who only goes prone on their own turn gets the side
alone. While they lie, all but the side SHALL be dropped only when they are on another cell: a blow leaves it. Killed on that
cell, their death's `fell` SHALL also have `after`: the side, the force, the push and the room of the fall that downed them.
It is for the picture alone: their cell never changes. No rule and no AI decision SHALL read it. It SHALL be saved with the
fight, go with an undo, be dropped when the fighter gets up or lives again standing, and be the same when the fight's
commands are replayed. A lying fighter SHALL lie to this side on every screen that turns one.

#### Scenario: Killed standing by a heavy blow

- **WHEN** A at (4, 4) kills B, standing at (5, 4), with a blow that takes half of B's max HP
- **THEN** B's status has `fell` `{"side": 1, "force": "heavy", "stood": true, "push": [1, 0]}` and its `room`

#### Scenario: Knocked down, then killed

- **WHEN** A, west of B, knocks B down, then C, south-east of B, kills them with a blow of a tenth of their max HP
- **THEN** after the first turn B's `fell` has the side 1, `stood` true, the push `[1, 0]` and `at` B's cell, and after the second it has `after`, the first fall, and the same side, `light`, `stood`
  false and the push `[-1, -1]`

#### Scenario: The room beside a wall

- **WHEN** B dies with a wall right to the east, another two cells to the north, open air three cells to the west and
  nothing within three cells to the south
- **THEN** B's `fell` has the `room` `[2, 1, 0, 3]`, also after the wall to the east is destroyed

#### Scenario: Bleeding to death on the ground

- **WHEN** a fighter lying down dies at the end of their own turn
- **THEN** their `fell` keeps its side and has the push `[0, 0]`

#### Scenario: Hit while down

- **WHEN** a fighter who was knocked down is missed by a blow, and then hurt by another that leaves them alive
- **THEN** their `fell` is unchanged after both

#### Scenario: Moved while down

- **WHEN** a fighter who was knocked down is moved to another cell and still lies
- **THEN** their `fell` is the side alone, and in 3D they lie whole on their new cell

#### Scenario: Lying down with care

- **WHEN** a fighter goes prone on their own turn
- **THEN** their `fell` is the side alone, and in 3D their card tips over whole on their cell

#### Scenario: Up again

- **WHEN** a fighter who was knocked down stands up
- **THEN** their status has no `fell`

#### Scenario: Saved, undone and replayed

- **WHEN** a fight with a knockdown to the left and a death is saved and opened again, or its commands are replayed
- **THEN** both `fell` are the same and both still lie to the same sides; after an undo of the death's turn that
  fighter's `fell` is what it was before it

### Requirement: Falls sent with the map

The map node of a `layers` session SHALL carry `falls`: `[side, force, seed, push, stood, room]` by fighter id, and
seventh the entry of the fall in `after`, if there is one, with the same seed and `stood` true, for each fighter in
`lying` whose `fell` has a `force`, dead or alive on the cell of its `at`, and whose portrait has parts; `push`, `stood` and `room` are as recorded, `room` being `[3, 3, 3, 3]` for a save without it; `seed` is a
whole number made from the fighter's id and the cell they died, or were downed, on. It SHALL be held back while a motion plays, as
`lying` is.

#### Scenario: Who is in it

- **WHEN** the map shows four bodies: one with parts killed standing, one with parts killed lying, one whose portrait
  has no parts and one from a save with no `fell`, and three fighters with parts who lie alive: one whose `fell` is the
  side alone, one downed on their cell and one moved since
- **THEN** `falls` has only the first two and the one downed on their cell, each with its push and room, the first alone as `stood`, and it is the same after the fight is opened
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

- **From an earlier fall** (`after`): the figure starts as that fall, at rest, left it, with its garments, and takes the jolt
  alone: no limb lets go again, and with a push of `[0, 0]` it stays as it lies.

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

#### Scenario: Killed as they lay thrown

- **WHEN** falls with an `after`, with twenty seeds each, are followed to their end, with a push and with none
- **THEN** each starts with every point where the first fall left it on the map, is at rest by 2.2 s, and with no push its
  middle ends within a tenth of a cell of where it was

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
palette's colours alone, over the black rim. The pose at rest SHALL be the body until it is taken (map-3d-drag), and nothing more is drawn
for it. One downed alive SHALL collapse the same way, keep their name tag and be clicked and targeted
on their own cell, and SHALL NOT be taken by the grab mode; hurt again they SHALL stay in
the pose they lie in, with their new stains, and killed there SHALL go on from it, flat. Once out of `falls` they SHALL lie
whole on their cell, or turn up from it if they stand. A body the client had not drawn alive just before SHALL be drawn at rest at once, in the same pose. A frame that comes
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

- **WHEN** a fighter with parts is knocked down alive, and later stands
- **THEN** their body collapses as one killed standing does, a click on it is one on their cell, and their card turns
  back up on that cell

#### Scenario: Hit while down

- **WHEN** a fighter with parts who was thrown when downed is hurt again, and then killed, with the gore flag on
- **THEN** after the first blow they lie in the same pose with the new stains, and after the second the blow shoves them on
  from there, never jumping back to their cell

#### Scenario: Only the palette

- **WHEN** a pose is drawn with no soil
- **THEN** every pixel is a palette colour, the rim's black or nothing

### Requirement: The turn waits for the body

In the 3D view, a turn that throws a body SHALL go on to the next one only once the body, and every piece of it, has stopped
moving and has lain still for 700 ms more, for 5 s at the most: the motion lasts until then, so a key or a press ends the wait
as it ends the motion, and the auto-play delay starts after it. The blood may still spread. Where the 3D view doesn't
show, nothing SHALL wait. The `play` of such a turn SHALL carry what lays the bodies (`rest`), and the server's fallback for
a silent client SHALL be `FALL_SLACK` (6 s) longer.

#### Scenario: The turn waits for the body

- **WHEN** a fighter with parts is knocked down in 3D while auto-play runs
- **THEN** they fall while it is still the same turn, and the next begins once they have lain still for a moment, the
  body not falling again

### Requirement: The ragdoll keeps the card's gore

A ragdoll SHALL keep every stain the standing card had, with the gore flag on (Soiled cards in 3D): blood or the fighter's
own material in its colour, char, acid and poison, in the same amounts, seeded by the same fighter. A stain SHALL start where it was on the
standing or lying figure and stay on that place of its part or garment while the body falls and at rest, never sliding over it, and only
over the body's ink. A body whose soil changes SHALL be drawn again with it in the pose it lies in. With the flag off
there SHALL be none.

#### Scenario: Stains through a fall

- **WHEN** a fighter with soil `{"blood": 0.5, "burnt": 0.3}` and parts is killed standing, and another while lying, the gore flag on
- **THEN** the first pose, the ones on the way and the one at rest all hold the blood's reds and the char's colour, each
  stained place of a part being the same in all of them

#### Scenario: No jump at the start

- **WHEN** the figure's starting pose is stained
- **THEN** its stained pixels are those the card's own painter stains on that same picture

#### Scenario: Another material

- **WHEN** the one killed bleeds oil of the colour #1a4fd0
- **THEN** the body at rest has oil's stains, and no blood's reds

#### Scenario: Soiled after death

- **WHEN** the soil of a body at rest grows
- **THEN** its picture has more stained pixels, and its pose is the same

#### Scenario: The gore flag off

- **WHEN** the same fighter falls with the gore flag off
- **THEN** no pixel is a stain's

#### Scenario: Blood on a skirt

- **WHEN** a fighter in a closed garment with soil `{"blood": 0.5}` is killed standing, the gore flag on
- **THEN** the garment has blood's reds in the first pose and at rest, on the same places of it, and the legs it hid at the
  start have none there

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

### Requirement: Garments in a fall

A body whose parts have garments SHALL wear them through the fall: each garment's top moves with the torso, its lower part with
the thighs it follows, lagging behind them, swinging and settling a little askew, by the fall's seed alone. The same inputs SHALL give the same garments at the
same time, whatever the frames drawn, and the body with its garments SHALL be at rest at most 2.2 s after the start. A
`closed` garment SHALL keep the knees no further apart than its hem's width, keep its width when the legs cross and lie over both thighs.

#### Scenario: The same twice

- **WHEN** a fall in a skirt is worked out in steps of 16 ms and again in one of 3 s
- **THEN** the body and every point of the skirt end in the same place, and another seed ends in another

#### Scenario: It lags

- **WHEN** a fighter in a skirt is thrown to the right
- **THEN** during the fall the hem's middle trails where the thighs would carry it, and at rest it is within 10 units (a
  96th of the figure's height each) of there

#### Scenario: The knees in a skirt

- **WHEN** falls from standing and from lying in a closed garment, with twenty seeds each, are followed to their end
- **THEN** at rest the knees are never further apart than the hem's width by more than 5%, and all are at rest by 2.2 s

#### Scenario: An open coat

- **WHEN** a body with a left and a right panel falls and its legs part
- **THEN** each panel goes with its own leg, and the knees are limited by the joints alone

### Requirement: Garments drawn

The mosaic SHALL draw the garments `behind` before the legs, and the others over the legs and the torso, under the arms and the head, in the palette's colours, bent, with no gap inside
them. What a `closed` garment covers of the upper legs SHALL not be drawn, so that no bare thigh shows beside it. A leg's pixels beside a garment's edge SHALL be darkened, as the body's beside an arm; a colour's
darker one SHALL keep its tint: a white's is a grey. The border, the rim, the middle and the click of a fallen body SHALL count its garments.

#### Scenario: No bare thigh

- **WHEN** the falls of the closed garment are drawn every 0.1 s
- **THEN** no pixel is of the covered part of an upper leg, and the body is one connected shape, but for bits of two pixels at most

#### Scenario: The lining behind the legs

- **WHEN** a body with a garment `behind` and two panels lies with its legs apart
- **THEN** the lining's colour shows between the legs, and never over a leg

#### Scenario: A grey shadow

- **WHEN** the palette has a white, a grey and a light brown, the brown nearer in light to a shaded white than the grey is
- **THEN** the white's darker colour is the grey

#### Scenario: A finer portrait

- **WHEN** the same figure falls from a portrait of 96 rows and from one of 128
- **THEN** both end in the same pose, the second drawn on a grid a third finer, and neither reaches the canvas's edge

