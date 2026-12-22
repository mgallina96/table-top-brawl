## MODIFIED Requirements

### Requirement: The map's events

A presenter SHALL learn what happens on its map through events: `MapPicked` (the map's id and the cell), `MapCleared`,
`FighterClicked` (a cell the cursor can't go to), `ZoneMarked` (the two corners), `CellHovered` (the cell, or None on
leaving) and `MotionDone`; and SHALL tell the map, before its view, the shaded cells, the home cell, the actor's cell, the fighters' cells in order, whether drags
mark a zone, and a cell it wants seen. It SHALL be told the cursor's cell (`MapState.cursor`) and SHALL NOT know the
window or the zoom. A notice the map gives (a level that isn't there) SHALL reach the context's `notify` with its severity.

#### Scenario: Esc on the map

- **WHEN** a presenter has a focused map and `escape` is pressed
- **THEN** the presenter receives `MapCleared` for its map

#### Scenario: The cursor told

- **WHEN** the client says the cursor is on the shaded cell (6, 2), then on (0, 0), which isn't shaded
- **THEN** the presenter's map has its cursor on (6, 2)

### Requirement: A map's own keys

A `Map` with `bindings` SHALL try them, while it has the focus, before `MAP_BINDINGS`, as a `MapView` subclass's
`BINDINGS` act before its base's: an owner binding SHALL run the presenter's action of that name, or the map's own
action when it is named `map.<action>` (the placers' `v` is `map.fit`), and a key it doesn't bind SHALL go on to
`MAP_BINDINGS`, then to the presenter. The footer, the keys screen and the manual's key reference SHALL list a map's
owner bindings as they list a `MapView` subclass's. A `Map` SHALL fill its content size with cells,
refitted by the client when that changes, the cursor kept in view; one with `keep_cursor` SHALL keep the cursor where it was
when the map loses the focus.

#### Scenario: The placer's z and v

- **WHEN** a presenter's focused map has the bindings `z` (the presenter's `zone`) and `v` (`map.fit`), and `z`
  then `v` are pressed
- **THEN** the presenter's `zone` action runs and the zoom doesn't change on `z`, and on `v` the whole map shows

#### Scenario: A fitted window

- **WHEN** a map of Night Alley (32×12) is laid out with a content size of 40×10 cells
- **THEN** its window is 20 cells wide and 10 high, with the cursor inside it

### Requirement: The kit's components

The kit SHALL hold, as plain data: `Pane` (a border, a title and the panel key shown in it), `Row` and `Column`,
`Grid` (children in a grid of columns), `Static` (Rich `Text`), `Button` (label, variant), `OptionList` (options with
id, Rich label, disabled and an optional tooltip; the highlighted index), `SelectionList` (as an option list, each
option also selected or not), `Input` (a value, a placeholder, `type` text or integer, an optional `max_length`, an
optional list of `suggestions` and an optional integer `valid_range`), `Select` (options, the value or blank, a
prompt, blank allowed or not), `Checkbox` (a label and a value, drawn as `Tick`), `Tree` (nodes with an id, a Rich
label, children, expanded or not; the cursor's node), `Tabs` (tab panes with an id and a label, the active one),
`Switcher` (children of which the current one is shown), `Collapsible` (a title, collapsed or not, its children),
`CodeEditor` (a text, its version, the tab behaviour, `soft_wrap`), `Header` (title and sub-title), `Footer` (the
bindings it shows) and `Map` (the drawn Rich text of the whole level, two characters a cell, the cell its text starts at, its tooltip, the animation to play, focusable, the owner's
`bindings`, the cell to look at). Any component MAY carry a tooltip and MAY ask to have its size reported. Each component SHALL
carry its layout as a subset of Textual CSS (`width`, `height`, `min-width`, `max-width`, `min-height`, `max-height`,
`margin`, `padding`, `align`, `content-align`, `text-align`, `dock`, `display`, `layout`, `grid-size`,
`grid-columns`, `grid-gutter`, `color`, `background`, `text-style`, `border`), which the layout engine and the renderer
read; the kit SHALL hold no component that a host fills with a widget of its own.

#### Scenario: A pane's title

- **WHEN** the New menu's view is built
- **THEN** its list is a `Pane` with the title "New (m)" holding an `OptionList` whose options are New fight, New
  scenario, New tournament, New campaign and New world

#### Scenario: A map on the web host

- **WHEN** a presenter whose view holds a pane with a `Map` of `alley.json` runs on the web host, the map is focused
  and `right` is pressed
- **THEN** the map region's patch shows the cursor one shaded cell east, and the presenter's `MapState` has that
  cursor
