## ADDED Requirements

### Requirement: Scuffs at a wall

`marks.stain(before, after, outcome, command)` SHALL add a `scuff` mark, whatever the gore flag, where a blocking cell
stopped a fighter's forced move:

- for a `Pushed` with `blocked` over 0, on its `to` (else the fighter's cell), with `dir` the push's direction (from
  its `frm`, else from the pusher's cell);
- for a `Slid`, on its last cell, with `dir` its last step;

and only when the cell at that cell plus `dir` blocks, or, for a diagonal `dir`, the cell one step along x or the one
step along y does. A scuff SHALL carry `dir`, `seed` and `round` as every mark, and no `blood` or gore field; it SHALL
be kept in `fight.state`, replayed and undone as every mark. It SHALL be sent in the map's `ground` as every mark, its
`dir` in `dx, dy`. `map_text()` SHALL draw nothing for it (a cell's newest mark drawn is the newest of the other
kinds), and the flat web map SHALL draw nothing for it, gore on or off: only the 3D view draws it, on the wall
(web-map-3d).

#### Scenario: Shoved into the wall

- **WHEN** A pushes B from 3,2 toward a wall at 7,2, and B stops on 6,2 with `blocked` 1
- **THEN** the marks gain a `scuff` at 6,2 with `"dir": [1, 0]`

#### Scenario: Stopped by a fighter

- **WHEN** A pushes B toward 7,2, where C stands on open floor, and B stops on 6,2 with `blocked` 1
- **THEN** the marks gain no `scuff`

#### Scenario: Slid into the bar

- **WHEN** B slides from 2,4 over 3,4 to 4,4, and 5,4 is a blocking counter
- **THEN** the marks gain a `scuff` at 4,4 with `"dir": [1, 0]`

#### Scenario: Gore off

- **WHEN** the gore flag is off and A pushes B into the wall as above
- **THEN** the marks still gain the `scuff`

#### Scenario: Not on the floor

- **WHEN** cell 6,2 holds a `pool` and then a `scuff`
- **THEN** `map_text()` draws 6,2 with the pool's colour and glyph

#### Scenario: On the wire

- **WHEN** the state holds a `scuff` at 6,2 with `"dir": [1, 0]` and the map is built for a layers client
- **THEN** its ground entry has kind `scuff`, dx 1, dy 0 and ends with `{}`

#### Scenario: Undone

- **WHEN** the push that made the scuff is undone
- **THEN** the marks no longer hold it
