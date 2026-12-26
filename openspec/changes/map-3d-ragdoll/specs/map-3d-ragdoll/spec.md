## ADDED Requirements

### Requirement: A death records the fall

The session SHALL give each fighter who died in a turn, in their status, `fell`: `side` (1 to the right, -1 to the left:
away from the turn's actor by column; 1 when they share the column, are the actor themselves or there is none),
`force` (by the share of their max HP the turn took: under 0.15 `light`, from 0.4 `heavy`, else `normal`) and `stood`
(they were not prone, down, unconscious or asleep before the turn). No rule and no AI decision SHALL read it. It SHALL be
saved with the fight, go with an undo, be dropped when the fighter lives again, and be the same when the fight's commands
are replayed. The dead SHALL fall to this side on every screen that turns a lying fighter.

#### Scenario: Killed by a heavy blow

- **WHEN** A at (4, 4) kills B, standing at (5, 4), with a blow that takes half of B's max HP
- **THEN** B's status has `fell` `{"side": 1, "force": "heavy", "stood": true}`

#### Scenario: Killed on the ground

- **WHEN** A, standing east of a prone B, kills them with a blow of a tenth of their max HP
- **THEN** B's `fell` has the side -1, `light` and `stood` false

#### Scenario: Saved, undone and replayed

- **WHEN** a fight with that death is saved and opened again, or its commands are replayed
- **THEN** B's `fell` is the same, and B still lies to the same side; after an undo of the turn B has none

### Requirement: Falls sent with the map

The map node of a `layers` session SHALL carry `falls`: `[side, force, seed]` by fighter id, for each body in `lying`
that died standing and whose portrait has parts; `seed` is a whole number made from the fighter's id and the cell they
died on. It SHALL be held back while a motion plays, as `lying` is.

#### Scenario: Who is in it

- **WHEN** the map shows four bodies: one with parts killed standing, one with parts killed prone, one whose portrait has
  no parts and one from a save with no `fell`
- **THEN** `falls` has only the first, and it is the same after the fight is opened again

#### Scenario: After the blow

- **WHEN** a killing blow's motion plays
- **THEN** the client gets `falls` with `lying`, in the patch at the motion's end

### Requirement: The fall

A fall SHALL be worked out by the client from the parts, the side, the force and the seed alone, in fixed steps: the
same inputs give the same pose at the same time, whatever the frames drawn. The parts SHALL stay joined at their joints,
turn only within each joint's limits, and stay above the floor's line; the body SHALL be thrown to its side, harder with
more force, and SHALL be at rest at most 2.2 s after it starts.

#### Scenario: The same twice

- **WHEN** a fall is worked out in steps of 16 ms and again in one of 3 s
- **THEN** both end in exactly the same pose, and another seed ends in another

#### Scenario: Held together

- **WHEN** falls to both sides, of each force, with twenty seeds each, are followed to their end
- **THEN** every bone keeps its length within 5%, no joint is more than 10 degrees past its limit at rest, no point is
  under the floor's line, and all are at rest by 2.2 s

#### Scenario: Away from the blow

- **WHEN** those falls end
- **THEN** in every one the head has moved to the fall's side of where it stood

### Requirement: The ragdoll in 3D

In the 3D view, a fighter in `falls` whom the client had drawn standing SHALL collapse on their card when they enter
`lying`: the card tips from its lean back onto the floor while the body falls in its plane, and the body's middle ends
on the middle of their cell. The mosaic SHALL be drawn again for each pose on the portrait's own pixel size, in the
palette's colours alone, over the black rim. The pose at rest SHALL be the body from then on, and nothing more is drawn
for it. A body the client had not drawn standing SHALL be drawn at rest at once, in the same pose. A frame that comes
late SHALL draw the pose of its own time.

#### Scenario: A death seen

- **WHEN** a fighter with parts is killed standing, in 3D
- **THEN** after the motion's last frame their card's picture changes from frame to frame as it tips, then stays, flat on
  the floor, its middle on their cell's

#### Scenario: Opened again

- **WHEN** the page is loaded again after that death
- **THEN** the body is drawn at once in the same pose, with no fall

#### Scenario: No parts

- **WHEN** a fighter with no portrait, or a portrait with no parts, is killed standing
- **THEN** their card tips over whole, as before

#### Scenario: A knockdown

- **WHEN** a fighter with parts is knocked down alive
- **THEN** their card tips over whole, and turns back up when they stand

#### Scenario: Only the palette

- **WHEN** a pose is drawn with no soil
- **THEN** every pixel is a palette colour, the rim's black or nothing

### Requirement: The ragdoll keeps the card's gore

A ragdoll SHALL keep every stain the standing card had, with the gore flag on (Soiled cards in 3D): blood or the fighter's
own material in its colour, char, acid and poison, in the same amounts, seeded by the same fighter. A stain SHALL start where it was on the
standing figure and stay on that place of its part while the body falls and at rest, never sliding over it, and only
over the body's ink. A body whose soil changes SHALL be drawn again with it in the pose it lies in. With the flag off
there SHALL be none.

#### Scenario: Stains through a fall

- **WHEN** a fighter with soil `{"blood": 0.5, "burnt": 0.3}` and parts is killed standing, the gore flag on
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

### Requirement: A fallen body is a card

A fallen body SHALL take the light, the shade, the fog and the levels as any lying card does. In the side overlay it SHALL have the portrait's border round its shape as it lies, and no ring
and no name tag. A click on its ink SHALL be a click on its cell.

#### Scenario: The border of a body

- **WHEN** the side overlay shows with a fallen body on the map
- **THEN** the border follows the body's shape as it lies, not the standing portrait's

#### Scenario: A click on a body

- **WHEN** the mouse clicks an arm that lies over the next cell
- **THEN** the cell sent is the body's
