## MODIFIED Requirements

### Requirement: Falls and strikes in 3D

A fighter who enters `lying` at a motion's end SHALL tip over in 3D on the lying clock the flat map's labels use, the
card turning down onto the floor about its foot toward the side they fall to, but for a body in `falls`, which collapses
instead (map-3d-ragdoll); one who gets up SHALL turn back up. A
frame of phase ACT whose `flash` holds a cell another fighter stands on SHALL carry `strike` (`[actor id, x, y]`, the
first such cell), and in 3D the actor's card SHALL move a quarter of a cell toward that cell and back over the frame.
A card standing on a flashed cell SHALL be drawn in the flash's colour for that frame.

#### Scenario: A knockdown

- **WHEN** a jab knocks a fighter down, falling to the right, with the side overlay on
- **THEN** after the motion's last frame their card turns down onto the floor to the right, and lies flat once the
  lying clock's turn is done, their name tag still shown

#### Scenario: A slow frame while they fall

- **WHEN** the page is held up for longer than the turn right after its first frame
- **THEN** the next frame draws their card flat, and nothing else has to redraw the scene for it

#### Scenario: A jab lands

- **WHEN** A, at (4, 4), jabs B at (5, 4) and the hit's frame flashes (5, 4)
- **THEN** that frame carries `strike` `[A's id, 5, 4]`, A's card moves toward (5, 4) and back during it, and B's card
  is drawn in the flash's colour

#### Scenario: A death with no ragdoll

- **WHEN** a fighter who is not in `falls` is killed standing, falling to the left
- **THEN** their card turns down whole onto the floor to the left
