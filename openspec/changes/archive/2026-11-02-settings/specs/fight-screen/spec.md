## MODIFIED Requirements

### Requirement: The start menu

`fight.py` with no sheets, no `--creature`, no `--resume`, no `--scenario` and no `--tournament` SHALL open a start
menu in the fight screen's frame (the header `TTBrawl`, rounded titled panes lit when focused, the footer). It SHALL
open on its home: the title "TTBrawl" in ASCII art above two buttons, New and Resume (New focused; Enter or a click
presses the focused one, left and right move between them, `n` and `r` press them), and under them the active
setting's name. `s` SHALL open a list of the settings (each with its name and the chain it extends) with the active one
highlighted; Enter SHALL make the highlighted one active for the rest of the run, so New offers its library, and Esc
SHALL go back to the home unchanged. New SHALL open a list of "New fight", "New scenario" and "New tournament"; Resume a
list of every run that can be resumed, or, with none, say "nothing to resume yet" and stay on the home. Beside either
list a pane SHALL describe the highlighted entry; Enter SHALL open or start the highlighted entry and Esc go back to
the home. `ctrl+q` SHALL quit (a plain `q` does not), and `?` SHALL list the keys. Any of those command-line arguments
SHALL skip the menu and behave as before.

#### Scenario: Bare fight

- **WHEN** the player runs `uv run fight` with no arguments
- **THEN** the start menu opens on its home: the TTBrawl title over the New and Resume buttons, New focused, and the
  default setting's name under them

#### Scenario: New

- **WHEN** the player presses Enter on New
- **THEN** a list of "New fight", "New scenario" and "New tournament" opens, and Esc goes back to the home

#### Scenario: Another setting

- **WHEN** the player presses `s`, highlights Base and presses Enter, then opens New and "New fight"
- **THEN** the home shows Base, and the new fight's list holds base's sheets and creatures only

#### Scenario: Nothing to resume

- **WHEN** the logs folder holds no fight or tournament and the player presses `r`
- **THEN** the home says "nothing to resume yet" and stays

#### Scenario: The command line skips it

- **WHEN** the player runs `uv run fight --scenario dogs_in_the_alley`
- **THEN** the slot screen opens as before, with no start menu

### Requirement: Resuming from the start menu

The start menu's Resume list SHALL hold the runs of the logs folder (`--logs`, default `data/logs/`) that can be
resumed, newest first, whatever their setting: each top-level folder holding a fight (`fight.settings`) or a
tournament (`tournament.json`), except the `fights-resolve` CLI's `cli` folder. Each entry SHALL show its kind (fight,
scenario or tournament), its name (the tournament's or scenario's name, else the fighters' names), its setting's name,
when it started, and how far it got (the round; for a tournament its next match, or its winner once it is over). Enter
SHALL go on with it exactly as `--resume <folder>` does, in the run's own setting. A folder that can't be read, or
whose setting doesn't exist, SHALL be listed as unusable, and Enter on it SHALL say why and stay on the menu.

#### Scenario: Newest first

- **WHEN** the logs folder holds a fight from 21 October and a tournament from 27 October
- **THEN** the tournament is listed above the fight, with its name, "tournament", its setting, its start, and its
  next match

#### Scenario: Going on with a fight

- **WHEN** the player highlights a saved scenario fight at round 4 and presses Enter
- **THEN** the fight screen opens on that fight at round 4, as `--resume` on its folder would

#### Scenario: A run of another setting

- **WHEN** modern-city is active and the player resumes a fight started in base
- **THEN** the fight opens in base

#### Scenario: A broken folder

- **WHEN** a folder's `fight.settings` is not valid JSON
- **THEN** it is listed as unusable, and Enter on it says it can't be read without leaving the menu

#### Scenario: A missing setting

- **WHEN** a folder's `fight.settings` says `"setting": "fantasy"` and there is no such setting
- **THEN** it is listed as unusable, and Enter on it says "unknown setting 'fantasy'"
