## ADDED Requirements

### Requirement: Fighters with an icon drawn as it in the browser

A `layers` session's detail-view `Map` node SHALL carry `figures`: one `[col, row, size, key, icon, colour]` per
fighter with an `icon` whose footprint touches the window or the cell round it (`col, row` the footprint's top-left
in the node's cells, `size` its cells per side, `key` the fighter id, `colour` the colour their label would have),
and `icons`: `{name: [[class, tag, attrs], ...]}` for the names in `figures`. The cells of such a fighter's footprint
SHALL hold no label and no `▒` (what lies under them shows) and no LABEL flag, and keep their background (a marker,
the selection, a flash); the active fighter's footprint cells SHALL be tinted with their colour at 25%.

The client SHALL draw each figure over its footprint, scaled from 100 units to 94% of the footprint's box and centred:
first a rim (the `body` shapes filled and stroked in black, twice the move paths' rim wide in device pixels, the rim
drawn at 60% as one layer), then the `body` shapes in `colour`, `shade` at 30% black, `line` strokes at 35% black,
`cut` in the floor's dark; under the paths' lines except on a path's first cell. A figure whose key is in `lying`
SHALL be turned and fitted about its footprint's centre at the angle a lying label of that key has, with the same
tip-over and getting up. A session without `layers` SHALL get no `figures`, and its cells, like the terminal's,
SHALL hold the label and `▒` as before.

#### Scenario: A dragon on the wire

- **WHEN** a `layers` session shows a huge fighter with `"icon": "dragon"` whose top-left is at map cell 4,3, the
  window starting at 2,1
- **THEN** `figures` holds `[2, 2, 3, id, "dragon", colour]`, `icons` holds `dragon`'s shapes, and the nine cells of
  the footprint hold no label, no `▒` and no LABEL flag

#### Scenario: An icon on a medium fighter

- **WHEN** a medium fighter has an icon
- **THEN** `figures` holds them with size 1 and their cell holds no label

#### Scenario: The active fighter tinted

- **WHEN** the fighter with an icon is the actor
- **THEN** their footprint cells' background is their colour at 25% over the cell's own

#### Scenario: An old client

- **WHEN** a session without `layers` shows a fighter with an icon
- **THEN** the node has no `figures` and their cells hold their label and `▒`

#### Scenario: Drawn on the canvas

- **WHEN** the client draws a figure of a fixture icon (a `body` square with a `cut` circle in its middle) on a 3×3
  footprint
- **THEN** the footprint's centre is the floor's dark, a point inside the square is the figure's colour, the square's
  edge is darkened by the rim, and a point outside the 94% box is the floor

#### Scenario: A figure lies down

- **WHEN** a figure's key goes into `lying` with side -1
- **THEN** 0.3 s later the figure is drawn turned -90° about its footprint's centre and fitted inside it
