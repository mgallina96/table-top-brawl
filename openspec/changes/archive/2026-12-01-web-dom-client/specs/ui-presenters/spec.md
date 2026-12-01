## MODIFIED Requirements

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
