# map-3d-drag Specification

## Purpose
TBD - created by archiving change drag-the-fallen. Update Purpose after archive.
## Requirements
### Requirement: The grab mode

On the fight screen `g` SHALL turn a grab mode on and off, whatever panel has the focus, answered in the browser with no wait for the
server. It SHALL work only while the 3D view draws the map: otherwise `g` SHALL leave it off with the notice "Grab works in the 3D view".
Turned on, the notice SHALL be "Grab: drag a body, Shift lifts it", and while it is on the map's bottom border SHALL say "grab". Esc SHALL turn it
off before it does anything else; a switch to the tactical view and the map being hidden SHALL turn it off too. A fight SHALL open with it off, and it
SHALL NOT be written to the settings. In a text field `g` SHALL be the field's.

#### Scenario: On and off

- **WHEN** a fight shows its map in 3D and the player presses `g`, then `g` again
- **THEN** the mode is on after the first press, with "grab" on the map's border, and off after the second

#### Scenario: In the tactical view

- **WHEN** the tactical view shows and the player presses `g`
- **THEN** the mode stays off and the notice is "Grab works in the 3D view"

#### Scenario: Esc leaves it first

- **WHEN** the log is maximised, the mode is on and the player presses Esc, then Esc again
- **THEN** the first turns the mode off with the log still maximised, and the second gives the room back

#### Scenario: A switch of view

- **WHEN** the mode is on, a body is held and the player switches to the tactical view
- **THEN** the body is let go and the mode is off, also after the switch back

### Requirement: What can be taken

In the mode a press of the left button on the ink of a body in `falls`, on the level shown, SHALL take it at the point pressed, by the part under
it, or for a garment by the nearest part it covers. A piece that came off (dismemberment) SHALL be taken by itself. Where
bodies overlap, the one last taken SHALL come first, and a body SHALL come before a living fighter's card and a standing cell in front of it. One whose
fall is still running or whose parts still bleed SHALL NOT be taken, nor SHALL a living fighter or a body whose portrait has no parts. The pointer SHALL be a `grab`
hand over what can be taken and a `grabbing` one while it is held. The middle button SHALL still move the view.

#### Scenario: Taken by a leg

- **WHEN** the mode is on and the player presses on the shin of a body at rest
- **THEN** it is held by that lower leg, at the point pressed, and no point of it has moved

#### Scenario: Behind a fighter

- **WHEN** a living fighter stands over a body's arm and the player presses where both have ink
- **THEN** the body is taken

#### Scenario: Not yet

- **WHEN** the player presses on a body 1 s after the blow that killed it
- **THEN** nothing is taken

#### Scenario: A piece

- **WHEN** a body lost a forearm and the player drags the forearm three cells away
- **THEN** the forearm moves and the body doesn't

### Requirement: The hand

A held part SHALL follow the mouse as a hand with weight would bring it: at most 10 cells a second, speeding up and slowing down at a
limited pace, and never past the mouse by more than a twentieth of a cell.
- **Sliding:** the body is dragged over the floor by the part held.
- **Lifting:** while Shift is held, the part rises to 2 cells over what is under it and the body hangs from it; Shift let go, it is
  lowered to what is under it.
- **Letting go:** the button released, the page losing the focus or the mode turned off SHALL let the body go with the speed it has, at most 9 cells a second.

The body SHALL be held inside the map. A turn that plays, by a player or the AI, SHALL leave the body in the hand.

#### Scenario: No overshoot

- **WHEN** a body held by a wrist, by a foot or by the trunk is dragged 6 cells in a tenth of a second and the mouse then stops, sliding and lifted
- **THEN** the point held never passes the mouse by more than 0.05 of a cell, and is there within 1.5 s

#### Scenario: Lifted and lowered

- **WHEN** a body held by a hand is lifted on the bare floor, and Shift is let go with the button still pressed
- **THEN** the hand held is 2 cells up, no point of the body on the floor under it, and then on the floor again

#### Scenario: Thrown

- **WHEN** a lifted body moving 8 cells a second is let go
- **THEN** it goes on the way it moved and lands past the point it was let go over

#### Scenario: A turn meanwhile

- **WHEN** an AI's turn plays while a body is held
- **THEN** the body is still held after it, and the turn's motion was drawn

### Requirement: How a dragged body moves

A taken body SHALL move in three dimensions, in fixed steps, under its weight, by the approved numbers: joined at its joints, each held within its
limits (one the starting pose is past being widened to hold it), bending at the waist. Lifted, it SHALL swing. With the
mouse still it SHALL come to a stop, whatever part it is held by. Let go, it SHALL be at rest within 4 s and is stepped no more.
With no back in its portrait (fighter-portraits), its front SHALL never be turned away from the camera for longer than an instant, and at rest it SHALL look up; with one, it
SHALL keep the side it is on (The two sides of a body). A late frame SHALL slow it, never make it jump.

#### Scenario: It swings

- **WHEN** a body hanging still from its head, a forearm, a lower leg or the trunk is moved 6 cells in a tenth of a second and stopped
- **THEN** its middle swings at least 45 degrees behind the hand, then at least 30 past it, and is within 15 degrees of its rest after 4 s

#### Scenario: Still in the hand

- **WHEN** bodies are lifted by each of eight parts with twelve seeds each, moved about, and then held 8 s with the mouse still
- **THEN** in the next second no point's speed changes by more than a twentieth of the body's weight in 20 ms, a leg pointing straight up included

#### Scenario: The recorded drags

- **WHEN** the drags of `drags.json` (the user's own, which made earlier versions twitch) are played with the approved numbers
- **THEN** with the hand still no point is kicked back and forth, and in at most 3% of the pictures does anything drawn, a part or a garment, jump by more than 4 units

#### Scenario: Held together

- **WHEN** thirty random drags that slide, thirty that lift and thirty of both, about a room with a wall, a counter, a table and a crate, are followed until
  the body rests
- **THEN** 99% of the time every bone keeps its length within 5%, at rest within 1%, and every body rests within 4 s

#### Scenario: With no back

- **WHEN** a body whose portrait has no back is dragged, lifted, swung and let go as in `drags.json`
- **THEN** each of its points is, step by step, exactly where it was before backs came

### Requirement: What stands in the way

No point of a taken body SHALL be inside a standing cell, held, thrown or at rest. A cell at least 0.8 of a cell tall, as
`solids` has it and not as it is cut for the view, SHALL stop a body at any height, and so SHALL open air, a stair and the map's edge. A lower one SHALL hold what lies
on it: a body SHALL come to rest on top of it, draped over its edge, or on the floor beside it, as its weight takes it. When a standing
cell under or beside a moved body changes, the body SHALL move again until it rests. Bodies and fighters SHALL pass through one another.

#### Scenario: Swung against a wall

- **WHEN** a lifted body is swung at a wall drawn cut low
- **THEN** no point of it is ever past the wall's side

#### Scenario: Dropped over furniture

- **WHEN** bodies hanging still are let go over the middle and the edges of a counter 0.62 tall, a table 0.5 tall and a crate 0.3 tall, fifteen seeds each
- **THEN** all come to rest within 4 s, none inside anything, and over the middle of the counter each rests on its top at least in part

#### Scenario: Over a hole

- **WHEN** a body is dragged at open air
- **THEN** it stops at its edge

#### Scenario: The table goes

- **WHEN** a body lies on a table and a turn destroys the table
- **THEN** the body falls to the floor and rests there

### Requirement: A dragged body is drawn

A taken body SHALL be drawn as the camera sees it, on the portrait's own pixel size, in the palette's colours alone, over the black rim, with its garments,
its soil and its raw ends each on their place, and lying over what holds it up. Its first picture SHALL be in the pose the body showed when taken. Nothing drawn
SHALL turn over between two pictures, but for a body turned over (The two sides of a body): the way each part looks SHALL turn at a limited pace, and a garment's two sides SHALL never change places. Off the floor it SHALL cast a round shadow
on what is under it. It SHALL take the light, the shade and the fog of where it lies, and the side overlay's border SHALL follow it. The blood it shed SHALL stay where it was, but for what dragged bodies wipe up (map-3d-smears).

#### Scenario: Only the palette

- **WHEN** a clean body is drawn lifted, swinging and at rest over a counter
- **THEN** every pixel is a palette colour, the rim's black or nothing

#### Scenario: A coat with crossing legs

- **WHEN** a body in a closed garment is swung by a thigh so that its legs cross and part again
- **THEN** the hem's left end is never right of its right end across the hips

#### Scenario: Stained

- **WHEN** a body with soil `{"blood": 0.5}` is lifted and dropped
- **THEN** each stained place of a part is the same before, during and after

#### Scenario: The pool stays

- **WHEN** a body that lost a leg is lifted off its pool and carried five cells away
- **THEN** the pool is where it was

### Requirement: Where a moved body is

A moved body SHALL still count on the cell it died on: no command and no message about it SHALL go to the host, and with the mode off a click on it SHALL be a click on
that cell. Its place and pose SHALL last through turns, through the mode turned off and on, and through the tactical view and back, where its label shows on
its own cell. They SHALL be forgotten, the body being again as its fall left it, when the page is loaded again and when its entry in `falls` goes or changes.

#### Scenario: Clicked where it lies now

- **WHEN** a body that died at (5, 4) was dragged to (9, 4), the mode is off and the player clicks it
- **THEN** the cell sent is (5, 4)

#### Scenario: Through the tactical view

- **WHEN** a body was dragged and the player switches to the tactical view and back
- **THEN** it lies where it was dragged, in the same pose

#### Scenario: Undone

- **WHEN** a body was dragged and the turn that killed it is undone, then played again
- **THEN** the fighter stands in their cell, and then the body lies as the fall leaves it

#### Scenario: Loaded again

- **WHEN** a body was dragged and the page is loaded again
- **THEN** it lies as its fall left it

### Requirement: The two sides of a body

A body whose portrait has a back SHALL always be on one of two sides: its front to the camera, or its back; lying, face up or face down. When first taken it SHALL be on the side its fall left it on, and it SHALL be held to its side within 32 degrees, lifted,
sliding, thrown and at rest. Off the floor the length of its trunk SHALL NOT come nearer than 33 degrees to the way the camera looks.

The one way to the other side SHALL be a turn: the whole body, as one, about its length or the line it hangs along, in one direction, within 0.6 s. A turn SHALL start:
- **By the key:** `f` while the body is in the hand, lifted or not.
- **By the drag:** the body lies, and a hand moving at 1.5 cells a second or more has pulled it 30 degrees off its side for 0.2 s; at least 1.2 s after the last turn.

Lifted, nothing but the key SHALL turn it. A piece that came off SHALL have two sides only if it has a trunk (`half`); any other SHALL show its front.

#### Scenario: Turned over in the air

- **WHEN** a body hangs still from its head, a hand, a foot or the trunk and the player presses `f`, then `f` again a second later
- **THEN** it shows its back within 0.6 s and its front within 0.6 s of the second press, having changed side once each time

#### Scenario: Turned over on the floor

- **WHEN** a body held by a hand lies on the floor, the player presses `f` and lets go
- **THEN** it comes to rest face down, no point of it under the floor

#### Scenario: A still hand

- **WHEN** a body is lifted by each of ten parts, at once or after a jerk of two cells, and the mouse then keeps still
- **THEN** from 1.7 s on it never changes side, its shoulders turn by less than 45 degrees in all, and its picture is never narrower than 0.7 of its width

#### Scenario: Held across the middle

- **WHEN** a body is lifted by its waist or its balance point, at once or after a jerk of two cells, and the mouse then keeps still
- **THEN** from 2.5 s on, for 7.5 s, it never changes side and its shoulders turn by less than 45 degrees in all

#### Scenario: Shaken

- **WHEN** a lifted body is swung three cells to and fro for 5 s
- **THEN** it never changes side

#### Scenario: Rolled by a drag

- **WHEN** a body lying face up is dragged along the floor by an arm, across itself and back, for 8 s
- **THEN** each change of side is a whole turn, and no two are less than 1.2 s apart

#### Scenario: Nothing in the hand

- **WHEN** the grab mode is on, no body is held and the player presses `f`
- **THEN** no body moves

### Requirement: The back drawn

A body on its back's side SHALL be drawn from its portrait's `back`: every part, every garment on the net it hangs on, and the hair, which SHALL hang from the head over the torso and come off with the head. Every part SHALL show the same side as the trunk. During a turn the picture
SHALL follow the body all the way round, narrowing and widening in one direction, and change from one side's to the other's where it is narrowest. Otherwise it SHALL never be more than 22 degrees off square to the camera. From behind, the arms SHALL
be under the torso unless they are nearer to the camera, and a garment `behind` the legs SHALL be over them.

With the gore flag on the back SHALL be stained too, as much as the front and in the same looks, seeded by the same fighter, and a raw end SHALL show on both sides.

#### Scenario: One turn

- **WHEN** a hanging body is turned over and its picture is taken at every step
- **THEN** the trunk's angle to the camera only grows, the picture shows the front before it is edge on and the back after, and it is under half its width for less than 0.2 s

#### Scenario: Hair over the back

- **WHEN** a body with `hair` lies face down, then face up
- **THEN** the hair's colour is over the torso in the first, and not drawn in the second

#### Scenario: A skirt from behind

- **WHEN** a body in a closed garment is turned over
- **THEN** the garment shows its back's colours, and its two edges never cross

#### Scenario: Stains on both sides

- **WHEN** a body with soil `{"blood": 0.5}` is turned over and back, the gore flag on
- **THEN** its back is stained too, and the front's stains are where they were

### Requirement: Taken as it lies

A body the hand takes for the first time SHALL start from the pose it is drawn in, as its spine and its last twitches left it (map-3d-ragdoll), with its garments and its blood; one taken while it still twitches SHALL
stop, and none that was taken SHALL twitch again.

#### Scenario: Taken after its twitches

- **WHEN** a body whose last twitches moved an arm and a thigh away from the fall's pose is taken
- **THEN** at the first step each of its joints is within 3 units (a 96th of the figure's height each) of where it was drawn

#### Scenario: Taken while it twitches

- **WHEN** a body is taken a second after it came to rest from a kill by a share of 1, and dropped
- **THEN** it moves by the hand and its own fall alone, and once at rest stays in that pose

