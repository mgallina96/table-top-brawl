## ADDED Requirements

### Requirement: The browser owns the map's view

The client SHALL hold, for each map, its window (the first cell shown and how many fit the pane), its zoom, whether it
follows the action and its cursor, and SHALL draw every change of them on the next display frame without sending a
message or waiting for one, the cursor's place excepted (Cursor and hover answer at once). The host SHALL NOT hold a
window, a zoom or whether the map follows. The view SHALL outlive a patch that replaces the map's pane and a
reconnection, and SHALL start afresh for another map. A pan, a zoom or a drag during a motion SHALL move the view and
leave the motion playing.

#### Scenario: A pan with a server that doesn't answer

- **WHEN** the server stops answering and the user pans the warehouse with `shift+right`, drags it and zooms it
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
while the mouse is on the cell it was made for.

#### Scenario: The cursor doesn't wait

- **WHEN** the server takes a second to answer and `right` is pressed three times on a focused map
- **THEN** the cursor is three shaded cells further right at once

#### Scenario: Enter picks what the user saw

- **WHEN** `right` then `enter` are pressed on a slow server
- **THEN** the presenter receives `MapPicked` with the cell the cursor was drawn on

#### Scenario: A late tooltip

- **WHEN** the mouse goes from (7, 3) to (8, 3) before the words for (7, 3) arrive
- **THEN** the words for (7, 3) are not shown

### Requirement: The map drawn only when it changes

The host SHALL draw a map's text and layers only when something they show changed since they were last drawn, and at
most once for one message; a message that changes nothing they show SHALL draw no map and SHALL send no cell of it. The
map drawn SHALL always be the one a fresh drawing gives.

#### Scenario: A step in the action list

- **WHEN** the highlight moves between two actions that shade and preview nothing on the map
- **THEN** `map_text()` isn't called and the patch holds no op for the map

#### Scenario: Drawn once

- **WHEN** a destination is set on a map in the 3D view
- **THEN** the map's text is drawn once and its bare floor once

#### Scenario: Never stale

- **WHEN** a scripted fight goes through moves, picks, overlays, levels, turns and an undo
- **THEN** after every key the map sent equals one drawn afresh

## MODIFIED Requirements

### Requirement: Map keys as MapView answers them

A focused map's view keys SHALL be answered by the client, from the node's `view_keys` (made from `MAP_BINDINGS` and the
owner's bindings): the arrows and `h` `j` `k` `l` move the cursor to the next shaded cell that way (a cell not shaded is
skipped; none: it stays), the window keeping `MARGIN` cells round the cursor; `H` `J` `K` `L` and shift+arrows pan the
window by `PAN` cells and PgUp / PgDn by its height, following off; `c` centres the window on the actor (the cursor when
there is none), following on; `[` / `]` centre the previous / next fighter in the order the owner gives; an owner's key
for `map.fit` (`z` on the replay viewer and the editor's painter and picker, `v` on the placers; `0` on the fight's)
zooms the map to fit, and back. `<` / `>` (the level on the left / right, the cursor going to the nearest shaded cell of
that level), Enter (picks the cursor's shaded cell), Esc and every key the map doesn't bind SHALL go to the host. A view
key that reaches the host SHALL be sent back to the client, which answers it.

#### Scenario: The cursor skips what isn't shaded

- **WHEN** the map's cursor is on (3, 2), the shaded cells are (3, 2), (4, 2) and (6, 2), and `right` is pressed twice
- **THEN** the cursor is on (4, 2), then on (6, 2)

#### Scenario: One level

- **WHEN** `>` is pressed on a focused map of `alley.json`, which has one level
- **THEN** a warning says "This map has one level" and the window doesn't move

#### Scenario: Up a level

- **WHEN** the map of `two_level_loft.json` shows the ground and `>` is pressed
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

### Requirement: Zoom

Ctrl+plus and ctrl+minus SHALL step a map's zoom through `ZOOMS` (plus: in) in the client, whatever key the layout puts
plus and minus on (`=` and `_` on theirs, the numpad's), stopping the browser's page zoom, on every map that has no fixed
zoom; the screen's one map SHALL take them without the focus. The client SHALL draw every character of the map that
many times bigger and fit the window to the pane at that zoom (fewer, bigger cells in the same room). The wheel SHALL
never zoom a map. The pane's border SHALL name a zoom other than 100%. A zoom step SHALL leave the map's room as tall as it
was, and on the flat map SHALL glide (160 ms): the map drawn at the new zoom grows or shrinks from where its cells were,
over the look it had.

A middle-button drag over a map SHALL move its window with the mouse, to the pixel, for as long as the button is held
(the map follows the mouse), stopping where the window can go no further, following off, and SHALL send nothing: no press,
release, click or hover. The release SHALL settle the window on the nearest cell.

Zoom to fit (`0` on the fight screen, the owner's `map.fit` key elsewhere) SHALL take the biggest zoom, in steps of 0.05
from 0.25 to the last of `ZOOMS`, at which the window holds the whole level shown, kept as the pane is resized, the
border saying "zoom fit" and the percentage. A zoom key from a fit SHALL step to the next of `ZOOMS` that way and end the
fit; the key again SHALL go back to the zoom and the window before it.

#### Scenario: Zoom to fit

- **WHEN** the user presses `0` on a fight on the warehouse, bigger than the pane
- **THEN** the window holds the whole map at the biggest such zoom, the border says "zoom fit", a bigger pane fits it
  again at a bigger zoom, and `0` again is 100%

#### Scenario: Zoomed in

- **WHEN** the user presses ctrl+plus on the fight
- **THEN** the zoom is 125%, the window holds fewer cells, the map's box is as tall as before, the border says "zoom
  125%" and no message is sent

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
