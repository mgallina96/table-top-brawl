## MODIFIED Requirements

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
change the window's size; a zoom SHALL keep the middle of a view the player panned. A fight opened in 3D on a map its pane
holds whole at 100% SHALL open zoomed to fit.

#### Scenario: The camera after a pan

- **WHEN** the 3D view shows a map 120 cells wide, wider than its pane, and the player pans right with shift+right
- **THEN** `floor` and `solids` keep all 120 columns, nothing is sent either way, and the camera glides to the new window

#### Scenario: A drag holds the floor

- **WHEN** the middle button is pressed near the top of the 3D view, the mouse moves down, across and back, and the
  button is released
- **THEN** the floor's point pressed is under the mouse at every step, and the camera then glides to the window

#### Scenario: Past the map's edge

- **WHEN** the 3D view, zoomed in, centres on a fighter at 3,3 and the player then pans far up and left
- **THEN** the window's middle cell is 3,3, then 0,0, the window starting off the map, and `3` shows the tactical view with
  its window inside the map

#### Scenario: Every zoom step

- **WHEN** a fight opens in 3D on the arena, smaller than its pane, and the player zooms all the way out, pans, then
  zooms all the way in
- **THEN** it opens zoomed to fit, the window is smaller at every step in, and the window's middle cell stays the same

#### Scenario: A click off the window

- **WHEN** the 3D view shows that map and the player clicks a cell of the level outside the window
- **THEN** the host takes the click on that cell

### Requirement: The mouse in 3D

In the 3D view the client SHALL find the cell under the pointer (a card where it has ink, else a standing cell's top
or side, else the floor) and SHALL send each press, release and move as that cell, as the flat map does; a pointer over no cell SHALL send `leave`.

#### Scenario: A click on a cell

- **WHEN** the window's corner is (10, 0) and the player clicks the floor of the cell (12, 2) in 3D
- **THEN** the client sends a press and a release on the cell (12, 2), and the host gives it to the presenter

#### Scenario: A click on a fighter's card

- **WHEN** a fighter's card stands in front of the floor cell north of them and the player clicks the card's ink
- **THEN** the cell sent is the fighter's

### Requirement: The handoff matches the tactical view

The client SHALL work out where the tactical view draws the same window: `flat`, the window moved and cut to be inside
the map, and `tactical`, the characters and lines before its first cell (its padding and its rulers counted). At the end
of the morph the 3D camera SHALL map the corners of every cell of the window to the corners the flat map's
`MapCanvas.cellRect()` gives the same cell at the map's zoom (its column `tactical[0] + 2 (c - flat[0])`, its line
`tactical[1] + (r - flat[1])`), placed by the flat canvas's corner in the 3D canvas's box, within half a device pixel.
The cells of the window that the two views draw alike (no fighter, body, figure or callout on them) SHALL then show
the same colours in both, within the difference of the floor texture's resampling.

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

### Requirement: Input during the transition

The fight map's node SHALL carry `view_key`, the key of the view switch (`3`), in the detail view of a client that
draws the layers. During a transition the client SHALL treat input so: the view key SHALL reverse the transition from
where it is (the time already played played back); any other key SHALL end it at its destination before the key is
answered in the client or sent; a press on the map SHALL end it at its destination and SHALL then be taken by the view that
shows; a pointer move SHALL send nothing; a motion (`play`) reaching the map SHALL end it at its destination and play
there.

#### Scenario: `3` mid-way reverses

- **WHEN** a transition toward the tactical view is 150 ms in and the player presses `3`
- **THEN** the `morph` hook reads `3d` with the progress it had, falling, and the transition ends in the 3D view
  about 150 ms later

#### Scenario: A key mid-way

- **WHEN** a transition toward the tactical view is running and the player presses shift+right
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

- **WHEN** the fight page is opened with `?gpu=0` and the player presses `3` twice
- **THEN** the flat canvas shows throughout, no `morph` hook is set and no still picture is taken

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
