## MODIFIED Requirements

### Requirement: Starting a fight

The system SHALL start from sheet files and common creatures (`--creature ID`, repeatable, spawned into the fight's
folder), with optional scene tags (`--env`), seed, and alternative common actions and creatures paths, and SHALL open
the fight's folder (`logs/<date>_<time>/`, or the `--resume` folder) as the fight whose state is read and saved, with
`--no-log` too. A new fight SHALL start every fighter on their starting status with an empty ground. It SHALL refuse
to start with fewer than two characters, with two characters of the same name, or when fewer than two are alive or
nobody is standing. `--reset` with `--resume` SHALL first put every fighter back on their starting status and empty
the ground; without `--resume` it SHALL change nothing and say on stderr that a new fight always starts fresh.

#### Scenario: Needs two

- **WHEN** only one sheet is given
- **THEN** it exits with "need at least two characters" and no app runs

#### Scenario: A finished fight is refused

- **WHEN** a fight in which one of two fighters died is resumed
- **THEN** it exits saying the fight is already over (use --reset)

#### Scenario: Reset first

- **WHEN** `--resume DIR --reset` is given and a fighter is down in that fight
- **THEN** that fighter's status equals their starting status before the fight starts

#### Scenario: A new fight is fresh

- **WHEN** a fight is started with a sheet whose last fight left them down
- **THEN** they start with full HP and the sheet file is not written

### Requirement: Acting and dry runs

The system SHALL check legality for the selected action, target, object and compel target and report why it is
blocked. Act SHALL resolve it, save every fighter's status and the ground in the fight's state, clean up, log the
beat, rolls, checks, flags and narrator line, and start the next turn; it SHALL write no sheet file. Dry run SHALL
resolve it on copies of the whole scene and restore the pool, changing nothing.

#### Scenario: Dry run changes nothing

- **WHEN** a dry run of a pick-up is made
- **THEN** the fight's state and the ground pool are unchanged and the log is tagged DRY RUN

#### Scenario: Blocked action

- **WHEN** the selected action is not legal
- **THEN** Act notifies the reason and nothing is resolved

#### Scenario: Act saves the fight, not the sheets

- **WHEN** a jab lands on Dario
- **THEN** the fight folder's `fight.state` records Dario's lower hp and his sheet file is unchanged

### Requirement: Joining and spawning

The system SHALL offer as join candidates the sheets in every folder a fighter of this fight came from and in the
fight's folder, plus a typed path, and a spawn row per common creature. A joiner SHALL come in with this fight's state
for them when it has one (they fled or left earlier), else on their starting status; the optional reset SHALL put
them on their starting status either way. A joiner SHALL be standing and not already in the fight, roll initiative,
be inserted into the order without changing whose turn it is, and be placed on a free cell through the placement
screen (the cursor starting by an exit), arriving apart from everyone who isn't adjacent. Joining a finished fight
SHALL restart it with the fighter after the last actor.

#### Scenario: Spawning two wolves

- **WHEN** a wolf is spawned twice from the roster
- **THEN** "Wolf" and "Wolf 2" join, both in the wolf pack, with their sheets in the fight's folder, each on its own
  cell

#### Scenario: Rejoin after the end

- **WHEN** the fight is over and a sheet joins
- **THEN** the fight resumes and the buttons are enabled again

#### Scenario: Back as they left

- **WHEN** Lucia fled with hp 5 and joins again without reset
- **THEN** she comes back with hp 5

### Requirement: Saved settings and resuming

The system SHALL keep `fight.settings` in the fight's folder (sheets in the fight as absolute paths, sides,
lethality, scene tags, the map as an absolute path, the deploy zones by side), written atomically and only when
something changed: at every turn start, at the end, after the sides screen and when the scene tags change. `--resume
DIR` SHALL bring back the listed sheets (one moved is looked for next to the settings, one gone is skipped with a
message), their statuses and the ground from the folder's `fight.state`, the settings, the map (a missing map file
falls back to the default arena with a message), the zones and the same log file, with `--side`, `--lethality`,
`--env`, `--map` and `--zone` given too winning and extra sheet files joining; initiative is rolled again. A state
entry that matches no loaded sheet SHALL be kept and reported on stderr ("fight.state: no sheet named Marco"). A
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

- **WHEN** a fight saved on Warehouse with A at 30,40 is resumed with `--map maps/arena.json`
- **THEN** no picker is shown, the fight is on the arena, and A is placed again

#### Scenario: Two fights, one fighter

- **WHEN** Marco is down in the fight in `logs/a/` and a new fight with Marco is started
- **THEN** Marco is fresh in the new fight, and resuming `logs/a/` still finds him down

### Requirement: Objects on the ground

The system SHALL show the ground pool when the highlighted action picks something up (objects the actor can't lift
dimmed) and pass the highlighted entry itself so the engine takes it off the ground, and SHALL let the user add an
instance of a common object to the ground with `n`.

#### Scenario: Adding an object

- **WHEN** a baseball bat is added with `n`
- **THEN** it appears in the ground pool and the fight's state is saved with it
