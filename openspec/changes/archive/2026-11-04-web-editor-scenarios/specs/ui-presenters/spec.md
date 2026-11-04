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
