## MODIFIED Requirements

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
