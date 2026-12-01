# web-fight Specification

## Purpose
TBD - created by archiving change web-fight. Update Purpose after archive.
## Requirements
### Requirement: A fight in the browser

`uv run fight --web` SHALL play in a browser tab, through the web host, what `uv run fight` plays in the terminal for
a fight: the sheets and `--creature`s given (the map picker first, unless `--map`, `--place` or `--zone` says where),
`--resume` of a fight folder, and `--scenario` (its slot screen for the slots the sheets given don't fill), with the
fight's flags (`--seed`, `--auto`, `--delay`, `--motion`, `--callouts`, `--map`, `--place`, `--zone`, `--auto-place`,
`--env`, `--tiles`, `--no-log`) as `fight` reads them; the program SHALL end when that fight is quit. Tournaments and
campaigns (`--tournament`, `--campaign`, `--resume` of their folders) SHALL play as the `web-campaign-tournament`
capability says, and `--world`, `--dm` and `--resume` of a chronicle's folder their world (the `web-world`
capability). No flag of `fight` SHALL make `fight --web` print that something isn't in the web version yet.

#### Scenario: Two sheets in a tab

- **WHEN** `fight --web --no-browser --port 8766 "Aida Grassi" "Zoie Ross" --map "Night Alley" --auto-place --seed 3`
  runs and a client connects at 160×45
- **THEN** the first screen is the fight screen with Aida Grassi and Zoie Ross in the roster, Night Alley in the map
  pane, and the first fighter's action list focused

#### Scenario: A scenario's slots first

- **WHEN** `fight --web --no-browser --scenario "Dogs in the Alley"` runs with no sheets and a client connects
- **THEN** the slot screen of Dogs in the Alley is shown, titled "Dogs in the Alley: fill the slots", with the slots
  First in and Second in

#### Scenario: A world on the command line

- **WHEN** `fight --web --no-browser --world Ashford` runs and a client connects
- **THEN** the party picker for Ashford is shown, and no not-here-yet line is printed

### Requirement: The start menu's fights in the browser

The web start menu SHALL open New fight (the fighter picker), New scenario (the scenario picker) and Resume of a
fight's folder in the same tab, as in the terminal; quitting what they opened (ctrl+q) SHALL bring the start
menu back with its resume list read again, and a setup error (what `p.error()` says) SHALL come back as the menu's
message line, as `menu()` shows it. New tournament, New campaign and Resume of their folders SHALL open as the
`web-campaign-tournament` capability says, and New world and Resume of a chronicle as the `web-world` capability
says; none of them SHALL notify that it isn't in the web version yet.

#### Scenario: Two sheets and a wolf, in the browser

- **WHEN** in the web start menu the player opens New fight, ticks Aida Grassi and Zoie Ross, adds one wolf, presses
  Enter and picks `alley.json` in the map picker
- **THEN** the fight screen opens with Aida Grassi, Zoie Ross and Wolf, placement first for the three of them

#### Scenario: A fight then the menu, in the browser

- **WHEN** a fight started from the web start menu is quit with ctrl+q
- **THEN** the start menu's home is back, and its Resume list has that fight at the top

#### Scenario: The world doesn't wait

- **WHEN** in the web start menu New world is opened and Ashford is chosen
- **THEN** the party picker for Ashford is shown and no not-here-yet notification is given

### Requirement: The fight's logic free of Textual

The fight's logic SHALL be free of Textual.
The fight screen's presenter, its areas (`board`, `actions`, `roster`, `log_strip` with its `undo`, `autoplay`), its
screens' presenters (the map picker, placement, the roster dialog, the sides screen, the add-object screen, the target
list, the scene tags, the scenario picker, the slot screen), the play loop and the fight's setup (`FightSetup` from the
command line's or the start menu's arguments) SHALL live in `fights.present` and load no `textual` module; `fights.web`
SHALL import nothing of `fights.ui`. `fights.fight` and `src/fights/ui/fight/` SHALL re-export every name another
module of `src/` imports from them.

#### Scenario: A turn in a fresh interpreter

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.fight`, builds the fight of two fixture sheets
  on `alley.json` in a web session at 160×45, and plays a jab with `x`
- **THEN** the log's last lines are the jab's, and no module whose name starts with `textual` is in `sys.modules`

#### Scenario: The old names still work

- **WHEN** a test reads `fights.fight.KeysScreen`, `fights.fight.binding_rows`, `fights.fight.SlotScreen`,
  `fights.fight.SidesScreen`, `fights.fight.load_settings` and `fights.fight.scenario_setup`
- **THEN** each is defined, and the setup functions are the objects of `fights.present.fight.setup` of the same name

### Requirement: The AI's pick and auto-play through the context

The AI's pick for an auto fighter SHALL be computed by a worker run through the presenter's context, on copies of the
sheets and the ground, and its result SHALL be applied only if it is still the pick of that fighter's turn and
auto-play isn't paused; the delay before an auto turn is played SHALL be a timer of the context (`max(delay,
MIN_DELAY)` seconds), cancelled on a pause, an undo, a roster change and quit. While the worker runs, Act, Dry run,
undo, the roster and adding an object SHALL warn "The AI is still thinking" and do nothing, and every other key SHALL
be answered.

#### Scenario: A result that lands after a pause

- **WHEN** fighter A is played by the AI, its pick's worker is still running, `p` is pressed and then the worker is let
  finish
- **THEN** auto-play is paused, no auto turn is scheduled, nothing was played and no "AI (A):" line was logged

#### Scenario: The screen answers while the AI thinks

- **WHEN** the AI's worker for the auto fighter is running and `D` is pressed, then `x`
- **THEN** the Details pane has the focus after `D`, and after `x` a warning says "The AI is still thinking" and the
  log is unchanged

#### Scenario: The delay on the clock

- **WHEN** the auto fighter's pick lands with the delay at 0.8 seconds and the clock is advanced 0.7, then 0.1 seconds
- **THEN** the turn is played after the second advance only

### Requirement: Copying to the clipboard

The fight SHALL copy text through the context.
`s` (the latest summary, with the positions line first under `P`) and ctrl+c (the text selected in the log with the
mouse) SHALL copy through the context: in Textual to the terminal's clipboard as before, in the browser by a `copy`
message the client writes to the browser's clipboard. A copy the browser refuses SHALL warn "Copy failed: the browser
refused the clipboard".

#### Scenario: The summary in the browser

- **WHEN** a jab has been played in the browser and `s` is pressed
- **THEN** the client receives a `copy` message holding that turn's summary, and the toast says what `s` says in the
  terminal

#### Scenario: The log's selection

- **WHEN** the mouse goes down on the first character of the log's second line, moves to the end of its third line and
  goes up, then ctrl+c is pressed
- **THEN** the copied text is those two lines joined by a newline, and "Copied" is shown

