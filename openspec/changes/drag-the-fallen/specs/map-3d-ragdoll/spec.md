## MODIFIED Requirements

### Requirement: The ragdoll in 3D

In the 3D view, a fighter in `falls` whom the client had drawn standing SHALL collapse on their card when they enter
`lying`: the card tips from its lean back onto the floor about its foot while the body falls in its plane, and the body
lies where the fall leaves it, on its cell or beside it. One whom the client had drawn lying alive SHALL go limp where they lie, their card flat
throughout, when they enter `falls`. The mosaic SHALL be drawn again for each pose on the portrait's own pixel size, in the
palette's colours alone, over the black rim. The pose at rest SHALL be the body until it is taken (map-3d-drag), and nothing more is drawn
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
