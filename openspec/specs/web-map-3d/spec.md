# web-map-3d Specification

## Purpose
TBD - created by archiving change map-3d-scene. Update Purpose after archive.
## Requirements
### Requirement: The view switch

The fight screen SHALL have the key `3` ("3D view", in its Map group) that switches its map between the flat map and
the 3D view at once, both ways, and SHALL send the choice as the map node's `view3d` field. Pressing it SHALL write
`map_3d` (true or false) to the data root's `settings.json`, and a fight SHALL open in the view `settings.map_3d()`
gives. The 3D view SHALL apply to the fight screen's map in its detail view only: the overview, the editor's maps and
the replay viewer SHALL stay flat.

#### Scenario: Switching on and off

- **WHEN** a fight is open on the arena in the flat map and the player presses `3`, then `3` again
- **THEN** the map node's `view3d` is true after the first press and false after the second, and the data root's
  `settings.json` ends with `"map_3d": false`

#### Scenario: Remembered

- **WHEN** the data root's `settings.json` has `"map_3d": true` and a fight is opened
- **THEN** the map node's `view3d` is true

#### Scenario: The overview stays flat

- **WHEN** the 3D view is on and the player presses `z`
- **THEN** the client draws the overview on the flat map, and the 3D view comes back when `z` is pressed again

### Requirement: The 3D view falls back to the flat map

The client SHALL draw the 3D view only where its renderer can draw by the rules of `Gpu.can()` (no `?gpu=0`, a
WebGL2 context, not on a software renderer, the context not lost). Where it can't, the client SHALL draw the flat map
with the label "3D needs WebGL2" over the map's corner, SHALL tell the host (the map message `no3d`), which then draws
the map's window as for the flat map, and `view3d` SHALL stay as the player set it.

#### Scenario: No GPU

- **WHEN** the fight page is opened with `?gpu=0` and the map node has `view3d` true
- **THEN** the flat map's canvas is shown, no 3D canvas is drawn, and the label "3D needs WebGL2" is over the map

### Requirement: The scene holds the level, the camera looks at the window

While the 3D view shows, the host SHALL draw the whole level shown (its text, `floor`, `solids` and the ground's
layers, with no rulers and no padding) and SHALL send the map's window as `cam` (`[col, row, cols, rows]` in the
node's cells). The 3D view SHALL hold every cell of the level and look at `cam` from a perspective camera looking
north, tilted 38 degrees from straight down with a vertical field of view of 26 degrees, the whole window in view and
centred in the map's pane; one cell SHALL be one unit of the scene. When `cam` changes the camera SHALL glide there
(an ease with a time constant of 110 ms) without building the scene again; a new pane size SHALL put it there at once.
Panning (the keys, the wheel, a middle-button drag), zoom and following the actor SHALL move the window on the host as
on the flat map; a drag SHALL count its cells by a cell's size at the middle of the 3D view.

#### Scenario: The camera after a pan

- **WHEN** the 3D view shows a map 120 cells wide, wider than its pane, and the player pans right with shift+right
- **THEN** `floor` and `solids` keep all 120 columns, `cam` is the new window in the node's cells, no `floor` patch is
  sent, and the camera glides to the new window

#### Scenario: A click off the window

- **WHEN** the 3D view shows that map and the player clicks a cell of the level outside the window
- **THEN** the host takes the click on that cell

### Requirement: The 3D view is sharp

The 3D view's drawing buffer SHALL be its canvas's box in device pixels (at most 2 a CSS pixel), the canvas shown at
exactly that size, so the page never resamples the picture. Its textures SHALL be read 0.75 of a mip level sharper
than the GPU's choice. Its text (the fighters' name tags, the callouts) SHALL be the page's own text, in the screen's
font, laid over the canvas at its anchors' places on whole pixels, never a picture of text in the scene.

#### Scenario: Sharp

- **WHEN** two fighters stand on a map in 3D
- **THEN** the canvas's buffer is its box times the device-pixel ratio, and the two name tags are elements of the page
  with the fighters' labels, on whole pixels from the canvas's corner

### Requirement: The floor

The map node SHALL carry `floor`: the drawn cells as the map draws them with no fighters, no bodies, no figures and no
callouts, every standing cell drawn as its own tile, the objects, the selection, the shading, the cursor and the
paths' cells kept. `floor` SHALL be sent whole with a view and afterwards as the cells that changed, as `cells` is.
The 3D view SHALL draw `floor` with the client's cell drawing and the ground's images (the marks, the liquids, the wet
floors, the spills, the paths) as the texture of the floor and of the standing cells' tops; the flat cells (`cells`)
SHALL NOT be drawn in it.

#### Scenario: The floor under a fighter

- **WHEN** a fighter stands on a bare floor cell of the arena
- **THEN** that cell of `cells` holds the fighter's label and that cell of `floor` holds the floor tile's glyph

#### Scenario: A wall's top

- **WHEN** the dive bar's map is drawn with the dark tileset
- **THEN** every cell of its `#` walls is drawn in `floor` as the map draws it, not as the floor tile

#### Scenario: A callout only once

- **WHEN** a callout "miss" is held over the map in 3D
- **THEN** `cells` holds it (the 3D view floats it as a tag) and `floor` doesn't (no top or floor shows it)

#### Scenario: A cursor move patches the floor

- **WHEN** the cursor moves one cell on the focused map
- **THEN** the patch holds the two cells of `floor` whose look changed, as it does for `cells`

### Requirement: Standing cells

The map node SHALL carry `solids`: `shapes`, a list of `[height, inset, face, fg, bg]`, and `cells`, rows of the
window's cells, each 0 (flat) or k for `shapes[k - 1]`, with the tile's own `fg` and `bg`. A cell's shape SHALL be its
tile's `height`, `inset` and `face` when the tile has a `height`; else a blocking and opaque cell SHALL be a wall
(height 1.15, inset 0, face `stone`), a blocking cell a low block (height 0.45, inset 0.08, face `plain`) and any other
cell flat; a `height` of 0 SHALL be flat. The 3D view SHALL draw each standing cell as a block of its height: its top
the cell's drawing from `cells`, its sides the face's pattern in the shape's colours. Two neighbouring standing cells
of the same height SHALL join: no side between them and no inset on that edge.

#### Scenario: A wall by the rules

- **WHEN** the arena's wall cell has a tile with no `height`, and its legend entry blocks and is opaque
- **THEN** its shape is `[1.15, 0, "stone", fg, bg]` with the tile's colours

#### Scenario: A flat tile that blocks

- **WHEN** a blocking cell's tile has `"height": 0`
- **THEN** the cell is 0 in `solids.cells`

#### Scenario: A row of tables

- **WHEN** three cells side by side have the same shape, height 0.4 and inset 0.1
- **THEN** the client builds one top over the three cells, inset 0.1 at its two ends and along its two long edges
  only, and no side between them

#### Scenario: A lamp in a wall

- **WHEN** a lamp tile of height 1.15 stands between two walls of height 1.15
- **THEN** no side is built between the lamp and the walls

### Requirement: Near walls are cut low

The 3D view SHALL draw a standing cell at least 0.8 tall whose cell to the north is not as tall at a height of 0.28,
so that it hides none of the cells behind it.

#### Scenario: The arena's south wall

- **WHEN** the arena is shown in 3D
- **THEN** its south wall's cells are 0.28 tall and its north wall's cells are 1.15 tall

### Requirement: The light in 3D

The 3D view SHALL light the floor, the standing cells and the cards with the map's light as the flat map's light
layer draws it: each point darkened by the darkness canvas and brightened by the glow canvas read at its place on the
floor (a top at its own cell, a side half a cell in front of it, a card where it stands now, through every move). A
standing cell that
gives light or burns SHALL be drawn at least 0.75 lit, and a card at least 0.5 lit. A map with no light SHALL be drawn
unlit, as the flat map is.

#### Scenario: A lamp's light on a wall

- **WHEN** a dark map has a lamp three cells south of a wall
- **THEN** the wall's south side is lit as the floor cell before it is, and its north side, facing away, is not lit by
  that lamp

### Requirement: Fighters as standing cards

The 3D view SHALL draw every living fighter as a card standing at their footprint's centre, facing the camera and
leaning back 20 degrees: the icon's mosaic for a fighter with an icon, the footprint's size; the client's person shape,
1.45 cells tall, for one without. The card SHALL be in the side's colour, with a ring of that colour at its feet and a
name tag with the fighter's label above it, the tag drawn over everything. A lying fighter and a body SHALL lie flat
on their cell, turned to the side they fell to; a lying fighter SHALL keep their name tag, over the lying card.

#### Scenario: Two fighters and a dragon

- **WHEN** two fighters with no icon and a dragon of footprint 3 stand on a map in 3D
- **THEN** the scene has three cards, the dragon's 3 cells wide, the others 1.45 cells tall, each with its label's tag

#### Scenario: A body

- **WHEN** a fighter lies dead on the map
- **THEN** their card lies flat on their cell and has no name tag

### Requirement: Fog in 3D

The 3D view SHALL draw a map's fog as the flat map's fog layer draws it, on three planes at 0.25, 0.55 and 0.85 of a
cell above the floor.

#### Scenario: A foggy alley

- **WHEN** a map with fog of density 0.45 is shown in 3D
- **THEN** the scene has three fog planes drawn from the fog layer's canvas

### Requirement: The mouse in 3D

In the 3D view the client SHALL find the cell under the pointer (a card where it has ink, else a standing cell's top
or side, else the floor) and SHALL send each press, release, move and wheel turn as the place on the map's text of
that cell's first character, so the host handles it as on the flat map; a pointer over no cell SHALL send `leave`.

#### Scenario: A click on a cell

- **WHEN** the map's offset is (4, 1) and its window's corner is (10, 0), and the player clicks the floor of the cell
  (12, 2) in 3D
- **THEN** the client sends a press and a release at column 8, row 3 of the map's text, and the host gives the
  presenter the cell (12, 2)

#### Scenario: A click on a fighter's card

- **WHEN** a fighter's card stands in front of the floor cell north of them and the player clicks the card's ink
- **THEN** the cell sent is the fighter's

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
  lying clock's turn is done, their name tag still shown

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
glyphs and colours, unlit, over everything: the page's text over the canvas.

#### Scenario: A miss called out

- **WHEN** a frame calls out "miss" over a fighter's cell
- **THEN** the 3D view shows the tag "miss", the page's text, over that cell for the frame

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

