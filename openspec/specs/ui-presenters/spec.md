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
and, when given, a timeout in seconds), set the screen's message line, set and cancel a timer, run a worker (its
result coming back as an event), copy a text to the clipboard, and show the keys screen for its bindings. The Textual
adapter, the web host and the harness SHALL all provide every one of them.

#### Scenario: A screen's result

- **WHEN** the home presenter pushes the setting picker and the picker pops with the setting `base`
- **THEN** the home's callback receives `base`, and the home's setting line reads "setting: Base"

#### Scenario: A toast that stays longer

- **WHEN** a fight ends with one fighter standing on the harness
- **THEN** the harness's notifications hold the end's message with a timeout of 10 seconds

#### Scenario: A copy in the harness

- **WHEN** a jab has been played on the harness and `s` is pressed
- **THEN** the harness's clipboard holds that turn's summary

### Requirement: The component kit

The kit SHALL hold, as plain data: `Pane` (a border, a title and the panel key shown in it), `Row` and `Column`,
`Static` (Rich `Text`), `Button` (label, variant), `OptionList` (options with id, Rich label and disabled; the
highlighted index), `SelectionList` (as an option list, each option also selected or not), `Header` (title and
sub-title), `Footer` (the bindings it shows), `Map` (the map's drawn Rich text, its cell width of two characters
or one in the overview, the offset of padding and rulers before its first cell, its tooltip, the animation to play,
focusable), `Select` (options of label and value, the value or none, a prompt, whether a blank is allowed, compact,
open or closed), `Checkbox` (a label and a value, drawn as `[x]` / `[ ]` as `Tick` draws it, compact), `Log` (Rich
lines appended to a buffer the presenter owns, wrapped or not, a line limit, following the newest line only while
scrolled to the bottom, its text selectable with the mouse, not focused by a click) and `Selector` (a title, the key
that cycles it, items of id and Rich label, the current index). Each component SHALL carry its layout as a subset of
Textual CSS (`width`, `height`, `min-width`, `max-width`, `min-height`, `max-height`, `margin`, `padding`, `align`,
`text-align`, `content-align`, `dock`, `display`, `color`, `background`, `text-style`, `border`, `border-top`,
`text-wrap`, `text-overflow`, `scrollbar-size-vertical`, `scrollbar-gutter`), and may carry a focus style in the same
subset, which the Textual adapter applies as styles (the focus style as `#id:focus`). The Textual adapter SHALL draw a
`Map` with a `MapView` over the presenter's `MapState`, a `Select` with Textual's `Select`, a `Checkbox` with `Tick`,
and a `Log` and a `Selector` with the widgets the fight screen drew them with.

#### Scenario: A pane's title

- **WHEN** the New menu's view is built
- **THEN** its list is a `Pane` with the title "New (m)" holding an `OptionList` whose options are New fight, New
  scenario, New tournament, New campaign and New world

#### Scenario: A map in Textual

- **WHEN** a presenter whose view holds a pane with a `Map` of `alley.json` runs under the Textual adapter and the map
  is focused and `right` is pressed
- **THEN** the `MapView` widget shows the presenter's drawn text with the cursor one shaded cell east, and the
  presenter's `MapState` has that cursor

#### Scenario: The turn panel's components

- **WHEN** the fight screen's view is built for the fight of A and B with A up
- **THEN** the turn panel holds the `Selector` `targets` titled "Target" with key `t` and B as its current item, the
  `OptionList` `actions`, the `Selector`s `pool` and `compel`, and the log is a `Log` with the id `log`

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

A key SHALL go first to the focused component's own behaviour, then to the presenter's bindings, then to the app's
(`ctrl+q`, `?`); a text field SHALL take every printable key before any binding sees it. Tab and shift+Tab SHALL move
the focus through the focusable components in the order of the view. A `PANELS` row's key SHALL focus that pane's
widget, and one whose pane isn't shown SHALL notify "The <title> pane isn't shown now". Esc in a text field SHALL
move the focus to the pane that holds it.

#### Scenario: Focusing the details

- **WHEN** the New menu is shown with the list focused and `d` is pressed
- **THEN** the Details pane has the focus, and `m` gives it back to the list

#### Scenario: A letter in a text field

- **WHEN** a presenter with a text field focused and a binding on `q` gets `q`
- **THEN** the field's value ends with "q" and the binding doesn't run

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

`tests/present.py` SHALL run a presenter with no Textual app at a size in cells: press keys, type text, click a
component (by id, or at a cell through the layout engine's rectangles), press, release and move the mouse at a cell
(with `shift`, `ctrl` and `alt`) and turn the wheel, read the view and find a component by id, read a component's
rectangle, read a log's lines and its selection, open and pick in a select, read the notifications (with their
severity and timeout), the message line and the clipboard, own the clock (advancing it runs a map's motion and its
callouts' hold) and the workers (a pending worker runs only when the test lets it), and give each pushed screen's
result back. A list's page SHALL be its laid-out height. A test on the harness SHALL carry no `tui_*` marker.

#### Scenario: The New menu in the harness

- **WHEN** a test runs the start menu's home in the harness at 160×45 and presses `n`, `down`, `enter`
- **THEN** the harness's app exits with the start menu's choice for New scenario, and no Textual app was started

#### Scenario: The buttons centred, without Textual

- **WHEN** the home is laid out in the harness at 160×45
- **THEN** the New and Resume buttons' rectangles are centred under the title, as the Textual home draws them

#### Scenario: A motion on the harness's clock

- **WHEN** a presenter in the harness starts a motion of 0.15 seconds on its map and the clock is advanced by 0.2
- **THEN** the presenter has received `MotionDone` for its map

#### Scenario: A fight in the harness

- **WHEN** the fight of A and B runs in the harness at 160×45 and `x` is pressed on `jab` with the dice scripted
- **THEN** the log's lines end with the jab's, B is up, and no Textual app was started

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

