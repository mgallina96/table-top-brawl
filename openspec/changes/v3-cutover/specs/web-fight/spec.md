## MODIFIED Requirements

### Requirement: A fight in the browser

`uv run fight` SHALL play in a browser tab, through the web host, a fight: the sheets and `--creature`s given (the map
picker first, unless `--map`, `--place` or `--zone` says where), `--resume` of a fight folder, and `--scenario` (its
slot screen for the slots the sheets given don't fill), with the fight's flags (`--seed`, `--auto`, `--delay`,
`--motion`, `--callouts`, `--map`, `--place`, `--zone`, `--auto-place`, `--env`, `--tiles`, `--no-log`); the program
SHALL end when that fight is quit. `--tournament`, `--campaign` and `--resume` of their folders SHALL play their run
(the `web-campaign-tournament` capability), and `--world`, `--dm` and `--resume` of a chronicle's folder their world
(the `web-world` capability).

#### Scenario: Two sheets in a tab

- **WHEN** `fight --no-browser --port 8766 "Aida Grassi" "Zoie Ross" --map "Night Alley" --auto-place --seed 3`
  runs and a client connects at 160×45
- **THEN** the first screen is the fight screen with Aida Grassi and Zoie Ross in the roster, Night Alley in the map
  pane, and the first fighter's action list focused

#### Scenario: A scenario's slots first

- **WHEN** `fight --no-browser --scenario "Dogs in the Alley"` runs with no sheets and a client connects
- **THEN** the slot screen of Dogs in the Alley is shown, titled "Dogs in the Alley: fill the slots", with the slots
  First in and Second in

#### Scenario: A tournament on the command line

- **WHEN** `fight --no-browser --tournament "Back Alley Cup"` runs and a client connects
- **THEN** the Back Alley Cup's bracket is shown, and no not-here-yet line is printed

#### Scenario: A world on the command line

- **WHEN** `fight --no-browser --world Ashford` runs and a client connects
- **THEN** the party picker for Ashford is shown, and no not-here-yet line is printed

## REMOVED Requirements

### Requirement: The fight's tests on the presenters, counted

**Reason**: The count compared the harness tests plus the adapter's `tui_fight` tests with the Textual suite before
wave 4; the adapter's tests and the `tui_fight` marker are deleted with Textual.

**Migration**: The fight's tests stay on the presenter harness, unmarked; the counts per screen recorded in
`docs/dev/testing.md` by wave 4 stay as history.

### Requirement: The start menu's fights in the browser

**Reason**: Its text and scenarios were about `fight --web` and the screens not yet in the web version; with the web the only front end and every screen in it, the requirement is restated without them.

**Migration**: "Fights from the start menu" (below).

### Requirement: The fight's logic free of Textual

**Reason**: It required `fights.fight` and `src/fights/ui/fight/` to re-export every moved name for the Textual side; `src/fights/ui/` is deleted and `fights.fight` keeps only its entry point.

**Migration**: "The fight's logic in `fights.present`" (below); importers use `fights.present`.

## ADDED Requirements

### Requirement: Fights from the start menu

In the start menu, New fight (the fighter picker), New scenario (the scenario picker) and Resume of a fight's folder
SHALL open their screens in the same tab; quitting what they opened (ctrl+q) SHALL bring the start menu back with its
resume list read again, and a setup error (what `p.error()` says) SHALL come back as the menu's message line, as
`menu()` shows it. New tournament, New campaign and Resume of their folders SHALL open as the
`web-campaign-tournament` capability says, and New world and Resume of a chronicle as the `web-world` capability says.

#### Scenario: Two sheets and a wolf, in the browser

- **WHEN** in the start menu the player opens New fight, ticks Aida Grassi and Zoie Ross, adds one wolf, presses
  Enter and picks `alley.json` in the map picker
- **THEN** the fight screen opens with Aida Grassi, Zoie Ross and Wolf, placement first for the three of them

#### Scenario: A fight then the menu, in the browser

- **WHEN** a fight started from the start menu is quit with ctrl+q
- **THEN** the start menu's home is back, and its Resume list has that fight at the top

### Requirement: The fight's logic in `fights.present`

The fight screen's presenter, its areas (`board`, `actions`, `roster`, `log_strip` with its `undo`, `autoplay`), its
screens' presenters (the map picker, placement, the roster dialog, the sides screen, the add-object screen, the target
list, the scene tags, the scenario picker, the slot screen), the play loop and the fight's setup (`FightSetup` from the
command line's or the start menu's arguments) SHALL live in `fights.present` and load no `textual` module.
`fights.fight` SHALL hold the command line's `parser()` and `main()` only, and every other module SHALL import the fight's
names from `fights.present`.

#### Scenario: A turn in a fresh interpreter

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.fight`, builds the fight of two fixture sheets
  on `alley.json` in a web session at 160×45, and plays a jab with `x`
- **THEN** the log's last lines are the jab's, and no module whose name starts with `textual` is in `sys.modules`

#### Scenario: The entry point only

- **WHEN** the classes and functions `fights.fight` defines are listed
- **THEN** it defines no class, `main` and `parser` are among its functions, and `load_settings` and
  `scenario_setup` are found in `fights.present.fight.setup` and not in `fights.fight`
