## MODIFIED Requirements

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

## ADDED Requirements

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
to end the program), so one tab can play the start menu, what it chose, and the menu again. The web host SHALL ask it
on every exit; the Textual hosts SHALL keep running one app per screen as before.

#### Scenario: From the menu to a fight and back

- **WHEN** the play loop's start menu exits with a fight's choice of two sheets on `alley.json`, and that fight exits
- **THEN** the loop gives the fight's presenter, then the start menu's home with its resume list read again
