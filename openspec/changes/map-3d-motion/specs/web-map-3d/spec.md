## ADDED Requirements

### Requirement: Fighters move with the frames

A motion's frames SHALL carry every living fighter's place: the map's `living` set in each frame where it changes,
each moving fighter at its frame's cell, the tree held for the client taking the last frame's. In the 3D view a card
whose cell changes between two frames SHALL slide from the old cell's centre to the new one's over the new frame's
time on the motion's effect clock, rising 0.14 of a cell at the middle of the step; a move of more than two cells in
one frame SHALL slide without rising. A motion ended early SHALL put every card where the last frame has it.

#### Scenario: A three-step walk

- **WHEN** a fighter walks from (2, 2) to (5, 2) in a motion of three frames of 120 ms each
- **THEN** the frames set `living` with the fighter at (3, 2), (4, 2) and (5, 2), and in 3D their card is half way
  between (3, 2) and (4, 2), 0.14 above the floor, 60 ms into the second frame

#### Scenario: Ended by a key

- **WHEN** the player presses a key during that walk's first frame
- **THEN** the card stands at (5, 2)

#### Scenario: A push

- **WHEN** a fighter is pushed three cells in one frame
- **THEN** their card slides the three cells without rising

### Requirement: The floor follows the frames

A motion's frames SHALL carry the floor's changed cells (`floor`), beside `cells`, the floor drawn with the frame's
flashes, glyphs and callouts; the client SHALL paint them on the 3D floor in the frame's paint, and the tree held for
the client SHALL take the last frame's floor.

#### Scenario: A flash on the floor

- **WHEN** a frame flashes the cell (6, 3) red
- **THEN** that frame's `floor` holds the cell (6, 3) with the red background, and the 3D floor shows it for the frame

### Requirement: Falls and strikes in 3D

A fighter who enters `lying` at a motion's end SHALL tip over in 3D on the lying clock the flat map's labels use, the
card turning down onto the floor about its foot toward the side they fall to; one who gets up SHALL turn back up. A
frame of phase ACT whose `flash` holds a cell another fighter stands on SHALL carry `strike` (`[actor id, x, y]`, the
first such cell), and in 3D the actor's card SHALL move a quarter of a cell toward that cell and back over the frame.
A card standing on a flashed cell SHALL be drawn in the flash's colour for that frame.

#### Scenario: A knockdown

- **WHEN** a jab knocks a fighter down, falling to the right
- **THEN** after the motion's last frame their card turns down onto the floor to the right, and lies flat once the
  lying clock's turn is done

#### Scenario: A jab lands

- **WHEN** A, at (4, 4), jabs B at (5, 4) and the hit's frame flashes (5, 4)
- **THEN** that frame carries `strike` `[A's id, 5, 4]`, A's card moves toward (5, 4) and back during it, and B's card
  is drawn in the flash's colour

### Requirement: Effects in 3D

In the 3D view the motion's fire, gore bursts, acid sprays and burns SHALL be drawn by the layers that draw them on the
flat map, each on a canvas placed like the floor's texture and laid on a plane 0.02 of a cell above the floor, on the
motion's effect clock; the fire SHALL light the map as it does on the flat map. Each burning cell SHALL also send up
embers for its burn time, and a standing flame a few embers while it burns. A shot SHALL fly 0.7 of a cell above the
floor along its line, its glyph in its colour, over the effect's time.

#### Scenario: A firebomb

- **WHEN** a firebomb bursts over five cells in 3D
- **THEN** the fire layer's flames lie on those cells, embers rise from each as the front reaches it, and the floor
  around is lit by the fire

#### Scenario: A thrown knife

- **WHEN** a knife is thrown from (2, 2) to (8, 2) in a shot of 300 ms
- **THEN** its glyph flies from above (2, 2) to above (8, 2), 0.7 over the floor, in 300 ms

### Requirement: Callouts in 3D

In the 3D view each callout (a cell flagged TOP) SHALL be drawn as a tag 1.6 cells over its cell with the callout's
glyphs and colours, unlit, over everything.

#### Scenario: A miss called out

- **WHEN** a frame calls out "miss" over a fighter's cell
- **THEN** the 3D view shows the tag "miss" over that cell for the frame

### Requirement: The side overlay in 3D

With the map's `side_overlay` on, the 3D view SHALL draw every card unlit in its side's colour, its ring twice as
thick and its name tag 1.5 times bigger.

#### Scenario: Sides shown

- **WHEN** the player presses `S` in the 3D view
- **THEN** every card is drawn flat in its side's colour, and pressing `S` again lights them as before

### Requirement: The flat map idles in 3D

While the 3D view shows, the client SHALL keep the flat map's state up to date but SHALL NOT paint its canvases;
switching to the flat map SHALL paint them at once.

#### Scenario: Back to flat after a turn

- **WHEN** a turn is played in 3D and the player presses `3`
- **THEN** the flat map shows the state after the turn at once

## REMOVED Requirements

### Requirement: A motion plays on the flat map

**Reason**: motions play in 3D ("Fighters move with the frames", "Falls and strikes in 3D", "Effects in 3D").
**Migration**: none: the flat map still plays motions when it is the view shown.
