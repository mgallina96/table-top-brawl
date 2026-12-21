## MODIFIED Requirements

### Requirement: The view switch

The fight screen SHALL have the key `3` ("3D / tactical view", in its Map group) that switches its map between the
3D view and the tactical view (the flat map), both ways, and SHALL send the choice as the map node's `view3d` field;
the notice SHALL be "3D view" or "Tactical view", the view switched to. The host SHALL draw the view switched to at
once; the client SHALL play the transition between them (The tactical transition). Pressing it SHALL write `map_3d`
(true or false) to the data root's `settings.json`, and a fight SHALL open in the view `settings.map_3d()` gives, with
no transition. The 3D view SHALL apply to the fight screen's map in its detail view only: the overview, the editor's
maps and the replay viewer SHALL stay flat, and entering or leaving the overview SHALL switch at once.

#### Scenario: Switching on and off

- **WHEN** a fight is open on the arena in the tactical view and the player presses `3`, then `3` again
- **THEN** the map node's `view3d` is true after the first press and false after the second, the notices are
  "3D view" then "Tactical view", and the data root's `settings.json` ends with `"map_3d": false`

#### Scenario: Remembered

- **WHEN** the data root's `settings.json` has `"map_3d": true` and a fight is opened
- **THEN** the map node's `view3d` is true, and the 3D view shows with no transition

#### Scenario: The overview stays flat

- **WHEN** the 3D view is on and the player presses `z`
- **THEN** the client draws the overview on the flat map at once, with no transition, and the 3D view comes back,
  again at once, when `z` is pressed again

### Requirement: The flat map idles in 3D

While the 3D view shows and no transition runs, the client SHALL keep the flat map's state up to date but SHALL NOT
paint its canvases. From the start of a transition toward the tactical view the client SHALL paint the flat map
(every layer, on the new node) under the 3D canvas. At the start of a transition toward the 3D view the client SHALL
draw the flat map's look, as the page showed it, into a still picture over the flat canvases before they take the new
node, keep it until the 3D canvas is opaque, and then idle the flat map.

#### Scenario: Back to flat after a turn

- **WHEN** a turn is played in 3D and the player presses `3`
- **THEN** the flat map is painted with the state after the turn from the transition's start, and shows it when the
  transition ends

#### Scenario: A still toward 3D

- **WHEN** the tactical view shows and the player presses `3`
- **THEN** the still picture is taken before the flat canvas paints the 3D node (its `draws` the flat canvas's when
  the still was taken), and once the transition ends the still is gone and the flat canvas is paused

## ADDED Requirements

### Requirement: The tactical transition

A switch between the 3D view and the tactical view by `3` SHALL play a transition of 480 ms on the display's clock:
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

- **WHEN** the 3D view shows the arena and the player presses `3`
- **THEN** the 3D canvas's `morph` hook reads `tactical` with its progress rising, the camera's pitch is between 0 and
  38 degrees half way through the morph, and after 480 ms of display frames the 3D canvas is gone and the flat canvas
  shows

#### Scenario: Into the 3D view

- **WHEN** the tactical view shows the arena and the player presses `3`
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

The map node of the 3D view SHALL carry `tactical`: `[chars, lines]`, where the tactical view draws the top-left of
the window's first cell on the flat map's text (its padding and its rulers counted) for the same window. At the end
of the morph the 3D camera SHALL map the corners of every cell of the window to the corners the flat map's
`MapCanvas.cellRect()` gives the same cell at the node's zoom (its column `tactical[0] + 2 (c - cam[0])`, its line
`tactical[1] + (r - cam[1])`), placed by the flat canvas's corner in the 3D canvas's box, within half a device pixel.
The cells of the window that the two views draw alike (no fighter, body, figure or callout on them) SHALL then show
the same colours in both, within the difference of the floor texture's resampling.

#### Scenario: The host's place

- **WHEN** the arena is shown in 3D in a pane larger than the map (the flat map padded), with rulers on
- **THEN** the node's `tactical` is the flat map's padding plus its rulers, and in the tactical view of the same
  window the host takes the place `tactical` as the window's first cell

#### Scenario: The corners line up

- **WHEN** the end pose is computed for a window at `cam` [10, 3, 24, 12] with `tactical` [8, 2], 8.4 by 19 pixel
  characters, zoom 1.25, a device-pixel ratio of 1.5 and the flat canvas 6 pixels right of the 3D canvas's corner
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
sent; a press or a wheel turn on the map SHALL end it at its destination and SHALL then be taken by the view that
shows; a pointer move SHALL send nothing; a motion (`play`) reaching the map SHALL end it at its destination and play
there.

#### Scenario: `3` mid-way reverses

- **WHEN** a transition toward the tactical view is 150 ms in and the player presses `3`
- **THEN** the `morph` hook reads `3d` with the progress it had, falling, and the transition ends in the 3D view
  about 150 ms later

#### Scenario: A key mid-way

- **WHEN** a transition toward the tactical view is running and the player presses shift+right
- **THEN** the transition has ended in the tactical view before the key reaches the host, and the tactical view pans

#### Scenario: A click mid-way

- **WHEN** a transition toward the tactical view is running and the player clicks a floor cell
- **THEN** the transition ends in the tactical view and the host takes the click on that cell

#### Scenario: A turn arrives mid-way

- **WHEN** a transition toward the 3D view is running and an AI turn's motion reaches the map
- **THEN** the transition ends in the 3D view and the motion plays there

### Requirement: Where the transition doesn't run

The client SHALL switch at once, with no transition, where the 3D view doesn't draw (the renderer can't draw by the
rules of `Gpu.can()`: the flat map stays as it was), when the map's cell width changes (the overview), and on a map's
first node.

#### Scenario: No GPU, no transition

- **WHEN** the fight page is opened with `?gpu=0` and the player presses `3` twice
- **THEN** the flat canvas shows throughout, no `morph` hook is set and no still picture is taken
