# ui-presenters Specification

## Purpose
Presenters: a screen's state, keys and view in Python, free of Textual and the web; the component kit and its
behaviours held equal to Textual's; key routing and focus; the context; the Textual adapter and the test harness.
## Requirements
### Requirement: Presenters own a screen, free of Textual and the web

A screen moved onto presenters SHALL keep its state, its keys and what it shows in a `Presenter` of `fights.present`:
`BINDINGS` and `PANELS` as data, `view()` returning a tree of kit components (each with an id), and `handle(event)`
for every key, click, highlight, selection, timer and finished worker. The package `fights.present` SHALL import
neither Textual, nor `fights.ui`, nor `fights.web`, nor any module that loads them (`fights.fight` included), and the
engine SHALL import nothing of it (`tests/test_layout.py`, and a fresh interpreter importing every module of
`fights.present` with no `textual` module loaded).

#### Scenario: A presenter that imports Textual

- **WHEN** a module of `fights.present` imports `textual`
- **THEN** `tests/test_layout.py` fails naming that module

#### Scenario: Textual through the back door

- **WHEN** a module of `fights.present` imports `fights.fight`
- **THEN** the fresh-interpreter test fails, naming the `textual` modules that got loaded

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

### Requirement: The component kit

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
`grid-columns`, `grid-gutter`, `color`, `background`, `text-style`, `border`), which the Textual adapter applies as
styles. The Textual adapter SHALL draw a `Map` with a `MapView` over the presenter's `MapState` (with the owner's
bindings before `MapView`'s), a `CodeEditor` with a `TextArea` (soft-wrapped when `soft_wrap` is set), a `Tree`
with a `Tree` whose nodes carry the kit's ids, and an `Input` with Textual's `max_length`, `SuggestFromList`
(case-insensitive) and `Integer` validator for its options; the kit SHALL hold no component that a host fills with
a widget of its own.

#### Scenario: A pane's title

- **WHEN** the New menu's view is built
- **THEN** its list is a `Pane` with the title "New (m)" holding an `OptionList` whose options are New fight, New
  scenario, New tournament, New campaign and New world

#### Scenario: A map in Textual

- **WHEN** a presenter whose view holds a pane with a `Map` of `alley.json` runs under the Textual adapter and the map
  is focused and `right` is pressed
- **THEN** the `MapView` widget shows the presenter's drawn text with the cursor one shaded cell east, and the
  presenter's `MapState` has that cursor

#### Scenario: An input's options in Textual

- **WHEN** a presenter's view holds an `Input` with `max_length` 2, the suggestions `players` and `dogs` and the
  `valid_range` 0 to 10, and it runs under the Textual adapter
- **THEN** the Textual `Input` has `max_length` 2, a `SuggestFromList` of `players` and `dogs` that ignores case, and
  an `Integer` validator from 0 to 10

#### Scenario: A wrapping briefing in Textual

- **WHEN** a presenter's view holds a `CodeEditor` with `soft_wrap` and it runs under the Textual adapter
- **THEN** the Textual `TextArea` has `soft_wrap` set, and a line longer than its width is shown on two rows

#### Scenario: No native slot

- **WHEN** the kit's components are listed (`fights.present.kit`)
- **THEN** none is `Native`, and the Textual adapter has no registry of native widgets

### Requirement: Behaviours equal to Textual's

The kit's interactive components SHALL carry their own behaviour in Python, equal to Textual's for the same keys:
an option list's `up`, `down`, `home`, `end`, `pageup` and `pagedown` (disabled options skipped; `up` and `down` wrap round the list as Textual's do, the page keys stop at the ends), `enter`
selecting the highlighted option; a selection list's `space` toggling the highlighted option; a button's `enter`
pressing it. A parity test SHALL drive Textual's widget and the kit's behaviour with the same keys and find the same
highlight and selection after each one.

#### Scenario: Thirty options, one disabled

- **WHEN** an option list of 30 options whose third is disabled gets `down`, `down`, `pagedown`, `end`, `up`, `home`
  in a pane 10 lines high, in Textual and in the kit
- **THEN** after each key the highlighted index is the same in both, and the third option is never highlighted

#### Scenario: Ticking a fighter

- **WHEN** a selection list of three fighters gets `down`, `space`, `space`, `down`, `space` in Textual and in the kit
- **THEN** after each key the selected ids are the same in both, ending with the third fighter selected only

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

### Requirement: Timers and workers through the context

A presenter SHALL set timers and run workers only through its context. In the harness the clock SHALL move only
when the test advances it, and a worker SHALL run when the test lets it, its result arriving as an event.

#### Scenario: A timer that falls due

- **WHEN** a presenter sets a timer of 2 seconds and the harness advances 1.9 seconds, then 0.1
- **THEN** the timer's event arrives after the second advance only

### Requirement: The Textual adapter

`PresenterScreen` and `PresenterApp` SHALL draw a presenter with Textual's native widgets (one per kit component,
by id), apply each component's layout as styles, forward the widgets' events and the keys to the presenter, and
redraw from its view after each event, changing only the widgets whose component changed. A native Textual app SHALL
be able to push a `PresenterScreen` and get its result.

#### Scenario: The highlight follows the presenter

- **WHEN** the start menu runs in Textual, Resume is opened and `down` is pressed
- **THEN** the Textual list's highlighted option is the presenter's highlighted option, the second run

### Requirement: The presenter harness

`tests/present.py` SHALL run a presenter with no Textual app and no layout at a window size in cells: press keys,
click a component by id (with an option's index, a tree node's id or a tab's id), press, release and move the mouse
and turn the wheel on a map at a place on its text (with `shift`, `ctrl` and `alt`), set a field's value, pick a
choice's option, move a tree's cursor to a node by id, edit a code editor's text as the client's edits do, report a
component's size as the browser would (`report(id, w, h)`), read the view and find a component by id, read the
notifications and the message line, own the clock (advancing it runs a map's motion and its callouts' hold) and the
workers (each worker's posted progress delivered before its result), and give each pushed screen's result back. A
list's page SHALL be its reported height, else 10. A test on the harness SHALL carry no `tui_*` marker.

#### Scenario: The New menu in the harness

- **WHEN** a test runs the start menu's home in the harness at 160×45 and presses `n`, `down`, `enter`
- **THEN** the harness's app exits with the start menu's choice for New scenario, and no Textual app was started

#### Scenario: A click by id

- **WHEN** a test runs the home in the harness and clicks `home-resume`
- **THEN** the Resume screen is pushed, as a click on the Resume button does in Textual

#### Scenario: A motion on the harness's clock

- **WHEN** a presenter in the harness starts a motion of 0.15 seconds on its map and the clock is advanced by 0.2
- **THEN** the presenter has received `MotionDone` for its map

#### Scenario: The editor in the harness

- **WHEN** a test runs the editor presenter on the fixture data in the harness at 200×50, moves the tree's cursor to
  the haymaker and sets its `cost` field to "4"
- **THEN** the haymaker's `cost` is 4, the common file is unsaved, and no Textual app was started

### Requirement: The start menu runs on presenters, as before

The start menu SHALL run on presenters through the Textual adapter, with every key, message and result of the
`fight-screen` start-menu requirements unchanged: the home, the New and Resume lists, the setting picker, the fighter
picker, the tournament, campaign and world pickers, and the Load screen it opens with `l` on a chronicle. The manual's
`start-menu` and `start-resume` screenshots, shot again, SHALL be the same as before the change (their generated ids
aside).

#### Scenario: Nothing to resume

- **WHEN** the home is shown with no saved run and `r` is pressed
- **THEN** the message line reads "nothing to resume yet" and the home stays

#### Scenario: The same pictures

- **WHEN** `docs/manual/screenshots.py --only start-menu start-resume` runs after the change
- **THEN** both SVGs equal the committed ones once their generated ids are normalised

#### Scenario: A chronicle's saves from the start menu

- **WHEN** Resume is open on a chronicle with a quick-save, `l` is pressed and then Esc
- **THEN** the Load screen listed the quick-save, and after Esc the Resume list is back with the chronicle still
  highlighted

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

### Requirement: The new components behave as Textual's

The kit's `Select`, `Checkbox`, `Log` and `Selector` SHALL carry their own behaviour in Python, equal to the widget the
adapter draws them with for the same keys and clicks: a select's `enter`, `space` or a click opening it, the list's
keys moving in it, `enter` or a click picking (a `Changed` with the value) and `escape` closing it unchanged; a
checkbox's `enter`, `space` or a click toggling it (`Changed`); a log scrolled by the wheel and the page keys when
focused, following the newest line only at the bottom, and a mouse press and drag selecting text without taking the
focus; a selector's `left` and `right` stepping round its items and a click on its left half stepping back, on its
right half on (`Changed` with the item's id). A parity test SHALL drive each widget and the kit's behaviour with the
same input and find the same value, selection or scroll after each step.

#### Scenario: Picking a lethality

- **WHEN** a select of `unconscious`, `down` and `dead` with `down` chosen gets `enter`, `down`, `enter` in Textual and
  in the kit
- **THEN** after each key the open state and the value are the same in both, ending closed on `dead`

#### Scenario: The selector's halves

- **WHEN** a selector of four targets on the first gets a click on its right half, then `right`, then a click on its
  left half, in Textual and in the kit
- **THEN** after each the current index is the same in both: 1, 2, then 1

#### Scenario: A log scrolled up holds its place

- **WHEN** a log of 40 lines 10 rows high is scrolled up 5 lines and 3 lines are written, in Textual and in the kit
- **THEN** the scroll offset is the same in both and is where it was, and once scrolled back to the bottom a new line
  keeps it at the bottom

### Requirement: A program goes on after a screen ends

A `Program` SHALL be able to say what follows when its last screen exits (`next(value)`: a presenter to show, or None
to end the program), so one tab can play the start menu, what it chose, and the menu again. A run of several screens
(a tournament's bracket and matches, a campaign's party picker, campaign screen and steps) SHALL be a flow with
`first()` and `next(value)` of its own, which the program hands over to until it gives None and then takes the screen
back. The web host SHALL ask the program on every exit; the Textual hosts SHALL keep running one app per screen as
before, a flow's screens included (a fight presenter in its fight app, any other presenter in a presenter app).

#### Scenario: From the menu to a fight and back

- **WHEN** the play loop's start menu exits with a fight's choice of two sheets on `alley.json`, and that fight exits
- **THEN** the loop gives the fight's presenter, then the start menu's home with its resume list read again

#### Scenario: From the menu to a cup and back

- **WHEN** the play loop's start menu exits with the Back Alley Cup's choice, the bracket exits with "play", the match
  exits with "bracket", and the bracket exits with None
- **THEN** the loop gives the bracket, the first semifinal's `MatchFight`, the bracket again, then the start menu's
  home with the cup at the top of its resume list

#### Scenario: The same flow in Textual

- **WHEN** `fight --tournament "Back Alley Cup"` runs in the terminal with scripted apps, Enter on the bracket and
  ctrl+q on the match
- **THEN** the apps run are a `TournamentApp` then a `MatchApp`, each over the presenter the tournament's flow gave

### Requirement: The world's components behave as Textual's

The kit SHALL also hold: a focusable `Static` (`focusable`), bindings scoped to a component (`bindings`, answered while
it or a component inside it has the focus, after its own behaviour and before the presenter's bindings, as a Textual
widget's `BINDINGS`), a tooltip on any component (shown on hover as Textual shows a widget's), `compact` on `Input`
and `Button`, an `Input` of integers (`type="integer"`, taking only what Textual's integer `Input` takes), and the
event `Submitted` (Enter in a text field, with its value). A presenter's binding filter (`binding_live()`) SHALL say
which of its bindings are live now, for the router, the footer and the keys screen, as Textual's `check_action()`
does. A parity test SHALL drive each of them in Textual and in the kit with the same input and find the same focus,
value and result after each step; the Textual adapter and the web renderer SHALL draw them.

#### Scenario: The world map's arrows

- **WHEN** the world screen of Ashford has the map focused and `right` is pressed, then `p` and `left`, in Textual and
  in the kit
- **THEN** after `right` the cursor is one cell east in both; after `p` and `left` the party list has the focus and
  the cursor hasn't moved in either

#### Scenario: Enter in a field

- **WHEN** the save-as name has "docks" typed and Enter is pressed, in Textual and in the kit
- **THEN** both report `Submitted` with "docks" and no binding on `enter` runs

#### Scenario: Only digits

- **WHEN** the count screen's integer field holding "3" gets `backspace`, `x`, `2`, in Textual and in the kit
- **THEN** the value is "2" in both

#### Scenario: The DM view's keys only in the DM view

- **WHEN** the world screen is in the player view and `M` is pressed, then `D` and `M`
- **THEN** the first `M` does nothing and isn't in the footer; after `D` the DM menu opens

### Requirement: Watching files through the context

A presenter SHALL be able to ask its host to watch files (`watch(paths, name)`, `unwatch(name)`) and SHALL get a
`FilesChanged(name)` event when the size or modification time of one of them changed since it last looked. The
Textual adapter SHALL look every second; the web host SHALL look once a second for all its sessions and, after any
session's event, at that session's watched files at once, telling every session watching them; the harness SHALL look
after every event and on every advance of its clock.

#### Scenario: A file written in the harness

- **WHEN** a presenter in the harness watches `chronicle.commands` as "chronicle", a line is appended to it and the
  clock is advanced 0.1 seconds
- **THEN** the presenter has received one `FilesChanged("chronicle")`, and none on the next advance with no write

#### Scenario: From one session to another

- **WHEN** two sessions of one web host watch one chronicle's log and the first session's key appends an entry
- **THEN** the second session receives `FilesChanged` before the host takes its next message, with no timer elapsed

### Requirement: A worker that posts progress

A presenter SHALL be able to run a worker with progress through its context (`run_worker(fn, name, progress=True)`):
`fn` is given `post`, whose values come back as `WorkerProgress(name, value)` events in order before the
`WorkerDone`, and `stopped`, true once another worker of that name was started or the presenter's screen is gone.

#### Scenario: Progress before the result

- **WHEN** a presenter runs a worker with progress that posts 1, then 2, and returns 3
- **THEN** the presenter receives `WorkerProgress` with 1, then with 2, then `WorkerDone` with 3

#### Scenario: A newer rating stops the older

- **WHEN** the danger overlay's worker is running in the harness and the party moves to another map, starting a new one
- **THEN** the first worker's `stopped()` is true, and none of its results is shown on the map

### Requirement: Running the editor from a screen

A presenter SHALL run the editor (a child `python -m fights.editor` with its arguments) through its context
(`launch(argv)`), which SHALL say whether the screen waited for it: the Textual adapter SHALL suspend the app while it
runs (where the terminal can't, it starts it in a console of its own and doesn't wait); the web host SHALL start it in a
console of its own where the system gives one, and elsewhere start nothing and answer so, for the presenter to say
the command.

#### Scenario: The terminal waits

- **WHEN** the world screen under the Textual adapter launches the editor with `--open world:Ashford`
- **THEN** the app is suspended until the child exits, and `launch()` answers that it waited

### Requirement: A session's tab comes and goes

The web host SHALL send a session's presenters `Attached(False)` when the last tab connected to the session disconnects
and `Attached(True)` when a tab connects to it again; the Textual adapter never sends `Attached(False)`, and the
harness sends either when the test says so.

#### Scenario: A tab gone and back

- **WHEN** a session's only tab disconnects and reconnects with the session's id
- **THEN** the presenter on top receives `Attached(False)`, then `Attached(True)`, and the tab is drawn as it was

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
whether it is valid; an option's tooltip SHALL be shown while the mouse is over its row. A parity test SHALL drive
Textual's widget and the kit's behaviour with the same keys and find the same cursor, open nodes, collapsed state,
active tab, value, suggestion or validity after each one.

#### Scenario: Forty nodes, two closed

- **WHEN** a tree of three groups (the second closed) holding forty nodes gets `down` ×5, `space`, `down` ×3,
  `shift+up`, `enter`, `up` in Textual and in the kit
- **THEN** after each key the cursor's node and the open nodes are the same in both

#### Scenario: Letters in a number

- **WHEN** an integer field gets `1`, `a`, `-`, `2` in Textual and in the kit
- **THEN** after each key the value is the same in both, ending "12"

#### Scenario: A suggestion taken

- **WHEN** a field suggesting `players` and `dogs` gets `d`, `backspace`, `p`, `l`, then `right`, in Textual and in
  the kit
- **THEN** after each key the value and the suggestion shown are the same in both ("ogs" after `d`, none once it is
  empty, "ayers" after `pl`), and after `right` the value is "players"

#### Scenario: Two characters at most

- **WHEN** a field with `max_length` 2 gets `#`, `#`, `#`
- **THEN** its value is "##" in both, the third key refused

#### Scenario: Out of range

- **WHEN** a field of `valid_range` 0 to 10 gets `1`, `1`
- **THEN** after `1` it is valid and after the second `1` it is invalid in both, and the presenter's `Changed` for "11"
  says so

#### Scenario: A row's tooltip

- **WHEN** the mouse moves over the third row of an option list whose rows carry the tooltips `a.json`, `b.json`,
  `c.json`, then off the rows
- **THEN** the tooltip "c.json" is shown, then none

### Requirement: A map's own keys

A `Map` with `bindings` SHALL try them, while it has the focus, before `MAP_BINDINGS`, as a `MapView` subclass's
`BINDINGS` act before its base's: an owner binding SHALL run the presenter's action of that name, or the map's own
action when it is named `map.<action>` (the placers' `v` is `map.overview`), and a key it doesn't bind SHALL go on to
`MAP_BINDINGS`, then to the presenter. The footer, the keys screen and the manual's key reference SHALL list a map's
owner bindings as they list a `MapView` subclass's. A `Map` with `fit` SHALL size its window to its content size,
refitted when that changes, with the cursor kept in view and kept where it was when the map loses the focus.

#### Scenario: The placer's z and v

- **WHEN** a presenter's focused map has the bindings `z` (the presenter's `zone`) and `v` (`map.overview`), and `z`
  then `v` are pressed
- **THEN** the presenter's `zone` action runs and the overview doesn't open on `z`, and on `v` the overview opens

#### Scenario: A fitted window

- **WHEN** a fitted map of Night Alley (32×12) is laid out with a content size of 40×10 cells
- **THEN** its window is 20 cells wide and 10 high, with the cursor inside it

### Requirement: Sizes and scrolling through the context

A component that asks for its size SHALL give the presenter `Sized` with its id and its content width and height in
cells when they change: the Textual adapter from the widget's resize, the web host from the sizes the browser
reports, the harness from `report()`. The context SHALL offer `scroll_to(id, top)`, scrolling the component into view
in the scroll pane that holds it (at the top when `top`), as Textual's `scroll_to_widget()` does: the web host sends
it to the client, which scrolls the element into view. A component taking the focus SHALL be scrolled into view as
Textual scrolls it.

#### Scenario: Beside, then above

- **WHEN** a presenter shows its placer beside its list while its form is 120 cells wide and above it otherwise, and
  the form's size is reported 140 wide, then 100 wide
- **THEN** the presenter receives `Sized` for the form with 140, then with 100, and the placer is beside the list,
  then above it, each after one event

#### Scenario: The placer scrolled to the top

- **WHEN** a presenter's scroll pane holds forty rows above its placer and the presenter calls `scroll_to` on the
  placer with `top`, on the web host in Chromium and under the Textual adapter
- **THEN** the placer's first row is the pane's first shown row in both

