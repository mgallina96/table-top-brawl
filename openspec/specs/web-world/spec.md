# web-world Specification

## Purpose
TBD - created by archiving change web-world. Update Purpose after archive.
## Requirements
### Requirement: A world in the browser

`uv run fight --web` SHALL play in a browser tab, through the web host, what `uv run fight` plays in the terminal for a
world: `--world NAME|PATH` (the party picker, then a new chronicle and its world screen), `--resume` of a chronicle's
folder (its world screen, or the place in progress) with `--auto`, and in the web start menu New world (the world
picker, the party picker, the world screen) and Resume of a chronicle (and `l` on it: its Load screen, the save loaded,
then the chronicle resumed). In one tab the world screen, the place or encounter it hands over, its fight or peaceful
visit and the world screen again SHALL follow one another as `play()` runs them in the terminal, a save loaded on any
of them reopening what it holds. Quitting the world screen (ctrl+q) SHALL end a program started from the command line
and bring the start menu back, with its resume list read again, in a program started from it.

#### Scenario: Ashford in a tab

- **WHEN** `fight --web --no-browser --resume <a new chronicle of Ashford>` runs and a client connects at 160×45
- **THEN** the first screen is the world screen of `region` with the party at 4,6, "Day 1, day" in the sub-title, the
  map focused and the cells within 2 of 4,6 drawn

#### Scenario: Into the bar and back, in one tab

- **WHEN** in the browser the party of Aida Grassi and Pete Rammer stands at The Tavern's door on `town` (the chronicle
  of `tests/tavern.py`) and `e` is pressed
- **THEN** The Tavern opens in peace in the same tab, "In peace: Aida Grassi, Pete Rammer can walk about." in its log,
  and once a party fighter stands on its exit and `L` is pressed the world screen is back with the visit in its log

#### Scenario: New world from the menu

- **WHEN** in the web start menu New is opened, New world chosen, Ashford started and the party picker's first two
  fighters picked
- **THEN** the world screen of a new chronicle opens in the tab, and its folder is in the logs folder

#### Scenario: Back to the menu

- **WHEN** a chronicle resumed from the web start menu's Resume list is quit with ctrl+q on its world screen
- **THEN** the start menu's home is back, and its Resume list has that chronicle at the top

### Requirement: The DM app in the browser

`uv run fight --web --dm DIR` SHALL serve the DM app of the chronicle in `DIR` on a server of its own (with `--port`,
`--lan` and `--no-browser`, and its own token under `--lan`): every tab connected to it SHALL run the DM app, the world
screen in the DM view locked on with the DM's keys only, as `fight --dm` runs it in the terminal. Its heartbeat
(`chronicle.dm`) SHALL be written when it opens and every 10 seconds while at least one tab is connected to its
session, no longer once the last tab has gone, again as soon as a tab reconnects, and removed when the server stops
or the DM app is quit.

#### Scenario: The DM's own address

- **WHEN** `fight --web --no-browser --lan --dm <a chronicle's folder>` runs
- **THEN** it prints an address with a token of its own, and a client connecting with it gets the DM app titled
  "Brawl · DM"

#### Scenario: A closed tab is a closed terminal

- **WHEN** the DM app's only tab disconnects and the clock moves on 70 seconds
- **THEN** the heartbeat file is older than a minute and a player's `D` turns the DM view on

#### Scenario: Back at the table

- **WHEN** the DM app's tab reconnects after its heartbeat went stale
- **THEN** the heartbeat file is written at once and a player's `D` says "the DM is at the table"

### Requirement: Table play over the server

Each tab SHALL be a session of its own with its own program and its own `Chronicle` on a chronicle's folder; sessions
SHALL share a chronicle only through its files (the log under its lock, the state, the heartbeat, the saves), as
terminals do, so sessions of one server, of two servers and terminals SHALL play one chronicle together. A command one
session appends SHALL be on every other session's screen on the same server after that session's event is handled,
and on a session of another process within 2 seconds of the append.

#### Scenario: Two tabs on one chronicle

- **WHEN** two tabs of one server show the world screen of one chronicle and the party is moved to 6,6 in the first
- **THEN** after the first tab's patch, the second tab's next patch shows the party at 6,6, with no second elapsed

#### Scenario: The DM in a terminal, the players in a browser

- **WHEN** the Textual DM app on a chronicle gives Aida Grassi painkillers while a browser tab shows its world screen
- **THEN** within 2 seconds the tab's party panel shows the painkillers and its log says "A stranger presses
  painkillers into Aida Grassi's hand."

#### Scenario: The DM loads under the players' tab

- **WHEN** the DM app in one browser loads the day-2 autosave while a players' tab on another server is at day 4
- **THEN** within 2 seconds the players' tab shows day 2 and the line "The DM loaded a save."

### Requirement: The chronicle read when it changes

The world screen SHALL watch its chronicle's log and heartbeat and its world file through its host and read them
(`refresh()`, the world's reload, `DM.present()`) when one of them changed, and check the DM's presence every 10
seconds; it SHALL no longer read the log on a timer. The Textual adapter SHALL look at the watched files every second,
the web server once a second for all its sessions and at once after any of its sessions' events, the harness after
every event and on every advance of its clock.

#### Scenario: Nothing changed, nothing read

- **WHEN** the world screen is open in the harness, nothing writes to the chronicle and the clock is advanced 5 seconds
- **THEN** the chronicle's log was not read again and the screen wasn't redrawn

#### Scenario: Another writer's entry

- **WHEN** a second `Chronicle` on the folder appends a move and the harness's clock is advanced 1 second
- **THEN** the world screen shows the party where that move put it

### Requirement: The world's logic free of Textual

The world's logic SHALL live in `fights.present` and load no `textual` module: the world screen's and the DM app's
presenters, the journal, the tend screen, the trade panel with its count and partner screens, the talk screen, the DM
menu and form, the save keys, the save-as name, the Load screen, a place's fight and a peaceful place's presenters,
and the world's loop (`WorldFlow`). `fights.ui.fight.world`, `peace`, `trade`, `dm` and `saves` SHALL re-export every name another
module of `src/` imports from them.

#### Scenario: A move in a fresh interpreter

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.world`, opens the world screen of a new
  chronicle of Ashford in a web session at 160×45, moves the cursor right three times and presses Enter
- **THEN** the party stands at 7,6, the log's last line is the move's, and no module whose name starts with `textual`
  is in `sys.modules`

#### Scenario: The old names still work

- **WHEN** a test reads `fights.ui.fight.world.WorldApp`, `DMApp`, `PlaceApp`, `play`, `world_map_text`,
  `fights.ui.fight.peace.PeaceApp` and `fights.ui.fight.saves.SAVE_BINDINGS`
- **THEN** each is defined, and the drawing helpers are the objects of `fights.present.world.text` of the same name

### Requirement: The save keys in the browser

On the world screen, in a peaceful place and in a place's fight in the browser, `F5`, `F9`, `ctrl+s` and `ctrl+l` SHALL
reach the server and do what they do in the terminal, the browser's own action (reloading, saving the page, the
address bar) prevented. They SHALL need no second key.

#### Scenario: A quick-save in the tab

- **WHEN** the world screen is open in Chromium (Playwright) and `F5` is pressed
- **THEN** the page didn't reload, the message line says "Quick-saved.", and the chronicle's saves hold the quick-save

#### Scenario: The Load screen in the tab

- **WHEN** the world screen is open in Chromium and `ctrl+l` is pressed
- **THEN** the Load screen is shown over the world screen and the address bar doesn't have the focus

### Requirement: Editing the world from the browser

In the DM view in the browser, `E` SHALL start the web editor on the world (`editor --web` with the arguments `fight`
gives the editor: `--open world:<world>/<place or entry>`, the setting) as a child process, which opens the world's
form in a new browser tab; where it can't be started, the message line SHALL say "run `uv run editor --open
world:<world>/<id>` in a terminal: the world is read again once saved" and the command SHALL be copied to the
clipboard. The world screen SHALL read the world again once its file changes, whichever way the editor ran.

#### Scenario: The web editor in a new tab

- **WHEN** the DM view in a web session has the cursor in the Ashford `to_town` entry and `E` is pressed
- **THEN** `editor --web --open world:Ashford/to_town` is started as a child process, the message line says "editing
  the world... (it is read again once saved)" and nothing is copied

#### Scenario: No console to open

- **WHEN** the DM view in a web session can't start the editor, the cursor in the Ashford `to_town` entry, and `E`
  is pressed
- **THEN** the message line says "run `uv run editor --open world:Ashford/to_town` in a terminal: the world is read
  again once saved" and the client receives a `copy` of that command

#### Scenario: A place added from the browser

- **WHEN** the DM presses `E` in the browser and the (fake) launcher adds a place `cellar` with an entry on `town`
- **THEN** the town map offers the `cellar` entry without the tab being reloaded

### Requirement: The world drawn as Textual draws it

For the world's screens, the layout engine's rectangles SHALL equal the regions Textual gives their widgets under the
adapter, and the renderer's cells SHALL equal Textual's screen cell for cell (character, colours, bold, italic,
underline, strike): the world screen of Ashford at 160×45, 120×40 and 100×30, the DM view with the risk heat and with
the danger overlay rated, the DM app with the party in a place, the journal, the tend screen, the trade panel with its
count screen, the partner list, the talk screen with a greyed choice, the DM menu, the DM form with a select open, the
save-as name, the Load screen and its question, and a peaceful place in peace and in its brawl.

#### Scenario: The world screen at three sizes

- **WHEN** the world screen of a chronicle of Ashford is drawn after three moves at 160×45, 120×40 and 100×30
- **THEN** at each size every component's rectangle and every cell of the screen equal Textual's

#### Scenario: The DM form with a select open

- **WHEN** the DM form for Give is open over the DM view at 160×45 and its fighter select is opened
- **THEN** every cell, the open overlay and the compact fields included, equals Textual's

#### Scenario: A greyed choice

- **WHEN** the talk screen with an NPC shows a choice that needs what the fighter doesn't carry, at 160×45
- **THEN** every cell equals Textual's, the greyed choice with its reason in italics included

### Requirement: The world's tests on the presenters, counted

The world's `tui_fight` tests SHALL run on the presenter harness, one for one (the world screen, a place with peace,
talk and trade, the saves and the Load screen, and the DM view and the DM app: 88 on 2026-11-03, 19, 38, 13 and 18), except
the adapter tests that prove what only Textual or the terminal does (7, named in the design), which keep `tui_fight`.
Per screen, the tests on the harness plus the adapter tests SHALL be at least as many as before, and
`docs/dev/testing.md` SHALL record both counts per screen.

#### Scenario: The world's counts hold

- **WHEN** the tests are collected after the change
- **THEN** for each of the four screens the harness tests plus its `tui_fight` tests are at least the count before (19,
  38, 13, 18), and the world screen's harness tests carry no `tui_*` marker

### Requirement: The world at parity

The world screen, its dialogs, a chronicle's places, the saves and the Load screen, the DM view and the DM app SHALL be
at parity in the browser: their cells equal Textual's (the parity test), their behaviour that of their harness tests, a
browser smoke test driving them with keys and the mouse, a side-by-side page of the manual's world recipes
(`world-screen`, `dm-menu`, `danger-overlay`, `journal`, `peace`, `trade`) signed off by the user, and their speed
within the roadmap's budget against the Textual world screen. `tests/bench_ui.py --world` SHALL measure, median and
p95 on a chronicle of Ashford at 160×45: start-up to the world screen's first paint, key to paint for a cursor move, a
move (Enter), `D`, opening the trade panel, and a step in a peaceful place, printed beside the budget (one frame at p95
for a cursor move; the others no slower than Textual's). No test SHALL assert the timings.

#### Scenario: A walk in Chromium

- **WHEN** the world screen of Ashford is open in Chromium and `right` three times, then Enter, then `j` are pressed
- **THEN** the paints show the cursor moving, the party at 7,6 with the clock and log moved on, then the journal over
  the world screen

#### Scenario: Two tabs in Chromium

- **WHEN** two Chromium pages of one server show the world screen of one chronicle and Enter moves the party in the
  first
- **THEN** the second page paints the party at its new cell without a key pressed in it

#### Scenario: The world's rows

- **WHEN** `uv run python tests/bench_ui.py --world` runs with Chromium available
- **THEN** it prints a row each for the start-up, the cursor move, the move, `D`, the trade panel and the peaceful step,
  for Textual and for the web

