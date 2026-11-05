## MODIFIED Requirements

### Requirement: The map drawn in the browser as Textual draws it

The web host SHALL send a `Map` component as a map region: its cells (two characters a cell in the detail view, one
in the overview) for the client's canvas, inside its pane's border, title and subtitle, and after any event a patch
holding only the map cells that changed. The renderer's cells for a pane holding a map SHALL equal those of Textual's
`MapView` showing the same map, cell for cell (character, colours, bold, italic, underline, strike): the detail view
with shading and the cursor, the overview, the upper level of a map with two, a held callout, and a hovered cell's
tooltip. For a session whose client draws ground layers, the detail view's cells SHALL equal Textual's drawn with no
marks and no fog (`map_text(marks=(), fog=None)`).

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

#### Scenario: Layers leave the marks out of the cells

- **WHEN** a fight on `alley.json` with fog of density 0.5 and a `pool` at 7,7 is drawn for a session whose hello has
  `layers: 1`
- **THEN** the map's cells equal Textual's drawing of the same map with no marks and no fog

## ADDED Requirements

### Requirement: The client draws ground layers

The client SHALL send `layers: 1` in its `hello`, and the server SHALL keep it on the session. For such a session:

- **The node's fields:** a detail-view `Map` node SHALL carry, in its own cell grid (the window's first cell at 0,0,
  the offset aside):
  - `ground`: the marks in the window and one cell round it, each `[col, row, kind, seed, dx, dy, ocol, orow]`,
    newest last;
  - `raised`: the window's blocking cells;
  - `living`: the cells of the living fighters on the shown level;
  - `fog`: `{density, color}` or null;
  - `mark_style`: `{opacity, blood, scorch}`.
- **The floor flag:** each cell whose text is its tile's own glyph on a floor cell with no content SHALL carry flag
  16 (FLOOR).
- **No fog clock:** the map's fog clock SHALL NOT run.
- **Held back during a motion:** a change of `ground` while a motion plays SHALL be held back and sent in the patch
  the motion's end brings.

A session without `layers` SHALL get none of these fields, and its cells SHALL hold the marks and the fog as
`map-effects` draws them.

#### Scenario: The fields

- **WHEN** a session with `layers: 1` shows a fight whose state has a `drip` at 4,3 with `dir` [1, 0], and the window
  starts at map cell 2,1
- **THEN** the map node's `ground` holds `[2, 2, "drip", seed, 1, 0, -1, -1]`, and its cells at column 2, row 2 hold
  no mark's tint

#### Scenario: An old client

- **WHEN** a session whose hello has no `layers` shows the same fight
- **THEN** the map node has no `ground` field and its cells hold the drip's tint

#### Scenario: The walk plays first

- **WHEN** a bleeding fighter's move is played in a `layers` session
- **THEN** the patch with the `play` holds no `ground` change, and the patch the motion's end brings holds the new
  drips

### Requirement: Marks drawn as shapes in the browser

The client SHALL draw a `ground` list as seeded shapes between each cell's background and its glyph, with FLOOR glyphs
under the shapes and every other glyph over them.

- **The shapes:**

  | Kind | Shape |
  |---|---|
  | `drip` | an ellipse along `dir` |
  | `spray` | a fan of droplets round `dir` |
  | `blood` | lobes |
  | `pool` | lobes with a darker rim |
  | `scorch` | a soft charred stain with streaks, flecks and ash, drawn once per origin as a radial burst |
  | `singe` | a small soft stain |

- **Deterministic:** the same mark SHALL be drawn the same way on every draw, reload and viewer.
- **Stacking:** marks SHALL stack in list order, newest on top, and a run of marks of one kind SHALL be drawn as one
  layer, so overlapping shapes of that run merge.
- **Opacity:** each layer SHALL be drawn at `mark_style.opacity` (blood × 0.92).
- **Raised cells:** each layer SHALL be cut away on the `raised` cells.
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

### Requirement: New marks arrive animated

The client SHALL animate a mark it hasn't drawn before on that node:
- blood spreads, and dries from `rgb(150,14,22)` to `rgb(78,8,12)` over 7 seconds;
- a pool grows over 2.4 seconds;
- a scorch with an origin flashes a glow, with sparks for up to 2.8 seconds, which also lights the fog over it.

A mark is identified by its kind, its map cell and its seed, so panning the window doesn't replay it. The marks
present at a node's first draw SHALL show fully arrived. The animations SHALL run whatever `prefers-reduced-motion`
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

#### Scenario: Reduced motion

- **WHEN** the browser reports `prefers-reduced-motion: reduce` and a patch adds a `scorch`
- **THEN** its glow and sparks play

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
