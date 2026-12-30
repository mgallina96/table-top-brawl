# web-map-3d Specification

## Purpose
TBD - created by archiving change map-3d-scene. Update Purpose after archive.
## Requirements
### Requirement: The view switch

The fight screen SHALL switch its map, on `v` while the map has the focus, between the
3D view and the tactical view (the flat map), both ways, in the browser: the map node SHALL hold what both views draw (`floor`, `solids`, `calls`), whichever shows;
the notice SHALL be "3D view" or "Tactical view", the view switched to. The client SHALL start at once, with no answer to wait for, and SHALL play the transition between them (The tactical transition). Pressing it SHALL have the host write `map_3d`
(true or false) to the data root's `settings.json`, and a fight SHALL open in the view `settings.map_3d()` gives, with
no transition. The 3D view SHALL apply to the fight screen's map only: the editor's maps and the replay viewer SHALL stay
flat.

#### Scenario: Switching on and off

- **WHEN** a fight is open on the arena in the tactical view and the player presses `m`, `v`, then `v` again
- **THEN** the 3D view shows after the first press and the tactical view after the second, the notices are
  "3D view" then "Tactical view", and the data root's `settings.json` ends with `"map_3d": false`

#### Scenario: Remembered

- **WHEN** the data root's `settings.json` has `"map_3d": true` and a fight is opened
- **THEN** the 3D view shows with no transition

#### Scenario: A switch with a server that doesn't answer

- **WHEN** the server stops answering and the player presses `m` and `v`
- **THEN** the transition plays to its end

### Requirement: The 3D view falls back to the flat map

The client SHALL draw the 3D view only where its renderer can draw by the rules of `Gpu.can()` (no `?gpu=0`, a
WebGL2 context, not on a software renderer, the context not lost). Where it can't, the client SHALL draw the flat map
with the label "3D needs WebGL2" over the map's corner, from the cells the node already holds and with no message to the
host, and `view3d` SHALL stay as the player set it.

#### Scenario: No GPU

- **WHEN** the fight page is opened with `?gpu=0` and the map node has `view3d` true
- **THEN** the flat map's canvas is shown, no 3D canvas is drawn, and the label "3D needs WebGL2" is over the map

### Requirement: The scene holds the level, the camera looks at the window

While the 3D view shows, the node SHALL hold `floor` and `solids` for the whole level shown beside the cells the flat
map has, and the client SHALL aim the camera at its own window of the map. In 3D that window SHALL be the cells the pane holds at the map's zoom, never cut to the map: it MAY reach
past the map's edges as long as its middle cell is on the map, so every cell can be centred; where it has room for the
whole map on an axis, following and centring on a fighter SHALL centre the map there instead. The 3D view SHALL hold every cell of the level and look at the window from a perspective camera looking
north, tilted 38 degrees from straight down with a vertical field of view of 26 degrees, the whole window in view and
centred in the map's pane; one cell SHALL be one unit of the scene. When the window moves the camera SHALL glide there
(an ease with a time constant of 110 ms) without building the scene again; a new pane size SHALL put it there at once.
Panning (the keys, a middle-button drag), zoom and following the actor SHALL move the window in the client as
on the flat map, with no message. While the middle button drags, the floor's point pressed SHALL stay under the mouse, the camera
following it with no glide and the window following cell by cell, both stopping where the window's middle cell would
leave the map; the release SHALL settle the camera on the window. Every zoom step SHALL
move the camera: it SHALL frame the pane's room at the zoom to the fraction of a cell, round the middle of the window's middle
cell (of the window where it holds the whole map); a zoom SHALL keep the middle of a view the player panned. A fight opened in 3D on a map its pane
holds whole at 100% SHALL open zoomed to fit. With nobody to look at (a fight that is over) it SHALL open on the map's middle.

#### Scenario: Nobody to look at

- **WHEN** a finished fight on a room of 10 x 10 cells is opened again in 3D
- **THEN** the window's middle cell is the room's

#### Scenario: The camera after a pan

- **WHEN** the 3D view shows a map 120 cells wide, wider than its pane, and the player pans right with shift+right
- **THEN** `floor` and `solids` keep all 120 columns, nothing is sent either way, and the camera glides to the new window

#### Scenario: A drag holds the floor

- **WHEN** the middle button is pressed near the top of the 3D view, the mouse moves down, across and back, and the
  button is released
- **THEN** the floor's point pressed is under the mouse at every step, and the camera then glides to the window

#### Scenario: Past the map's edge

- **WHEN** the 3D view, zoomed in, centres on a fighter at 3,3 and the player then pans far up and left
- **THEN** the window's middle cell is 3,3, then 0,0, the window starting off the map, and `v` shows the tactical view with
  its window inside the map

#### Scenario: Every zoom step

- **WHEN** a fight opens in 3D on the arena, smaller than its pane, and the player presses ctrl+minus, pans, then
  zooms all the way in
- **THEN** it opens zoomed to fit and ctrl+minus changes nothing, the camera is closer at every step in, the window's middle
  cell stays the same, and a person there ends more than half as tall as the pane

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
- **THEN** `calls` holds it (the 3D view floats it as a tag) and `floor` doesn't (no top or floor shows it)

#### Scenario: A cursor move patches the floor

- **WHEN** the cursor moves one cell on the focused map
- **THEN** the patch holds the two cells of `floor` whose look changed, as it does for `cells`

### Requirement: One pool of blood

The 3D view's floor SHALL draw the `ground`'s marks on square pixels, 16 a cell, with hard edges, and not in the flat
map's characters. All the blood, the marks', what the bodies that lost parts bled (dismemberment) and what the dragged
bodies smeared (map-3d-smears), SHALL be one stain: each pixel in one of a few flat tones of the blood's own ink, by how much blood lies round it: a thin film
the floor shows through at the edge, a darker rim where it dried, the blood, then the deep of it, darker and denser, with
a few glints. Blood that overlaps SHALL be no more opaque for it. The ink SHALL be the mark's, as it dries and ages by
the rounds; where two inks meet they blend. A lump's flesh SHALL keep its own paler colours, and SHALL NOT tint the
blood round it. What is no liquid (soot, etches, debris, bone, ash) SHALL keep its shape and colours on the same
pixels, the newest over the older. No mark and no body's pool SHALL be drawn on a raised cell, and nothing on water or lava, whose treatments, and
a puddle's film with the marks under it, stay as on the flat map. A fresh mark SHALL land, spread and dry as there. The
flat map, the overview and the tactical view SHALL draw exactly as they do without it, but for what the dragged bodies laid and wiped (map-3d-smears).

#### Scenario: Thin at the edge

- **WHEN** a settled `pool` lies alone on a floor
- **THEN** its middle is denser than its rim, and it has at most six opacities

#### Scenario: Square pixels

- **WHEN** the floor's canvas has 64 pixels a cell
- **THEN** each block of 4 by 4 is one colour

#### Scenario: New blood joins the old

- **WHEN** two pools lie on cells side by side and overlap
- **THEN** no edge shows between them, and nowhere are they more opaque than the deep tone

#### Scenario: A torn body's blood

- **WHEN** a body that lost a part bled beside a pool, and then the body is gone
- **THEN** its blood is drawn in the pool's tones, and then not at all

#### Scenario: Under a wall

- **WHEN** a pool and a body's blood reach a raised cell
- **THEN** nothing is drawn on that cell

#### Scenario: Another blood

- **WHEN** pools of green blood, of blue oil and of bone lie on the floor
- **THEN** the first is green, the second blue, the third pale chips

#### Scenario: Pieces of flesh

- **WHEN** a kill's `lumps` lie on its `pool`
- **THEN** they are paler than any of its blood

#### Scenario: A smear out of a pool

- **WHEN** a body's smear leads out of a settled `pool` of the same blood and round
- **THEN** no edge shows between them, and nowhere are they more opaque than the deep tone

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
leaning back 20 degrees: their portrait for a fighter with one (`portrait_of`), in its own colours, two picture pixels
to each of its pixels, unsmoothed, centred with its last row at the card's feet, over a black rim of two of its pixels
(the picture is that much wider and taller on every side); else the icon's
mosaic for a fighter with an icon; else the client's person shape; these two in the side's colour. An icon's card SHALL
be the footprint's size (1.45 cells tall for a humanoid on one cell), with a portrait too, and any other card 1.45
cells tall; the rows of a portrait above its head (`raised`, fighter-portraits) SHALL reach over that height, so that an arm held up
makes nobody smaller, standing or falling. The card SHALL have a dark shadow at its feet and its label printed on its chest (The chest label), in the
side's colour, a portrait's card no label. The ring of the side's colour at its feet and the name tag with the fighter's
label above it SHALL show only while the side overlay shows (The side overlay in 3D), the tag drawn over everything.
A lying fighter and a body SHALL lie flat on their cell, turned to the side they fell to; a lying fighter SHALL keep
their name tag, over the lying card, while the side overlay shows; a body SHALL have no name tag and no ring.
Every body SHALL be drawn, whoever stands on its cell or died there after it: the map node SHALL carry `covered`, the bodies that
`lying` leaves out as the flat map writes one label a cell, each `[col, row, key, side, soil, material, label]`; `falls`, `lost` and the
portraits SHALL hold theirs too, it SHALL be held back while a motion plays as `lying` is, and the flat map SHALL not draw it.

#### Scenario: Stepped on

- **WHEN** a fighter dies, another dies on the same cell, and a third then stands on it
- **THEN** the 3D view shows both bodies under the one standing, and the flat map that one's label alone

#### Scenario: Two fighters and a dragon

- **WHEN** two fighters with no icon and a dragon of footprint 3 stand on a map in 3D, the side overlay off
- **THEN** the scene has three cards, the dragon's 3 cells wide, the others 1.45 cells tall, each with its label on its
  chest, and no name tag and no side ring shows

#### Scenario: A ghoul

- **WHEN** a ghoul (a humanoid of one cell with an icon) stands on a map in 3D
- **THEN** its card is its icon, 1.45 cells tall

#### Scenario: A body

- **WHEN** a fighter lies dead on the map and the side overlay is on
- **THEN** their card lies flat on their cell and has no name tag and no ring

#### Scenario: A fighter with a portrait

- **WHEN** a fighter whose portrait has a red and a white half stands on a map in 3D, on the blue side
- **THEN** their card is 1.45 cells tall and its picture holds that red and that white, unblended, a black rim around
  them, and no label: neither the side's blue nor the label's plate

#### Scenario: An arm over the head

- **WHEN** two fighters stand on the map with the same portrait, one with 12 more rows, an arm over the head, as `raised`
- **THEN** a pixel of either is as large, and the second's picture is those 12 rows taller

#### Scenario: A portrait and an icon

- **WHEN** a one-cell humanoid has both an icon and a portrait
- **THEN** their card is the portrait, and the flat map draws the icon

#### Scenario: A body with a portrait

- **WHEN** a fighter with a portrait dies
- **THEN** the card that lies on their cell is still their portrait

### Requirement: Fog in 3D

The 3D view SHALL draw a map's fog as the flat map's fog layer draws it, on three planes at 0.25, 0.55 and 0.85 of a
cell above the floor.

#### Scenario: A foggy alley

- **WHEN** a map with fog of density 0.45 is shown in 3D
- **THEN** the scene has three fog planes drawn from the fog layer's canvas

### Requirement: The mouse in 3D

In the 3D view the client SHALL find the cell under the pointer (a card where it has ink, else a standing cell's top
or side, else the floor) and SHALL send each press, release and move as that cell, as the flat map does; a pointer over no cell SHALL send `leave`.
While the grab mode is on (map-3d-drag) it SHALL send no press and no release, and no move while a body is held.

#### Scenario: A click on a cell

- **WHEN** the window's corner is (10, 0) and the player clicks the floor of the cell (12, 2) in 3D
- **THEN** the client sends a press and a release on the cell (12, 2), and the host gives it to the presenter

#### Scenario: A click on a fighter's card

- **WHEN** a fighter's card stands in front of the floor cell north of them and the player clicks the card's ink
- **THEN** the cell sent is the fighter's

#### Scenario: A click in the grab mode

- **WHEN** the grab mode is on and the player clicks a living fighter's card, then the bare floor
- **THEN** the client sends no press and no release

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
card turning down onto the floor about its foot toward the side they fall to, but for one in `falls`, dead or downed, who collapses
instead (map-3d-ragdoll); one who gets up SHALL turn back up. A
frame of phase ACT whose `flash` holds a cell another fighter stands on SHALL carry `strike` (`[actor id, x, y]`, the
first such cell), and in 3D the actor's card SHALL move a quarter of a cell toward that cell and back over the frame.
A card standing on a flashed cell SHALL be drawn in the flash's colour for that frame.

#### Scenario: A knockdown

- **WHEN** a jab knocks a fighter whose portrait has no parts down, falling to the right, with the side overlay on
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

### Requirement: Effects in 3D

In the 3D view the motion's effects (fire, standing flames, gore, dust and cracks, acid sprays and burns, shots) SHALL
be drawn by the scene itself as mosaic particles: square specks, small cubes, flat squares on the floor and flame
tongues, sized in whole sixteenths of a cell (the mosaic's grain, `GRAIN` 16), in the colours the flat layers draw
them in. No flat effect layer's canvas SHALL be laid on a plane in the scene. Each effect's pieces SHALL come from the
plan its flat layer draws from (`fire.plan()` and `planStanding()`, `planBurst()`, `planAcid()`, the gore marks'
plans), so the same effect at the same time puts the same pieces in the same places for every viewer, and SHALL be
gone when the flat layer's effect would be gone. The motion's effects SHALL run on the motion's effect clock
(`Player.clock()`); a fresh gore mark's pieces SHALL run on the clock the floor's marks age on. A key that cuts the
motion short SHALL drop the motion's effects at once, as on the flat map. The fire SHALL light the map as it does on
the flat map (`LightLayer`'s effects).

At most `MAX_VFX` (8192) pieces SHALL show at once; past it, the later pieces in plan order are left out. The embers
keep their own cap. The pieces' buffers SHALL be made once, and a display frame SHALL allocate nothing for them.

The flat map SHALL draw the effects as it does today, by its own layers, whether or not the player ever switched to
the 3D view.

#### Scenario: A firebomb

- **WHEN** a firebomb bursts over five cells in 3D
- **THEN** flame tongues stand on those cells as the front reaches each, embers rise from them, the floor around is
  lit by the fire, and the scene holds no effect plane

#### Scenario: The same for every viewer

- **WHEN** two scenes are given the same firebomb, the same acid spray and the same fresh `spray` mark, and are asked
  for their pieces at 200 ms
- **THEN** both give the same pieces, piece for piece, in the same places, sizes and colours

#### Scenario: Ended by a key

- **WHEN** a key cuts a motion short while a firebomb burns and an acid spray flies in 3D
- **THEN** no tongue, glow, droplet or ember of them is drawn from the next display frame on

#### Scenario: Past the cap

- **WHEN** the effects of one motion would show 9000 pieces at once
- **THEN** 8192 are drawn, the first 8192 in plan order

#### Scenario: The flat map keeps its look

- **WHEN** the map is flat and a firebomb plays
- **THEN** the flat fire layer draws its flames on its canvas as before, and no 3D piece is made

### Requirement: Callouts in 3D

In the 3D view each callout SHALL be drawn as a tag centred over the head of the fighter it is about (over the lying
card of one down or dead; 0.6 cells over its cell when nobody stands there: a trap), following them through a motion,
with the callout's text and colours, unlit, over everything: the page's text over the canvas. The host SHALL send them
as the map node's `calls` (`[col, row, text, fg, bg]`, the cell each is about), on the flat map too, and with a
motion's frames. One that would cover a name tag or another callout SHALL be raised clear of it. A callout SHALL leave the light of the
cells under it as it is, the shadow of a fighter it covers included.

#### Scenario: A miss called out

- **WHEN** a frame calls out "miss" about a fighter
- **THEN** the 3D view shows the tag "miss", the page's text, over that fighter's head for the frame

#### Scenario: Side by side

- **WHEN** "heavy hook" is called out about a fighter and "miss" about the one on the next cell
- **THEN** each tag is centred over its own fighter and neither covers the other

#### Scenario: A callout changes no light

- **WHEN** a callout is held over a living fighter's cell and the cells beside it
- **THEN** the light pass gets no unshaded cell, and the same fighters' cells as without the callout

### Requirement: The side overlay in 3D

The 3D view SHALL draw every card but a portrait's unlit in its side's colour while the side overlay shows (by ctrl+i, or by
itself, the node's `picking`, while the player picks a target on their own turn), with a ring of that colour at its feet (outer radius 0.46
of its footprint, 0.2 of that radius thick) and over it the name tag with the fighter's label, the page's text in the
side's colour, 1.15 times the size of the callouts' text. A lying fighter's tag SHALL be over the lying card. While it
doesn't show no card SHALL have a ring or a name tag. A card drawn as a portrait SHALL not be filled: it keeps
its picture as the world lights it, with a border of the side's colour, unlit, around its shape (8 picture pixels wide,
outside the black rim).

#### Scenario: Sides shown

- **WHEN** the player presses ctrl+i in the 3D view
- **THEN** every card (a portrait's aside) is drawn flat in its side's colour with its ring and its name tag, and pressing ctrl+i again lights
  them as before and takes the rings and the tags away

#### Scenario: While picking a target

- **WHEN** the player's fighter highlights acid splash (an aimed cone) in 3D, the overlay off by the key
- **THEN** every standing fighter's ring and name tag show; and when they highlight a self action instead, none does

#### Scenario: A fighter down in the overlay

- **WHEN** a fighter lies knocked down and the side overlay is on
- **THEN** their name tag shows over their lying card

#### Scenario: A portrait in the overlay

- **WHEN** a fighter with a portrait and one without stand in 3D and the side overlay shows
- **THEN** the portrait keeps its own colours inside a border of its side's colour, the other card is filled with its
  side's colour, both have their ring and name tag, and with the overlay off the border is gone

### Requirement: The flat map idles in 3D

While the 3D view shows and no transition runs, the client SHALL keep the flat map's state up to date but SHALL NOT
paint its canvases. From the start of a transition toward the tactical view the client SHALL paint the flat map
(every layer, on the new node) under the 3D canvas. At the start of a transition toward the 3D view the client SHALL
draw the flat map's look, as the page showed it, into a still picture over the flat canvases before they take the new
node, keep it until the 3D canvas is opaque, and then idle the flat map.

#### Scenario: Back to flat after a turn

- **WHEN** a turn is played in 3D and the player presses `v`
- **THEN** the flat map is painted with the state after the turn from the transition's start, and shows it when the
  transition ends

#### Scenario: A still toward 3D

- **WHEN** the tactical view shows and the player presses `v`
- **THEN** the still picture is taken before the flat canvas paints the 3D node (its `draws` the flat canvas's when
  the still was taken), and once the transition ends the still is gone and the flat canvas is paused

### Requirement: Soiled cards in 3D

With the map node's `gore` true, the 3D view SHALL draw each card's picture with the fighter's soil (fighter-soil): one coat for each look in their `living` entry's soil (a
body's: their `lying` entry's, the soil they died with), `blood` in the look of their material and colour, `burnt`,
`acid` and `poison`, each at the flat map's level (none below 0.05 of the max HP, full at 0.5), its stains seeded by
the fighter's key.

A stain SHALL be made of whole pixels of the picture's own mosaic (a portrait's pixels; a shape's braille dots' squares),
each recoloured in the look's inks and keeping its own lightness, so that what is under it shows. It SHALL be over the picture's ink
only, never on its black rim nor on the chest label's plate. A look at its fullest SHALL cover `gore_most_covered` of the ink (0.35: 35%), and all of them together at most 1.4 times
that (49%), never more than all of it;
more of a look alone SHALL add to the stains it had. Blood SHALL be patches with runs down from them and drops (bone's: chips alone; ash's: no
runs), char patches with embers at their edge, acid patches with pale pits, poison livid patches with green edges and
veins, spread over the body. The face of a portrait and of the person shape SHALL be stained later than the rest, by the distance from the
head's middle and with no edge at any height of the body, by `gore_spare_face` (0.6; 0: as soon as the rest). A creature's icon has no face spared.

`gore_most_covered` and `gore_spare_face` SHALL be numbers from 0 to 1 in the data root's `settings.json`, beside `gore`; no file, no key or
any other value: 0.35 and 0.6. The map's fields SHALL carry them to the client, in the fight and in the replay viewer (a field missing there: the
same defaults), and they SHALL change nothing but the 3D cards' and bodies' pictures.

The soil
SHALL be part of the picture: lit, shaded, fogged and laid down with the card. The acting fighter's card (their cell
flagged ACTOR) SHALL keep its soil while they act (the flat map draws them clean; the 3D view doesn't). With `gore` false no card SHALL carry soil.

#### Scenario: A bloodied card

- **WHEN** the gore flag is on and a fighter of plain blood with soil `{"blood": 0.5}` stands in 3D, not acting
- **THEN** their card's picture holds the blood's reds over its ink, its corners outside the ink
  stay empty, and the canvas's `soil` hook names their key

#### Scenario: Oil, not blood

- **WHEN** the gore flag is on and a fighter whose material is `oil:#1a4fd0` has soil `{"blood": 0.3}`
- **THEN** their card's stains are in #1a4fd0 and its darker shade, with no red

#### Scenario: Char

- **WHEN** the gore flag is on and a fighter has soil `{"burnt": 0.5}`
- **THEN** their card's picture holds the char's dark brown over its ink

#### Scenario: On the mosaic

- **WHEN** a portrait is soiled with each look
- **THEN** every pixel of the portrait is either changed whole, to one colour, or not at all, and the rim is as on the clean card

#### Scenario: Never the whole of them

- **WHEN** a portrait has soil `{"blood": 0.5}`, then 0.9 of blood, then 0.5 of each of the four looks
- **THEN** 35% of its ink is stained with the first two, and between 35% and 49% with the last

#### Scenario: Set in settings.json

- **WHEN** `settings.json` holds `"gore_most_covered": 0.1` and `"gore_spare_face": 0` and a portrait is bloodied in full
- **THEN** the map's fields hold both, 10% of the portrait's ink is stained, and its face as much as the rest

#### Scenario: Not a share

- **WHEN** `gore_most_covered` is left out, or is 1.5, `"0.2"` or `true`
- **THEN** it reads as 0.35

#### Scenario: More of the same

- **WHEN** a fighter's blood goes from 0.15 to 0.4
- **THEN** every pixel stained before is still stained, and there are more

#### Scenario: What is under shows

- **WHEN** a portrait half dark grey and half light grey is bloodied
- **THEN** the stains on its light half are lighter than the ones on its dark half

#### Scenario: The face

- **WHEN** a portrait is bloodied in full, with twelve fighters' keys
- **THEN** the middle of the face is stained far less than the body beside it at the same height, and the body is stained above
  the chin's height as it is under it

#### Scenario: The label stays readable

- **WHEN** a card with a chest label has blood and acid in full
- **THEN** the plate and its letters are the clean card's

#### Scenario: Gore off

- **WHEN** the gore flag is off and the bloodied fighter of "A bloodied card" stands in 3D
- **THEN** their card's picture is the clean card's, and the `soil` hook is empty

#### Scenario: A body keeps its soil

- **WHEN** a fighter dies with soil `{"blood": 0.25}`, the gore flag on
- **THEN** their body's card, lying flat, carries the blood coat of level 4 (of 8)

#### Scenario: Soiled while acting

- **WHEN** the bloodied fighter of "A bloodied card" is the acting fighter
- **THEN** their card is drawn with the stain, as it is once the next fighter acts

#### Scenario: The same blotches

- **WHEN** a soiled fighter's card is built twice from the same node
- **THEN** the two pictures are the same, pixel for pixel

### Requirement: The chest label

The 3D view SHALL print the label of each card with no portrait on its chest, as part of the card's picture: the label's text (the `living`
entry's label; a body's, its cell's glyphs; none, nothing printed), bold in the screen's font, 0.22 of a cell tall, in
the card's colour, on a dark plate (#16181a) 0.5 of a cell wide and 0.28 tall, centred across the picture's ink and
0.4 of the way down its ink's box, both drawn over the picture's ink only. A card drawn as a portrait SHALL have no
label and no plate, and the `chest` hook SHALL not name it: the fighter is known by their looks, and the name tag of
the side overlay still names them. The chest label SHALL
stay free of the soil, so that it can be read, SHALL take the light, the shade and the fog as the rest of the card does, and SHALL turn and lie with the card.

#### Scenario: Printed

- **WHEN** a fighter labelled "Ai" of the side colour #5ab0e0 stands in 3D, the side overlay off
- **THEN** their card's picture holds #5ab0e0 pixels and the plate's #16181a on its chest, the canvas's `chest` hook
  names "Ai" for them, and no name tag is an element of the page

#### Scenario: A dragon's label

- **WHEN** a dragon of footprint 3 labelled "Dr" stands in 3D
- **THEN** the plate on its card is 0.5 of a cell wide, as a person's is

#### Scenario: Soiled round the label

- **WHEN** the gore flag is on and a fighter with soil `{"blood": 0.5}` stands in 3D
- **THEN** none of the plate's and the label's pixels on their card changes, and the ink round them has the blood's reds

#### Scenario: Down with the card

- **WHEN** a fighter is knocked down in 3D, the side overlay off
- **THEN** their card lies flat with its picture unchanged, the chest label on it, and no name tag shows

#### Scenario: None on a portrait

- **WHEN** a fighter with a portrait and one without stand in 3D
- **THEN** the `chest` hook names only the one without, and with the side overlay on both have their name tag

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

The stains SHALL be drawn as the floor's blood is ("One pool of blood"): the same square pixels, 16 across a cell, in
the same tones and at the tileset's opacity of the marks, their rows standing on the side's foot.

#### Scenario: In the floor's pixels

- **WHEN** a side 1.15 tall holds a spray's splashes
- **THEN** every pixel, a sixteenth of a cell square, is one flat colour or bare, on a grid that stands on the foot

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
mark SHALL be drawn on a top; what a dragged body leaves there (map-3d-smears) SHALL be drawn over it. With the flag off, no
top SHALL be stained.

#### Scenario: Bloody sandbags

- **WHEN** a sandbag cell at 5,3 (cover 2) holds two `stain` marks of plain blood, the gore flag on
- **THEN** the 3D floor's drawing of 5,3, the sandbags' top, carries the stain the flat map's glyph carries there

#### Scenario: Off

- **WHEN** the same node is drawn with the gore flag off
- **THEN** the sandbags' top is drawn without a stain

#### Scenario: Smeared sandbags

- **WHEN** the sandbags of "Bloody sandbags" are smeared by a dragged body
- **THEN** their top carries the `stain` marks' coat and the smear over it

### Requirement: Flames in 3D

In the 3D view each burning cell of a fire effect SHALL show the four tongues of its cell in `fire.plan()`, standing
on the cell at their base (the cell's centre plus the tongue's `dx`, `dy`) and turned about the vertical axis to face
the camera. A tongue's height SHALL be `TONGUE_HEIGHT` (0.7 of a cell) times the length the flat map gives it at that
moment (`len × (0.45 + 0.55 × heat) × (1 + 0.08 × flicker)`, flicker `sin(local / 45 + phase)`), and nothing while
the cell's heat is 0; its top SHALL lean `LEAN` (0.35 rad) off the vertical toward its flat direction (the cell's
angle plus the tongue's turn and its flicker's wobble). Its picture SHALL be blocks of a sixteenth of a cell (nearest
filtering) in the flat flames' colours, from the pale core (`#fff4be`) through `#ffc450` and `#f06818` to `#c82808`
at its tip, added to what is behind it. Under the tongues a burning cell SHALL glow: a square of the cell, just over the
floor, in `#f06818` at `GLOW_ALPHA` (0.35) times the cell's heat, added. No tongue or glow SHALL be drawn outside the
effect's cells. The embers SHALL rise as before (`embers.ts`).

A cell in the node's `flames` (a burning tile) SHALL show its four tongues of `planStanding()` the same way, straight
up (no lean), at `standingHeat()` on its cell's phase, for as long as the node shows it; a motion cut short SHALL leave
them burning. While only standing flames move, the scene SHALL draw again at most every `STANDING_STEP_MS` (66 ms).

#### Scenario: The front reaches a cell

- **WHEN** a firebomb bursts on (10, 5) over (10, 5), (9, 5), (11, 5), (10, 4), (10, 6), its effect starting at 0 ms
- **THEN** at 30 ms (10, 5) has four tongues and (11, 5) none; at 169 ms each tongue of (11, 5) is between 0.6 and
  1.2 cells tall; from 520 ms on (11, 5) has no tongue and no glow

#### Scenario: Only the area

- **WHEN** a fire effect's cells are (4, 4) and (5, 4), next to a wall on (6, 4)
- **THEN** at any moment every tongue's base and every glow lies within (4, 4) or (5, 4)

#### Scenario: Leaning with the breath

- **WHEN** a cone of fire from (2, 5) aimed at (8, 5) burns
- **THEN** every tongue's top lies east of its base

#### Scenario: A burning tile

- **WHEN** the node's `flames` lists (3, 7) and no fire effect burns
- **THEN** at any time (3, 7) has four upright tongues at a heat between 0.44 and 1, and they are still there after a
  key cut a motion short

### Requirement: Gore flies in 3D

In the 3D view a fresh gore mark's flying pieces SHALL fly as cubes from the struck fighter and land where, and when,
the flat map draws them settled:

- a `spray`'s cone drops (`sprayDrops()` at 1) and, with a cut, a slash's swoosh drops (`castoffPlan()`) or a stab's
  spurt drops (`stabPlan()`);
- a `lumps` mark's lumps (`lumpPlan()`), each tumbling as it flies;
- a `splash`'s ring of drops, a `splat`'s drops at its spikes' tips, a `debris`'s bits.

A piece SHALL leave at the moment and from the place the flat map's animation has it leave (a stab's spurt at its
`t`, from 0.12 of a cell ahead of the target's centre; the others at the mark's birth, from the target's centre or the
cell's), at `LAUNCH` height (0.8 of a cell; a splash's and a splat's 0.15), and SHALL land on the floor at the flat
animation's landing time: a cone's drops at 0.25 s, a swoosh drop at its sweep's time (`(k mod 2) × 0.05 + t ×
(SWOOSH_S − 0.06) + 0.05` s), a spurt at its `t` plus `SPURT_FLIGHT_S` (0.3 s), lumps at `LUMP_FLIGHT_S` (0.4 s), a
splash at 0.2 s, a splat at 0.12 s, debris at 0.25 s. Between, it SHALL move at a steady pace across the floor and on a
parabola in height (`h(k) = LAUNCH × (1 − k) + ARC × d × 4k(1 − k)`, `ARC` 0.35, `d` its distance across the floor).
A drop the flat map stops at a raised cell's edge SHALL end on that edge where the wall's splash of it is (at the
splash's height on the side, `map3d/stains.ts`), and a lump a wall stops where its splat is; on a side the scene
doesn't build, at the foot of the edge. A cube's
edge SHALL be the piece's flat diameter rounded up to whole sixteenths of a cell, its colour the mark's fresh ink (its
material's: bone's pale chips, ash at 0.55), lit by the map's light where it is.

The floor's drawing of a fresh mark in the 3D view SHALL show each flying piece only from its landing on, settled;
what doesn't fly (a cone's main splash, a slash's splats, a splat's disc, pools, smears) SHALL be drawn on the floor
as the flat map draws it. A mark that isn't fresh SHALL make no flying piece. With the gore flag off, a `spray`'s
cone drops still fly (the flat map animates them); no gore kind does.

#### Scenario: A stab's spurts

- **WHEN** a fresh `spray` with `"cut": "stab"` and dir (1, 0) is born at 0 ms in 3D
- **THEN** its spurts' drops leave 0.12 of a cell ahead of the target's centre at 0.8 up at 0, 170 and 340 ms, each
  lands 300 ms after it left, between 0.3 and 0.8 cells ahead of the target on the x axis, where the flat map draws
  it settled; the floor shows none of a spurt's drops before they land

#### Scenario: Overkill lumps

- **WHEN** a fresh `lumps` mark with `over` 1.2 whose seed gives u = −1 is born at 0 ms
- **THEN** 7 cubes leave the cell's centre, tumble, and land at 400 ms on the 7 places `lumpPlan()` gives, 0.55 to
  1.3 cells out; none is in the air after 400 ms

#### Scenario: A slash's cast-off

- **WHEN** a fresh `spray` with `"cut": "slash"` and `share` 0.25 is born at 0 ms
- **THEN** each swoosh drop lands at its sweep's time, every one by 0.24 s, on its place in `castoffPlan()`, and the
  three splats are drawn on the floor from the mark's birth, as the flat map draws them

#### Scenario: Bone, not blood

- **WHEN** a fresh `spray` with no cut whose gore material is `bone` flies
- **THEN** its cubes are bone's fresh colour, and at most nine of them fly (the chips the flat map draws)

#### Scenario: Blood against the wall

- **WHEN** a fresh `spray` on the target's own cell points at a raised cell next to it, with the gore flag on
- **THEN** the drops the flat map stops at the shared edge end on that edge at their wall splash's height (at floor
  height where the side isn't built), and no cube is ever past the edge

#### Scenario: An old mark

- **WHEN** the node's `ground` holds a `spray` before `fresh_from`
- **THEN** it makes no cube and the floor shows it whole

#### Scenario: Gore off

- **WHEN** the gore flag is off and a fresh `spray` and a `lumps` mark arrive
- **THEN** the spray's cone drops fly and land, and nothing flies for the lumps

### Requirement: Dust and cracks in 3D

In the 3D view a `dust` burst SHALL be its `planBurst()` specks: square specks of `size` sixteenths of a cell facing
the camera, in `rgba(150, 140, 124)` at `(1 − t / life) × 0.55`, each at `speckAt()`'s place across the floor and
rising from 0.05 to `DUST_RISE` (0.45) of a cell as it spreads (`0.05 + 0.4 × (1 − e^(−3t/1000))`), gone at its
`life`. Its stone chips (dust at a wall) SHALL be cubes in `#6e665c` that leave from 0.3 of a cell up at the burst's
origin and land on the floor at `speckAt()`'s place at their `life`, on the arc of gore's pieces. A `crack` SHALL be its
`planBurst()` lines drawn as the flat map draws them (white over a dark red edge, fading over `CRACK_MS`) on a square
0.6 of a cell across, 0.8 of a cell over the held fighter's cell, turned to the camera, in front of the card.

#### Scenario: Shoved into the wall

- **WHEN** a `dust` burst on (6, 2) with dir (1, 0) starts at 0 ms in 3D
- **THEN** it shows 14 specks and 4 chips; every piece moves west of where it started and every speck rises; the
  chips are on the floor at their `life`; nothing of it shows from 1200 ms on

#### Scenario: A squeeze

- **WHEN** a `crack` burst on (3, 2) starts at 0 ms in 3D
- **THEN** its lines are drawn 0.8 of a cell over (3, 2) in front of the held fighter's card, and nothing of it shows
  from 400 ms on

### Requirement: Acid in 3D

In the 3D view an acid spray's droplets (`planAcid()`) SHALL fly as specks of `size + 1` sixteenths of a cell in
`rgba(200, 240, 80, 0.95)` from their `from` at `MOUTH_HEIGHT` (0.9 of a cell) to their `to` on the floor, leaving at
`leave` and landing at `land` (ms from the spray's start), along the flat map's easing across the floor (`dropAt()`)
and on gore's arc in height, each with a trail of three fading specks where it was 14, 28 and 42 ms before. A landed
drop SHALL be a flat blot of grains on the floor where it landed, in the flat map's splat colours, fading over
`SPLAT_MS` (450 ms) after the spray's `ms`. A burn (`acid_puff`) SHALL be its specks rising from its cell: across the
floor as the flat map drifts them sideways, up by `0.1 − vy × k` cells (`k = 1 − e^(−2t/1000)`, `vy` negative), in
`rgba(206, 240, 140)` fading over their `life`, with the cell flushed green for its first 260 ms as on the flat map.
Lit by the map's light, as gore's cubes.

#### Scenario: The spray

- **WHEN** an acid spray from (2, 2) aimed at (5, 2) over (4, 2) and (5, 2) for 450 ms starts at 0 ms in 3D
- **THEN** it has 14 droplets; each shows nowhere before its `leave`, is at 0.9 up near the mouth (2.9, 2.5) as it
  leaves, and lies on the floor at its `to` from its `land`; nothing of the spray shows from 900 ms on

#### Scenario: A burn

- **WHEN** an `acid_puff` on (3, 3) starts at 0 ms in 3D
- **THEN** 14 pale green specks rise from the cell, each higher at 300 ms than at 100 ms while it lives, and none
  shows from 700 ms on

### Requirement: Shots trail in 3D

In the 3D view a shot SHALL fly `SHOT_HEIGHT` (0.7 of a cell) over the floor along the straight line between its two
cells' centres, its glyph on a sprite in its colour, from its `at` for its `ms`, with a trail of `SHOT_TRAIL` (6)
square specks in its colour spaced evenly over the `STREAK` (1.2 cells) behind it along the line, never behind the cell
it left from, fading from the head back. Nothing of it SHALL show once it has landed.

#### Scenario: A thrown knife

- **WHEN** a knife is thrown from (2, 2) to (8, 2) in a shot of 300 ms
- **THEN** its glyph flies from above (2, 2) to above (8, 2), 0.7 over the floor, in 300 ms; at 150 ms it is over
  (5.5, 2.5) and its trail's specks lie at 0.7 up between x 4.3 and 5.5 on the line; from 300 ms on nothing of it shows

### Requirement: The tactical transition

A switch between the 3D view and the tactical view by `v` SHALL play a transition of 480 ms on the display's clock:
380 ms of morph, then 100 ms of handoff toward the tactical view (the handoff first, then the morph, toward the 3D
view). Its time SHALL move by each display frame's gap, at most 50 ms; toward the 3D view it SHALL start at the 3D
view's first render. During the morph toward the tactical view, on the smoothstep of its time, the camera SHALL tilt
from 38 degrees to straight down while it moves eight times farther and its field narrows (a dolly zoom), the
window's centre moving from the canvas's centre to its place in the tactical view and the cells' size to the
tactical view's; every standing cell's height SHALL go to 0; every standing card SHALL turn down about its foot onto
its footprint; the rings, the name tags, the callout tags and the embers SHALL fade out; the fog SHALL come down to
one plane on the floor; the least light of light-giving cells and cards SHALL ease to none; the level beyond the
window SHALL fade to the map's background. During the handoff the 3D canvas and its labels SHALL fade out over the
flat map. Toward the 3D view the transition SHALL play the same backwards.

#### Scenario: Into the tactical view

- **WHEN** the 3D view shows the arena and the player presses `v`
- **THEN** the 3D canvas's `morph` hook reads `tactical` with its progress rising, the camera's pitch is between 0 and
  38 degrees half way through the morph, and after 480 ms of display frames the 3D canvas is gone and the flat canvas
  shows

#### Scenario: Into the 3D view

- **WHEN** the tactical view shows the arena and the player presses `v`
- **THEN** the `morph` hook reads `3d` with its progress falling from 1, the still picture shows under the 3D canvas
  while it fades in, and the transition ends with the camera at its 38-degree pose over the window (`cam`)

#### Scenario: The poses at the ends

- **WHEN** the pose is computed at morph progress 0 and 1 for a window of 30 by 14 cells in a 1200 by 600 canvas
- **THEN** at 0 it is the 3D view's fitted camera (pitch 38 degrees, field 26 degrees), and at 1 the pitch is 0 and
  the distance eight times the 3D view's

#### Scenario: A hitch

- **WHEN** a display frame comes 300 ms after the one before during a transition
- **THEN** its progress moves by 50 ms, not 300

### Requirement: The handoff matches the tactical view

The client SHALL work out where the tactical view draws the same window: `flat`, the window moved and cut to be inside
the map, and `tactical`, the characters and lines before its first cell (its padding and its rulers counted). At the end
of the morph the 3D camera SHALL map the corners of every cell of the window to the corners the flat map's
`MapCanvas.cellRect()` gives the same cell at the map's zoom (its column `tactical[0] + 2 (c - flat[0])`, its line
`tactical[1] + (r - flat[1])`), placed by the flat canvas's corner in the 3D canvas's box, within half a device pixel.
The cells of the window that the two views draw alike (no fighter, body, figure or callout on them) SHALL then show
the same colours in both, within the difference of the floor texture's resampling. Water and lava SHALL show their
moving loop through the whole transition, on the same clock as in the two views, never their cells' glyphs.

#### Scenario: The tactical view's place

- **WHEN** the arena is shown in 3D in a pane larger than the map (the flat map padded), with rulers on
- **THEN** `tactical` is the flat map's padding plus its rulers, and in the tactical view of the same window a click there is
  on the window's first cell

#### Scenario: The corners line up

- **WHEN** the end pose is computed for a window at `flat` [10, 3, 24, 12] with `tactical` [8, 2], 8.4 by 19 pixel
  characters, zoom 1.25, a device-pixel ratio of 1.5 and the flat canvas 6 pixels right of the 3D canvas's corner,
  from a camera over its middle and from one looking past its edge
- **THEN** every corner of every cell of the window projects within 0.5 device pixels of the corner `cellRect()` gives
  it

#### Scenario: Pixels at the handoff

- **WHEN** a transition toward the tactical view is held at the end of its morph on a room with two fighters
- **THEN** at sample cells of bare floor the 3D canvas's colours are within 12 levels a channel of the flat canvas's
  once the transition ends, and a wall cell next to the floor shows on the same pixels in both

#### Scenario: Water through the transition

- **WHEN** a map with a river switches between the 3D view and the tactical view
- **THEN** the river shows its moving surface on every frame of the transition, and its glyphs on none

### Requirement: Input during the transition

The fight map's node SHALL carry the view switch's key on the focused map (`v`) among its `view_keys`, in the detail view of a
client that draws the layers. During a transition the client SHALL treat input so: the view key SHALL reverse the transition from
where it is (the time already played played back); any other key SHALL end it at its destination before the key is
answered in the client or sent; a press on the map SHALL end it at its destination and SHALL then be taken by the view that
shows; a pointer move SHALL send nothing; a motion (`play`) reaching the map SHALL end it at its destination and play
there.

#### Scenario: The view key mid-way reverses

- **WHEN** a transition toward the tactical view is 150 ms in and the player presses `v`
- **THEN** the `morph` hook reads `3d` with the progress it had, falling, and the transition ends in the 3D view
  about 150 ms later

#### Scenario: A key mid-way

- **WHEN** a transition toward the tactical view is running and the player presses ctrl+right
- **THEN** the transition has ended in the tactical view before the pan, and the tactical view pans

#### Scenario: A click mid-way

- **WHEN** a transition toward the tactical view is running and the player clicks a floor cell
- **THEN** the transition ends in the tactical view and the host takes the click on that cell

#### Scenario: A turn arrives mid-way

- **WHEN** a transition toward the 3D view is running and an AI turn's motion reaches the map
- **THEN** the transition ends in the 3D view and the motion plays there

### Requirement: Where the transition doesn't run

The client SHALL switch at once, with no transition, where the 3D view doesn't draw (the renderer can't draw by the
rules of `Gpu.can()`: the flat map stays as it was) and on a map's first node.

#### Scenario: No GPU, no transition

- **WHEN** the fight page is opened with `?gpu=0` and the player presses `v` twice
- **THEN** the flat canvas shows throughout, no `morph` hook is set and no still picture is taken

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

When another level is shown (ctrl+`,`, ctrl+`.`, a fighter followed or looked at), the 3D view SHALL move every level to its new
height in 220 ms on the display's clock, a display frame counting for at most 50 ms, the window staying where it is: a
level that comes into the drawing SHALL fade in and one that leaves it SHALL fade out. A press of the mouse SHALL end
the move before the cell under it is looked for. A motion that plays SHALL go on. Nothing SHALL be asked of the host.

#### Scenario: Up a level

- **WHEN** the bar floor is shown in 3D and the player presses ctrl+`.`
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

