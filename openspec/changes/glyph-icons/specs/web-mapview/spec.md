## MODIFIED Requirements

### Requirement: Fighters with an icon drawn as it in the browser

A `layers` session's detail-view `Map` node SHALL carry `figures`: one `[col, row, size, key, icon, colour]` per
fighter with an `icon` whose footprint touches the window or the cell round it (`col, row` the footprint's top-left
in the node's cells, `size` its cells per side, `key` the fighter id, `colour` the colour their label would have),
`icons`: `{name: [[class, tag, attrs, dots], ...]}` for the names in `figures`, and `baselines`: `{name: baseline}`
(`icons.baseline()`). Every cell of such a fighter's footprint SHALL hold blank text, no LABEL flag and the FIGURE
flag (64), with the look their label's cell would have: the label's style
(the side colour faded by HP, dim when not standing, `reverse` for the actor, `underline` for a fighter the AI plays,
the dead body's grey) and that cell's background (the bleeding, burning, poisoned or held marker, a hit or crit
flash, the selection) applied to the whole footprint.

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
