## ADDED Requirements

### Requirement: Move previews drawn as lines in the browser

A `layers` session's detail-view `Map` node SHALL carry `paths`: a list of `{kind, cells}`, one per preview the board
shows: `move` (the cells from the mover's cell through each step of the path to the destination), `then` (from the
action cell through the move after the action) and `line` (the cell the action is used from and the throw's or shot's
line's last cell), in the node's own cells, a path sent whole even where it leaves the window; empty when the board
previews nothing. `mark_style` SHALL carry `paths: {move: "#d0dce8", then: "#9fd8a8", line: "#e0b050"}`. The node's
cells SHALL then hold none of those paths' `∙ ` marks; a push's arrow SHALL stay in the cells.

The client SHALL draw the paths on the map's over-canvas, above every glyph, `line` first and `move` last: each a dark
outline stroke and then a stroke in its colour, through the cells' centres in order; for `move` and `then` a dot on
each cell but the first and a ring on the last. A session without `layers` SHALL get no `paths`, and its cells, like
the terminal's, SHALL hold the `∙ ` marks as before.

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
