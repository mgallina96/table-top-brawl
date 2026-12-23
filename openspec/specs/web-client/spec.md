# web-client Specification

## Purpose
TBD - created by archiving change web-dom-client. Update Purpose after archive.
## Requirements
### Requirement: Protocol v2 sends the component tree

The web host SHALL send a screen to the client as its presenter's kit tree (protocol version 2): per component its
kind, id, style, classes, parts, focus style, tooltip, its own fields and its children, Rich `Text` as lines of spans
with named colours resolved through `MONOKAI`, every component keyed by its id or, without one, by its parent's key
and its place. A modal screen SHALL be sent with the screens beneath it. After an event the host SHALL send a patch
holding only the components whose own fields changed (`set`: the id and those fields) and the subtrees whose children
changed (`replace`), and nothing for an unchanged screen; a new screen, a new size or a reconnect SHALL be a whole
`view`. The host SHALL NOT lay a view out in cells or draw it into a grid.

#### Scenario: The home as a tree

- **WHEN** a client connects to `fight --web` at 160×45
- **THEN** the first `view` holds a `Root` with a `Header`, the home's `Button` `home-new` labelled "New" with variant
  `primary` and `home-resume` labelled "Resume", and a `Footer`, and no message carries rows of cells

#### Scenario: One field changed

- **WHEN** on the New list the highlight moves down one option
- **THEN** the patch is one `set` of the list's `highlighted`, and no other component is in it

#### Scenario: A dialog pushed

- **WHEN** Resume's `l` opens the Load box over the Resume list
- **THEN** a whole `view` is sent holding the Load box's tree on top of the Resume screen's tree

### Requirement: A web component per kit kind

The client SHALL build every kit kind from HTML elements: `Root`, `Row`, `Column` and `Grid` as boxes laid out by
CSS; `Pane` as a bordered box with its title and panel key ("Title (k)") and subtitle in its edges; `Static`,
`Selector` and `Log` as text of spans; `Button` as a `<button>` with its variant's look; `Input` as an `<input>`;
`OptionList` and `SelectionList` as lists of options (the highlighted, disabled and selected ones marked as Textual
marks them); `Select` as its current value with `▼` and, expanded, its overlay list; `Checkbox` as Textual's toggle;
`Tree` with its guides, arrows and cursor; `Tabs` with its tab bar and the active pane; `Switcher` and `Collapsible`
showing what is shown; `CodeEditor` as CodeMirror; `Header` and `Footer`; `Map` as a canvas. No component SHALL be
drawn as rows of characters standing for its box.

#### Scenario: Real elements

- **WHEN** the start menu's home is open in Chromium (Playwright)
- **THEN** the document holds two `<button>` elements reading "New" and "Resume", the New one with the primary
  variant's class

#### Scenario: A field is an input

- **WHEN** the editor is open in Chromium on the haymaker and its Form tab is shown
- **THEN** the `cost` field is an `<input>` whose value is the haymaker's cost

### Requirement: The style subset as CSS

The client SHALL turn each component's style into CSS in cell units (one cell `var(--cell)` wide, one line
`var(--line)` high) for every key of `STYLE_KEYS`: sizes in cells, `fr`, `%` and `auto`, minimums and maximums,
margins (touching vertical margins collapsing to the larger, as Textual's) and padding, `layout`, `grid-size`,
`grid-columns` and `grid-gutter`, `dock` (the docked child at its edge, the rest laid out in what is left), `align`,
`content-align`, `text-align`, `display`, `border` and `border-top` by Textual's kinds (each taking one cell a side),
`color`, `background` and `background-tint` from the theme's variables, `text-style`, `text-wrap`, `text-overflow`,
`scrollbar-size-vertical` and `scrollbar-gutter`; and SHALL apply a component's `focus_style` while it has the focus
and its `parts` to its parts' elements.

#### Scenario: Cells, fractions and docks

- **WHEN** `style.ts` is given `{"width": "30"}`, `{"width": "1fr"}`, `{"height": "auto"}` and `{"dock": "bottom",
  "height": "1"}` (Vitest)
- **THEN** it gives a width of 30 cells, a flex share of 1 in the row's direction, an automatic height, and the
  bottom edge's area one line high

#### Scenario: A round border keeps its cells

- **WHEN** a `Pane` styled `width: 20; height: 5` with Textual's round border is rendered in Chromium
- **THEN** its box is 20 cells wide and 5 lines high, its corners rounded, its title in the top edge one cell in from
  the corner

### Requirement: Colours composed as Textual composes them

The client SHALL draw spans and components in the theme's colours (`theme.css`, Textual's `textual-dark`): a `dim`
span blended 66% of the way from the background beneath it, a `reverse` span with its colours swapped, an `auto`
colour as Textual's contrast rule picks it from the background, a tint mixed over the background, and a modal
screen's backdrop `$background` at 60% over the screens beneath. Every foreground it draws (text, a span, a
border, a map's glyph) SHALL then be made legible on the opaque background beneath it as Windows Terminal's
`adjustIndistinguishableColors: always` makes it (ColorFix::GetPerceivableColor(): a colour under an Oklab distance
of 0.5 from its background moved by lightness to that distance); `?contrast=0` in the address draws Textual's own
colours.

#### Scenario: Dim on a panel

- **WHEN** a dim span of `#e0e0e0` is drawn inside a pane whose background is `$panel`, with `?contrast=0`
- **THEN** its computed colour is `#e0e0e0` mixed 66% with `$panel`'s value

#### Scenario: Legible as Windows Terminal draws it

- **WHEN** the same span is drawn without `?contrast=0`
- **THEN** its computed colour is that mix lifted to an Oklab distance of 0.5 from `$panel` (`#babec1`)

### Requirement: Focus mirrored, keys to the router

The client SHALL mark the component holding the focus and every container around it, so a focused pane
draws its focus border as Textual's `.pane:focus-within`, and SHALL give the DOM focus to it when it is a field or a
code editor. On the fight screen a panel's focus key, Esc back to the actions and a click on a pane SHALL move the focus in the
page at once, the client telling the host with a number (`{type: "focus", id, n}`) before any later key; an answer made
before the client's latest move SHALL NOT move it back, and a focus the host moves after it SHALL hold. Every key the page receives SHALL go to the server under Textual's name, as protocol v1 sent it, except
the editing keys of a field holding the DOM focus (Typing in native fields), a focused map's view keys and the fight
screen's switches; the bindings, panel keys, focus moves
and Esc rules SHALL be the presenters' through `fights.present.keys`.

#### Scenario: A panel key moves the focus

- **WHEN** the fight screen is open in Chromium with the actions list focused and the map's panel key is pressed
- **THEN** the map's pane carries the focus border and the actions pane does not

#### Scenario: The focus doesn't wait

- **WHEN** the server takes a second to answer and `d` then `f` are pressed
- **THEN** the fighters' pane has the lit border at once, and keeps it as both answers come in

#### Scenario: A key after the focus

- **WHEN** `m` then `enter` are pressed before any answer
- **THEN** the host takes `enter` with the map focused

#### Scenario: Enter in a field goes to the presenter

- **WHEN** the editor's New action name field holds the DOM focus and Enter is pressed
- **THEN** the server receives `enter` and the presenter acts on it as the harness's `press("enter")` does

### Requirement: Typing in native fields

A field's value SHALL be edited by the browser: printable characters, Backspace, Delete, `left`, `right`, `home`,
`end`, selection, paste and undo stay in the `<input>`, which sends its id, the version it edited and the new value
after each change. The host SHALL apply it as typing into the field does (`max_length`, `type: integer` and
`valid_range` as Textual's `Input` applies them, `Changed` to the presenter) and drop an edit of an older version; a
value set by the presenter SHALL replace the field's. A field with `suggestions` SHALL show the suggested rest of the
word after the caret, dimmed, and `right` at the end SHALL take it.

#### Scenario: A name typed

- **WHEN** "Brick" is typed into the editor's `name` field of a new action in Chromium
- **THEN** the presenter's field value is "Brick" and the tree marks the record unsaved

#### Scenario: A stale edit

- **WHEN** the presenter sets a field's value while an edit of the version before is on its way
- **THEN** the older edit is dropped and the field shows the presenter's value

#### Scenario: A side suggested

- **WHEN** a scenario's entry has sides "heroes" and "thugs" and "th" is typed into a new entry's side field
- **THEN** the field shows "ugs" dimmed after the caret, and `right` makes the value "thugs"

### Requirement: The mouse as the browser gives it

A click SHALL be sent as the clicked component's id (with the option's index in a list, the node's id in a tree, the
tab's id in tabs) and handled by `behave.click()`; a click on a footer key SHALL run its binding. Hover SHALL be drawn
by CSS. A component's or an option's tooltip SHALL be shown by the client after half a second under the mouse, at most
40 cells wide on `$panel`. The wheel and the scrollbars SHALL scroll natively without moving a highlight; the client
SHALL keep a list's highlighted option and the focused component in view, and SHALL scroll a component into view on
the host's `scroll` (at the top when asked). On a map the mouse SHALL be sent as the map cell under it (press,
release and move, with the modifiers); a middle-button drag SHALL send nothing. Text in a static or a log SHALL be selectable and copied by the
browser; `ctrl+c` SHALL go to the server only when nothing is selected.

#### Scenario: An option clicked

- **WHEN** the third option of the New list is clicked in Chromium
- **THEN** the server receives a click on the list with option 2, and the option is highlighted and chosen as a click
  does in Textual

#### Scenario: A zone dragged on the placer

- **WHEN** in the editor's scenario placer `z` is pressed and the mouse is dragged from map cell (2, 3) to (5, 4)
- **THEN** the presenter receives the press at (2, 3), the moves and the release at (5, 4), and the zone covers those
  corners

#### Scenario: Wheel over a long list

- **WHEN** the Resume list overflows and the wheel is turned over it
- **THEN** the list scrolls and its highlighted option is unchanged, and the server received no message

### Requirement: Sizes from the browser

The client SHALL send the window's size in cells on connect and on every resize, and, batched per frame, the size in
cells of every component that reports its size, of every option list, tree and log (their page) whenever it changes; a map's size stays in the client,
which fits its window. The host SHALL give a changed size to the presenter as `Sized` and use the page for
`pageup` and `pagedown`. A presenter SHALL draw with its defaults until a size arrives.

#### Scenario: Beside, then above

- **WHEN** the editor's scenario form is shown in a window wide enough for its placer beside the entry list, then the
  window is narrowed
- **THEN** the presenter receives `Sized` for the form with each width, and the placer moves above the list

#### Scenario: A page down

- **WHEN** a tree shown 12 lines high has its cursor on its first node and `pagedown` is pressed
- **THEN** the cursor moves twelve nodes down, as Textual's tree pages

### Requirement: Dialogs, toasts and the keys screen in the DOM

A modal screen SHALL be drawn over the screens beneath it under its backdrop and placed by its `Root`'s `align`;
toasts SHALL come in the view and be drawn as Textual's rack (bottom right, the severity's colour, gone when the
server's timeout removes them); the keys screen SHALL be drawn from its presenter's tree like any screen.

#### Scenario: A warning toast

- **WHEN** Resume is chosen on the home with no runs saved
- **THEN** a toast reading the start menu's "nothing to resume" warning is shown at the bottom right in the warning
  colour, and it is gone after the toast timeout

### Requirement: Every screen in the DOM

Every program's every screen SHALL work in the browser through the DOM client: the start menu, the replay viewer, a
fight with its map picker, placement, sides, roster, keys screen and dialogs, the scenario picker and slot screen,
the party picker, the campaign screen and a step, the bracket and a match, the world screen and its places, peace,
trade, talk, the journal, the saves and the Load screen, the DM view and the DM app, and the editor with every record
kind, the painter, the placers and the map picker. Each group SHALL have a Chromium test (`web` marker) that drives it
by keys and clicks and reads its panes' titles and keys, the focus and the words it asserts from the DOM.

#### Scenario: A turn in the browser

- **WHEN** a fight of Aida Grassi and Pete Rammer is open in Chromium and the jab is chosen and confirmed
- **THEN** the log shows the jab's narration line, the HP change on the fighters' bar, and the turn passes, read from the DOM

#### Scenario: The editor's kinds

- **WHEN** the editor is open in Chromium and an action, a sheet, a creature, an object, a map, a tileset, a scenario,
  a tournament, a campaign and a world are opened from the tree in turn
- **THEN** each shows its form, with its fields as inputs and its title in the Form tab

#### Scenario: A walk in the world

- **WHEN** a chronicle of Ashford is open in Chromium and a move is made on the world map
- **THEN** the party's place in the world pane and the journal's last line change, read from the DOM

### Requirement: The look reviewed side by side

A side-by-side page SHALL show, for each of the manual's screenshot recipes, Textual's committed picture beside the
browser's picture of the same recipe at the same size in cells, on the same fixtures and seed, for the user's
sign-off. A pane, a word, a colour, a glyph, a key or the focus that differs SHALL be fixed before the sign-off;
differences of pixels or of less than a cell are accepted.

#### Scenario: The page made

- **WHEN** the page's script runs
- **THEN** `.scratch/web-dom-client/parity.html` holds one pair per recipe of `docs/manual/screenshots.py`, each
  named by its recipe

### Requirement: The fight screen laid out in the browser

The client SHALL lay out a view marked `layout: "fight"` (the fight screen's and the replay viewer's) from the window's
size and the panes shown, by the sizes of `fight-screen`'s "Map-first layout", and SHALL show and hide its panes itself:
the map hidden, shown, wide or big, the log shown, on the whole screen or hidden. The host SHALL send every pane whatever
is shown, with no size. A pane hidden and shown again SHALL keep its scroll, and the map its view.

#### Scenario: A pane hidden with a server that doesn't answer

- **WHEN** the server stops answering and the user presses `N` until the log hides
- **THEN** the log is gone and the map has its rows on the next display frame

#### Scenario: Nothing sent for a switch

- **WHEN** the user makes the map wide with `m`
- **THEN** the host's answers hold no pane and no cell of the map

#### Scenario: A pane keeps its place

- **WHEN** the log is scrolled up 20 lines, the map made big and brought back
- **THEN** the log is where it was scrolled

#### Scenario: Every key has one side

- **WHEN** each key bound on the fight screen is pressed with the actions focused, then with the map focused
- **THEN** the client answers those listed in the tree's `switches` and the map's `view_keys`, the host every other, and none
  is answered by both

### Requirement: Settings kept by the host

When a switch the browser holds is remembered between fights (the 3D view, the log hidden), the client SHALL send it as
`{type: "setting", key, value}` and the host SHALL write it to the data root's `settings.json`. The host SHALL take only
`map_3d` and `hide_log`, with a boolean, and SHALL answer anything else with an error and write nothing. The first view
SHALL carry both.

#### Scenario: Remembered

- **WHEN** the client sends the setting `hide_log` true and another fight is opened
- **THEN** `settings.json` has `"hide_log": true` and the fight opens with no log pane

#### Scenario: Another key

- **WHEN** a message asks to set `narrator_model`
- **THEN** the answer is an error and `settings.json` isn't written

