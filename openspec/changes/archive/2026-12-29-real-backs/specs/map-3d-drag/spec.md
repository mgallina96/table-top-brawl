## ADDED Requirements

### Requirement: The two sides of a body

A body whose portrait has a back SHALL always be on one of two sides: its front to the camera, or its back; lying, face up or face down. It SHALL be on its front when first taken, and it SHALL be held to its side within 32 degrees, lifted,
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

## MODIFIED Requirements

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
