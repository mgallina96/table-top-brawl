## MODIFIED Requirements

### Requirement: The component kit

The kit SHALL hold, as plain data: `Pane` (a border, a title and the panel key shown in it), `Row` and `Column`,
`Static` (Rich `Text`), `Button` (label, variant), `OptionList` (options with id, Rich label and disabled; the
highlighted index), `SelectionList` (as an option list, each option also selected or not), `Header` (title and
sub-title), `Footer` (the bindings it shows) and `Map` (the map's drawn Rich text, its cell width of two characters
or one in the overview, the offset of padding and rulers before its first cell, its tooltip, the animation to play,
focusable). Each component SHALL carry its layout as a subset of Textual CSS (`width`, `height`, `min-width`,
`max-width`, `margin`, `padding`, `align`, `text-align`, `dock`, `display`, `color`, `text-style`, `border`), which
the Textual adapter applies as styles. The Textual adapter SHALL draw a `Map` with a `MapView` over the presenter's
`MapState`.

#### Scenario: A pane's title

- **WHEN** the New menu's view is built
- **THEN** its list is a `Pane` with the title "New (m)" holding an `OptionList` whose options are New fight, New
  scenario, New tournament, New campaign and New world

#### Scenario: A map in Textual

- **WHEN** a presenter whose view holds a pane with a `Map` of `alley.json` runs under the Textual adapter and the map
  is focused and `right` is pressed
- **THEN** the `MapView` widget shows the presenter's drawn text with the cursor one shaded cell east, and the
  presenter's `MapState` has that cursor

### Requirement: The presenter harness

`tests/present.py` SHALL run a presenter with no Textual app at a size in cells: press keys, click a component (by id,
or at a cell through the layout engine's rectangles), press, release and move the mouse at a cell (with `shift`,
`ctrl` and `alt`) and turn the wheel, read the view and find a component by id, read a component's rectangle, read
the notifications and the message line, own the clock (advancing it runs a map's motion and its callouts' hold) and
the workers, and give each pushed screen's result back. A list's page SHALL be its laid-out height. A test on the
harness SHALL carry no `tui_*` marker.

#### Scenario: The New menu in the harness

- **WHEN** a test runs the start menu's home in the harness at 160×45 and presses `n`, `down`, `enter`
- **THEN** the harness's app exits with the start menu's choice for New scenario, and no Textual app was started

#### Scenario: The buttons centred, without Textual

- **WHEN** the home is laid out in the harness at 160×45
- **THEN** the New and Resume buttons' rectangles are centred under the title, as the Textual home draws them

#### Scenario: A motion on the harness's clock

- **WHEN** a presenter in the harness starts a motion of 0.15 seconds on its map and the clock is advanced by 0.2
- **THEN** the presenter has received `MotionDone` for its map

## ADDED Requirements

### Requirement: The map's events

A presenter SHALL learn what happens on its map through events: `MapPicked` (the map's id and the cell), `MapCleared`,
`FighterClicked` (a cell the cursor can't go to), `ZoneMarked` (the two corners), `CellHovered` (the cell, or None on
leaving) and `MotionDone`; and SHALL tell the map, before its view, the data `MapView`'s owner gives through
callbacks today: the shaded cells, the home cell, the actor's cell, the fighters' cells in order, and whether drags
mark a zone. A notice the map gives (a level that isn't there) SHALL reach the context's `notify` with its severity.

#### Scenario: Esc out of the detail view

- **WHEN** a presenter's focused map is in the detail view and `escape` is pressed
- **THEN** the presenter receives `MapCleared` for its map

#### Scenario: Esc out of the overview

- **WHEN** the map is in the overview and `escape` is pressed
- **THEN** the detail view is back and the presenter receives no `MapCleared`
