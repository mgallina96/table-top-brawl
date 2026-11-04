## MODIFIED Requirements

### Requirement: A fight in the browser

`uv run fight --web` SHALL play in a browser tab, through the web host, what `uv run fight` plays in the terminal for
a fight: the sheets and `--creature`s given (the map picker first, unless `--map`, `--place` or `--zone` says where),
`--resume` of a fight folder, and `--scenario` (its slot screen for the slots the sheets given don't fill), with the
fight's flags (`--seed`, `--auto`, `--delay`, `--motion`, `--callouts`, `--map`, `--place`, `--zone`, `--auto-place`,
`--env`, `--tiles`, `--no-log`) as `fight` reads them; the program SHALL end when that fight is quit. Tournaments and
campaigns (`--tournament`, `--campaign`, `--resume` of their folders) SHALL play as the `web-campaign-tournament`
capability says. With `--world`, `--dm`, or `--resume` of a chronicle's folder, `fight --web` SHALL print "<what>
isn't in the web version yet: run `uv run fight` for it" and exit with status 1.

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

- **WHEN** `fight --web --world "Ashford"` runs
- **THEN** it prints "Ashford isn't in the web version yet: run `uv run fight` for it" and exits with status 1

### Requirement: The start menu's fights in the browser

The web start menu SHALL open a fight's screens in the same tab, as in the terminal, from New fight (the fighter
picker), New scenario (the scenario picker) and Resume of a fight's folder; quitting what they opened (ctrl+q) SHALL bring the start
menu back with its resume list read again, and a setup error (what `p.error()` says) SHALL come back as the menu's
message line, as `menu()` shows it. New tournament, New campaign and Resume of their folders SHALL open as the
`web-campaign-tournament` capability says. New world and Resume of a chronicle SHALL still notify "<what> isn't in the
web version yet: run `uv run fight` for it".

#### Scenario: Two sheets and a wolf, in the browser

- **WHEN** in the web start menu the player opens New fight, ticks Aida Grassi and Zoie Ross, adds one wolf, presses
  Enter and picks `alley.json` in the map picker
- **THEN** the fight screen opens with Aida Grassi, Zoie Ross and Wolf, placement first for the three of them

#### Scenario: A fight then the menu, in the browser

- **WHEN** a fight started from the web start menu is quit with ctrl+q
- **THEN** the start menu's home is back, and its Resume list has that fight at the top

#### Scenario: The world still waits

- **WHEN** in the web start menu New world is opened and Ashford is chosen
- **THEN** a notification says "New world isn't in the web version yet: run `uv run fight` for it" and the world list
  is still shown
