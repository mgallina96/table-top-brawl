## ADDED Requirements

### Requirement: The start menu

`fight.py` with no sheets, no `--creature`, no `--resume`, no `--scenario` and no `--tournament` SHALL open a start
menu in the fight screen's frame (the header `Brawl`, rounded titled panes lit when focused, the footer). Its list
SHALL offer "New fight", "New scenario" and "New tournament", then every run that can be resumed; a pane beside it SHALL
describe the highlighted entry. Enter SHALL open or start the highlighted entry, `q` and ctrl+q SHALL quit, and `?`
SHALL list the keys. Any of those command-line arguments SHALL skip the menu and behave as before.

#### Scenario: Bare fight

- **WHEN** the player runs `uv run fight` with no arguments
- **THEN** the start menu opens with "New fight", "New scenario" and "New tournament" first

#### Scenario: The command line skips it

- **WHEN** the player runs `uv run fight --scenario dogs_in_the_alley`
- **THEN** the slot screen opens as before, with no start menu

### Requirement: Resuming from the start menu

The start menu SHALL list the runs of the logs folder (`--logs`, default `data/logs/`) that can be resumed, newest
first: each top-level folder holding a fight (`fight.settings`) or a tournament (`tournament.json`), except the
`fights-resolve` CLI's `cli` folder. Each entry SHALL show its kind (fight, scenario or tournament), its name (the
tournament's or scenario's name, else the fighters' names), when it started, and how far it got (the round; for a
tournament its next match, or its winner once it is over). Enter SHALL go on with it exactly as `--resume <folder>`
does. A folder that can't be read SHALL be listed as unusable, and Enter on it SHALL say why and stay on the menu.

#### Scenario: Newest first

- **WHEN** the logs folder holds a fight from 21 October and a tournament from 27 October
- **THEN** the tournament is listed above the fight, with its name, "tournament", its start, and its next match

#### Scenario: Going on with a fight

- **WHEN** the player highlights a saved scenario fight at round 4 and presses Enter
- **THEN** the fight screen opens on that fight at round 4, as `--resume` on its folder would

#### Scenario: A broken folder

- **WHEN** a folder's `fight.settings` is not valid JSON
- **THEN** it is listed as unusable, and Enter on it says it can't be read without leaving the menu

### Requirement: A new fight from the start menu

"New fight" SHALL open a screen listing the fighters folder's sheets and the common creatures: sheets SHALL be ticked
at most once each, creatures added any number of times. Enter SHALL start the fight once at least two fighters are
chosen (otherwise say "pick at least two fighters"), with the map picker over the maps folder (`--maps`, default
`data/maps/`), then the sides, placement and the fight as for the same sheets and `--creature`s on the command line;
Esc SHALL go back to the menu.

#### Scenario: Two sheets and a wolf

- **WHEN** the player ticks Aida Grassi and Zoie Ross, adds one wolf and presses Enter
- **THEN** the map picker opens, and after a map is picked the fight has Aida Grassi, Zoie Ross and Wolf

#### Scenario: Not enough fighters

- **WHEN** the player ticks one sheet and presses Enter
- **THEN** nothing starts and the screen says "pick at least two fighters"

### Requirement: A new tournament from the start menu

"New tournament" SHALL open a list of the tournaments folder's tournaments (`--tournaments`, default
`data/tournaments/`), an unusable one dimmed with its first lint error and not startable, beside a summary of the
highlighted one: its format, entrants (and who the AI plays at the start), rounds with their scenarios, full recovery
and playoff. Enter SHALL start it as `--tournament` with its file does; Esc SHALL go back to the menu.

#### Scenario: Starting a cup

- **WHEN** the player picks "New tournament", highlights the Back Alley Cup and presses Enter
- **THEN** the bracket screen of a new Back Alley Cup opens, auto-play paused

### Requirement: Back to the start menu

The start menu SHALL come back, with its resume list read again, when something started from it ends or is quit (a
fight, a scenario fight, a tournament's bracket); only quitting the menu SHALL end the program. Started from
the command line, the program SHALL exit when it ends, as before.

#### Scenario: A fight then the menu

- **WHEN** the player starts a new fight from the menu and quits it with ctrl+q
- **THEN** the start menu is back, with that fight at the top of the resume list
