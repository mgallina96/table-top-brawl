# web-mapview Specification

## Purpose
TBD - created by archiving change web-mapview. Update Purpose after archive.
## Requirements
### Requirement: Map keys as MapView answers them

A focused map's view keys SHALL be answered by the client, from the node's `view_keys` (made from `MAP_BINDINGS` and the
owner's bindings): the arrows and `h` `j` `k` `l` move the cursor to the next shaded cell that way (a cell not shaded is
skipped; none: it stays), the window keeping `MARGIN` cells round the cursor; `H` `J` `K` `L` and shift+arrows pan the
window by `PAN` cells and PgUp / PgDn by its height, following off; `c` centres the window on the actor (the cursor when
there is none), following on; `[` / `]` centre the previous / next fighter in the order the owner gives; an owner's key
for `map.fit` (`z` on the replay viewer and the editor's painter and picker, `v` on the placers)
zooms the map to fit, and back; `<` / `>` show the level on the left / right, following off, the cursor going to the
nearest shaded cell of that level. The fight screen's map (in a
peaceful place too, but not the placement screen's) SHALL have only the arrows, PgUp / PgDn and `[` / `]` of these: its pan, fit, recentring
and levels are the screen's ctrl keys, answered from the node's `free_keys` whatever has the focus (`keyboard`, "The view from any panel"). Enter (picks the cursor's shaded cell), Esc and every key the map doesn't bind SHALL go to the host. A view
key that reaches the host SHALL be sent back to the client, which answers it.

#### Scenario: The cursor skips what isn't shaded

- **WHEN** the map's cursor is on (3, 2), the shaded cells are (3, 2), (4, 2) and (6, 2), and `right` is pressed twice
- **THEN** the cursor is on (4, 2), then on (6, 2)

#### Scenario: One level

- **WHEN** `>` is pressed on the editor's focused map of `alley.json`, which has one level
- **THEN** a warning says "This map has one level" and the window doesn't move

#### Scenario: Up a level

- **WHEN** the editor's focused map of `two_level_loft.json` shows the ground and `>` is pressed
- **THEN** the map shows the mezzanine, following is off, and the cursor is on the mezzanine's shaded cell nearest
  where it was

#### Scenario: Fit and back

- **WHEN** `z` is pressed on a focused map whose owner binds it to `map.fit`, then `z` again
- **THEN** the whole map shows, then the zoom and the window are what they were

#### Scenario: Picking a cell

- **WHEN** a presenter's focused map has its cursor on the shaded cell (5, 4) and `enter` is pressed
- **THEN** the presenter receives `MapPicked` for its map with the cell (5, 4)

#### Scenario: A key before the focus

- **WHEN** `m` and `right` are pressed before the answer to `m` is in
- **THEN** the map has the focus and its cursor has moved one shaded cell right

### Requirement: The mouse on the map

The client SHALL find the map cell under a press, a release and a move, through its window, zoom and rulers, and SHALL
send it as that cell with the modifiers; outside the map's cells a press or a release SHALL send no cell and a move
SHALL send `leave`. A click on a shaded cell SHALL move the cursor there and pick it (`MapPicked`); a click on another
cell SHALL give the presenter `FighterClicked` with it. The wheel over a map SHALL do nothing: no message, no pan, no
zoom, and no scroll or zoom of the page. A move onto a new cell SHALL give the presenter `CellHovered` with it once, and
the text the presenter gives for it SHALL be drawn as a tooltip; leaving the map SHALL clear the hovered cell and the
tooltip.

#### Scenario: A click through the window

- **WHEN** the rulers take 4 characters and 1 line, the window's corner is (10, 0), and a click lands on the third cell
  of the window's third row
- **THEN** the cell sent is (12, 2)

#### Scenario: The wheel does nothing

- **WHEN** the wheel turns over the map, with shift held or not
- **THEN** the window stays where it is

#### Scenario: Hovering a cell

- **WHEN** the mouse moves twice within the cell (7, 3), then onto (8, 3)
- **THEN** the presenter receives `CellHovered` for (7, 3) once and then for (8, 3)

### Requirement: A drag marks a zone

A drag SHALL mark a zone on a map whose owner says so. While a map's owner says drags mark a zone (`FittedMap.drags()`, a presenter's `drags` on the state), a mouse press on
one cell and its release on another SHALL give both corners (`ZoneMarked` with the two cells; `FittedMap` picks each
as Enter would), drop a corner Enter took before, and swallow the click that follows the release. A press and release
on the same cell SHALL be a click.

#### Scenario: From one corner to the other

- **WHEN** drags mark a zone and the mouse goes down on (2, 2) and up on (5, 4)
- **THEN** the presenter receives `ZoneMarked` with (2, 2) and (5, 4) and no `MapPicked`

#### Scenario: A press and release in place

- **WHEN** drags mark a zone and the mouse goes down and up on the shaded cell (3, 3)
- **THEN** the presenter receives `MapPicked` with (3, 3) and no `ZoneMarked`

### Requirement: Animation played on the client

When a presenter starts a motion on its map, the host SHALL send one `play` message holding the map region, the
motion's number (`motion`), its frames (each the cells it changes from the frame before and its duration in
milliseconds, from `build_animation()`'s frames drawn as `map_text(frame=...)` draws them) and no cells to show after
the last frame; the client SHALL keep the last frame until the next patch, which SHALL hold every cell that differs
from it.

The client SHALL play the frames on a motion timeline:

- The motion time starts at 0 on the display frame that paints the first frame, and each display frame moves it by
  that frame's gap, at most `STALL_MS` (50 ms).
- Frame *k* SHALL be painted on the first display frame where the motion time plus half the display's frame interval
  reaches the sum of the durations of the frames before it.
- At most one frame SHALL be painted per display frame. The motion time SHALL never pass the end of the next frame
  still to be painted.

So an on-time frame never moves the frames after it, a duration is rounded to the nearest display frame, and a late
display frame pauses the motion instead of compressing it.

A frame MAY carry `ops` (patch ops of other components that change with it: the fighters' cards with a hit's flash),
which the client SHALL apply in the same paint as the frame's cells; the patch with the `play` SHALL then leave those
fields out (the tree held for the client takes the last frame's).

The motion's effects (flames, shots, gore bursts, their light) SHALL run on the motion time, scaled by the motion
speed. Inside a motion it is continuous between display frames and stops only where the motion time does. Every
layer SHALL read the same value within one display frame.

A patch made while the motion plays (a worker's post, a timer) SHALL leave out the map's cells and the fields its
frames paint (figures, paths, the frames' `ops`). Whatever reaches the client for a playing map SHALL NOT end its
frames:

- a `cells` op, or new cells of the map's node, SHALL be painted after the last frame;
- a change of the map's offset, size, zoom or box, or of the device-pixel ratio, SHALL redraw the frame on show and
  keep the motion playing.

Only this client's own input (a key, a mouse press) and a new `view` SHALL end a motion early. A motion ended other
than by this client's key or press (a `view`, a new `play`, the map's component replaced) SHALL still send `played`
for its number.

The `play` SHALL also hold `focus`, a box of a level's cells for each frame, which the camera keeps in view (fight-screen, "The camera
of a played turn"), and, for a turn that throws a body, `rest` (map-3d-ragdoll, "The turn waits for the body").

Once the motion time reaches the frames' total, with the last frame painted and no body to wait for, the client SHALL send
`{"type": "played", "id": <map>, "motion": <number>}`, and the server SHALL end that motion then (a `played` for a
motion no longer playing is ignored) and give the presenter `MotionDone`. The server SHALL keep a fallback: a motion
the client hasn't reported SHALL end when the frames' total time plus `MOTION_SLACK` (3 s) has passed on the
session's clock, counted from when it drew the frames for the `play`. A host with no client reporting (the presenter
harness) SHALL end the motion when the frames' total time has passed, as before.

A key or a mouse press during a motion SHALL end it at once, before the input is answered, and the client SHALL drop
the frames it had left. The turn's callouts SHALL then be held for `CALLOUT_HOLD` seconds and cleared, or cleared by
the next key or mouse press.

The client SHALL record its pace in `window.__fights`:

- `late`: each painted frame's paint time minus its due time on the timeline;
- `stalls`: each display-frame gap over `STALL_MS`;
- `cuts`: each motion ended before its natural end, with its reason and the ms left.

#### Scenario: A step east

- **WHEN** a motion of a fighter walking from (2, 3) to (4, 3) is started
- **THEN** the client gets one `play` whose frames each change only the cells the walker leaves and enters, with
  `MOVE_STEP` (50 ms) each, and `MotionDone` reaches the presenter once the clock passes the total

#### Scenario: A key cuts it short

- **WHEN** a key is pressed while a motion's frames are playing
- **THEN** the presenter gets `MotionDone` before the key, and the next patch holds the after-cells

#### Scenario: The last frame stays until the next patch

- **WHEN** a motion's frames have all been painted
- **THEN** the client shows the last frame until the patch the motion's end brings, and with that patch its map is
  the server's, cell for cell

#### Scenario: A played turn on the fight screen

- **WHEN** a turn that moves its actor is played on the fight screen in a web session
- **THEN** the client gets one `play` of the fight's map with the turn's frames and the map's motion number, and the
  patch after it changes no field of the map (a changed field would draw the map again)

#### Scenario: The fighters' flash in the frames

- **WHEN** a jab that hits is played on the fight screen in a web session
- **THEN** each frame of the `play` that flashes the target's cell carries a `set` of the fighters' cards, and the patch
  with the `play` sets no cards

#### Scenario: A worker's post mid-motion

- **WHEN** a worker posts to the fight screen (the AI turn stream's pick) while a played turn's frames are playing
- **THEN** the patch it brings holds no cells of the map and no fighters' cards, and the patch the motion's end brings
  holds every cell that differs from the last frame

#### Scenario: The client ends the motion

- **WHEN** a web session plays a 780 ms motion and the session's clock passes 780 ms with no `played` from the client
- **THEN** the motion is still playing; once the client sends `played` with that motion's number the presenter gets
  `MotionDone` and the next patch holds the real cells

#### Scenario: A stale report

- **WHEN** the client sends `played` with the number of a motion a key already ended
- **THEN** nothing happens: no second `MotionDone`, and a motion playing now goes on

#### Scenario: The fallback for a silent tab

- **WHEN** a web session plays a 780 ms motion and the client never reports it
- **THEN** the motion ends once the clock passes 780 ms plus `MOTION_SLACK` (3 s) after the frames were drawn

#### Scenario: Even steps on a 60 Hz display

- **WHEN** the client plays eight frames of 50 ms on display frames 16.67 ms apart, each display frame's time off by
  up to 0.3 ms either way (alternating early and late)
- **THEN** every frame after the first is painted exactly three display frames after the one before, and `played`
  goes out three display frames after the last

#### Scenario: No drift on a 144 Hz display

- **WHEN** the client plays ten frames of 50 ms on display frames 6.94 ms apart
- **THEN** each frame *k* is painted within half a display interval (3.5 ms) of 50·*k* ms after the first, and the
  last no later than 453.5 ms after the first

#### Scenario: A hitch pauses the motion

- **WHEN** the client plays four frames of 50 ms on a 60 Hz display, and one display frame comes 200 ms after the one
  before, while the second frame shows
- **THEN** that display frame paints the third frame only (the motion time moves 50 ms, not 200). The fourth is
  painted three display frames later, and no display frame paints two frames.

#### Scenario: Short frames on a slow display

- **WHEN** the client plays ten frames of 30 ms on a display that manages a frame every 50 ms
- **THEN** each display frame paints one frame, in order, and the effect clock at each paint equals the sum of the
  durations of the frames before it

#### Scenario: A shot moves on every display frame

- **WHEN** a shot's flight effect of 150 ms plays across frames of 50 ms on a 60 Hz display
- **THEN** its position changes on every display frame of its flight (no display frame where it stands still), and it
  lands with the frame that shows the hit

#### Scenario: A late display frame delays the rest

- **WHEN** the client plays three frames of 50 ms and its second display frame comes 120 ms after the first
- **THEN** that display frame paints only the second frame, the third is painted three display frames of 16.67 ms
  later, and the `played` report comes three display frames after the third

#### Scenario: A shot keeps to the frames

- **WHEN** a shot's flight effect starts at a frame that the client paints on a display frame 120 ms after the one
  before
- **THEN** the shot lands 70 ms later on the wall clock than its `at` plus `ms` (the gap less `STALL_MS`: the time
  the motion paused), with the frame that shows the hit

#### Scenario: One clock in a display frame

- **WHEN** an effect layer reads the effect clock in a display frame before the player's own callback runs in it, and
  another layer reads it after
- **THEN** both read the same value, and it is the one the player paints that display frame's frame at

#### Scenario: Cells mid-motion wait for the end

- **WHEN** a `cells` op for the playing map arrives while its second of four frames shows
- **THEN** the third and fourth frames are painted on their own display frames, the op's cells are painted after the
  fourth, no cut is recorded and `played` goes out as for an uncut motion

#### Scenario: A resize mid-motion

- **WHEN** the map's box is resized while a motion's second of four frames shows
- **THEN** the map is drawn again at the new size showing the second frame, the motion plays on to `played`, and no
  cut is recorded

#### Scenario: A key's cut on record

- **WHEN** a key is pressed with 300 ms of a motion's frames left
- **THEN** the frames left are painted at once, its effects are dropped, and `window.__fights.cuts` gets
  `{"reason": "key", "left": 300}`

#### Scenario: A view ends a motion and reports it

- **WHEN** a `view` arrives while a motion's second of four frames shows
- **THEN** the frames left are painted at once and the client sends `played` with that motion's number

#### Scenario: Callouts held, then gone

- **WHEN** a turn ends with a "hit" callout held and the clock passes `CALLOUT_HOLD`
- **THEN** a patch clears the callout's cells back to the map

### Requirement: Zoom

Ctrl+plus and ctrl+minus SHALL step a map's zoom (plus: in) in the client by the camera's distance from the map, which goes
as one over the zoom: a step in SHALL leave `CLOSER` (0.8) of the distance there is and a step out SHALL undo one. The
farthest SHALL be the zoom to fit, the last step out being that fit itself (a map smaller than its pane that opened at 100%
SHALL step back to 100%, no farther), and the closest SHALL show `CLOSEST` (2) cells across the pane's shorter side; a step that would stop less than half a step
from either SHALL go to it. They SHALL work whatever key the layout puts
plus and minus on (`=` and `_` on theirs, the numpad's), stopping the browser's page zoom, on every map that has no fixed
zoom; the screen's one map SHALL take them without the focus. The client SHALL draw every character of the map that
many times bigger and fit the window to the pane at that zoom (fewer, bigger cells in the same room). The wheel SHALL
never zoom a map. The pane's border SHALL name a zoom other than 100%. A zoom step SHALL leave the map's room as tall as it
was, and on the flat map SHALL glide (160 ms): the map drawn at the new zoom grows or shrinks from where its cells were,
over the look it had.

A middle-button drag over a map SHALL move its window with the mouse, to the pixel, for as long as the button is held
(the map follows the mouse), stopping where the window can go no further, following off, and SHALL send nothing: no press,
release, click or hover. The release SHALL settle the window on the nearest cell.

Zoom to fit (ctrl+0 on the fight screen, the owner's `map.fit` key elsewhere) SHALL take the biggest zoom, in steps of 0.05
from 0.25 to the closest, at which the window holds the whole level shown, centred, kept as the pane is resized, the
border saying "zoom fit" and the percentage. A zoom key from a fit SHALL step from the fit's own distance and end the
fit; the key again SHALL go back to the zoom and the window before it.

#### Scenario: Zoom to fit

- **WHEN** the user presses ctrl+0 on a fight on the warehouse, bigger than the pane
- **THEN** the window holds the whole map at the biggest such zoom, the border says "zoom fit", a bigger pane fits it
  again at a bigger zoom, and ctrl+0 again is 100%

#### Scenario: Zoomed in

- **WHEN** the user presses ctrl+plus on the fight
- **THEN** the zoom is 125%, the window holds fewer cells, the map's box is as tall as before, the border says "zoom
  125%" and no message is sent

#### Scenario: Even steps

- **WHEN** the user presses ctrl+plus five times from 100%, then ctrl+minus as many times
- **THEN** every step in left four fifths of the distance before it, and the zoom is 100% again

#### Scenario: The farthest is the fit

- **WHEN** the user presses ctrl+minus until it stops, on a map bigger than its pane
- **THEN** the whole map shows, zoomed to fit, and ctrl+0 goes back to the zoom before the last step

#### Scenario: The closest

- **WHEN** the user presses ctrl+plus until it stops, in a pane of any size
- **THEN** the window is 2 cells across the pane's shorter side

#### Scenario: Zoom keys

- **WHEN** ctrl is held with `=`, `+` (on its own key, as on an Italian keyboard, or the numpad's), `-` or the
  numpad's minus
- **THEN** the map's zoom steps and the page's doesn't

#### Scenario: The same room at every zoom

- **WHEN** the fight's map is zoomed through every step, flat or in 3D
- **THEN** its height on the page doesn't change

#### Scenario: A smooth zoom

- **WHEN** ctrl+plus zooms the flat map from 100% to 125%
- **THEN** every cell starts where it was drawn and glides to its new place

#### Scenario: A fixed zoom isn't stepped

- **WHEN** ctrl+plus is pressed over a map with a fixed zoom
- **THEN** its zoom doesn't change

#### Scenario: Drag to pan

- **WHEN** the middle button drags the map 45 pixels right and 32 up, with cells 20 pixels wide and 16 high, and is
  released
- **THEN** the map follows the mouse to the pixel, the window then starts two columns further left and two rows further
  down, and no message was sent

#### Scenario: The map's edge

- **WHEN** a drag goes past where the window can move
- **THEN** the map stops there and nothing springs back at the release; moving back past the edge moves it again

### Requirement: The client draws ground layers

The client SHALL send `layers: 1` in its `hello`, and the server SHALL keep it on the session. For such a session:

- **The node's fields:** a detail-view `Map` node SHALL carry, in its own cell grid (the window's first cell at 0,0,
  the offset aside):
  - `ground`: the marks in the window and one cell round it, each `[col, row, kind, seed, dx, dy, ocol, orow,
    round, blood, gore]`, in the state's order (newest last). `round` SHALL be the mark's round (`map-effects`);
    `blood` SHALL be the mark's own colour (`map-effects`: the bleeder's sheet's) or "" for none, and the client
    SHALL draw a mark that has one with it in the place of `mark_style.blood`. An entry SHALL depend only on its mark,
    the window and the level, so a mark's entry never changes while they stay;
  - `round`: the state's round, as a mark's is stamped (`map-effects`);
  - `fresh_from`: the index in `ground` of the first entry the state change shown made (the fight's last change, its
    `say` and `turn` entries aside; the replay viewer's last step), or the length of `ground` when it made none;
  - `raised`: the window's blocking cells;
  - `living`: the cells of the living fighters on the shown level;
  - `fog`: `{density, color}` or null;
  - `liquid`: `{"water": [[col, row], …], "lava": […]}`, the cells in the window and one cell round it whose tile
    (as the tileset picks it) has a `liquid`, whatever is on them;
  - `mark_style`: `{opacity, blood, scorch}`.
- **The floor flag:** each cell whose text is its tile's own glyph on a floor cell with no content SHALL carry flag
  16 (FLOOR).
- **The liquid flags:** each cell whose text is its tile's own glyph, whose tile has `liquid`, and which has no
  content (no fighter, body, object, path mark or marker), no stair and isn't seen from a level above SHALL carry
  flag 512 (WATER) for `"liquid": "water"` or 1024 (LAVA) for `"liquid": "lava"`.
- **No fog clock:** the map's fog clock SHALL NOT run.
- **Held back during a motion:** a change of `ground` while a motion plays SHALL be held back and sent in the patch
  the motion's end brings, but for the marks a hit's flash lays: an action of one hit SHALL lay the marks of its
  strike (and any before it) in the frame of its hit flash, while what lands with a push, a landing, a fall, a drag or
  the move after it waits for the motion's end.

A session without `layers` SHALL get none of these fields and no liquid flag, and its cells SHALL hold the marks and
the fog as `map-effects` draws them.

#### Scenario: The fields

- **WHEN** a session with `layers: 1` shows a fight whose state has a `drip` at 4,3 with `dir` [1, 0], and the window
  starts at map cell 2,1
- **THEN** the map node's `ground` holds `[2, 2, "drip", seed, 1, 0, -1, -1, 0, "", {}]`, and its cells at column 2,
  row 2 hold no mark's tint

#### Scenario: Their own colour on the wire

- **WHEN** that drip carries `"blood": "#0d5a0d"`
- **THEN** the map node's `ground` holds `[2, 2, "drip", seed, 1, 0, -1, -1, 0, "#0d5a0d", {}]`, and the client draws a
  pool with it greener than red where one without is redder than green

#### Scenario: Fresh marks

- **WHEN** a fight with a `pool` on the ground plays a turn whose blow makes two new marks in the window
- **THEN** the map node's `ground` holds the pool first and the new marks last, and `fresh_from` is the index of the
  first new one

#### Scenario: A pan is no change

- **WHEN** the window of a fight whose state has marks pans with no turn played
- **THEN** the map node's `fresh_from` is the length of its `ground`

#### Scenario: An old client

- **WHEN** a session whose hello has no `layers` shows the same fight
- **THEN** the map node has no `ground` field and its cells hold the drip's tint

#### Scenario: The walk plays first

- **WHEN** a bleeding fighter's move is played in a `layers` session
- **THEN** the patch with the `play` holds no `ground` change or `ground` op, and the patch the motion's end brings
  appends the new drips

#### Scenario: The blood lands with the hit

- **WHEN** a single heavy hit sprays blood and pushes its target away in a `layers` session
- **THEN** the hit's flash frame lays the spray, and a mark made where the target lands waits for the motion's end

#### Scenario: Water on the wire

- **WHEN** a session with `layers: 1` shows a map in the dark tileset whose cells 3,2 and 4,2 are a pond (`"tile":
  "water"`), a chair stands on 4,2, and the window starts at map cell 0,0
- **THEN** the cell at column 3, row 2 carries flag 512 and the one at column 4, row 2 doesn't, and the map node's
  `liquid` is `{"water": [[3, 2], [4, 2]], "lava": []}`

#### Scenario: Lava on the wire

- **WHEN** that session shows a map whose cell 6,5 is a lava fissure (`"tile": "lava"`)
- **THEN** the cell at column 6, row 5 carries flag 1024 and the node's `liquid.lava` holds `[6, 5]`

#### Scenario: Burning oil isn't liquid

- **WHEN** a cell's tile is `fire`
- **THEN** it carries neither flag and isn't in `liquid`

#### Scenario: No liquids for an old client

- **WHEN** a session whose hello has no `layers` shows the pond
- **THEN** the map node has no `liquid` field and no cell carries flag 512 or 1024

#### Scenario: The round on the wire

- **WHEN** a session with `layers: 1` shows a fight in round 4 whose `pool` was made in round 2
- **THEN** the node's `round` is 4 and the pool's entry carries 2 as its 9th element

### Requirement: Marks drawn as shapes in the browser

The client SHALL draw a `ground` list as seeded shapes between each cell's background and its glyph, with FLOOR glyphs
and a liquid cell's loop under the shapes and every other glyph over them, each shape drawn as a mosaic of characters, 8 across a cell and 4
lines down it, as a figure is: the shapes laid out at 8 x 16 samples a character, then each character, from its four
quadrants' mean coverage, a full or shade block (`█ ▓ ▒ ░`, alpha 1, 0.75, 0.5, 0.25 by the mean) where every
quadrant is over half covered, a quadrant block on a clean edge (each quadrant over 0.62 or under 0.07), braille dots
(2 x 4, a dot where its box is over 0.2 covered) anywhere else, and nothing where no quadrant reaches 0.07; each
character in the mean colour of the shapes under it. The glow, the sparks and the sheen over the marks SHALL be a
mosaic the same way, added over the map. The mosaic SHALL be the same characters at every zoom, scaled. A cell a
living fighter stands on (their label's, every cell of their footprint) SHALL carry the SOLID flag (128), and the
client SHALL draw the fighter over the floor as it shows, never over a cleared cell: the layers are the floor, its
marks (surfaces and gore), the marks' light, the fighter, then the flames and the fog. A body's cell has no SOLID
flag. A callout's cells SHALL carry the TOP flag (256) and none of the figure's flags, and
the client SHALL paint their background and glyph last, over the marks, the figures, the light and the paths. A canvas not sized yet SHALL draw no marks (and not fail), and a
map drawn again from its node's cells SHALL show what its motion's frames left.

- **The shapes:**

  | Kind | Shape |
  |---|---|
  | `drip` | an ellipse along `dir` |
  | `spray` | a fan of droplets round `dir` |
  | `blood` | lobes |
  | `pool` | lobes, borderless like every blood shape |
  | `scorch` | a soft charred stain with streaks, flecks and ash. The `scorch` marks of one area (the same origin) are drawn as one stain over that area's own cells: darker toward the origin, its streaks pointing away from it, feathered at most a quarter of a cell past them. A `scorch` without an origin is a small burst |
  | `singe` | a small soft stain |

- **Deterministic:** the same mark SHALL be drawn the same way on every draw, reload and viewer.
- **Stacking:** marks SHALL stack in list order, newest on top, and a run of marks of one kind SHALL be drawn as one
  layer, so overlapping shapes of that run merge.
- **Opacity:** each layer's braille dots SHALL be drawn at `mark_style.opacity` times their shade, its blocks at their
  shade; blood's coverage is taken at × 0.92.
- **Raised and liquid cells:** each layer SHALL be cut away on the `raised` cells and on the node's `liquid` cells,
  and the glow, the sparks and the sheen over the marks SHALL be cut away on the `liquid` cells, so no mark settles on
  water or lava.
- **Zoom:** the shapes SHALL scale with the map's zoom.

#### Scenario: The same shapes twice

- **WHEN** the same `ground` is drawn twice at the same cell size
- **THEN** the two composed images are identical

#### Scenario: Hidden under the bar

- **WHEN** a `pool` at column 10, row 11 spills toward a raised cell at column 10, row 10
- **THEN** the composed image is clear on column 10, row 10

#### Scenario: Newest on top

- **WHEN** a `scorch` is drawn after a `pool` on the same cell
- **THEN** the cell's centre pixel is darker than with the pool alone

#### Scenario: Floor dots under, labels over

- **WHEN** a cell with flag FLOOR and a cell holding a fighter's label each hold a `blood` mark
- **THEN** the floor glyph is painted before the shape and the label after it

#### Scenario: A fighter over the floor's marks

- **WHEN** a cell with flags LABEL and SOLID holds a `blood` mark and the marks' light covers it
- **THEN** the cell's background is painted, then the marks' slice, then the light, then the label over them (the
  background isn't painted again); a body's cell there gets the marks, its glyph, then the light, as before

#### Scenario: A callout over a figure

- **WHEN** a "hit" callout covers two cells of a living dragon's footprint
- **THEN** those cells carry TOP and no FIGURE or SOLID, and the client paints their background and the callout's
  text after the figure, the light and the paths; the footprint's other cells stay the figure's

#### Scenario: Living fighters' cells are solid

- **WHEN** a `layers` session shows a fight
- **THEN** the map cells carrying SOLID are exactly the living fighters' cells in the window

#### Scenario: Marks at the first draw

- **WHEN** a map whose node has `ground` is first drawn, before its box is measured
- **THEN** no error is raised and the map is drawn once its box has a size

#### Scenario: Drawn again after a motion

- **WHEN** a map that played a walk is drawn again from its node's cells (its box resized)
- **THEN** it shows what the walk's last frame and the patches after it left, not the cells from before the walk

#### Scenario: A cone's scorch is a wedge

- **WHEN** the `scorch` marks of a Dragon's cone aimed east (origin at the Dragon) are drawn
- **THEN** the cells west of the origin and outside the cone have no soot, and a cone cell next to the origin is
  darker than one at the cone's far end

#### Scenario: A pool in characters

- **WHEN** a `pool` is drawn at column 3, row 3
- **THEN** within every character box of 3,3 (an eighth of the cell across, a quarter down), each quadrant's pixels
  are one colour, or the character is braille dots, and at least one character is a full block

#### Scenario: A faint edge in braille

- **WHEN** the `scorch` marks of a Dragon's cone aimed east are drawn
- **THEN** the characters along the stain's feathered edge are braille dots and the ones near the origin are blocks

#### Scenario: The same characters at every zoom

- **WHEN** the same `ground` is drawn at zoom 1 and at zoom 2
- **THEN** the same characters are on, at the same places in their cells

#### Scenario: Not on the river

- **WHEN** a `pool` at column 5, row 3 spills over column 6, row 3, which is in the node's `liquid.water`
- **THEN** once the pool has arrived the composed under-image is clear on column 6, row 3 and not on column 5, row 3

#### Scenario: No sparks on the lava

- **WHEN** a `scorch` with an origin lands at column 4, row 7, next to a `liquid.lava` cell at column 5, row 7
- **THEN** while it glows the composed over-image is clear on column 5, row 7

#### Scenario: Shown later, still clean

- **WHEN** a tab is reloaded on a fight whose state has a `pool` on a water cell
- **THEN** the pool's cell is drawn with no mark and no treatment

### Requirement: New marks arrive animated

The client SHALL animate a mark only when its entry is at or past the node's `fresh_from` and the node has never
drawn it (a node remembers every mark
it has drawn, for its life in the tab):
- blood spreads, and dries from `rgb(150,14,22)` to `rgb(78,8,12)` over 7 seconds (then ages by rounds,
  `mark-ageing`);
- a pool grows over 2.4 seconds;
- a scorch with an origin flashes a glow, with sparks for up to 2.8 seconds, which also lights the fog over it.

A mark is identified by its kind and its seed (which hashes its map cell), so panning the window, a mark scrolled
out and back in, or a level shown again replays nothing, and a mark made off-screen in an earlier turn shows fully
arrived when first scrolled to. The marks present at a node's first draw SHALL show fully arrived. The animations SHALL run whatever `prefers-reduced-motion`
says.

#### Scenario: A death in the browser

- **WHEN** a patch adds a `pool` to a map's `ground`
- **THEN** the pool is drawn growing from its first paint until 2.4 seconds later

#### Scenario: A reload

- **WHEN** a tab is reloaded on a fight whose state already has a `pool`
- **THEN** the pool is drawn full and dried from the first paint

#### Scenario: Panning

- **WHEN** the window pans one cell and every mark's column shifts by one
- **THEN** no mark is animated

#### Scenario: Out and back

- **WHEN** a fresh pool arrives, leaves the window and comes back into it
- **THEN** it isn't animated again, and the map runs no repaint loop for it

#### Scenario: Made earlier, off-screen

- **WHEN** a `ground` adds a mark the node never drew before its `fresh_from`
- **THEN** it is drawn fully arrived, and a scorch's glow doesn't light the fog

#### Scenario: Reduced motion

- **WHEN** the browser reports `prefers-reduced-motion: reduce` and a patch adds a `scorch`
- **THEN** its glow and sparks play

#### Scenario: Two on one cell

- **WHEN** a patch adds a second `blood` on a cell that already holds one
- **THEN** the new one arrives animated over the old one, and the old one stays drawn under it

### Requirement: Fog drawn as a drifting layer in the browser

When a map node's `fog` isn't null, the client SHALL draw it on a canvas laid over the map's, which takes no mouse
events:
- two tiling noise textures in the fog's colour, drifting at different speeds;
- under them, a base haze of 0.16 × density;
- thinned softly round each `living` cell.

The fog SHALL move on the client's own clock (no server messages), SHALL pause while the tab is hidden, and SHALL run
whatever `prefers-reduced-motion` says. A null `fog` SHALL clear the canvas.

#### Scenario: It drifts

- **WHEN** a foggy map has been showing for one second
- **THEN** the fog canvas differs from its first frame, and no message went to or from the server for it

#### Scenario: Clicks go through

- **WHEN** the mouse is pressed on a fogged cell
- **THEN** the map gets the press for that cell

#### Scenario: Fog cleared

- **WHEN** a patch sets the node's `fog` to null
- **THEN** the fog canvas is empty

### Requirement: Fiery areas burn across the map in the browser

The server SHALL send a fire effect with a turn's motion for each fiery area in it, to a session whose client draws
ground layers: for each `AreaStruck` whose action is fiery (as `marks` decides it), the `play` holds
`{at, kind: "fire", origin, cells, aim}`:

- `origin` and `cells` SHALL be in the map node's cell grid;
- `aim` SHALL be null for a burst;
- `at` SHALL be the time in the motion when the action happens, after the actor's move before it.

The motion SHALL hold for `FIRE_MS` (900 ms) after that point, so the motion's end comes after the flames. The
marks the area leaves (its scorch, the blood it draws) SHALL land with its flames, in the frame that starts them, not
with the motion's end; an area of several shells lays each shell's with that shell (multi-hit-actions).

The client SHALL draw the flames on a canvas over the map that takes no mouse events, as a mosaic of characters as
the ground marks are, every display frame while they burn, over a faint soft glow (the flames at 35% alpha, blurred
by 0.15 of a cell), both added to the map:
- **Spreading:** each of the effect's cells SHALL start burning after a delay proportional to its distance from the
  origin, so the fire spreads out from the origin;
- **Direction:** tongues SHALL point along the direction from the origin to `aim` for a cone or a line, and outward
  from the origin for a burst;
- **Only the area:** no flame SHALL be drawn on a cell outside the effect's cells;
- **Clearing:** the canvas SHALL be clear once the effect has died down.

A session without ground layers SHALL get no `effects`.

#### Scenario: The dragon breathes

- **WHEN** a Dragon on the map breathes `dragonfire` east in a layers session
- **THEN** the turn's `play` holds one `fire` effect whose cells are the cone's cells, whose origin is the Dragon's
  cell nearest the aim and whose aim is the aimed cell, and the motion lasts at least 900 ms after its `at`

#### Scenario: The fire spreads from the mouth

- **WHEN** the client plays a `fire` effect of a cone of size 5
- **THEN** a cell next to the origin is burning before a cell five cells away is

#### Scenario: Not behind the wall

- **WHEN** a cone's cells stop at a wall (the cells behind it are not in the effect)
- **THEN** no flame pixel is drawn on the cells behind the wall or on the cells behind the Dragon

#### Scenario: A firebomb's burst

- **WHEN** A lobs a firebomb that bursts at 10,5 in a layers session
- **THEN** the `play` holds a `fire` effect with origin 10,5, the burst's cells and a null aim

#### Scenario: Not fiery, no flames

- **WHEN** a sweep (an area that sets nothing burning) is played in a layers session
- **THEN** its `play` holds no effect

#### Scenario: An old client

- **WHEN** the Dragon breathes in a session whose hello has no `layers`
- **THEN** the `play` has no `effects`

#### Scenario: Flames in characters

- **WHEN** the client plays a `fire` effect and a cell next to the origin is burning
- **THEN** that cell's flame pixels over the soft glow lie in character boxes (blocks or braille dots), and the
  glow is no brighter than 35% of the flames' brightest

### Requirement: Flights flown along their line in the browser

For a session whose client draws ground layers, a throw's or a shot's flight SHALL be one frame of the motion (as long
as its cell by cell flight, `FLY_STEP` a cell) whose `play` holds a `shot` effect
`{at, kind: "shot", from, to, ms, glyph, colour}`: `from` the thrower's cell it leaves from and `to` the cell it
ends on (the target's, an area's origin, or where what blocks sight stopped it), in the node's cells; no frame SHALL
draw the flying glyph on a cell. The client SHALL draw the glyph moving along the straight line between the two
cells' centres (the line the move preview draws) from `at` for `ms`, with a short fading streak behind it, on a
canvas over the map that takes no mouse events, clear once it has landed; a key cutting the motion short drops it. A
session without ground layers, and the terminal, SHALL keep the flight drawn cell by cell.

#### Scenario: A shot along its line

- **WHEN** A throws a bottle from 2,2 at B on 7,4 in a layers session
- **THEN** the `play` holds one `shot` effect from 2,2 to 7,4 lasting five `FLY_STEP`s, and no frame draws the bottle
  on a cell

#### Scenario: Along the line, not from cell to cell

- **WHEN** the client draws a `shot` from 1,1 to 9,4 at any moment of its flight
- **THEN** the glyph is on the straight line between the two cells' centres, and nothing is drawn once it landed

### Requirement: Burning tiles flicker with flames in the browser

A tile MAY say `"flames": "fire"`, display only. A map node drawn with ground layers SHALL send `flames`, the cells of
the window and one cell round it whose tile says so. The client SHALL draw flames rising over those cells on the
effects canvas, clipped to them, looping for as long as the node shows them, at most 15 times a second when no fiery
area burns. No motion SHALL wait for them, and a motion cut short SHALL leave them burning.

#### Scenario: The burning cells are sent

- **WHEN** a map has cells whose tile has `flames`
- **THEN** the node's `flames` lists them in its own cells, and those one cell outside the window

#### Scenario: A tile without flames

- **WHEN** no tile of the tileset has `flames`
- **THEN** the node's `flames` is empty

#### Scenario: Flames over the burning cells

- **WHEN** the node's `flames` lists a cell
- **THEN** that cell is drawn with flames at any later time, and no cell outside the list is

#### Scenario: A motion cut short

- **WHEN** a key cuts a motion short
- **THEN** the standing flames are still drawn

### Requirement: Lying fighters drawn on their side in the browser

A `layers` session's detail-view `Map` node SHALL carry `lying`: one `[col, row, key, side]` per fighter lying down
whose label cell is in the window or one cell round it, in the node's own cells. A fighter SHALL count as lying when
they are prone (`R.has_cond(c, "prone")`, which holds for `down` and `unconscious`), asleep, or dead with a
`died_at` cell that `draw.bodies()` draws; their label cell is their position's (a big fighter's top-left), a body's
its `died_at`. `key` SHALL be the fighter's id; `side` SHALL be 1 (to the right) or -1 (to the left). The node's
`living` entries SHALL be `[col, row, key]`.

When a state change makes a fighter lie who didn't, their `side` SHALL be the sign of their column minus the turn
actor's column, and 1 when that is 0, when the turn has no actor, or when the actor is the fighter themselves; the
presenter SHALL keep it for as long as they lie, and a fighter already lying when the screen opens SHALL lie on 1.
A change of `lying` while a motion plays SHALL be held back and sent with the patch the motion's end brings.

The client SHALL draw a lying fighter's label turned `side × 90°` about its cell's centre (clockwise for 1), scaled so
the turned label fits inside the cell, and nothing else in the cell differently. Only a cell whose flags hold 32
(LABEL: the server sets it on a cell showing a fighter's label or a body, never on a callout's or another glyph)
SHALL turn. A key that appears in `lying` after the node's first draw, whose fighter the
node had drawn standing, SHALL tip over from upright in 0.3 s; a key that leaves `lying` for `living` SHALL turn
back upright in 0.3 s. A key lying at the node's first draw, or coming back into the window lying, SHALL be drawn
lying with no animation. The map SHALL repaint every display frame while a label turns. A session without `layers`
SHALL get no `lying`, and the terminal SHALL draw lying fighters as before.

#### Scenario: Knocked down to the left

- **WHEN** a `layers` session shows A at 5,4 trip B at 4,4 and B is prone after it
- **THEN** the map node's `lying` holds `[col, row, "B", -1]` for B's label cell, and A is in `living` with key "A"

#### Scenario: Dropping prone

- **WHEN** B, standing, drops prone on their own turn
- **THEN** B's entry in `lying` has side 1

#### Scenario: Still on their side after a crawl

- **WHEN** B, knocked to the left, crawls one cell on their next turn
- **THEN** B's entry in `lying` keeps side -1, at the new cell

#### Scenario: Asleep and dead

- **WHEN** the state has a sleeper C and a dead D with `died_at` 7,7
- **THEN** `lying` holds C's cell with key "C" and 7,7 (in the node's cells) with key "D"

#### Scenario: Held back during a motion

- **WHEN** a trip's motion plays
- **THEN** the patches during the motion hold no `lying` change, and the one its end brings holds B's entry

#### Scenario: An old client

- **WHEN** a session whose hello has no `layers` shows a prone fighter
- **THEN** the map node has no `lying`

#### Scenario: Tipping over

- **WHEN** the client has drawn B standing and a patch puts B in `lying` with side -1
- **THEN** B's label is drawn upright at the arrival, turned part way 0.15 s later, and at -90° from 0.3 s on (the
  overshoot settled)

#### Scenario: Getting up

- **WHEN** B lies at -90° and a patch moves B from `lying` to `living`
- **THEN** B's label turns back to upright over 0.3 s

#### Scenario: Already down

- **WHEN** the client's first draw of a node has B in `lying`, or B comes back into the window lying after a pan
- **THEN** B's label is at -90° at once, and no animation plays

#### Scenario: A label on its side in a real browser

- **WHEN** a Chromium page shows a fight where a fighter is tripped
- **THEN** after the motion that fighter's label cell, read back from the canvas, differs from its upright drawing
  and matches the label turned 90°

### Requirement: Move previews drawn as lines in the browser

A `layers` session's detail-view `Map` node SHALL carry `paths`: a list of `{kind, cells}`, one per preview the board
shows: `move` (the cells from the mover's cell through each step of the path to the destination), `then` (from the
action cell through the move after the action) and `line` (the cell the action is used from and the throw's or shot's
line's last cell, between the cells the rules judge the shot on, R.sight_pair(), so a big fighter's line runs from and to
cells that see each other; one `line` per fighter a spread action's hits are set on), in the node's own cells, a path sent whole even where it leaves the window; empty when the board
previews nothing. `mark_style` SHALL carry `paths: {move: "#d0dce8", then: "#9fd8a8", line: "#e0b050"}`. The node's
cells SHALL then hold none of those paths' `∙ ` marks; a push's arrow SHALL stay in the cells.

The client SHALL draw the paths on the map's over-canvas, above every glyph but the active fighter's label (a
LABEL cell that is a path's first cell, which is drawn over them), `line` first and `move` last: each a dark
outline stroke and then a stroke in its colour, through the cells' centres in order; for `move` and `then` a dot on
each cell but the first and a ring on the last. Chevrons pointing the way the path goes SHALL be drawn along it,
stroked like it: on a `move` or `then` path at the middle of every third step from the second (one on the middle
step of a path of one or two steps), on a `line` one per three cells of its length, evenly spread. A session without
`layers` SHALL get no `paths`, and its cells, like
the terminal's, SHALL hold the `∙ ` marks as before.

While a turn plays, its paths SHALL go with its frames (a `set` of `paths` in the frame where they change; the patch
sent with the `play` SHALL not change them): `move` and `then` on every frame until the motion ends, `line` only on
the action's frames; the patch the motion's end brings SHALL hold the paths after the turn. `move` and `then` SHALL
be the walks the turn made (its moves before and after the action, or its flight, each from the cell it left),
whatever was previewed; `line` the aim it was chosen with.

#### Scenario: The moves stay until the turn ends

- **WHEN** from 3,3 a move to 4,3, a guard and a move after it to 6,3 are played
- **THEN** the patch sent with the `play` doesn't change `paths`, `move` and `then` show on every frame, and the
  patch at the motion's end clears them

#### Scenario: A walk with no destination shows its path

- **WHEN** a "close the distance" on a target six cells away is played with no destination set (as the AI plays it)
- **THEN** no `move` was previewed, and every frame of the motion shows a `move` from the actor's cell to where the
  walk ended

#### Scenario: The aim only during the action

- **WHEN** a step to 3,2 and then a throw at a target at 7,2 are played
- **THEN** the first frame shows `move` without `line`, and `line` shows on the action's frames, with `move` on
  every frame

#### Scenario: A move previewed

- **WHEN** a `layers` session's actor stands at 2,2 and the destination is 5,3, the path 3,2, 4,3, 5,3
- **THEN** the map node's `paths` holds `{kind: "move", cells: [[2,2],[3,2],[4,3],[5,3]]}` in the node's cells, and
  none of those cells' text is `∙ `

#### Scenario: The move after the action

- **WHEN** the selected action has a move after it from the action cell 4,3 to 6,3
- **THEN** `paths` holds a `then` path starting at 4,3 and ending at 6,3

#### Scenario: A throw's line

- **WHEN** the actor at 2,2 aims a throw at a target at 7,2 with a clear line
- **THEN** `paths` holds `{kind: "line", cells: [[2,2],[7,2]]}` and no step of it is a `∙ ` mark in the cells

#### Scenario: A push keeps its arrow

- **WHEN** the selected action pushes the target
- **THEN** the arrow's glyph is still in the cells it drives over

#### Scenario: An old client

- **WHEN** a session whose hello has no `layers` previews a move
- **THEN** the map node has no `paths` and the path's cells hold `∙ `

#### Scenario: Drawn over a fighter

- **WHEN** the client draws a `move` path whose second cell holds a fighter's label
- **THEN** the over-canvas has the path's colour over that cell's centre, a dot on each step, and a ring around the
  last cell's centre, and nothing outside the path's cells and their edges

#### Scenario: Paths drawn in order

- **WHEN** a `line` and a `move` path cross on a cell
- **THEN** that cell's centre on the over-canvas has the move's colour

#### Scenario: Under the mover, over the rest

- **WHEN** a `move` path starts on the active fighter's LABEL cell and crosses another fighter's LABEL cell
- **THEN** the active fighter's label is drawn over the path, and the other fighter's under it

#### Scenario: A turned label fits its cell

- **WHEN** a lying label is drawn on a cell twice as wide as tall
- **THEN** its ink stays inside the cell, its length and height halved; and a callout's glyph on a lying fighter's cell
  (no LABEL flag) stays upright

#### Scenario: Arrows along a long move

- **WHEN** a `move` path has seven steps in a row
- **THEN** chevrons are drawn at the middles of its second and fifth steps, pointing along it; a line nine cells long
  gets three

### Requirement: Fighters with an icon drawn as it in the browser

A `layers` session's detail-view `Map` node SHALL carry `figures`: one `[col, row, size, key, icon, colour]` per
fighter with an `icon` whose footprint touches the window or the cell round it (`col, row` the footprint's top-left
in the node's cells, `size` its cells per side, `key` the fighter id, `colour` the colour their label would have),
`icons`: `{name: [[class, tag, attrs, dots], ...]}` for the names in `figures`, and `baselines`: `{name: baseline}`
(`icons.baseline()`). Every cell of such a fighter's footprint SHALL hold blank text, no LABEL flag and the FIGURE
flag (64), with the look their label's cell would have: the label's style
(the side colour faded by HP, dim when not standing, `reverse` for the actor, `underline` for a fighter the AI plays,
the dead body's grey) and that cell's background (the bleeding, burning, poisoned or held marker, a hit or crit
flash, the selection) applied to the whole footprint; reversed (the actor), every footprint cell SHALL take the
label cell's background without the selection (the cursor or a destination behind them), so the figure has one
ink.

The client SHALL draw each figure as a mosaic of terminal characters, 8 across a cell and 4 lines down it, the
icon's view box mapped onto the whole footprint unscaled and moved vertically so the icon's baseline lands on the
footprint's bottom-row baseline (`(size − 1) × lh + ascent` from its top); what lies below the icon's baseline hangs
into the bottom row's descender band, and nothing is drawn outside the footprint: each character a full block, a shade block (`▓ ▒ ░` at
78%, 55%, 32%), a quadrant block or a braille cell of 2 × 4 dots, chosen from the shapes as the design says (a shape
marked `dots`, a thin part or a ragged edge in braille), in each cell's ink scaled by the shading, over a black rim
at 60% 0.06 of a cell wide; under the paths' lines except on a path's first cell. When the footprint's cells carry
UNDERLINE, the client SHALL underline the bottom row only, across the footprint, where a glyph's underline goes. A
figure whose key is in `lying` SHALL be the standing figure's image exactly as drawn (full size, baseline shift
included) turned about its footprint's centre at the angle a lying label of that key has, with the same tip-over and
getting up, with no refit or rescaling, in the top-left cell's ink. A session without `layers` SHALL get
no `figures`, and its cells, like the terminal's, SHALL hold the label and `▒` as before.

#### Scenario: A dragon on the wire

- **WHEN** a `layers` session shows a huge fighter with `"icon": "dragon"` whose top-left is at map cell 4,3, the
  window starting at 2,1
- **THEN** `figures` holds `[2, 2, 3, id, "dragon", colour]`, `icons` holds `dragon`'s shapes with their `dots`,
  `baselines` its baseline, and the nine cells of the footprint hold blank text, no `▒`, no LABEL flag and the FIGURE
  flag, each in the label's style

#### Scenario: An icon on a medium fighter

- **WHEN** a medium fighter has an icon
- **THEN** `figures` holds them with size 1 and their cell holds no label, in the label's style

#### Scenario: The active fighter reversed

- **WHEN** the huge fighter with an icon is the actor
- **THEN** all nine footprint cells carry the label's style with `reverse` and the label cell's background

#### Scenario: A hit flashes the whole footprint

- **WHEN** a hit flashes the huge fighter with an icon
- **THEN** all nine footprint cells have the flash's background

#### Scenario: A bleeding figure

- **WHEN** the huge fighter with an icon bleeds
- **THEN** all nine footprint cells have `BLEED_BG` as their background

#### Scenario: An old client

- **WHEN** a session without `layers` shows a fighter with an icon
- **THEN** the node has no `figures` and their cells hold their label and `▒`

#### Scenario: Drawn as a mosaic

- **WHEN** the client draws a figure of a fixture icon (`data-baseline="90"`, a `body` square from 10 to 90 with a
  `cut` circle of radius 15 in its middle) on a 3 × 3 footprint of cells with a red ink
- **THEN** a character inside the square away from the circle is a full red rectangle, the circle's centre is the
  cell's background, the square's bottom edge is at the bottom row's baseline within a mosaic line, and the bottom
  row below its baseline is the cell's background

#### Scenario: A part below the baseline

- **WHEN** a fixture shape extends below its icon's `data-baseline`
- **THEN** it is drawn into the bottom row's descender band, and not below the footprint

#### Scenario: A shape in dots

- **WHEN** the fixture's square is marked `dots`
- **THEN** a point at a braille dot's centre inside it is the ink and a point midway between two dots is no ink
  (the cell's background under the dots' rim)

#### Scenario: Underlined on the bottom row

- **WHEN** the footprint's cells carry UNDERLINE
- **THEN** the underline is drawn across the bottom row at a glyph's underline position, and not on the rows above

#### Scenario: A figure lies down

- **WHEN** a figure's key goes into `lying` with side -1
- **THEN** 0.3 s later the figure is the standing image turned -90° about its footprint's centre, the same size

### Requirement: Guides over a map
A `kit.Map` with `guides` true SHALL be drawn by the client with a one-device-pixel line on every cell edge and, for
each figure, a line at its bottom row's baseline (where the icon's `data-baseline` lands), over the cells and the
figures; with `guides` false (the default, not sent) the map SHALL draw as before.

#### Scenario: The grid and a baseline
- **WHEN** a map with a size-2 figure is drawn with `guides` true
- **THEN** the canvas has the grid lines on the cell edges and one baseline line across the figure's footprint at the
  bottom row's baseline (client test)

#### Scenario: Not sent when off
- **WHEN** a map's `guides` is false
- **THEN** the serialized node has no `guides` field

### Requirement: A fixed zoom
A `kit.Map` with `fixed_zoom` true SHALL keep its presenter's `zoom`: the zoom keys SHALL never step it.

#### Scenario: The zoom strip's maps

- **WHEN** the icon preview's strip shows its maps with `fixed_zoom` at 0.75, 1, 1.5, 2 and 3 and ctrl+plus is pressed
- **THEN** each keeps its zoom

### Requirement: Liquids drawn as a looping mosaic in the browser

The client SHALL draw a cell with flag WATER or LAVA as a looping mosaic of characters in the place of its glyph,
over the cell's own background (its light, fog, selection and overlay kept), as the ground marks are drawn: 8
characters across a cell and 4 lines down it, rastered at 4 x 8 samples a character.

- **The loop:** each liquid SHALL be a loop of 24 frames over 3 seconds, the same at every zoom, that repeats over
  the map in squares of 8 x 8 cells with no seam between them, and whose last frame leads into its first with no jump.
- **Water:** braille ripple lines drifting over the water, inked as the cell's background mixed 0.2 of the way toward
  its foreground and brighter on the crests; on each side or corner of a WATER cell that borders no water, faint
  foam dots in the foreground mixed toward white by 0.8.
- **Lava:** a crust in the cell's foreground, split by cracks through which its background shows, drifting slowly;
  some cells (one possible bubble a cell, at a chance of 0.35) have a bubble that swells and pops once a loop.
- **Only the liquid:** no character of the loop SHALL be drawn on a cell without the flag.
- **The clock:** the map SHALL step the loop on its own clock while it has a flagged cell, repainting only the
  flagged cells, with no message to or from the server; it SHALL pause while the tab is hidden, and SHALL run
  whatever `prefers-reduced-motion` says.
- **Made once:** each liquid's loop SHALL be made once for the tab, off the main thread where a Worker exists; until
  it has arrived the cell SHALL show its glyph, as without the flag.

#### Scenario: It ripples

- **WHEN** a map with WATER cells has shown for a second
- **THEN** the cells' characters differ from their first frame, and no message went to or from the server for it

#### Scenario: A seamless loop

- **WHEN** the water loop's 24th frame and its first are compared with its 1st and 2nd
- **THEN** the share of characters that change between the 24th and the 1st is no more than twice the largest share
  between two consecutive frames

#### Scenario: Tiles without a seam

- **WHEN** a lake's cells 7,3 and 8,3 (the edge between two squares of the loop) are drawn
- **THEN** the characters along that edge continue the ripples as they do between 6,3 and 7,3: the alpha across it
  differs no more than across an edge inside the square

#### Scenario: Its own colours

- **WHEN** a WATER cell's background is `#10263a` and its foreground `#5ab0e0`
- **THEN** every ripple character's ink lies between `#10263a` mixed 0.2 toward `#5ab0e0` and white, and no foam is
  drawn on a side that borders water

#### Scenario: A lit pond

- **WHEN** a light makes one WATER cell's background lighter than its neighbour's
- **THEN** the lit cell's ripples are inked from its own lighter background

#### Scenario: Foam on the bank

- **WHEN** a WATER cell has floor to its north and water on its other sides
- **THEN** foam characters are drawn along its north edge only

#### Scenario: A body in the water

- **WHEN** a body lies on a water cell
- **THEN** that cell carries no WATER flag and shows the body as today

#### Scenario: Paused while hidden

- **WHEN** the tab is hidden for two seconds
- **THEN** the loop draws no step in that time

#### Scenario: Before the loop arrives

- **WHEN** a map with WATER cells is first painted, before the water loop is made
- **THEN** each WATER cell shows its `≈≈` glyph, and its characters replace it once the loop arrives

### Requirement: Fresh marks dissolve on liquids in the browser

A mark that arrives (`New marks arrive animated`) and whose shape falls on a cell of the node's `liquid` SHALL get a
liquid treatment for each liquid kind it touches, made from the part of its shape that lies on that kind's cells,
drawn as the marks are (a mosaic in the marks' slice, at half the samples, a step every 80 ms):

| Layer | On water | On lava |
|---|---|---|
| blood (`drip`, `spray`, `blood`, `pool`) | a cloud: it grows to 1.9 times its size, drifts with the water at 0.1 cell a second, turns to braille and toward `#8a2a30` (a mark carrying its own `blood`: that colour's channels × 1.3), and fades out in 7 seconds | a sizzle: white-hot `#ffd27a` turning to a dark crust `#1a0a05` as it shrinks, gone in 1.6 seconds, with steam |
| soot (`scorch`, `singe`) | steam: `#dfe9f2`, rising 0.7 of a cell, blurred and thinning, gone in 2 seconds | nothing |

Steam over lava SHALL be `#d8d0c8` and last 1.2 seconds. A cloud and a sizzle SHALL be drawn only on that liquid's
cells; steam MAY rise over the bank. A mark that is not fresh, or that the node has drawn before, SHALL get none. The
part of a mark on dry cells SHALL be drawn as any mark. The treatments SHALL run whatever `prefers-reduced-motion`
says.

#### Scenario: Blood in the river

- **WHEN** a fresh `pool` arrives on a water cell
- **THEN** half a second later the cell holds red characters, two and a half seconds later braille dots covering
  more of the water than the pool did, and seven seconds later nothing

#### Scenario: Oil in the river

- **WHEN** a fresh `pool` carrying `"#1a4fd0"` arrives on a water cell
- **THEN** its cloud's characters and braille are blue, from the first to the last

#### Scenario: A spray from the bank

- **WHEN** a fresh `spray` on a floor cell points east into a water cell
- **THEN** its drops on the floor cell stay as a mark, and its drops on the water cell become a cloud that never
  leaves the water

#### Scenario: Fire over the water

- **WHEN** an area's fresh `scorch` marks cover floor and water cells
- **THEN** the floor cells keep the scorch, the water cells get steam above them that is gone two seconds later, and
  no soot is drawn on the water

#### Scenario: Blood on the lava

- **WHEN** a fresh `drip` arrives on a lava cell
- **THEN** its characters are near `#ffd27a` at first and dark by a second, gone after 1.6 seconds, and steam rises
  from it

#### Scenario: A bottle on the lava

- **WHEN** a fresh `scorch` without an origin lands on a lava cell
- **THEN** no treatment is drawn and no soot shows on the lava

#### Scenario: Not fresh, not dissolved

- **WHEN** a `ground` adds a `pool` on a water cell with `fresh` 0
- **THEN** no treatment is drawn

### Requirement: Mosaic effects drawn on the GPU where the browser can

The client SHALL draw the flames of a fiery area, the ground marks (young and settled, with their glow, sparks and
sheen) and the liquid treatments through a WebGL2 mosaic pass when the browser can (`Mosaic effects fall back to the
canvas` says when it can't), with what `Marks drawn as shapes in the browser`, `Fiery areas burn across the map in the
browser` and `Fresh marks dissolve on liquids in the browser` describe unchanged on screen.

- **No read back:** a step of any of these SHALL NOT read pixels back from a canvas or pick characters in JavaScript.
- **The flames' pace:** the flames SHALL be drawn on every display frame while they burn.
- **The marks' pace:** the marks and the treatments SHALL keep their half samples and their step of 80 ms while young.
- **One set of numbers:** the shader SHALL take the picker's thresholds (0.07, 0.5, 0.62, 0.2) and the dots' radius from
  the same constants as the canvas path.
- **In the map's layers:** a mark's characters SHALL be painted in the marks' slice of each cell, between its background
  and its glyph, on the cell's own rounded edges.
- **Contexts:** a map SHALL make a WebGL context only when it first has something to draw on it, at most two, and SHALL
  give them back when the map goes.

#### Scenario: Flames with no read back

- **WHEN** a `fire` effect burns on the GPU path for ten display frames
- **THEN** ten frames are drawn, one each, and `getImageData` isn't called

#### Scenario: A young mark with no read back

- **WHEN** a fresh `pool` is composed on the GPU path
- **THEN** its raster is uploaded as a texture, its characters are copied into the under-image, and `getImageData` isn't
  called

#### Scenario: A settled mark drawn once

- **WHEN** a settled `pool` is composed twice at the same place on the GPU path
- **THEN** the mosaic pass runs once for it and the second compose blits the cached image

#### Scenario: A treatment with no read back

- **WHEN** a fresh `pool` on a water cell makes a cloud on the GPU path
- **THEN** its source is uploaded once, each step draws a field and mosaic pass, and `getImageData` isn't called

#### Scenario: The same numbers in the shader

- **WHEN** the mosaic shader's source is built
- **THEN** it holds the values of `FAINT`, `SOLID`, `CLEAN`, `DOT` and `DOT_R`

#### Scenario: The same characters as the canvas

- **WHEN** the same `fire` effect at 350 ms, and the same settled `pool`, are drawn on both paths at zoom 1 and at zoom 3
- **THEN** at least 98% of the characters either path drew are of the same kind (none, block or dots), in the same
  places

#### Scenario: No context before it's needed

- **WHEN** a map with no marks and no flames is shown
- **THEN** it has made no WebGL context

#### Scenario: Contexts given back

- **WHEN** a map that drew flames and marks on the GPU path is destroyed
- **THEN** its two contexts are released

### Requirement: Mosaic effects fall back to the canvas

The client SHALL draw an effect on the Canvas 2D path, as it was drawn before the GPU path, when the browser has no
WebGL2, when a context can't be made without a major performance caveat (a software renderer), when a shader doesn't
compile or link, while its context is lost, or when the page's address has `?gpu=0`. On the canvas path the flames SHALL
be drawn at most every 40 ms. An effect under way SHALL go on from the same moment when the path changes.

#### Scenario: No WebGL2

- **WHEN** `getContext("webgl2")` returns null and a `fire` effect burns
- **THEN** the flames are drawn on the 2D canvas and `FireLayer.mosaic` holds their characters

#### Scenario: A software renderer

- **WHEN** a context asked for with `failIfMajorPerformanceCaveat` can't be made
- **THEN** the effect is drawn on the canvas path

#### Scenario: A shader that won't compile

- **WHEN** the mosaic shader fails to compile
- **THEN** the effect is drawn on the canvas path, and one warning goes to the console however many effects follow

#### Scenario: The context lost mid-burn

- **WHEN** the flames' context is lost 200 ms into a `fire` effect
- **THEN** the next frame draws the flames on the 2D canvas at 200 ms and later, the GL canvas is hidden, and no error is
  raised

#### Scenario: The context comes back

- **WHEN** the lost context is restored
- **THEN** the next effect is drawn on the GPU path

#### Scenario: Turned off by hand

- **WHEN** the page's address has `?gpu=0`
- **THEN** no WebGL context is made and every effect is drawn on the canvas path

### Requirement: The map's light sent to the client

For a session whose client draws ground layers, the server SHALL send a fight's detail-view `Map` node (the fight
screen's, and the replay viewer's) a `light` field, in the node's own cells (the window's first cell at 0,0):

- `bounds`: `[x, y, w, h]`, the whole map and one cell round it;
- `opaque`: the opaque cells within the bounds;
- `cover`: `[x, y, cover]` for each cell with a `cover`;
- `lights`: `[x, y, N, colour, kind]` for each cell giving light. A cell gives light through its entry as the fight
  shows it, else its tile. The colour is its `light_color`, else `#ffcc66`. The kind is:
  - `fire` for a tile with flames, or a tile named `fire`, `fireplace` or `brazier`;
  - `lava` or `water` for a tile with that liquid;
  - `neon_sign` or `strobe` for a tile with that name;
  - `steady` otherwise.
- `dark`: whether the map is dark;
- `lit`: on a dark map, the rules' lit cells in the window and one cell round it; null on a map that isn't dark;
- `model`: `{reach, core, cover_pass, lit_level}`, the engine's light model numbers (`grid-movement`: Darkness).

The field SHALL keep its value while the map, its trap state and the window don't change, so a patch carries it only
when it changes. The editor's, the world placer's and the scenario forms' maps, and a session without `layers`,
SHALL get no `light`.

#### Scenario: The light's fields

- **WHEN** a fight on a dark map with a legend light `L` (`light: 3`, `light_color: "#ff8800"`) and a cover cell is
  drawn for a session with `layers: 1`
- **THEN** its map node's `light` holds the map's bounds, its opaque cells, the cover cell with its cover,
  `[x, y, 3, "#ff8800", "steady"]` for L in the node's cells, `dark: true`, the rules' lit cells round the window and
  `model` `{reach: 3.5, core: 0.6, cover_pass: {"1": 0.65, "2": 0.3}, lit_level: 0.1}`

#### Scenario: Unchanged, not resent

- **WHEN** a fighter steps one cell on that map and the window doesn't move
- **THEN** the patch holds no `light`

#### Scenario: No layers, no light

- **WHEN** the same fight is drawn for a session without `layers`, or the map editor shows that map
- **THEN** no map node carries `light`

### Requirement: The map's light drawn in the browser

When a map node has `light` and the browser offers WebGL2, the client SHALL draw the map's light over the map, the
fire effects and the fog, and under the guides, on two canvases that take no mouse events:

- **The darkness** (`mix-blend-mode: multiply`): at each pixel, `ambient + (1 − ambient) × lt × mix(1, hue, 0.5)`.
  The ambient is 0.12 on a dark map.
- **The glow** (`mix-blend-mode: screen`): `hue × lt × 0.35`.

`lt` and `hue` are worked out as follows:

- **The light:** at 4 × 4 samples a cell, the light reaching each sample from every light, using the model's falloff,
  sent in `model`. A light can reach well past its `N`: up to `reach × N`.
- **Shadows:** walls stop the light; cover lets `cover_pass` of it through; a living fighter's cell lets half
  through. Exactly through a corner, the clearer of the corner's two cells counts (the engine's traversal).
- **Soft edges:** a light is a disc of radius 0.4 of a cell round its centre, not a point: each sample's light is
  the mean of the traces to nine points of it (its centre and two rings, every one inside the light's own cell), so
  a shadow's edge is a short penumbra instead of a step at the samples' spacing (which drew a staircase along a
  diagonal edge). The rules' lit cells are the engine's, unchanged.
- **Smooth:** the samples are blended smoothly between their centres. A wall's own cell gets no light.
- **The tone:** `lt = 1 − exp(−level × 1.6 × exposure)`. `hue` is the lights' colours weighted by their share, scaled
  so its brightest channel is 1.

Lights SHALL flicker by kind:

- fire, lava and water lights vary their brightness, and fire and lava their reach, on a smooth noise;
- neon lights buzz off now and then;
- a strobe pulses three times a second;
- a steady light doesn't change.

The flicker SHALL step 20 times a second. While a fiery area burns (`Fiery areas burn across the map in the
browser`), its cells SHALL light the map as the fire reaches them, and fade after.

On a map that isn't dark, the darkness SHALL stay 1 (the map is never darkened) and its lights SHALL show as glow
only.

The light SHALL be drawn again only when something it depends on changes:

- the map's place or size;
- the living fighters' cells;
- `light`;
- the flicker's step, while a light flickers;
- a burning area;
- the exposure, while it moves.

It SHALL NOT be drawn while the tab is hidden.

#### Scenario: Light across the cave

- **WHEN** a dark map shows one light with `light: 2` and open floor all round it
- **THEN** the darkness at a cell 6 cells from the light is above the ambient and below that at a cell 2 cells from
  it

#### Scenario: A wall's shadow

- **WHEN** a dark map's only light is on one side of a wall and a floor cell is right behind the wall
- **THEN** that cell's darkness is the ambient (0.12 of white)

#### Scenario: A soft edge

- **WHEN** the light's points are laid out for a light at a cell's centre
- **THEN** there are nine, the centre first, none farther than 0.4 of a cell from it, all inside the light's cell

#### Scenario: Walls stay dark

- **WHEN** an opaque cell stands next to a light on a dark map
- **THEN** the darkness over that cell is the ambient

#### Scenario: Cover dims

- **WHEN** two floor cells are the same distance from a light, one with open floor between them and the light, the
  other behind a `cover: 2` cell
- **THEN** the covered cell's darkness is lower (darker) than the open one's

#### Scenario: An object doesn't shade itself

- **WHEN** a dark map has a row of shelves (`cover: 2`) from (4, 4) to (11, 4) and a lantern (`light: 3`) on (12, 5)
- **THEN** the far shelf (4, 4) is drawn within a few levels of the floor cell (4, 6) mirrored across the lantern's
  row: the shelves' own cells cast no shadow on the row

#### Scenario: Callouts ignore the light

- **WHEN** a callout is held over a dark part of a dark map in the tactical view
- **THEN** the darkness over its cells (the cells flagged TOP) is white and the glow there black: the callout is an
  overlay the light neither shades nor tints, while the dark cells beside it are shaded as ever

#### Scenario: Lit fog

- **WHEN** a dark, foggy map is drawn
- **THEN** the light's canvases come after the fog's canvas and before the guides' in the map's element

#### Scenario: A flickering fire

- **WHEN** a dark map shows only a light whose tile is `fire`
- **THEN** the darkness at a cell 2 cells from it differs between two frames 200 ms apart

#### Scenario: A steady light rests

- **WHEN** a dark map shows only a steady light, the eye has settled and nothing moves for a second
- **THEN** the light is drawn no more in that second

#### Scenario: A fireball lights the room

- **WHEN** a `fire` effect plays on a dark map
- **THEN** the darkness beside its cells rises while it burns, and after it has burnt out, falls back to what it was

#### Scenario: A lit map isn't darkened

- **WHEN** a map that isn't dark, with a light, is drawn
- **THEN** the darkness canvas is white everywhere, and the glow canvas is above black near the light

### Requirement: The eye adapts to the dark

On a dark map the client SHALL scale its light by an exposure that adapts to the scene:

- **The meter:** the mean light level over the samples of open cells (walls aside), shadows, flames and flashes
  included, measured at most 5 times a second.
- **The target:** `−ln(1 − 0.4) / (1.6 × mean)`, kept within 0.05 and 16.
- **The pace:** the exposure moves toward the target with a time constant of 0.8 s opening up, and of 0.15 s closing
  down (a flash shuts the eye at once, the dark comes back slowly).

On a map that isn't dark, the exposure SHALL be 1.

#### Scenario: A dim cave opens up

- **WHEN** a dark map has a single light with `light: 1` and is shown for 3 seconds
- **THEN** the exposure is above 2

#### Scenario: A flash closes it down

- **WHEN** the eye has settled on that map and a large `fire` effect plays
- **THEN** the exposure falls below its settled value while the effect burns

### Requirement: The light falls back without WebGL2

When a map node has `light` and the browser offers no WebGL2, the client SHALL fall back to a per-cell shade:

- **A dark map:** the client SHALL shade each cell of the window outside `light.lit` at the ambient level (0.12) on a
  `multiply` canvas, and draw no other light.
- **A map that isn't dark:** it SHALL draw nothing.

No error SHALL be shown.

#### Scenario: Shaded unlit cells

- **WHEN** a dark map with a light is drawn in a browser with WebGL2 turned off
- **THEN** a cell outside `lit` has a darkness of 0.12 of white, a cell inside has none, and the page shows no error

### Requirement: The light's look from the setting and the action

The map's `light` field SHALL carry `look`, the active setting's merged lighting without `effects`, with every key
filled: `{eye: {key, min, max, open_s, close_s}, ambient, glow, tint}`. Each fire effect sent with a motion's `play`
SHALL carry `light: {brightness, color, radius}`: the striking action's `light`, each missing key from the setting's
`effects`.

The client SHALL draw with these values in place of the numbers the other light requirements name, which are
the shipped defaults:

- **The darkness:** the ambient of a dark map, the glow and the tint;
- **The eye:** its target brightness (`key`), its limits (`min`, `max`) and its time constants (`open_s` opening up,
  `close_s` closing down);
- **An effect's flames:** each flame cell is a light in the effect's `color`, peaking at `min(1.2, 3/√n) ×
  brightness` for an effect of `n` flame cells, its curve stretched by `√brightness`: it reaches
  `LIGHT_REACH × radius × √brightness` cells and its core is `max(LIGHT_CORE × radius × √brightness, 0.5)`, as an
  inverse-square light `brightness` times brighter would carry. At brightness 1 that is the shipped flame exactly.
  The map's own lights keep their reach of `LIGHT_REACH × N`.

A node or an effect without these fields SHALL be drawn with the shipped defaults.

#### Scenario: The look sent

- **WHEN** the active setting's lighting has `"glow": 0.5` and `"eye": {"key": 0.6}`
- **THEN** a fight map node's `light.look` has `glow` 0.5, `eye.key` 0.6, and every other key at its default

#### Scenario: A brighter breath sent

- **WHEN** a creature whose `fire_breath` has `"light": {"brightness": 2}` breathes on a dark map
- **THEN** the motion's fire effect has `light` `{brightness: 2, color: "#ff8a30", radius: 2.5}`

#### Scenario: A plain firebomb sent

- **WHEN** a firebomb (`lob_firebomb`, no `light`) bursts
- **THEN** its effect's `light` is the setting's `effects`

#### Scenario: Brighter flames drawn

- **WHEN** the same fire effect is drawn on the same dark map, once with brightness 1 and once with brightness 2, the
  eye held still
- **THEN** the darkness next to its cells at its peak is lighter with brightness 2

#### Scenario: The eye's key drawn

- **WHEN** a dark map with one light is shown with `eye.key` 0.6 and, separately, with the default 0.4, each until
  the eye settles
- **THEN** the settled exposure is higher with 0.6

#### Scenario: A blast lights far

- **WHEN** on a dark map 44 cells wide an effect with radius 4 and brightness 9 burns at one end, the eye held still
- **THEN** the darkness at a cell 35 cells away rises above the ambient while it burns, where the same effect at
  brightness 1 leaves it at the ambient

### Requirement: The map on a canvas in its pane

The host SHALL send a `Map` component as the cells of the whole level shown, two characters a cell, cut from the map's
text with their characters and colours as `map_text()` draws them (no cursor, padding, ruler or callout among them) and
`origin`, the map cell of the first one; after an event it SHALL send only the map cells that changed. The client SHALL
draw the cells its window holds on a canvas inside the map's pane, a map smaller than the window centred. The pane's
border, title and subtitle SHALL be the pane component's, the client putting the view's own words (the zoom, the actor off
screen) before the host's in the subtitle.

#### Scenario: One cell moved

- **WHEN** the cursor moves one cell on a focused map in the browser
- **THEN** no patch holds a cell of the map, and the pane's subtitle names the new cell

#### Scenario: The whole level

- **WHEN** a fight on the 50×50 warehouse is opened at 160×45
- **THEN** the node holds 50 rows of 50 cells, and the canvas draws those the window holds

#### Scenario: The canvas in the pane

- **WHEN** the fight screen is open in Chromium at 160×45
- **THEN** the map's canvas is inside the map pane's element, and its size is the window's cells times the cell's size

### Requirement: Marks sent by appending

When a `layers` map node's `ground` changes and its old `ground` is a prefix of the new one, the server SHALL send
`{"op": "ground", "s": screen, "id": node, "add": [entries]}` with the entries past the old length, and SHALL leave
`ground` out of the node's `set` (its `round` and `fresh_from` go in the `set` as other fields do). Any other change
of `ground` (a level shown, an undo) SHALL be sent whole in the `set`. A `ground` held back during a motion SHALL be sent
at its end against the `ground` the client holds, as an op when that is a prefix. The client SHALL append an op's entries
to the node's `ground`.

#### Scenario: A turn appends

- **WHEN** a `layers` session shows a fight whose level holds 300 marks, and a turn adds a `spray` on it
- **THEN** the patch holds a `ground` op adding one entry, and no `set` of `ground`

#### Scenario: An undo sends it whole

- **WHEN** a turn that made marks is undone
- **THEN** the patch sets the node's `ground` whole, without those marks

#### Scenario: The client's copy

- **WHEN** a client holding a node's `ground` of 300 entries applies a `ground` op adding 2
- **THEN** its `ground` holds 302 entries, the old 300 first and unchanged

### Requirement: The map's drawing and state in `fights.present.map`

The package `fights.present.map` SHALL hold the map's drawing (`map_text()`, `draw_cell()`, `Viewport`,
`legend_text()`, `elsewhere()`, `build_animation()`, `Frame`, `Animation`, the callouts) and the host's part of its state
(`MapState`), which loads no `textual` module, and every module that draws or
moves a map SHALL import them from there.

#### Scenario: A fresh interpreter draws a map

- **WHEN** a fresh Python imports `fights.present.map` and draws `map_text()` for the fixture map `alley.json` with two
  fighters on it
- **THEN** the drawing has a line per row of the map and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: One home for the map's names

- **WHEN** the modules under `src/`, `tests/` and `docs/` are searched for an import of `map_text`, `Viewport` or
  `build_animation`
- **THEN** every one imports it from `fights.present.map`

### Requirement: The browser owns the map's view

The client SHALL hold, for each map, its window (the first cell shown and how many fit the pane), its zoom, whether it
follows the action and its cursor, and SHALL draw every change of them on the next display frame without sending a
message or waiting for one, the cursor's place excepted (Cursor and hover answer at once). The host SHALL NOT hold a
window, a zoom or whether the map follows. The view SHALL outlive a patch that replaces the map's pane and a
reconnection, and SHALL start afresh for another map. A pan, a zoom or a drag during a motion SHALL move the view and
leave the motion playing.

#### Scenario: A pan with a server that doesn't answer

- **WHEN** the server stops answering and the user pans the warehouse with ctrl+right, drags it and zooms it
- **THEN** each shows on the next display frame, no message is sent, and nothing moves back when the server answers
  again

#### Scenario: A pan during a turn

- **WHEN** an AI turn's motion plays and the user pans
- **THEN** the window moves and the motion's later frames still play

#### Scenario: The pane replaced

- **WHEN** the map is panned to (10, 5) and a patch replaces the pane it is in
- **THEN** the window still starts at (10, 5)

### Requirement: The host asks for a look

The map node SHALL carry `look`, `[n, x, y, kind]`, when the host wants a cell seen, `n` higher than the one before,
and the client SHALL apply each `n` once: `turn` SHALL centre the window on the cell, `follow` SHALL centre it only while
the map follows the action, and `show` SHALL scroll it by the least that shows the cell 2 cells from the edge.

#### Scenario: An AI turn while looking elsewhere

- **WHEN** the user has panned away and a `look` of kind `follow` arrives
- **THEN** the window stays

#### Scenario: Applied once

- **WHEN** a `look` of kind `turn` was applied, the user pans, and a patch arrives with the same `n`
- **THEN** the window stays where the user put it

### Requirement: Cursor and hover answer at once

The client SHALL draw the cursor's new cell and the hovered cell's outline on the display frame after the key or the
mouse move. It SHALL send the cursor's cell to the host (one message a display frame at most, the last cell) before
any key or press that follows it, and the host SHALL ignore a cell that isn't shaded. The host's words and previews for
the cursor SHALL be drawn when they arrive. A hovered cell SHALL be sent once, and its tooltip SHALL be shown only
while the mouse is on the cell it was made for, under the mouse, in the tactical view and in the 3D view alike. The
words' arrival SHALL draw nothing of the map again.

#### Scenario: The cursor doesn't wait

- **WHEN** the server takes a second to answer and `right` is pressed three times on a focused map
- **THEN** the cursor is three shaded cells further right at once

#### Scenario: Enter picks what the user saw

- **WHEN** `right` then `enter` are pressed on a slow server
- **THEN** the presenter receives `MapPicked` with the cell the cursor was drawn on

#### Scenario: A late tooltip

- **WHEN** the mouse goes from (7, 3) to (8, 3) before the words for (7, 3) arrive
- **THEN** the words for (7, 3) are not shown

#### Scenario: The words draw nothing

- **WHEN** the words for the hovered cell arrive
- **THEN** the tooltip shows them and the map's canvas is not drawn again

#### Scenario: A tooltip in the 3D view

- **WHEN** in the 3D view the mouse rests on a cell, then on another
- **THEN** the tooltip shows each cell's words, under the mouse

### Requirement: The map drawn only when it changes

The host SHALL draw a map's text and layers only when something they show changed since they were last drawn, and at
most once for one message; a message that changes nothing they show SHALL draw no map and SHALL send no cell of it. The
turn's previewed paths, which the client draws, SHALL draw no text, and a change of the shaded cells alone SHALL, on a map
with one level, draw only the rows it reaches. The map drawn SHALL always be the one a fresh drawing gives.

#### Scenario: A preview draws no text

- **WHEN** the highlight moves between two actions with the same shading and different previewed paths
- **THEN** `map_text()` isn't called and no cell is sent

#### Scenario: Only the rows whose shading changed

- **WHEN** the highlight moves on the arena to an action that shades other cells, on some of its rows only
- **THEN** fewer rows than the map's are drawn, and the map sent equals one drawn afresh, a huge fighter standing across
  the edge of those rows included

#### Scenario: A step in the action list

- **WHEN** the highlight moves between two actions that shade and preview nothing on the map
- **THEN** `map_text()` isn't called and the patch holds no op for the map

#### Scenario: Drawn once

- **WHEN** a destination is set on a map in the 3D view
- **THEN** the map's text is drawn once and its bare floor once

#### Scenario: Never stale

- **WHEN** a scripted fight goes through moves, picks, overlays, levels, turns and an undo
- **THEN** after every key the map sent equals one drawn afresh

### Requirement: The browser holds every level

For a map with levels the node SHALL hold each level's cells and layers, in the order the level keys go through them, and the
client SHALL hold which one shows. The first view SHALL carry the level the host asks to see, the others following it in a
patch; a level asked for before it has come SHALL show as soon as it is in. A change on one level SHALL draw and send only
the levels that show it. A motion SHALL play on every level it touches, whichever shows.

#### Scenario: Up a level at once

- **WHEN** the server stops answering and ctrl+`.` is pressed on the ground level of `two_level_loft.json`
- **THEN** the mezzanine shows on the next display frame and the title names it

#### Scenario: Only the level that changed

- **WHEN** a fighter on the mezzanine moves between cells with floor under them and nobody below
- **THEN** the ground level's text is drawn again only for the mark over the cell they stand above

#### Scenario: A map with one level

- **WHEN** a fight on the arena is opened
- **THEN** the node holds one level and no patch follows for another

