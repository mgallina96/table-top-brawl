## MODIFIED Requirements

### Requirement: Fighters with an icon drawn as it in the browser

A `layers` session's detail-view `Map` node SHALL carry `figures`: one `[col, row, size, key, icon, colour]` per
fighter with an `icon` whose footprint touches the window or the cell round it (`col, row` the footprint's top-left
in the node's cells, `size` its cells per side, `key` the fighter id, `colour` the colour their label would have),
and `icons`: `{name: [[class, tag, attrs, dots], ...]}` for the names in `figures`. Every cell of such a fighter's
footprint SHALL hold blank text and no LABEL flag, with the look their label's cell would have: the label's style
(the side colour faded by HP, dim when not standing, `reverse` for the actor, `underline` for a fighter the AI plays,
the dead body's grey) and that cell's background (the bleeding, burning, poisoned or held marker, a hit or crit
flash, the selection) applied to the whole footprint.

The client SHALL draw each figure as a mosaic of terminal characters, 8 across a cell and 4 lines down it, over the
footprint's top `4 × (size − 1) + 3` lines (ending at the bottom row's baseline), the icon's view box fitted in that
box keeping its aspect, bottom-aligned and centred across: each character a full block, a shade block (`▓ ▒ ░` at
78%, 55%, 32%), a quadrant block or a braille cell of 2 × 4 dots, chosen from the shapes as the design says (a shape
marked `dots`, a thin part or a ragged edge in braille), in each cell's ink scaled by the shading, over a black rim
at 60% 0.06 of a cell wide; under the paths' lines except on a path's first cell. When the footprint's cells carry
UNDERLINE, the client SHALL underline the bottom row only, across the footprint, where a glyph's underline goes. A
figure whose key is in `lying` SHALL be turned and fitted about its footprint's centre at the angle a lying label of
that key has, with the same tip-over and getting up, in the top-left cell's ink. A session without `layers` SHALL get
no `figures`, and its cells, like the terminal's, SHALL hold the label and `▒` as before.

#### Scenario: A dragon on the wire

- **WHEN** a `layers` session shows a huge fighter with `"icon": "dragon"` whose top-left is at map cell 4,3, the
  window starting at 2,1
- **THEN** `figures` holds `[2, 2, 3, id, "dragon", colour]`, `icons` holds `dragon`'s shapes with their `dots`, and
  the nine cells of the footprint hold blank text, no `▒` and no LABEL flag, each in the label's style

#### Scenario: An icon on a medium fighter

- **WHEN** a medium fighter has an icon
- **THEN** `figures` holds them with size 1 and their cell holds no label, in the label's style

#### Scenario: The active fighter reversed

- **WHEN** the huge fighter with an icon is the actor
- **THEN** all nine footprint cells carry the label's style with `reverse`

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

- **WHEN** the client draws a figure of a fixture icon (a `body` square from 10 to 90 with a `cut` circle of radius
  15 in its middle) on a 3 × 3 footprint of cells with a red ink
- **THEN** a character inside the square away from the circle is a full red rectangle, the circle's centre is the
  cell's background, and the bottom row below its baseline is the cell's background

#### Scenario: A shape in dots

- **WHEN** the fixture's square is marked `dots`
- **THEN** a point at a braille dot's centre inside it is the ink and a point midway between two dots is the cell's
  background

#### Scenario: Underlined on the bottom row

- **WHEN** the footprint's cells carry UNDERLINE
- **THEN** the underline is drawn across the bottom row at a glyph's underline position, and not on the rows above

#### Scenario: A figure lies down

- **WHEN** a figure's key goes into `lying` with side -1
- **THEN** 0.3 s later the figure is drawn turned -90° about its footprint's centre and fitted inside it
