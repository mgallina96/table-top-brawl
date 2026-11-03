## MODIFIED Requirements

### Requirement: A world in the browser

`uv run fight` SHALL play in a browser tab, through the web host, a world: `--world NAME|PATH` (the party picker,
then a new chronicle and its world screen), `--resume` of a chronicle's folder (its world screen, or the place in
progress) with `--auto`, and in the start menu New world (the world picker, the party picker, the world screen) and
Resume of a chronicle (and `l` on it: its Load screen, the save loaded, then the chronicle resumed). In one tab the
world screen, the place or encounter it hands over, its fight or peaceful visit and the world screen again SHALL follow
one another as `play()` runs them, a save loaded on any of them reopening what it holds. Quitting the world screen
(ctrl+q) SHALL end a program started from the command line and bring the start menu back, with its resume list read
again, in a program started from it.

#### Scenario: Ashford in a tab

- **WHEN** `fight --no-browser --resume <a new chronicle of Ashford>` runs and a client connects at 160×45
- **THEN** the first screen is the world screen of `region` with the party at 4,6, "Day 1, day" in the sub-title, the
  map focused and the cells within 2 of 4,6 drawn

#### Scenario: Into the bar and back, in one tab

- **WHEN** in the browser the party of Aida Grassi and Pete Rammer stands at The Tavern's door on `town` (the chronicle
  of `tests/tavern.py`) and `e` is pressed
- **THEN** The Tavern opens in peace in the same tab, "In peace: Aida Grassi, Pete Rammer can walk about." in its log,
  and once a party fighter stands on its exit and `L` is pressed the world screen is back with the visit in its log

#### Scenario: New world from the menu

- **WHEN** in the start menu New is opened, New world chosen, Ashford started and the party picker's first two
  fighters picked
- **THEN** the world screen of a new chronicle opens in the tab, and its folder is in the logs folder

#### Scenario: Back to the menu

- **WHEN** a chronicle resumed from the start menu's Resume list is quit with ctrl+q on its world screen
- **THEN** the start menu's home is back, and its Resume list has that chronicle at the top

### Requirement: The DM app in the browser

`uv run fight --dm DIR` SHALL serve the DM app of the chronicle in `DIR` on a server of its own (with `--port`,
`--lan` and `--no-browser`, and its own token under `--lan`): every tab connected to it SHALL run the DM app, the world
screen in the DM view locked on with the DM's keys only. Its heartbeat (`chronicle.dm`) SHALL be written when it opens
and every 10 seconds while at least one tab is connected to its session, no longer once the last tab has gone, again
as soon as a tab reconnects, and removed when the server stops or the DM app is quit.

#### Scenario: The DM's own address

- **WHEN** `fight --no-browser --lan --dm <a chronicle's folder>` runs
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
SHALL share a chronicle only through its files (the log under its lock, the state, the heartbeat, the saves), so
sessions of one server and of two servers SHALL play one chronicle together. A command one session appends SHALL be on
every other session's screen on the same server after that session's event is handled, and on a session of another
process within 2 seconds of the append.

#### Scenario: Two tabs on one chronicle

- **WHEN** two tabs of one server show the world screen of one chronicle and the party is moved to 6,6 in the first
- **THEN** after the first tab's patch, the second tab's next patch shows the party at 6,6, with no second elapsed

#### Scenario: The DM in a terminal, the players in a browser

- **WHEN** the DM app of `fight --dm`, started from a terminal, on a chronicle gives Aida Grassi painkillers while a tab of another `fight`
  process shows its world screen
- **THEN** within 2 seconds the tab's party panel shows the painkillers and its log says "A stranger presses
  painkillers into Aida Grassi's hand."

#### Scenario: The DM loads under the players' tab

- **WHEN** the DM app in one browser loads the day-2 autosave while a players' tab on another server is at day 4
- **THEN** within 2 seconds the players' tab shows day 2 and the line "The DM loaded a save."

### Requirement: The chronicle read when it changes

The world screen SHALL watch its chronicle's log and heartbeat and its world file through its host and read them
(`refresh()`, the world's reload, `DM.present()`) when one of them changed, and check the DM's presence every 10
seconds; it SHALL no longer read the log on a timer. The web server SHALL look at the watched files once a second for
all its sessions and at once after any of its sessions' events, the harness after every event and on every advance of
its clock.

#### Scenario: Nothing changed, nothing read

- **WHEN** the world screen is open in the harness, nothing writes to the chronicle and the clock is advanced 5 seconds
- **THEN** the chronicle's log was not read again and the screen wasn't redrawn

#### Scenario: Another writer's entry

- **WHEN** a second `Chronicle` on the folder appends a move and the harness's clock is advanced 1 second
- **THEN** the world screen shows the party where that move put it

### Requirement: Editing the world from the browser

In the DM view, `E` SHALL start the editor on the world (`--open world:<world>/<place or entry>`, the setting) as a
child process that serves the editor and opens it in a tab of its own, without waiting for it, and the message line
SHALL say "the editor opens in a new tab: the world is read again once saved". The world screen SHALL read the world
again once its file changes.

#### Scenario: No console to open

- **WHEN** the DM view in a session on Linux has the cursor in the Ashford `to_town` entry and `E` is pressed, with the
  launcher faked
- **THEN** no console was asked for, the launcher was given `--open world:Ashford/to_town` and the setting, the screen didn't wait, and the
  message line says "the editor opens in a new tab: the world is read again once saved"

#### Scenario: A place added from the browser

- **WHEN** the DM presses `E` in the browser and the (fake) launcher adds a place `cellar` with an entry on `town`
- **THEN** the town map offers the `cellar` entry without the tab being reloaded

### Requirement: The world drawn as Textual draws it

For the world's screens, the layout engine's rectangles SHALL equal the regions Textual gave their widgets, and the
renderer's cells SHALL equal Textual's screen cell for cell (character, colours, bold, italic, underline, strike), both
as frozen in `tests/__snapshots__/` before Textual was removed: the world screen of Ashford at 160×45, 120×40 and
100×30, the DM view with the risk heat and with the danger overlay rated, the DM app with the party in a place, the
journal, the tend screen, the trade panel with its count screen, the partner list, the talk screen with a greyed
choice, the DM menu, the DM form with a select open, the save-as name, the Load screen and its question, and a
peaceful place in peace and in its brawl.

#### Scenario: The world screen at three sizes

- **WHEN** the world screen of a chronicle of Ashford is drawn after three moves at 160×45, 120×40 and 100×30
- **THEN** at each size every component's rectangle and every cell of the screen equal the frozen ones

#### Scenario: The DM form with a select open

- **WHEN** the DM form for Give is open over the DM view at 160×45 and its fighter select is opened
- **THEN** every cell, the open overlay and the compact fields included, equals the frozen one

#### Scenario: A greyed choice

- **WHEN** the talk screen with an NPC shows a choice that needs what the fighter doesn't carry, at 160×45
- **THEN** every cell equals the frozen one, the greyed choice with its reason in italics included

## REMOVED Requirements

### Requirement: The world's tests on the presenters, counted

**Reason**: The count compared the harness tests plus the adapter's `tui_fight` tests with the Textual suite before
wave 5; the adapter's tests and the marker are deleted with Textual.

**Migration**: The world's tests stay on the presenter harness, unmarked; the counts recorded in `docs/dev/testing.md`
stay as history.

### Requirement: The world at parity

**Reason**: Parity was the gate for leaving Textual; the cut-over closes it, and the Textual world, the DM app in a
terminal and the Textual half of `tests/bench_ui.py` are gone.

**Migration**: The cells are held by the frozen references (`The world drawn as Textual draws it`), the browser by the
world's and the DM app's smoke tests (`web-app`: A browser smoke test per screen), and the speed by
`tests/bench_ui.py`'s web rows against the Textual figures kept in `docs/dev/web.md`.

### Requirement: The world's logic free of Textual

**Reason**: It required `fights.ui.fight.world`, `peace`, `trade`, `dm` and `saves` to re-export the moved names; `src/fights/ui/` is deleted.

**Migration**: "The world's logic in `fights.present`" (below); importers use `fights.present`.

## ADDED Requirements

### Requirement: The world's logic in `fights.present`

The world screen's and the DM app's presenters, the journal, the tend screen, the trade panel with its count and
partner screens, the talk screen, the DM menu and form, the save keys, the save-as name, the Load screen, a place's
fight and a peaceful place's presenters, and the world's loop (`next_screen()`) SHALL live in `fights.present` and load
no `textual` module, and every module of `src/`, `tests/` and `docs/manual/` SHALL import them from there.

#### Scenario: A move in a fresh interpreter

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.world`, opens the world screen of a new
  chronicle of Ashford in a web session at 160×45, moves the cursor right three times and presses Enter
- **THEN** the party stands at 7,6, the log's last line is the move's, and no module whose name starts with `textual`
  is in `sys.modules`

#### Scenario: The drawing helpers' one home

- **WHEN** `docs/manual/screenshots.py` and the tests are searched for `world_map_text`
- **THEN** each import of it is from `fights.present.world.text`
