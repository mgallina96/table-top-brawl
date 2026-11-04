## MODIFIED Requirements

### Requirement: The component kit

The kit SHALL hold, as plain data: `Pane` (a border, a title and the panel key shown in it), `Row` and `Column`,
`Grid` (children in a grid of columns), `Static` (Rich `Text`), `Button` (label, variant), `OptionList` (options with
id, Rich label and disabled; the highlighted index), `SelectionList` (as an option list, each option also selected or
not), `Input` (a value, a placeholder, and `type` text or integer), `Select` (options, the value or blank, a prompt,
blank allowed or not), `Checkbox` (a label and a value, drawn as `Tick`), `Tree` (nodes with an id, a Rich label,
children, expanded or not; the cursor's node), `Tabs` (tab panes with an id and a label, the active one), `Switcher`
(children of which the current one is shown), `Collapsible` (a title, collapsed or not, its children), `CodeEditor`
(a text, its version, the tab behaviour), `Native` (a name the Textual adapter fills with a native widget, a text the
web shows there), `Header` (title and sub-title), `Footer` (the bindings it shows) and `Map` (the map's drawn Rich
text, its cell width of two characters or one in the overview, the offset of padding and rulers before its first
cell, its tooltip, the animation to play, focusable). Any component MAY carry a tooltip. Each component SHALL carry
its layout as a subset of Textual CSS (`width`, `height`, `min-width`, `max-width`, `min-height`, `max-height`,
`margin`, `padding`, `align`, `content-align`, `text-align`, `dock`, `display`, `layout`, `grid-size`,
`grid-columns`, `grid-gutter`, `color`, `background`, `text-style`, `border`), which the Textual adapter applies as
styles. The Textual adapter SHALL draw a `Map` with a `MapView` over the presenter's `MapState`, a `CodeEditor` with a
`TextArea`, a `Tree` with a `Tree` whose nodes carry the kit's ids, and a `Native` with the widget its app registered
under that name, left as it is on redraws.

#### Scenario: A pane's title

- **WHEN** the New menu's view is built
- **THEN** its list is a `Pane` with the title "New (m)" holding an `OptionList` whose options are New fight, New
  scenario, New tournament, New campaign and New world

#### Scenario: A map in Textual

- **WHEN** a presenter whose view holds a pane with a `Map` of `alley.json` runs under the Textual adapter and the map
  is focused and `right` is pressed
- **THEN** the `MapView` widget shows the presenter's drawn text with the cursor one shaded cell east, and the
  presenter's `MapState` has that cursor

#### Scenario: A native widget kept

- **WHEN** a presenter whose view holds a `Native` named `probe` runs under the Textual adapter with a `probe` widget
  registered, the widget's text is changed by the app, and the presenter's view changes elsewhere
- **THEN** the same widget instance is still mounted with the app's text

### Requirement: The context a presenter is given

A presenter SHALL act on the world only through the context its host gives it: push a presenter's screen (with a
callback for its result), pop its own screen with a result, exit the app with a result, notify (a message, a severity
and an optional timeout in seconds), set the screen's message line, set and cancel a timer, run a worker (its result
coming back as an event; a worker run with progress is given a `post` function whose values come back as
`WorkerProgress` events, in order, before its result), and show the keys screen for its bindings. The Textual adapter,
the web host and the harness SHALL all provide every one of them.

#### Scenario: A screen's result

- **WHEN** the home presenter pushes the setting picker and the picker pops with the setting `base`
- **THEN** the home's callback receives `base`, and the home's setting line reads "setting: Base"

#### Scenario: Progress before the result

- **WHEN** a presenter runs a worker with progress that posts 1, then 2, and returns 3
- **THEN** the presenter receives `WorkerProgress` with 1, then with 2, then `WorkerDone` with 3

### Requirement: Keys go where Textual sends them

A key SHALL go first to the focused component's own behaviour, then to the bindings scoped to the panes that hold the
focused component (the innermost first, as a Textual widget's `BINDINGS` act while the focus is inside it), then to
the presenter's bindings, then to the app's (`ctrl+q`, `?`); a text field SHALL take every printable key before any
binding sees it. Tab and shift+Tab SHALL move the focus through the focusable components in the order of the view. A
`PANELS` row's key SHALL focus that pane's widget, and one whose pane isn't shown SHALL notify "The <title> pane isn't
shown now". Esc in a text field SHALL move the focus to the pane that holds it.

#### Scenario: Focusing the details

- **WHEN** the New menu is shown with the list focused and `d` is pressed
- **THEN** the Details pane has the focus, and `m` gives it back to the list

#### Scenario: A letter in a text field

- **WHEN** a presenter with a text field focused and a binding on `q` gets `q`
- **THEN** the field's value ends with "q" and the binding doesn't run

#### Scenario: A binding scoped to the tree's pane

- **WHEN** the editor's tree has the focus on Pete Rammer and `m` is pressed, then the JSON text takes the focus and
  `m` is typed
- **THEN** after the first `m` Pete Rammer is marked; the second `m` goes into the text and marks nothing

### Requirement: The presenter harness

`tests/present.py` SHALL run a presenter with no Textual app at a size in cells: press keys, click a component (by id,
or at a cell through the layout engine's rectangles), press, release and move the mouse at a cell (with `shift`,
`ctrl` and `alt`) and turn the wheel, set a field's value, pick a choice's option, move a tree's cursor to a node by
id, edit a code editor's text as the client's edits do, read the view and find a component by id, read a component's
rectangle, read the notifications and the message line, own the clock (advancing it runs a map's motion and its
callouts' hold) and the workers (each worker's posted progress delivered before its result), and give each pushed
screen's result back. A list's page SHALL be its laid-out height. A test on the harness SHALL carry no `tui_*` marker.

#### Scenario: The New menu in the harness

- **WHEN** a test runs the start menu's home in the harness at 160×45 and presses `n`, `down`, `enter`
- **THEN** the harness's app exits with the start menu's choice for New scenario, and no Textual app was started

#### Scenario: The buttons centred, without Textual

- **WHEN** the home is laid out in the harness at 160×45
- **THEN** the New and Resume buttons' rectangles are centred under the title, as the Textual home draws them

#### Scenario: A motion on the harness's clock

- **WHEN** a presenter in the harness starts a motion of 0.15 seconds on its map and the clock is advanced by 0.2
- **THEN** the presenter has received `MotionDone` for its map

#### Scenario: The editor in the harness

- **WHEN** a test runs the editor presenter on the fixture data in the harness at 200×50, moves the tree's cursor to
  the haymaker and sets its `cost` field to "4"
- **THEN** the haymaker's `cost` is 4, the common file is unsaved, and no Textual app was started

## ADDED Requirements

### Requirement: The editor's components behave as Textual's

The kit's `Tree`, `Collapsible` and `Tabs` SHALL carry their behaviour in Python, equal to Textual's for the same
keys and clicks: a tree's keys as Textual's `Tree.BINDINGS` has them (the cursor moving over the shown nodes, a node
opened and closed, the cursor to a parent or a sibling), a click on a node moving the cursor and on its arrow toggling
it; a collapsible's title toggling it on `enter` and on a click; tabs changing on `left` and `right` when the tab bar
has the focus and on a click on a tab. An integer `Input` SHALL refuse what Textual's integer `Input` refuses. A
parity test SHALL drive Textual's widget and the kit's behaviour with the same keys and find the same cursor, open
nodes, collapsed state, active tab or value after each one.

#### Scenario: Forty nodes, two closed

- **WHEN** a tree of three groups (the second closed) holding forty nodes gets `down` ×5, `space`, `down` ×3,
  `shift+up`, `enter`, `up` in Textual and in the kit
- **THEN** after each key the cursor's node and the open nodes are the same in both

#### Scenario: Letters in a number

- **WHEN** an integer field gets `1`, `a`, `-`, `2` in Textual and in the kit
- **THEN** after each key the value is the same in both, ending "12"
