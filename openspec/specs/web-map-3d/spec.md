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
font, laid over the canvas at its anchors' places on whole pixels, never a picture of text in the scene; only the
chest labels, part of the cards' pictures (The chest label), and the floor's own glyphs are drawn in the scene.

#### Scenario: Sharp

- **WHEN** two fighters stand on a map in 3D and the side overlay is on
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
1.45 cells tall, for one without. The card SHALL be in the side's colour, with a dark shadow at its feet and its label
printed on its chest (The chest label). The ring of the side's colour at its feet and the name tag with the fighter's
label above it SHALL show only while the side overlay shows (The side overlay in 3D), the tag drawn over everything.
A lying fighter and a body SHALL lie flat on their cell, turned to the side they fell to; a lying fighter SHALL keep
their name tag, over the lying card, while the side overlay shows; a body SHALL have no name tag and no ring.

#### Scenario: Two fighters and a dragon

- **WHEN** two fighters with no icon and a dragon of footprint 3 stand on a map in 3D, the side overlay off
- **THEN** the scene has three cards, the dragon's 3 cells wide, the others 1.45 cells tall, each with its label on its
  chest, and no name tag and no side ring shows

#### Scenario: A body

- **WHEN** a fighter lies dead on the map and the side overlay is on
- **THEN** their card lies flat on their cell and has no name tag and no ring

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

- **WHEN** a jab knocks a fighter down, falling to the right, with the side overlay on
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

The 3D view SHALL draw every card unlit in its side's colour while the map's `side_overlay` is on (the `S` key, or by
itself while the player picks a target on their own turn), with a ring of that colour at its feet (outer radius 0.46
of its footprint, 0.2 of that radius thick) and over it the name tag with the fighter's label, the page's text in the
side's colour, 1.5 times the size of the callouts' text. A lying fighter's tag SHALL be over the lying card. With
`side_overlay` off no card SHALL have a ring or a name tag.

#### Scenario: Sides shown

- **WHEN** the player presses `S` in the 3D view
- **THEN** every card is drawn flat in its side's colour with its ring and its name tag, and pressing `S` again lights
  them as before and takes the rings and the tags away

#### Scenario: While picking a target

- **WHEN** the player's fighter highlights acid splash (an aimed cone) in 3D, the overlay off by the key
- **THEN** every standing fighter's ring and name tag show; and when they highlight a self action instead, none does

#### Scenario: A fighter down in the overlay

- **WHEN** a fighter lies knocked down and the side overlay is on
- **THEN** their name tag shows over their lying card

### Requirement: The flat map idles in 3D

While the 3D view shows, the client SHALL keep the flat map's state up to date but SHALL NOT paint its canvases;
switching to the flat map SHALL paint them at once.

#### Scenario: Back to flat after a turn

- **WHEN** a turn is played in 3D and the player presses `3`
- **THEN** the flat map shows the state after the turn at once

### Requirement: Soiled cards in 3D

With the map node's `gore` true, the 3D view SHALL draw each card's picture with the fighter's soil as the flat map
soils their label or figure (fighter-soil, gore-effects): one coat for each look in their `living` entry's soil (a
body's: their `lying` entry's, the soil they died with), `blood` in the look of their material and colour, `burnt`,
`acid` and `poison`, each at the flat map's level (none below 0.05 of the max HP, full at 0.5), its blotches seeded by
the fighter's key, painted over the picture's ink only (the chest label's included) and nowhere outside it. The soil
SHALL be part of the picture: lit, shaded, fogged and laid down with the card. The acting fighter's card (their cell
flagged ACTOR) SHALL be drawn without soil while they act. With `gore` false no card SHALL carry soil.

#### Scenario: A bloodied card

- **WHEN** the gore flag is on and a fighter of plain blood with soil `{"blood": 0.5}` stands in 3D, not acting
- **THEN** their card's picture holds the blood's reds (#800c14 and #54080c) over its ink, its corners outside the ink
  stay empty, and the canvas's `soil` hook names their key

#### Scenario: Oil, not blood

- **WHEN** the gore flag is on and a fighter whose material is `oil:#1a4fd0` has soil `{"blood": 0.3}`
- **THEN** their card's blotches are in #1a4fd0 and its darker shade, with no red

#### Scenario: Char

- **WHEN** the gore flag is on and a fighter has soil `{"burnt": 0.5}`
- **THEN** their card's picture holds the char's #1e1712 over its ink

#### Scenario: Gore off

- **WHEN** the gore flag is off and the bloodied fighter of "A bloodied card" stands in 3D
- **THEN** their card's picture is the clean card's, and the `soil` hook is empty

#### Scenario: A body keeps its soil

- **WHEN** a fighter dies with soil `{"blood": 0.25}`, the gore flag on
- **THEN** their body's card, lying flat, carries the blood coat of level 4 (of 8)

#### Scenario: Clean while acting

- **WHEN** the bloodied fighter of "A bloodied card" is the acting fighter
- **THEN** their card is drawn without the stain, and with it again once the next fighter acts

#### Scenario: The same blotches

- **WHEN** a soiled fighter's card is built twice from the same node
- **THEN** the two pictures are the same, pixel for pixel

### Requirement: The chest label

The 3D view SHALL print each card's label on its chest, as part of the card's picture: the label's text (the `living`
entry's label; a body's, its cell's glyphs; none, nothing printed), bold in the screen's font, 0.22 of a cell tall, in
the card's colour, on a dark plate (#16181a) 0.5 of a cell wide and 0.28 tall, centred across the picture's ink and
0.4 of the way down its ink's box, both drawn over the picture's ink only. The chest label SHALL take the soil, the
light, the shade and the fog as the rest of the card does, and SHALL turn and lie with the card.

#### Scenario: Printed

- **WHEN** a fighter labelled "Ai" of the side colour #5ab0e0 stands in 3D, the side overlay off
- **THEN** their card's picture holds #5ab0e0 pixels and the plate's #16181a on its chest, the canvas's `chest` hook
  names "Ai" for them, and no name tag is an element of the page

#### Scenario: A dragon's label

- **WHEN** a dragon of footprint 3 labelled "Dr" stands in 3D
- **THEN** the plate on its card is 0.5 of a cell wide, as a person's is

#### Scenario: Soiled over the label

- **WHEN** the gore flag is on and a fighter with soil `{"blood": 0.5}` stands in 3D
- **THEN** some of the plate's and the label's pixels on their card are the blood's reds

#### Scenario: Down with the card

- **WHEN** a fighter is knocked down in 3D, the side overlay off
- **THEN** their card lies flat with its picture unchanged, the chest label on it, and no name tag shows

### Requirement: The actor's marker in 3D

The 3D view SHALL mark the acting fighter (the card whose fighter's cell in the node's `cells`, their label's or any
of their figure's footprint, is flagged ACTOR) with a ring on the floor around their feet, from 1.04 to 1.14 of the
side ring's outer radius (0.46 of their footprint), #ffffff at 0.85 opacity, unlit, drawn after the fog, the flames
and the effects so that none of them covers it (a standing cell or a card in front still does). The marker SHALL move
with the card, SHALL stay while the fighter lies, and SHALL show with the side overlay on or off. No other card and no
body SHALL have it.

#### Scenario: Marked

- **WHEN** a fight of two fighters in 3D is at A's turn
- **THEN** the canvas's `actor` hook is A's key, and B's card has no marker

#### Scenario: In the dark under fog

- **WHEN** the acting fighter stands in shade under fog of density 0.45
- **THEN** the pixels at the marker's place in front of their feet are white, unshaded and unfogged

#### Scenario: The next turn

- **WHEN** A acts and B's turn begins
- **THEN** the marker is under B's card, and A's card has none

### Requirement: Stained sides in 3D

The 3D view SHALL draw stains on the sides of the standing cells, made from the map node's `ground`, `spills` and
`raised` fields as the requirements "Blood on the walls in 3D" and "Char, etch and scuffs on the walls in 3D" say, and
only there: the flat map, the overview and the Textual map SHALL draw exactly as they do without them. A side is a
standing cell's face toward one of its four neighbours as the scene builds it; a stain meant for a side the scene
doesn't build (between two joined cells of the same height, on a cell flat in 3D, or off the scene's level) SHALL be
dropped. The stains SHALL be made from the node's fields alone, each placed from its mark's seed, so a fight shows the
same stains on every load, after an undo and in a replay of it. Several stains on one side SHALL be drawn in the order
of their marks in `ground`, the newest over the older. A stain SHALL be laid on the side's colour before the light,
so the side's shade, the darkening toward its foot and the light read in front of it fall on the stain as on the face;
a side cut low SHALL show the part of its stains under its drawn height. The stains SHALL add no draw call to the
scene, and SHALL be sent to the GPU again only when a side's stains change: a new mark, a round that ages them, a
spill that changes, a fresh stain still running.

#### Scenario: The same on every load

- **WHEN** the 3D view places the stains of a node, gore on, whose `ground` holds a `spray` at 4,3 with dir 1,0 and
  whose `raised` holds 5,3, a wall 1.15 tall, twice
- **THEN** both placements are equal: the same sides, the same stains, at the same places and sizes

#### Scenario: A side that isn't built

- **WHEN** the same spray's drops stop at the edge of 5,3, and 5,3 blocks but its tile has `"height": 0` (flat in
  3D)
- **THEN** no side holds a stain

#### Scenario: The flat map stays as it was

- **WHEN** the flat map draws a node whose `ground` holds a `spray` at 4,3 with dir 1,0 against a wall at 5,3, a
  `scorch` at 4,4 and a `scuff` at 4,2 with dir 1,0, gore on
- **THEN** its ground images are the same as the ones it drew before this change for the spray and the scorch, and
  nothing is drawn for the scuff

#### Scenario: A quiet map uploads nothing

- **WHEN** the 3D view has shown a map with stained sides for a second, gore on, with nothing changing and nothing
  fresh
- **THEN** the stain texture has not been sent again, and the scene has as many draw calls as with no stain

#### Scenario: Blood on the wall in the browser

- **WHEN** a fight in the 3D view, gore on, plays a crit whose spray points at a wall 1.15 tall next to its target
- **THEN** after the motion the wall's side facing the target holds blood stains, and the scene's pixels on that side
  at a stain are redder than the same pixels before the turn

### Requirement: Blood on the walls in 3D

With the gore flag on, the 3D view SHALL put blood on the sides:

- **A spray's drops:** each drop of a `spray`'s cone that the floor stops at a raised cell's edge (gore-effects, "At a
  wall") SHALL also be drawn on that cell's side facing the drop, at the same place along the edge, as a splash: an
  oval about as wide as the floor's drop and 1.3 times taller, with two or three specks round it. Its centre SHALL be
  at the height 0.75 − 0.35 × d over the floor, d being the drop's flight in cells from the spray's origin to the
  edge, moved up or down by at most 0.08 from the mark's seed, and never under 0.08 or over the side's height less
  0.05 (a low block's side takes the drops that would fly over it).
- **Lumps:** each lump of a `lumps` mark whose landing lies inside a raised cell SHALL splat on that cell's side its
  throw crosses, at a height of 0.3 to 0.7 from its seed, drawn as the lump's look (a clot or a splat).
- **Running down:** on a side whose shape is at least 0.8 tall, a splash of a drop of radius 0.08 cell or more SHALL
  run down as a drip ending in a bead 0.15 to 0.5 cell below it (from its seed), never under 0.02 over the foot;
  ichor's drips SHALL be half as long, oil's 1.5 times as long, and bone and ash SHALL make no drip.
- **Their look:** the stains SHALL be inked as the floor inks the mark: the fighter's own blood colour, their gore
  material (bone as pale chips, ash as grey specks at 0.55), and blood aged by its round as on the floor.
- **Fresh:** a splash of a fresh mark SHALL show when its drop lands on the floor (0.25 s), and its drip SHALL run
  down over 1.5 s; a mark that isn't fresh SHALL be drawn settled.

With the flag off, no blood or lumps SHALL be drawn on a side.

#### Scenario: Blood against the wall

- **WHEN** the gore flag is on, a `spray` lies at 4,3 with dir 1,0, and 5,3 is raised and stands 1.15 tall
- **THEN** 5,3's west side holds one splash for each drop of the spray the floor stops at x = 5, each at that drop's
  place along the edge, each centred between 0.08 and 1.1 over the floor

#### Scenario: Higher close up

- **WHEN** a splash's drop stopped 0.5 cell from the spray's origin
- **THEN** its centre is between 0.495 and 0.655 over the floor

#### Scenario: Gore off

- **WHEN** the same node is drawn with the gore flag off
- **THEN** no side holds a stain

#### Scenario: Running down a wall

- **WHEN** a splash of a drop of radius 0.1 of plain blood is drawn on a side 1.15 tall, and another on a counter's
  side 0.45 tall
- **THEN** the first has a drip ending 0.15 to 0.5 cell below it and at least 0.02 over the foot, and the second has
  none

#### Scenario: Green blood

- **WHEN** the spray carries `"blood": "#0d5a0d"`
- **THEN** its splashes on the wall are drawn in the ink the floor draws its drops in at the same age

#### Scenario: A skeleton's spray

- **WHEN** the spray carries `"gore": "bone"`
- **THEN** its stains on the wall are pale chips, with no drip

#### Scenario: Old blood

- **WHEN** a splash's spray was made in round 1 and the node's round is 6
- **THEN** it is drawn in the floor's ink of that spray aged as the floor ages it at round 6

#### Scenario: Lumps against the wall

- **WHEN** the gore flag is on, a `lumps` mark lies at 4,3 with dir 1,0 and `over` 1.2, and 5,3 is a wall 1.15 tall
- **THEN** each lump whose landing lies inside 5,3 is a splat on 5,3's west side between 0.3 and 0.7 over the floor,
  and no other lump is on a side

### Requirement: Char, etch and scuffs on the walls in 3D

Whatever the gore flag, the 3D view SHALL put these on the sides:

- **Char:** a side whose cell in front holds a `scorch` SHALL be sooted from its foot up to 0.3 + 0.4 × k over the
  floor, k being the floor's darkness of that scorch cell (an area's: 1 − its distance from the origin ÷ (the area's
  extent + 1), in cells as the floor counts them; a lone scorch's 0.5), its top edge ragged by up to 0.08 from the
  seed, in the tileset's scorch colour, darkest at the foot.
- **Etch:** a side whose cell in front holds an `etch` SHALL be pitted up to 0.25 over the floor with pale pocks and
  dark rims in the etch's inks.
- **Acid:** a side whose cell in front is in the node's `spills.acid` SHALL show a film of the acid ink up to 0.12
  over the floor, at 0.45 × (0.5 + 0.5 × left ÷ turns), gone with the spill.
- **Scuff:** a `scuff` mark SHALL draw a pale grey-brown scrape, 0.35 to 0.55 cell wide with two to four short
  cracks, its centre 0.35 to 0.75 over the floor (from its seed), on the side facing back along its `dir` of the
  raised cell at its cell plus `dir`; for a diagonal `dir`, of the cell one step along x if it is raised, else the
  cell one step along y, else nowhere.

None of these SHALL age.

#### Scenario: A firebomb by the wall

- **WHEN** an area's `scorch` covers 3,2 to 5,4 with its origin at 4,3, and 3,1, 4,1 and 5,1 are walls 1.15 tall
- **THEN** the south sides of the three walls are sooted, each up to 0.3 + 0.4 × 0.5 = 0.5 give or take 0.08 (each
  cell in front of them is one step from the origin, in an area of extent 1)

#### Scenario: Gore off still chars

- **WHEN** the same node is drawn with the gore flag off
- **THEN** the three sides are sooted as with it on

#### Scenario: Etched

- **WHEN** an `etch` lies at 6,5 and 7,5 is a wall
- **THEN** 7,5's west side is pitted up to 0.25 over the floor

#### Scenario: A live puddle

- **WHEN** `spills.acid` holds 6,5 with left 1 of 3 turns, and 7,5 is a wall
- **THEN** 7,5's west side has the acid film at 0.45 × (0.5 + 0.5 ÷ 3) = 0.3, and once 6,5 leaves `spills`, none

#### Scenario: Shoved into the wall

- **WHEN** `ground` holds a `scuff` at 6,2 with dir 1,0, and 7,2 is a wall, with the gore flag on or off
- **THEN** 7,2's west side holds a scrape centred between 0.35 and 0.75 over the floor

#### Scenario: Shoved into a corner

- **WHEN** a `scuff` at 6,2 has dir 1,1, 7,2 is floor and 6,3 is a wall
- **THEN** 6,3's north side holds the scrape

### Requirement: Stains on the covers' tops in 3D

With the gore flag on, the 3D view SHALL draw a partial cover's `stain` marks on the cover's top as the flat map
stains its glyph (gore-effects, "Stained covers in the browser"): the same coat, at the same level and age. No other
mark SHALL be drawn on a top. With the flag off, no top SHALL be stained.

#### Scenario: Bloody sandbags

- **WHEN** a sandbag cell at 5,3 (cover 2) holds two `stain` marks of plain blood, the gore flag on
- **THEN** the 3D floor's drawing of 5,3, the sandbags' top, carries the stain the flat map's glyph carries there

#### Scenario: Off

- **WHEN** the same node is drawn with the gore flag off
- **THEN** the sandbags' top is drawn without a stain

