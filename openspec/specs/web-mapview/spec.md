# web-mapview Specification

## Purpose
TBD - created by archiving change web-mapview. Update Purpose after archive.

## Requirements

### Requirement: The map's drawing and state free of Textual

The map's drawing (`map_text()`, `draw_cell()`, `Viewport`, `overview_text()`, `legend_text()`, `offscreen()`,
`ruled()`, `build_animation()`, `Frame`, `Animation`, the callouts) and the widget's state and actions (`MapState`)
SHALL live in the package `fights.present.map`, which loads no `textual` module. `src/fights/ui/mapview.py` SHALL
re-export every public name it held before this change, and `MapView` SHALL keep its bindings, its callbacks and its
behaviour, doing each action through a `MapState`.

#### Scenario: A fresh interpreter draws a map

- **WHEN** a fresh Python imports `fights.present.map` and draws `map_text()` for the fixture map `alley.json` with two
  fighters on it
- **THEN** the drawing has a line per row of the map and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: The old names still work

- **WHEN** a test reads `fights.ui.mapview.map_text`, `fights.ui.mapview.Viewport` and `fights.fight.build_animation`
- **THEN** they are the objects of `fights.present.map` of the same name

### Requirement: Map keys as MapView answers them

A focused map SHALL answer the keys of `MapView.BINDINGS` through `MapState`, one source for both hosts: the arrows
and `h` `j` `k` `l` move the cursor to the next shaded cell that way (a cell not shaded is skipped; none: it stays),
the window keeping `MARGIN` cells round the cursor; `H` `J` `K` `L` and shift+arrows pan the window by `PAN` cells and
PgUp / PgDn by its height, following off; `c` centres the window on the actor (the cursor when there is none),
following on; `[` / `]` centre the previous / next fighter in the order the owner gives; `<` / `>` show the level on the
left / right, the cursor going to the nearest shaded cell of that level; `z` opens and closes the overview, where the
arrows move the overview's cursor and the window with it, Enter or a click centres the detail view there and `z` or
Esc puts the window back where it was; Enter on a shaded cell picks it and Esc clears. A key the map doesn't bind
SHALL go on to the presenter.

#### Scenario: The cursor skips what isn't shaded

- **WHEN** the map's cursor is on (3, 2), the shaded cells are (3, 2), (4, 2) and (6, 2), and `right` is pressed twice
- **THEN** the cursor is on (4, 2), then on (6, 2)

#### Scenario: One level

- **WHEN** `>` is pressed on a focused map of `alley.json`, which has one level
- **THEN** a warning says "This map has one level" and the window doesn't move

#### Scenario: Up a level

- **WHEN** the map of `two_level_loft.json` shows the ground and `>` is pressed
- **THEN** the window shows the mezzanine, following is off, and the cursor is on the mezzanine's shaded cell nearest
  where it was

#### Scenario: The overview and back

- **WHEN** `z` is pressed on a focused map, then `right` twice, then `z` again
- **THEN** the overview is shown with its cursor moved two characters' worth of cells, and after `z` the window's
  corner is where it was before the overview opened

#### Scenario: Picking a cell

- **WHEN** a presenter's focused map has its cursor on the shaded cell (5, 4) and `enter` is pressed
- **THEN** the presenter receives `MapPicked` for its map with the cell (5, 4)

### Requirement: The mouse on the map

A mouse cell over a map region SHALL become a map cell as `MapView.cell_at()` makes it: the region's offset (padding
and rulers) taken off, two characters a cell in the detail view, `overview_cell()` in the overview (below the level
names' line on a map with levels), nothing outside the map's cells. A click on a shaded cell SHALL move the cursor
there and pick it (`MapPicked`); a click on another cell SHALL give the presenter `FighterClicked` with it; a click in
the overview SHALL centre the detail view there. A wheel turn SHALL pan the window `WHEEL` rows (with shift, columns),
following off. A move onto a new cell SHALL give the presenter `CellHovered` with it once, and the text the presenter
sets as the map's tooltip SHALL be drawn as Textual's tooltip; leaving the map SHALL clear the hovered cell and the
tooltip.

#### Scenario: A click two characters a cell

- **WHEN** the map region's offset is (4, 1), its window's corner is (10, 0), and a click lands at column 9, row 3 of
  the region's content
- **THEN** the cell clicked is (12, 2)

#### Scenario: The wheel with shift

- **WHEN** the wheel turns down once over the map with shift held
- **THEN** the window moves 3 columns right and following is off

#### Scenario: Hovering a cell

- **WHEN** the mouse moves twice within the cell (7, 3), then onto (8, 3)
- **THEN** the presenter receives `CellHovered` for (7, 3) once and then for (8, 3)

### Requirement: A drag marks a zone

While a map's owner says drags mark a zone (`FittedMap.drags()`, a presenter's `drags` on the state), a mouse press on
one cell and its release on another SHALL give both corners (`ZoneMarked` with the two cells; `FittedMap` picks each
as Enter would), drop a corner Enter took before, and swallow the click that follows the release. A press and release
on the same cell SHALL be a click.

#### Scenario: From one corner to the other

- **WHEN** drags mark a zone and the mouse goes down on (2, 2) and up on (5, 4)
- **THEN** the presenter receives `ZoneMarked` with (2, 2) and (5, 4) and no `MapPicked`

#### Scenario: A press and release in place

- **WHEN** drags mark a zone and the mouse goes down and up on the shaded cell (3, 3)
- **THEN** the presenter receives `MapPicked` with (3, 3) and no `ZoneMarked`

### Requirement: The map drawn in the browser as Textual draws it

The web host SHALL send a `Map` component as a map region: its cells (two characters a cell in the detail view, one
in the overview) for the client's canvas, inside its pane's border, title and subtitle, and after any event a patch
holding only the map cells that changed. The renderer's cells for a pane holding a map SHALL equal those of Textual's
`MapView` showing the same map, cell for cell (character, colours, bold, italic, underline, strike): the detail view
with shading and the cursor, the overview, the upper level of a map with two, a held callout, and a hovered cell's
tooltip.

#### Scenario: Shading and the cursor

- **WHEN** a pane holding the map of `alley.json` with two fighters, the actor's free move shaded and the cursor on a
  shaded cell, is drawn at 160×45 by the renderer and by Textual
- **THEN** every cell of the pane is equal

#### Scenario: The overview, a level, a callout, a tooltip

- **WHEN** the same comparison is made for the overview of `alley.json`, the mezzanine of `two_level_loft.json`, a
  held "hit" callout over a fighter, and the tooltip of a hovered fighter's cell
- **THEN** every cell is equal in each

#### Scenario: One cell moved

- **WHEN** the cursor moves one cell on a focused map in the browser
- **THEN** the patch's map part holds the two cells whose look changed, and the subtitle's row

#### Scenario: A map sized by its cells

- **WHEN** a map whose width and height are `auto` (the placement dialog's) is drawn in the browser
- **THEN** its canvas is as big as its cells, not an empty box

### Requirement: Animation played on the client

When a presenter starts a motion on its map, the host SHALL send one `play` message holding the map region, its
frames (each the cells it changes from the frame before and its duration in milliseconds, from `build_animation()`'s
frames drawn as `map_text(frame=...)` draws them) and no cells to show after the last frame; the client SHALL paint
the frames on the display's frames, each from the time the one before ran out, and keep the last one until the next
patch, which SHALL hold every cell that differs from it. A frame MAY carry `ops` (patch ops of other components that
change with it: the roster's text with a hit's flash), which the client SHALL apply in the same paint as the frame's
cells; the patch with the `play` SHALL then leave those fields out (the tree held for the client takes the last
frame's). The server SHALL
end the motion when the frames' total time has passed on the session's clock, then give the presenter `MotionDone`. A
key or a mouse press during a motion SHALL end it at once, before the input is answered, and the client SHALL drop
the frames it had left. The turn's callouts SHALL then be held for `CALLOUT_HOLD` seconds and cleared, or cleared by
the next key or mouse press.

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
- **THEN** the client gets one `play` of the fight's map with the turn's frames, and the patch after it changes no
  field of the map (a changed field would draw the map again and end the frames at once)

#### Scenario: The roster's flash in the frames

- **WHEN** a jab that hits is played on the fight screen in a web session
- **THEN** each frame of the `play` that flashes the target's cell carries a `set` of the roster's text, and the patch
  with the `play` sets no roster text

#### Scenario: Callouts held, then gone

- **WHEN** a turn ends with a "hit" callout held and the clock passes `CALLOUT_HOLD`
- **THEN** a patch clears the callout's cells back to the map

### Requirement: Zoom

Ctrl+wheel (a trackpad's pinch) over a zoomable map SHALL send a `zoom` map action that steps its zoom through
`ZOOMS` (wheel up: in), and its owner SHALL fit the window to the pane at that zoom (fewer, bigger cells in the same
room); the client SHALL draw every character of the map that many times bigger and turn the mouse into the place on
the map's text through it. The fight's map SHALL be zoomable, its subtitle naming a zoom other than 100%. A map that
isn't zoomable SHALL ignore it; the terminal draws every map at 100%.

#### Scenario: Zoomed in

- **WHEN** the user turns the wheel up with ctrl over the fight's map
- **THEN** the zoom is 125%, the window holds fewer cells, the map's box is no taller than before and the subtitle
  says "zoom 125%"

#### Scenario: Not zoomable

- **WHEN** ctrl+wheel reaches a map whose owner doesn't fit it to a zoom
- **THEN** its zoom stays 100%

### Requirement: The map's speed measured

`tests/bench_ui.py` SHALL measure the map on the fixture fight at 160×45, the web against the Textual fight screen,
median and p95: key to paint for a cursor move and for a pan, the overview's toggle, and an animation's frame
intervals in the browser; it SHALL print them beside the roadmap's budget (one frame at p95 for a key, 60 frames a
second for an animation). No test SHALL assert the timings.

#### Scenario: The map's rows

- **WHEN** `uv run python tests/bench_ui.py --map` runs with Chromium available
- **THEN** it prints a row each for the cursor move, the pan, the overview and the animation's frames, for Textual
  and for the web where each applies
