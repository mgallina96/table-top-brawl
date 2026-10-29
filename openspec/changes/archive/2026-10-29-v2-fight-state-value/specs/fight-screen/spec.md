## MODIFIED Requirements

### Requirement: Acting and dry runs

The system SHALL check legality for the selected action, target, object and compel target and report why it is
blocked. Act SHALL apply it to the fight's session (resolve, clean up, one `act` entry in `fight.commands`, every
fighter's status and the ground in `fight.state`), log the beat, rolls, checks, flags and narrator line, and start the
next turn; it SHALL write no sheet file. Dry run SHALL resolve it on the current state and show the state it returns,
keeping nothing: the session's state, the ground and the fight's files stay as they were.

#### Scenario: Dry run changes nothing

- **WHEN** a dry run of a pick-up is made
- **THEN** the fight's state, its ground and `fight.commands` are unchanged and the log is tagged DRY RUN

#### Scenario: Blocked action

- **WHEN** the selected action is not legal
- **THEN** Act notifies the reason and nothing is resolved

#### Scenario: Act saves the fight, not the sheets

- **WHEN** a jab lands on Dario
- **THEN** the fight folder's `fight.state` records Dario's lower hp and his sheet file is unchanged

### Requirement: Saved settings and resuming

The system SHALL keep `fight.settings` in the fight's folder (sheets in the fight as absolute paths, lethality, the
map as an absolute path, the deploy zones by side), written atomically and only when something changed: at every
turn start, at the end and after the sides screen. The sides and the scene tags SHALL be saved in `fight.state`
(changed through `sides` and `env` entries of the fight's log); an older `fight.settings` that still has `sides` or
`env` SHALL give the fight's state its values once and lose them at its next write. `--resume
DIR` SHALL bring back the listed sheets (one moved is looked for next to the settings, then by its file name in the fighters folder (`--fighters`, default
`data/fighters/`), one gone is skipped with a message), their statuses, the ground, the sides and the scene tags from the folder's `fight.state`, the settings, the map (a missing map file
falls back to the default arena with a message), the zones and the same log file, with `--side`, `--lethality`,
`--env`, `--map` and `--zone` given too winning (as `sides` and `env` entries) and extra sheet files joining;
initiative is rolled again; the fight's log goes on in the same `fight.commands`. A state
entry that matches no sheet, neither a loaded one nor one in the loaded sheets' folders or the fight's folder, SHALL be
kept and reported on stderr ("fight.state: no sheet named Marco (renamed?), its entry is kept"). A
resumed fight SHALL never show the map picker. A settings file without zones SHALL load with none. Positions SHALL
come from the fight's state, except recorded cells that don't fit the map, which are dropped and placed again.

#### Scenario: Resume a fight

- **WHEN** `--resume` points at a fight folder with two sheets, a wolf, sides, scene tags and a map saved
- **THEN** the app starts with those three fighters, sides, lethality, scene tags and map, everyone where they stood
  and as hurt as they were, logging to the same file

#### Scenario: Not rewritten without a change

- **WHEN** a turn changes none of the settings
- **THEN** `fight.settings` is not rewritten

#### Scenario: Zones come back

- **WHEN** a fight started with `--zone red=2,20,11,29` is resumed
- **THEN** a red joiner is placed inside that rectangle

#### Scenario: Older settings

- **WHEN** a `fight.settings` without zones is resumed
- **THEN** the fight starts with no zones

#### Scenario: Resume with another map

- **WHEN** a fight saved on Warehouse with A at 30,40 is resumed with `--map data/maps/arena.json`
- **THEN** no picker is shown, the fight is on the arena, and A is placed again

#### Scenario: Two fights, one fighter

- **WHEN** Marco is down in the fight in `data/logs/a/` and a new fight with Marco is started
- **THEN** Marco is fresh in the new fight, and resuming `data/logs/a/` still finds him down

#### Scenario: A fight recorded before the move

- **WHEN** a fight whose settings list `.../Fights/fighters/zoie_ross.json` (no longer there) is resumed
- **THEN** it goes on with `data/fighters/zoie_ross.json`, with no "is gone" message

### Requirement: Objects on the ground

The system SHALL show the ground pool when the highlighted action picks something up (objects the actor can't lift
dimmed) and pass the highlighted entry's index in the ground so the engine takes it off the ground, and SHALL let
the user add an instance of a common object to the ground with `n`.

#### Scenario: Adding an object

- **WHEN** a baseball bat is added with `n`
- **THEN** it appears on the ground, the fight's state is saved with it and the log has a `ground` entry

