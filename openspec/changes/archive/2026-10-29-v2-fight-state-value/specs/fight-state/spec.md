## ADDED Requirements

### Requirement: A fight is a value

The engine SHALL hold everything that changes during a fight in a `FightState` value (`src/fights/engine/state.py`):
each fighter's status by id (the keys `current_status` had), who is present, the objects on the ground, the traps'
state, the sides, the scene tags and the AI's-view switch, pointing to read-only definitions (the sheets by id, the
common library, the map) shared by every state of the fight. No engine function SHALL change a `FightState` it is
given; the engine SHALL keep no fight state in module globals (no `FIGHT`, `POOL`, `TRAPS`, `_PLACED`,
`_ACTIONS_MEMO`, `HIDE_UNREVEALED` or `_TRAPS_VIEW`).

#### Scenario: Two states of one fight

- **WHEN** a jab is resolved on a state where B has hp 20 and the jab deals 4
- **THEN** the returned state gives B hp 16, the given state still gives B hp 20, and both share B's sheet

#### Scenario: Two fights at once

- **WHEN** a bottle is dropped in one state and another state of another fight is resolved in the same process
- **THEN** the other state's ground has no bottle

### Requirement: Sessions keep a fight folder

`R.open_fight(folder)` SHALL return a `Session`: the fight's current state and its folder. Every change to the
session's state SHALL go through one of its methods (act, upkeep, place, range, join, leave, status, ground, sides,
env, reset, map), each of which computes the new state with the engine's pure functions, appends one entry to the
command log and rewrites `fight.state`. Two sessions SHALL never share state.

#### Scenario: An act is one entry

- **WHEN** a session in `data/logs/x/` acts a jab of A on B
- **THEN** `data/logs/x/fight.commands` has one more line with `"op": "act"`, the command and the dice drawn, and
  `fight.state` records B's lower hp

#### Scenario: Nothing outside the methods

- **WHEN** a fighter is placed through `Session.place()`
- **THEN** the log has a `place` entry for that id and cell

### Requirement: The command log

The system SHALL keep `fight.commands` in the fight's folder: JSON lines, the first `{"format": 1, "seed",
"opening", "sheets"}` (the state the log starts from, the fight's seed, every sheet's path by id), then one entry per
change in order (`n`, `op` and its fields). An `act` or `upkeep` entry SHALL record every roll it made as `[name, who_id,
spec, value]`. Dry runs, AI suggestions, initiative rolls and app settings SHALL not be logged. A folder without the file
SHALL start one at its first change, whose opening is the state as it was then.

#### Scenario: The dice are kept

- **WHEN** a jab is acted with an attack of 7, a defense of 6 and a damage of 3
- **THEN** its entry's `dice` is `[["attack", "a", "1d10", 7], ["defense", "b", "1d10", 6], ["damage", "b", "1d4", 3]]`

#### Scenario: A dry run leaves no trace

- **WHEN** a dry run is made on the fight screen
- **THEN** `fight.commands` is unchanged

### Requirement: Replay

`R.replay(folder)` SHALL rebuild a fight from its log: the opening state, then every entry through its operation,
with the recorded dice handed back in order; the result SHALL equal the folder's `fight.state`. A replay whose action
asks for a roll the log doesn't have, or one of another name or spec, SHALL stop naming the entry ("replay: entry 12
rolled damage 1d6, the log has attack 1d10").

#### Scenario: A whole fight again

- **WHEN** a fight of 30 turns is played on the fight screen and its folder is replayed
- **THEN** the replayed state equals `fight.state`

#### Scenario: An edited sheet

- **WHEN** a sheet's jab is changed to roll 1d6 after the fight logged a jab rolling 1d4, and the fight is replayed
- **THEN** the replay stops naming that entry

### Requirement: Undo

`Session.undo()` SHALL take the last entry of the log back: the session's state SHALL be the one before it, the
entry SHALL be removed from `fight.commands` and `fight.state` rewritten. With no entry left it SHALL say "nothing to
undo" and change nothing.

#### Scenario: Taking a jab back

- **WHEN** B has hp 16 after a jab and the session undoes
- **THEN** B has hp 20 again, in memory and in `fight.state`, and the log has one entry less

#### Scenario: At the opening

- **WHEN** a session whose log has no entries undoes
- **THEN** it reports "nothing to undo" and both files are unchanged

## MODIFIED Requirements

### Requirement: Sheets hold no fight state

The system SHALL never write a fighter's status to a sheet file, and SHALL never keep it on a sheet in memory:
`R.load(path)` SHALL return the sheet as a definition (validated, with `_path`, without `current_status`). A fighter's
status SHALL come from the fight's state: the entry for the sheet's id when there is one, else a deep copy of
`starting_status` without `position` and `died_at` when the fighter joins. A `current_status` left in a sheet file
SHALL be ignored, except when migrating a fight from before fight states (see Older fight folders).

#### Scenario: Fresh in a new fight

- **WHEN** Marco's sheet joins a fight whose state has no entry for Marco's id
- **THEN** Marco's status equals his `starting_status` and has no `position`

#### Scenario: The fight's state wins

- **WHEN** the fight's state records Marco's id with hp 6 at 3,4 and the fight is opened
- **THEN** Marco's status has hp 6 and position [3, 4]

#### Scenario: A leftover is ignored

- **WHEN** a sheet file still has a `current_status` with hp 2 and joins a new fight
- **THEN** the fighter's hp is its starting hp, and the loaded sheet has no `current_status`

#### Scenario: Saving leaves the sheet alone

- **WHEN** a fighter is hurt in a session and the session saves
- **THEN** the sheet file is byte-for-byte what it was

### Requirement: The fight state file

The system SHALL keep a fight's current state in `fight.state` in the fight's folder: a JSON object `{"version": 3,
"seq": n, "fighters": {id: status}, "present": [ids], "ground": [objects on the ground], "terrain": {"spent": [[x, y,
i]], "revealed": [[x, y]]}, "sides": {id: side}, "env": [tags]}`, plus `"map"` on a map with levels as before
(`seq`: the last log entry it includes). `R.open_fight(folder)` SHALL read it when it exists; a missing file or
folder SHALL be an empty fight, created on the first change. Every change SHALL rewrite the whole file atomically
(temporary file in the folder, then replace). Entries for fighters not present SHALL be kept. An invalid file SHALL
stop with a message naming it, and a file with a newer `version` SHALL stop with "fight.state: version 4 is newer than
this program". When the log has an entry past `seq` (the state was not rewritten after the entry was appended), the
open SHALL apply it.

#### Scenario: Two fighters, one file

- **WHEN** Marco and Dario act in a session opened on `data/logs/x/`
- **THEN** `data/logs/x/fight.state` has both ids under `fighters`, the ground under `ground` and the traps' state
  under `terrain`

#### Scenario: A fighter who left

- **WHEN** Lucia fled, is no longer present, and Marco acts
- **THEN** the state still has Lucia's entry under `fighters`, and `present` doesn't list her

#### Scenario: Broken state

- **WHEN** `fight.state` holds `[1, 2]`
- **THEN** opening the fight stops with a message naming the file

#### Scenario: Interrupted between the two files

- **WHEN** `fight.commands` ends with entry 15 and `fight.state` has `seq` 14
- **THEN** opening the fight applies entry 15 and writes `fight.state` with `seq` 15

### Requirement: Nothing is saved without a fight

The system SHALL write a fight's files only through a `Session` opened on a folder: ratings, balance figures, AI
playouts and the editor SHALL play on states and write nothing. A session made in memory (no folder) SHALL refuse
to save with "no fight open", writing nothing.

#### Scenario: Rating never saves

- **WHEN** a sheet is rated with `-n 4`
- **THEN** no `fight.state` or `fight.commands` file is written anywhere

#### Scenario: An in-memory session

- **WHEN** a session without a folder is asked to save
- **THEN** it raises "no fight open" and no file changes

### Requirement: Older fight folders

The system SHALL open a fight folder written before this change through a one-way migration, and write it in
version 3 at its next change: a folder with a `fight.settings` and no `fight.state` (before fight states) SHALL take
each listed sheet's leftover `current_status` when it has one (else its starting status); a `fight.state` without
`version` keyed by names SHALL go through `v2-fighter-ids`' name-to-id step; a `fight.state` with `version` 2 (keyed
by ids) SHALL become version 3, with `present`, `sides` and `env` from the folder's `fight.settings` when it has them,
else everyone recorded present, the sheets' own sides and no scene tags.

#### Scenario: Resuming an old fight

- **WHEN** a folder with only `fight.settings` is resumed and Marco's sheet still records hp 6
- **THEN** Marco starts with hp 6, and after the first turn the folder has a version-3 `fight.state` and a
  `fight.commands`

#### Scenario: A state from before version 3

- **WHEN** a folder's `fight.state` is `{"status": {"<Marco's id>": {"hp": 6, ...}}, "ground": []}` and its
  `fight.settings` has `"sides": {"<Marco's id>": "red"}` and `"env": ["wall"]`
- **THEN** the opened state gives Marco hp 6, side red and the scene tag wall, and the next write has `"version": 3`
