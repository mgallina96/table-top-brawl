## MODIFIED Requirements

### Requirement: Presenters own a screen, free of Textual and the web

A screen SHALL keep its state, its keys and what it shows in a `Presenter` of `fights.present`: `BINDINGS` and
`PANELS` as data, `view()` returning a tree of kit components (each with an id), and `handle(event)` for every key,
click, highlight, selection, timer and finished worker. The package `fights.present` SHALL import neither Textual, nor
`fights.web`, nor the entry-point modules `fights.fight` and `fights.editor` (which serve their programs on the web
host), lazily or under `TYPE_CHECKING` either, and the engine SHALL import nothing of it (`tests/test_layout.py`, and
a fresh interpreter importing every module of `fights.present` with no `fights.web` module loaded).

#### Scenario: A presenter that imports Textual

- **WHEN** a module of `fights.present` imports `textual`
- **THEN** `tests/test_layout.py` fails naming that module

#### Scenario: Textual through the back door

- **WHEN** a module of `fights.present` imports `fights.fight` inside a function
- **THEN** `tests/test_layout.py` fails naming that module and `fights.fight`

### Requirement: Behaviours equal to Textual's

The kit's interactive components SHALL carry their own behaviour in Python, equal to Textual's for the same keys:
an option list's `up`, `down`, `home`, `end`, `pageup` and `pagedown` (disabled options skipped; `up` and `down` wrap round the list as Textual's do, the page keys stop at the ends), `enter`
selecting the highlighted option; a selection list's `space` toggling the highlighted option; a button's `enter`
pressing it. A behaviour test SHALL drive the kit's behaviour with the keys a parity test once gave Textual's
widget and find, after each one, the highlight and selection frozen from Textual in `tests/__snapshots__/` before
Textual was removed.

#### Scenario: Thirty options, one disabled

- **WHEN** an option list of 30 options whose third is disabled gets `down`, `down`, `pagedown`, `end`, `up`, `home`,
  `up` in a pane 10 lines high
- **THEN** after each key the highlighted index equals the frozen trace's, and the third option is never highlighted

#### Scenario: Ticking a fighter

- **WHEN** a selection list of three fighters gets `down`, `space`, `space`, `down`, `space`
- **THEN** after each key the selected ids equal the frozen trace's, ending with the third fighter selected only

### Requirement: The new components behave as Textual's

The kit's `Select`, `Checkbox`, `Log` and `Selector` SHALL carry their own behaviour in Python, equal to the Textual widget the
adapter drew them with for the same keys and clicks: a select's `enter`, `space` or a click opening it, the list's
keys moving in it, `enter` or a click picking (a `Changed` with the value) and `escape` closing it unchanged; a
checkbox's `enter`, `space` or a click toggling it (`Changed`); a log scrolled by the wheel and the page keys when
focused, following the newest line only at the bottom, and a mouse press and drag selecting text without taking the
focus; a selector's `left` and `right` stepping round its items and a click on its left half stepping back, on its
right half on (`Changed` with the item's id). A behaviour test SHALL drive the kit's behaviour with the
input a parity test once gave the widget and find, after each step, the value, selection or scroll frozen from Textual in
`tests/__snapshots__/`.

#### Scenario: Picking a lethality

- **WHEN** a select of `unconscious`, `down` and `dead` with `down` chosen gets `enter`, `down`, `enter`
- **THEN** after each key the open state and the value equal the frozen trace's, ending closed on `dead`

#### Scenario: The selector's halves

- **WHEN** a selector of four targets on the first gets a click on its right half, then `right`, then a click on its
  left half
- **THEN** after each the current index equals the frozen trace's: 1, 2, then 1

#### Scenario: A log scrolled up holds its place

- **WHEN** a log of 40 lines 10 rows high is scrolled up 5 lines and 3 lines are written
- **THEN** the scroll offset equals the frozen trace's and is where it was, and once scrolled back to the bottom a new line
  keeps it at the bottom

### Requirement: The editor's components behave as Textual's

The kit's `Tree`, `Collapsible`, `Tabs`, `Input` and `OptionList` SHALL carry their behaviour in Python, equal to
Textual's for the same keys, typing and mouse: a tree's keys as Textual's `Tree.BINDINGS` has them (the cursor moving
over the shown nodes, a node opened and closed, the cursor to a parent or a sibling), a click on a node moving the
cursor and on its arrow toggling it; a collapsible's title toggling it on `enter` and on a click; tabs changing on
`left` and `right` when the tab bar has the focus and on a click on a tab. An integer `Input` SHALL refuse what
Textual's integer `Input` refuses; an `Input` with `max_length` SHALL refuse a character past it; an `Input` with
suggestions SHALL show the rest of the first suggestion that starts with its value, ignoring case, dim after the
cursor, and `right` at the end of the value SHALL take it; an `Input` with a `valid_range` SHALL be drawn invalid while
its value is a number outside it, as Textual draws a failed `Integer` validator, and SHALL report its value with
whether it is valid; an option's tooltip SHALL be shown while the mouse is over its row. A behaviour test SHALL drive
the kit's behaviour with the keys a parity test once gave Textual's widget and find, after each one, the cursor, open
nodes, collapsed state, active tab, value, suggestion or validity frozen from Textual in `tests/__snapshots__/`.

#### Scenario: Forty nodes, two closed

- **WHEN** a tree of three groups (the second closed) holding forty nodes gets `down` ×5, `space`, `down` ×3,
  `shift+up`, `enter`, `up`
- **THEN** after each key the cursor's node and the open nodes equal the frozen trace's

#### Scenario: Letters in a number

- **WHEN** an integer field gets `1`, `a`, `-`, `2`
- **THEN** after each key the value equals the frozen trace's, ending "12"

#### Scenario: A suggestion taken

- **WHEN** a field suggesting `players` and `dogs` gets `d`, `backspace`, `p`, `l`, then `right`
- **THEN** after each key the value and the suggestion shown equal the frozen trace's ("ogs" after `d`, none once it is
  empty, "ayers" after `pl`), and after `right` the value is "players"

#### Scenario: Two characters at most

- **WHEN** a field with `max_length` 2 gets `#`, `#`, `#`
- **THEN** its value is "##", the third key refused

#### Scenario: Out of range

- **WHEN** a field of `valid_range` 0 to 10 gets `1`, `1`
- **THEN** after `1` it is valid and after the second `1` it is invalid, and the presenter's `Changed` for "11"
  says so

#### Scenario: A row's tooltip

- **WHEN** the mouse moves over the third row of an option list whose rows carry the tooltips `a.json`, `b.json`,
  `c.json`, then off the rows
- **THEN** the tooltip "c.json" is shown, then none

### Requirement: The world's components behave as Textual's

The kit SHALL also hold: a focusable `Static` (`focusable`), bindings scoped to a component (`bindings`, answered while
it or a component inside it has the focus, after its own behaviour and before the presenter's bindings, as a Textual
widget's `BINDINGS`), a tooltip on any component (shown on hover as Textual shows a widget's), `compact` on `Input`
and `Button`, an `Input` of integers (`type="integer"`, taking only what Textual's integer `Input` takes), and the
event `Submitted` (Enter in a text field, with its value). A presenter's binding filter (`binding_live()`) SHALL say
which of its bindings are live now, for the router, the footer and the keys screen, as Textual's `check_action()`
did. A behaviour test SHALL drive each of them in the kit with the input a parity test once gave Textual and find, after
each step, the focus, value and result frozen from Textual in `tests/__snapshots__/`; the web renderer SHALL draw them.

#### Scenario: The world map's arrows

- **WHEN** the world screen of Ashford has the map focused and `right` is pressed, then `p` and `left`
- **THEN** after `right` the cursor is one cell east; after `p` and `left` the party list has the focus and
  the cursor hasn't moved

#### Scenario: Enter in a field

- **WHEN** the save-as name has "docks" typed and Enter is pressed
- **THEN** the kit reports `Submitted` with "docks" and no binding on `enter` runs

#### Scenario: Only digits

- **WHEN** the count screen's integer field holding "3" gets `backspace`, `x`, `2`
- **THEN** the value is "2"

#### Scenario: The DM view's keys only in the DM view

- **WHEN** the world screen is in the player view and `M` is pressed, then `D` and `M`
- **THEN** the first `M` does nothing and isn't in the footer; after `D` the DM menu opens

### Requirement: The context a presenter is given

A presenter SHALL act on the world only through the context its host gives it: push a presenter's screen (with a
callback for its result), pop its own screen with a result, exit the app with a result, notify (a message, a severity
and an optional timeout in seconds), set the screen's message line, set and cancel a timer, run a worker (its result
coming back as an event; a worker run with progress is given a `post` function whose values come back as
`WorkerProgress` events, in order, before its result), and show the keys screen for its bindings. The web host and the
harness SHALL both provide every one of them.

#### Scenario: A screen's result

- **WHEN** the home presenter pushes the setting picker and the picker pops with the setting `base`
- **THEN** the home's callback receives `base`, and the home's setting line reads "setting: Base"

#### Scenario: Progress before the result

- **WHEN** a presenter runs a worker with progress that posts 1, then 2, and returns 3
- **THEN** the presenter receives `WorkerProgress` with 1, then with 2, then `WorkerDone` with 3

### Requirement: Watching files through the context

A presenter SHALL be able to ask its host to watch files (`watch(paths, name)`, `unwatch(name)`) and SHALL get a
`FilesChanged(name)` event when the size or modification time of one of them changed since it last looked. The
web host SHALL look once a second for all its sessions and, after any
session's event, at that session's watched files at once, telling every session watching them; the harness SHALL look
after every event and on every advance of its clock.

#### Scenario: A file written in the harness

- **WHEN** a presenter in the harness watches `chronicle.commands` as "chronicle", a line is appended to it and the
  clock is advanced 0.1 seconds
- **THEN** the presenter has received one `FilesChanged("chronicle")`, and none on the next advance with no write

#### Scenario: From one session to another

- **WHEN** two sessions of one web host watch one chronicle's log and the first session's key appends an entry
- **THEN** the second session receives `FilesChanged` before the host takes its next message, with no timer elapsed

### Requirement: A session's tab comes and goes

The web host SHALL send a session's presenters `Attached(False)` when the last tab connected to the session disconnects
and `Attached(True)` when a tab connects to it again, and the harness sends either when the test says so.

#### Scenario: A tab gone and back

- **WHEN** a session's only tab disconnects and reconnects with the session's id
- **THEN** the presenter on top receives `Attached(False)`, then `Attached(True)`, and the tab is drawn as it was

### Requirement: Sizes and scrolling through the context

A component that asks for its size SHALL give the presenter `Sized` with its id and its content width and height
after a layout that changed them (the web host and the harness from the layout engine's rectangles), and a host SHALL lay a view out at most twice for one event. The context SHALL offer
`scroll_to(id, top)`, scrolling the component into view in the scroll pane that holds it (at the top when `top`), as
Textual's `scroll_to_widget()` did, and a component taking the focus SHALL be scrolled into view as Textual scrolled
it.

#### Scenario: Beside, then above

- **WHEN** a presenter shows its placer beside its list while its form is 120 cells wide and above it otherwise, and
  the form is laid out 140 wide, then 100 wide
- **THEN** the presenter receives `Sized` for the form with 140, then with 100, and the placer is beside the list,
  then above it, each after one event

#### Scenario: The placer scrolled to the top

- **WHEN** a presenter's scroll pane holds forty rows above its placer and the presenter calls `scroll_to` on the
  placer with `top`
- **THEN** the placer's first row is the pane's first shown row, in the harness and on the web host

## REMOVED Requirements

### Requirement: The component kit

**Reason**: Its text bound the kit to the Textual adapter (the styles the adapter applied, the widgets it drew a `Map`, a `CodeEditor`, a `Tree` and an `Input` with) and two of its scenarios ran under the adapter; the adapter is deleted.

**Migration**: "The kit's components" (below) holds the same components and style subset, read by the layout engine and the renderer.

### Requirement: The Textual adapter

**Reason**: `PresenterScreen`, `PresenterApp` and `run_flow()` drew presenters with Textual's widgets so the Textual
apps could run on the same logic until the cut-over; the cut-over deletes Textual and `src/fights/ui/` with it.

**Migration**: The web host (`src/fights/web/host.py`) is the one host of a presenter, the harness (`tests/present.py`)
the one for tests. A program's flow is run by `fights.present.loop.PlayLoop` on the host.

### Requirement: The start menu runs on presenters, as before

**Reason**: It held the Textual start menu, drawn by the adapter, to the `fight-screen` start-menu requirements and
its two shots; the Textual start menu is deleted.

**Migration**: The start menu's behaviour stays under the `fight-screen` start-menu requirements and `web-shell`'s The
start menu in the browser; its shots `start-menu` and `start-resume` are taken from the browser (`user-docs`).

### Requirement: Running the editor from a screen

**Reason**: It described the Textual adapter suspending the app and the web host's console; the adapter is gone and the editor is a web program that needs no console.

**Migration**: "The editor launched from a screen" (below).

## ADDED Requirements

### Requirement: The editor launched from a screen

A presenter SHALL run the editor (a child `python -m fights.editor` with its arguments) through its context
(`launch(argv)`), which SHALL say whether the screen waited for it: the web host SHALL start it as a detached child,
which serves the editor and opens its own tab, and answer that it didn't wait; the harness SHALL hand the arguments
to a fake launcher and answer as the test sets it.

#### Scenario: The web doesn't wait

- **WHEN** the world screen on the web host launches the editor with `--open world:Ashford`, the process start faked
- **THEN** the child was started with `-m fights.editor --open world:Ashford` and the setting, and `launch()` answers
  that it didn't wait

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
bindings it shows) and `Map` (the map's drawn Rich text, its cell width of two characters or one in the overview, the
offset of padding and rulers before its first cell, its tooltip, the animation to play, focusable, the owner's
`bindings`, and `fit`). Any component MAY carry a tooltip and MAY ask to have its size reported. Each component SHALL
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
