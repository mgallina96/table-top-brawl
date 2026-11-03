## ADDED Requirements

### Requirement: The programs open in the browser

`uv run fight` and `uv run editor` SHALL serve their program to a browser tab through the web host, with every flag
each has (the folders, the setting, `--tiles`, the fight's and the run's flags, `--resume`, `--world`, `--dm`,
`--open`, ...) and `--port` (default: a free port), `--lan` (every interface, the address with a token) and
`--no-browser`; each SHALL print its address (`http://127.0.0.1:<port>/`, or under `--lan` the network address with
`?token=`) on stdout and open the browser unless `--no-browser`. The process SHALL end when its program ends (ctrl+q
in the tab, or the run's own end) with the status the program gives, 0 after a quit, and on ctrl+c in the terminal
with 130. A tab closed SHALL NOT end the program: a tab reconnecting with the session's id gets it back as it was.

#### Scenario: The start menu on a port

- **WHEN** `uv run fight --no-browser --port 8766` runs and a client connects at 160×45
- **THEN** stdout has the line `http://127.0.0.1:8766/` and the first screen is the start menu's home, with the title,
  New focused and Resume beside it

#### Scenario: Quit ends the process

- **WHEN** `uv run fight --no-browser --port 8766 "Aida Grassi" "Zoie Ross" --map "Night Alley" --auto-place` runs, a
  client connects and ctrl+q is pressed in the tab
- **THEN** the client shows that the program ended and the process exits with status 0

#### Scenario: The editor on a free port

- **WHEN** `uv run editor --no-browser` runs on the fixture data and a client connects at 200×50 to the printed address
- **THEN** the first screen shows the tree focused with "Records (t)" on its border and the action `brace` open in
  the Form tab

### Requirement: No `--web` flag

`fight` and `editor` SHALL have no `--web` flag; a command line that gives one SHALL fail as argparse fails on an
unknown argument, with status 2, before anything is served.

#### Scenario: An old command line

- **WHEN** `uv run fight --web --scenario "Dogs in the Alley"` runs
- **THEN** stderr ends with "unrecognized arguments: --web", the exit status is 2, and nothing listens on a port

### Requirement: No Textual

The project SHALL NOT depend on Textual: `pyproject.toml`'s dependencies and dependency groups SHALL NOT name
`textual` and SHALL name `rich`, `uv.lock` SHALL hold no `textual` package, no module under `src/`, `tests/` or `docs/`
SHALL import `textual` or `fights.ui` (at the top, lazily or under `TYPE_CHECKING`), and `src/fights/ui/` SHALL NOT
exist (`tests/test_layout.py`).

#### Scenario: An import left behind

- **WHEN** a test file has `from textual.widgets import OptionList`
- **THEN** `tests/test_layout.py` fails naming the file and `textual.widgets`

#### Scenario: The lock file

- **WHEN** `uv.lock` is read after `uv sync --locked`
- **THEN** it has a `rich` package and no package named `textual`

#### Scenario: Every program without Textual

- **WHEN** a fresh Python imports `fights.fight`, `fights.editor`, `fights.web.host` and every module of
  `fights.present`, and runs a start-menu session, a fight session and an editor session to their first draw
- **THEN** no module whose name starts with `textual` or `fights.ui` is in `sys.modules`

### Requirement: One theme

Every program SHALL draw with one theme, Textual's `textual-dark` as frozen at the cut-over: `src/fights/web/theme.json`
(the server's tokens) and `web/client/src/theme.css` (the client's) SHALL be kept sources holding the same value for
every token, with no tool that regenerates them. No program SHALL offer a theme switch or a command palette. The
shipped tilesets SHALL be `dark` and `ascii` (`fights.engine.tilesets.TILESETS`), and `--tiles` SHALL default to `dark`
in every program.

#### Scenario: The two theme files agree

- **WHEN** `theme.json`'s `primary` is changed to `#0178d5` and `theme.css` is not
- **THEN** the theme test fails naming `primary` and both values

#### Scenario: No palette

- **WHEN** ctrl+p is pressed on the fight screen in the browser
- **THEN** nothing opens, the fight is unchanged, and no binding of any presenter names `ctrl+p`

#### Scenario: The light tileset is gone

- **WHEN** the shipped `base` setting's `tiles/` folder is listed
- **THEN** it holds the tilesets named `dark` and `ascii` and none named `light`

### Requirement: Textual's look and behaviour frozen

The layout, cell and behaviour parity tests of waves 1 to 7 SHALL compare the layout engine's rectangles, the
renderer's cells and the kit's behaviours with syrupy snapshots in `tests/__snapshots__/` recorded from Textual's side
before Textual was removed: per screen and size the rectangle of every component by id; per cell its character,
foreground and background colours, bold, italic, underline, strike (and reverse where the wave compared it); per input
of a behaviour test the state after it (highlight, selection, value, cursor, scroll, open nodes, active tab). A
difference SHALL fail naming the screen, the size and the first differing row and cells, or the input and both states.
After an intended change the snapshots of one file SHALL be refrozen with `uv run pytest <that file>
--snapshot-update`.

#### Scenario: A colour changed by mistake

- **WHEN** the renderer draws the focused pane's border in `secondary` instead of `primary` and
  `tests/test_render_parity.py` runs
- **THEN** the home at 160×45 fails, naming the row and the border's cells with the frozen and the drawn colours

#### Scenario: Refrozen on purpose

- **WHEN** after that change `uv run pytest tests/test_render_parity.py --snapshot-update` runs and then
  `uv run pytest tests/test_render_parity.py`
- **THEN** the second run passes, and only that file's snapshot changed

#### Scenario: A behaviour drifts

- **WHEN** the kit's option list stops wrapping on `up` and the behaviour test of thirty options, one disabled, runs
- **THEN** it fails at the `up` from the first option, naming the frozen highlight (the last option) and the kit's

### Requirement: A browser smoke test per screen

Every screen group (the start menu; the fight, its pickers and slots; the tournament and its match; the campaign and
its party; the world, its places, peace, trade, talk, journal and saves; the DM view and DM app; the editor's records;
the editor's maps, tilesets, scenarios, tournaments, campaigns and worlds) SHALL keep a test that drives it in
Playwright's Chromium with keys and the mouse and checks what the next paints show. These tests SHALL carry `web`,
and a test that uses the `chromium` fixture without `web` SHALL fail naming the marker.

#### Scenario: Every group has one

- **WHEN** the `web` tests are collected
- **THEN** each of the eight screen groups has at least one, named in `docs/dev/testing.md`

#### Scenario: A browser test without the marker

- **WHEN** a new test uses the `chromium` fixture and carries no `web` marker
- **THEN** it fails with a message naming `web`
