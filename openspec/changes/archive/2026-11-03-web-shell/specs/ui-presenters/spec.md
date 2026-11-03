## MODIFIED Requirements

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

### Requirement: The presenter harness

`tests/present.py` SHALL run a presenter with no Textual app at a size in cells: press keys, click a component (by id,
or at a cell through the layout engine's rectangles), read the view and find a component by id, read a component's
rectangle, read the notifications and the message line, own the clock and the workers, and give each pushed screen's
result back. A list's page SHALL be its laid-out height. A test on the harness SHALL carry no `tui_*` marker.

#### Scenario: The New menu in the harness

- **WHEN** a test runs the start menu's home in the harness at 160×45 and presses `n`, `down`, `enter`
- **THEN** the harness's app exits with the start menu's choice for New scenario, and no Textual app was started

#### Scenario: The buttons centred, without Textual

- **WHEN** the home is laid out in the harness at 160×45
- **THEN** the New and Resume buttons' rectangles are centred under the title, as the Textual home draws them
