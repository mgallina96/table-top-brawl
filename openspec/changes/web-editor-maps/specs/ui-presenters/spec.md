## MODIFIED Requirements

### Requirement: The component kit

The kit SHALL hold, as plain data: `Pane` (a border, a title and the panel key shown in it), `Row` and `Column`,
`Grid` (children in a grid of columns), `Static` (Rich `Text`), `Button` (label, variant), `OptionList` (options with
id, Rich label, disabled and an optional tooltip; the highlighted index), `SelectionList` (as an option list, each
option also selected or not), `Input` (a value, a placeholder, `type` text or integer, an optional `max_length`, an
optional list of `suggestions` and an optional integer `valid_range`), `Select` (options, the value or blank, a
prompt, blank allowed or not), `Checkbox` (a label and a value, drawn as `Tick`), `Tree` (nodes with an id, a Rich
label, children, expanded or not; the cursor's node), `Tabs` (tab panes with an id and a label, the active one),
`Switcher` (children of which the current one is shown), `Collapsible` (a title, collapsed or not, its children),
`CodeEditor` (a text, its version, the tab behaviour), `Native` (a name the Textual adapter fills with a native
widget, a text the web shows there), `Header` (title and sub-title), `Footer` (the bindings it shows) and `Map` (the map's drawn Rich text, its cell width of two characters or one in the overview, the
offset of padding and rulers before its first cell, its tooltip, the animation to play, focusable, the owner's
`bindings`, and `fit`). Any component MAY carry a tooltip and MAY ask to have its size reported. Each component SHALL
carry its layout as a subset of Textual CSS (`width`, `height`, `min-width`, `max-width`, `min-height`, `max-height`,
`margin`, `padding`, `align`, `content-align`, `text-align`, `dock`, `display`, `layout`, `grid-size`,
`grid-columns`, `grid-gutter`, `color`, `background`, `text-style`, `border`), which the Textual adapter applies as
styles. The Textual adapter SHALL draw a `Map` with a `MapView` over the presenter's `MapState` (with the owner's
bindings before `MapView`'s), a `CodeEditor` with a `TextArea`, a `Tree` with a `Tree` whose nodes carry the kit's
ids, an `Input` with Textual's `max_length`, `SuggestFromList` (case-insensitive) and `Integer` validator for its
options, and a `Native` with the widget its app registered under that name, left as it is on redraws.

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

#### Scenario: An input's options in Textual

- **WHEN** a presenter's view holds an `Input` with `max_length` 2, the suggestions `players` and `dogs` and the
  `valid_range` 0 to 10, and it runs under the Textual adapter
- **THEN** the Textual `Input` has `max_length` 2, a `SuggestFromList` of `players` and `dogs` that ignores case, and
  an `Integer` validator from 0 to 10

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

## ADDED Requirements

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

A component that asks for its size SHALL give the presenter `Sized` with its id and its content width and height
after a layout that changed them (the Textual adapter from the widget's resize, the web host and the harness from
the layout engine's rectangles), and a host SHALL lay a view out at most twice for one event. The context SHALL offer
`scroll_to(id, top)`, scrolling the component into view in the scroll pane that holds it (at the top when `top`), as
Textual's `scroll_to_widget()` does, and a component taking the focus SHALL be scrolled into view as Textual scrolls
it.

#### Scenario: Beside, then above

- **WHEN** a presenter shows its placer beside its list while its form is 120 cells wide and above it otherwise, and
  the form is laid out 140 wide, then 100 wide
- **THEN** the presenter receives `Sized` for the form with 140, then with 100, and the placer is beside the list,
  then above it, each after one event

#### Scenario: The placer scrolled to the top

- **WHEN** a presenter's scroll pane holds forty rows above its placer and the presenter calls `scroll_to` on the
  placer with `top`
- **THEN** the placer's first row is the pane's first shown row, in the harness and under the Textual adapter
