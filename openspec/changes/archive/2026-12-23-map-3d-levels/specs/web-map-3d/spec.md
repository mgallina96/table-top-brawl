## ADDED Requirements

### Requirement: The levels stand one over the other in 3D

On a map with levels the 3D view SHALL draw the level shown and every level below it in one scene, each from its own
`Level` node, 1.6 cells (`STOREY`) under the next, column over column and row over row. The level shown SHALL be at
height 0, whichever it is, so the camera, the zoom, the drag and the window work on it as on a map with one level. A
level below SHALL keep all it has when shown (its floor, standing cells, light, fog, marks, stains, effects and
fighters), its light drawn at 0.8. A level whose cells haven't come yet SHALL be added when they do. A map with one level SHALL
be drawn as without this requirement.

#### Scenario: The bar under the mezzanine

- **WHEN** a fight on `two_level_loft.json` in 3D shows the mezzanine
- **THEN** the canvas's `levels` hook is `0:-1.600;1:0.000`, and a fighter on the bar floor at 5,2 has their card at
  height -1.6

#### Scenario: On the ground

- **WHEN** the same fight shows the bar floor
- **THEN** the `levels` hook is `0:0.000`

#### Scenario: One level

- **WHEN** a fight on the arena is shown in 3D
- **THEN** the `levels` hook is `0:0.000`, and `solids` and `calls` are what they are without levels

### Requirement: Open air and floors in 3D

The map node's `solids` SHALL carry `open`, the level's open-air cells, and `up`, its stair cells, as `[column, row]` in
the level's cells, both empty on a map with one level; nothing SHALL stand on an open-air cell. The 3D view SHALL leave the open-air cells out of a level's floor, so the level
below shows through them. A level above the ground SHALL have an edge 0.15 of a cell thick, down from its floor, along
every side between open air and any other cell, and round the map. A standing cell at least 0.8 tall whose cell directly
above is on a drawn level and isn't open air SHALL be drawn 1.6 tall, up to that level, and SHALL NOT be cut low; any other
standing cell SHALL keep its height.

#### Scenario: The holes on the wire

- **WHEN** a fight on `two_level_loft.json` is drawn
- **THEN** the mezzanine's `solids.open` holds the 12 cells from 4,1 to 7,3 and its `up` is empty, and the bar floor's
  `open` is empty and its `up` is `[[1, 4]]`

#### Scenario: A hole in the floor

- **WHEN** the mezzanine's floor is built
- **THEN** no part of it covers the cells 4,1 to 7,3, and an edge 0.15 thick runs along the hole's four sides

#### Scenario: Walls up to the floor

- **WHEN** the mezzanine is shown
- **THEN** the bar floor's south wall is 1.6 tall, and it is 0.28 tall when the bar floor is shown

#### Scenario: A counter under the mezzanine

- **WHEN** a counter 0.45 tall stands under a floor cell of the level shown
- **THEN** it is drawn 0.45 tall

### Requirement: The levels above in 3D

The 3D view SHALL NOT draw the floors, standing cells, marks, fog or effects of the levels above the one shown. Each
living fighter on them SHALL be drawn as a ghost: their card at their level's height at 0.4 opacity, with a thin line in
their side's colour down to the middle of the cell they stand over on the level shown. A ghost SHALL have a name tag
while the side overlay shows, SHALL cast no shadow, and SHALL NOT take the mouse.

#### Scenario: Someone upstairs

- **WHEN** the bar floor is shown and a fighter stands on the mezzanine at 2,2
- **THEN** the canvas's `ghosts` hook names them, their card is at height 1.6 over the cell 2,2, and the mezzanine's
  floor isn't drawn

#### Scenario: A click through a ghost

- **WHEN** the player clicks the bar floor where a ghost's card is drawn over it
- **THEN** the host gets the cell of the bar floor under the mouse

### Requirement: Fighters below seen through open air in 3D

A fighter or a body on a level below, with only open air over a cell of their footprint up to the level shown, SHALL
show wherever a floor or a standing cell hides their card, as a flat silhouette in their side's colour at 0.35
opacity. One under solid floor SHALL have no silhouette.

#### Scenario: Behind the edge of the gap

- **WHEN** the mezzanine is shown and a fighter stands on the bar floor at 5,3, under the gap's south edge
- **THEN** the canvas's `silhouettes` hook names them, and the pixels of the mezzanine's floor over their card take
  their side's colour

#### Scenario: Under the mezzanine

- **WHEN** the mezzanine is shown and a fighter stands on the bar floor at 2,2
- **THEN** the `silhouettes` hook is empty and no pixel shows them

### Requirement: Stairs in 3D

The 3D view SHALL draw a stair cell as four steps rising to the north, up to the level above (1.6) when that level is
drawn and to 0.6 when it is cut away. A fighter standing on a stair cell SHALL stand at half the steps' height.

#### Scenario: A stair with its top cut away

- **WHEN** the bar floor is shown and a fighter stands on the stairs at 1,4
- **THEN** the steps are 0.6 tall and the fighter's card is at height 0.3

#### Scenario: A stair to a level drawn

- **WHEN** the mezzanine is shown
- **THEN** the steps on the bar floor are 1.6 tall

### Requirement: Turning to another level in 3D

When another level is shown (`<`, `>`, a fighter followed or looked at), the 3D view SHALL move every level to its new
height in 220 ms on the display's clock, a display frame counting for at most 50 ms, the window staying where it is: a
level that comes into the drawing SHALL fade in and one that leaves it SHALL fade out. A press of the mouse SHALL end
the move before the cell under it is looked for. A motion that plays SHALL go on. Nothing SHALL be asked of the host.

#### Scenario: Up a level

- **WHEN** the bar floor is shown in 3D and the player presses `>`
- **THEN** the `levels` hook goes from `0:0.000` to `0:-1.600;1:0.000` through heights between them, and the `window` and
  `cam` hooks don't change

#### Scenario: A press on the way

- **WHEN** the player clicks a cell half way through that move
- **THEN** the mezzanine is at height 0 when the cell is picked

### Requirement: Moves and flights between levels in 3D

A card whose level changes between two frames of a motion SHALL slide from the one place to the other over the frame,
height included: speeding up as it goes when neither cell is a stair (a fall), evenly on a stair, and with no hop. A
fighter going to or coming from a level above the one shown SHALL turn into or out of a ghost at the level's height. A
shot's effect SHALL carry `to_level`, the level it ends on when it isn't its own, and the shot SHALL fly straight between
the two heights, drawn once and only when one of the two levels is drawn.

#### Scenario: Off the mezzanine

- **WHEN** a fighter shoved onto the open air at 4,2 falls to the bar floor in a frame of 200 ms, the mezzanine shown
- **THEN** 100 ms into it their card is between heights 0 and -0.8 over the cell 4,2, and at its end at -1.6

#### Scenario: Up the stairs

- **WHEN** a fighter goes from the stairs at 1,4 to the landing above in one frame, the mezzanine shown
- **THEN** half way through the frame their card is half way between the two heights

#### Scenario: A bottle thrown down

- **WHEN** a fighter on the mezzanine throws a bottle at one on the bar floor
- **THEN** the shot's effect carries `to_level` 0, and half way through its flight the bottle is 0.8 lower than where it
  started

### Requirement: The mouse through open air in 3D

On a map with levels the client SHALL take, of everything drawn on the level shown and those below, the nearest thing under
the pointer (a card where it has ink, a standing cell, a step, a floor cell) and SHALL send its cell on its own level. A hovered
cell of a level below SHALL be outlined on that level's floor. A click there SHALL NOT change the level shown by
itself. A silhouette SHALL be picked as the card it stands for, when no card is nearer.

#### Scenario: A fighter below

- **WHEN** the mezzanine is shown and the player clicks the card of a fighter on the bar floor at 5,2, seen through the
  gap
- **THEN** the host gets a press and a release on the bar floor's cell 5,2, and the mezzanine is still shown

#### Scenario: The floor of the mezzanine

- **WHEN** the player clicks the mezzanine's floor at 2,2, with a fighter under it on the bar floor
- **THEN** the cell sent is the mezzanine's 2,2

### Requirement: The tactical transition on a map with levels

During the transition toward the tactical view the standing cells, steps, edges and cards of every level drawn SHALL
fold as those of a map with one level do, each level onto its own floor, and the ghosts, their lines and the
silhouettes SHALL fade out with the rings and the tags. Its end SHALL match the tactical view of the level shown, its open-air
cells drawn as the tactical view draws them. The transition toward the 3D view SHALL play the same backwards.

#### Scenario: The handoff over a gap

- **WHEN** the mezzanine is shown in 3D with nobody below, and the transition toward the tactical view is held at its
  end
- **THEN** the cells of the gap show the tactical view's dimmed bar floor, within the tolerance of "The handoff matches
  the tactical view"

### Requirement: What the levels cost

The 3D view SHALL use the same number of WebGL contexts whatever the number of levels. A change on one level SHALL draw
again that level's canvases only, and turning to a level already drawn SHALL draw no floor again. The effects' cap
(`MAX_VFX`) SHALL count the pieces of every level together, the level shown first.

#### Scenario: Only the floor that changed

- **WHEN** the mezzanine is shown and blood falls on the bar floor
- **THEN** the canvas's `floorDraws` hook rises for level 0 and not for level 1

#### Scenario: Five levels

- **WHEN** a fight on a map of five levels is shown in 3D at its top level
- **THEN** all five are drawn, and as many WebGL contexts are made as for a map with two levels
