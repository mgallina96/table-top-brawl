# fight-state Specification

## Purpose

Where a fight's state lives (`resolve.py`): each fight folder's `fight.state` holds every fighter's
`current_status` by name and the objects on the ground, so sheet files stay definitions. Covers how a loaded sheet
gets its status, saving, the CLI's and the fight screen's fights, and folders from before fight states.
## Requirements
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

The system SHALL keep a fight's current state in `fight.state` in the fight's folder: a JSON object `{"version": 4,
"seq": n, "fighters": {id: status}, "present": [ids], "ground": [objects on the ground], "terrain": {"spent": [[x, y,
i]], "revealed": [[x, y]]}, "sides": {id: side}, "env": [tags]}`, plus `"turns": {"order": [ids], "keys": {id: [total,
bonus, tiebreak]}, "at": i, "no": n, "due": bool, "acted": bool}` and `"scenario": {...}` when the state has them,
`"marks": [{"at": [x, y], "kind": k, "seed": n, ...}]` when the ground has marks (cells as files write them, the newest
last), and `"map"` on a map with levels as before (`seq`: the last log entry it includes). `R.open_fight(folder)` SHALL
read it when it exists; a missing file or folder SHALL be an empty fight, created on the first change; a file without
`marks` SHALL read as no marks. Every change SHALL rewrite the whole file atomically (temporary file in the folder, then
replace). Entries for fighters not present SHALL be kept. An invalid file SHALL stop with a message naming it, and a
file with a newer `version` SHALL stop with "fight.state: version 5 is newer than this program". When the log has an
entry past `seq` (the state was not rewritten after the entry was appended), the open SHALL apply it.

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

#### Scenario: The turn order is kept

- **WHEN** the fight screen has Zoya Mitchell (key `[14, 6, 0.31]`) acting before Aida Grassi (key `[9, 4, 0.72]`), in
  round 3, turn 12
- **THEN** `fight.state` has `"turns": {"order": ["zoya_mitchell", "aida_grassi"], "at": 0, "no": 12, ...}` and
  `"scenario": {"round": 3, ...}`

#### Scenario: Marks are kept

- **WHEN** B dies on 7,7 in a session opened on `data/logs/x/` and the session is opened again
- **THEN** `data/logs/x/fight.state` has `"marks"` ending with `{"at": [7, 7], "kind": "pool", ...}`, and the reopened
  state holds the same marks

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
version 4 at its next change: a folder with a `fight.settings` and no `fight.state` (before fight states) SHALL take
each listed sheet's leftover `current_status` when it has one (else its starting status); a `fight.state` without
`version` keyed by names SHALL go through `v2-fighter-ids`' name-to-id step; a `fight.state` with `version` 2 (keyed
by ids) SHALL become version 3, with `present`, `sides` and `env` from the folder's `fight.settings` when it has them,
else everyone recorded present, the sheets' own sides and no scene tags; a version-3 record SHALL become version 4 with
`scenario` from the folder's `fight.settings` (`scenario_state`, else `{"round": <its round>}`; a settings file without
`version` goes through the scenario state's name-to-id step first) and no `turns`. A fight without `turns` SHALL roll
initiative when the fight screen next starts it.

#### Scenario: Resuming an old fight

- **WHEN** a folder with only `fight.settings` is resumed and Marco's sheet still records hp 6
- **THEN** Marco starts with hp 6, and after the first turn the folder has a version-4 `fight.state` and a
  `fight.commands`

#### Scenario: A state from before version 3

- **WHEN** a folder's `fight.state` is `{"status": {"<Marco's id>": {"hp": 6, ...}}, "ground": []}` and its
  `fight.settings` has `"sides": {"<Marco's id>": "red"}` and `"env": ["wall"]`
- **THEN** the opened state gives Marco hp 6, side red and the scene tag wall, and the next write has `"version": 4`

#### Scenario: A version-3 state with a round

- **WHEN** a folder's version-3 `fight.state` is resumed and its `fight.settings` has `"round": 5` and `"scenario_state":
  {"round": 5, "waves_done": [0]}`
- **THEN** the opened state's `scenario` has round 5 and `waves_done` `[0]`, its `turns` is None, and the next write is
  version 4

### Requirement: Fighter ids

The system SHALL identify every fighter in a fight by an id: the stem of the sheet file it was loaded from
(`R.load(path)` sets it, `R.fid(c)` reads it), kept in memory only and never written to the sheet. A sheet built in
memory SHALL be given one (`creature_sheet()`: the slug of its name; `balance.fighter()` and `balance.baseline()`:
the slug of the copy's name unless given). `R.fid()` SHALL fail on a fighter without an id rather than fall back to
the name. Two fighters with the same id SHALL be refused in one scene with a message naming both files and
`fights-uuid-names`; two with the same name SHALL still be refused. Renaming a sheet (its `name`) SHALL keep its id
and so its fight state.

#### Scenario: A shipped sheet

- **WHEN** `data/fighters/05e421f9-cdec-433c-8c2d-3867c8c80f32.json` is loaded
- **THEN** its id is `05e421f9-cdec-433c-8c2d-3867c8c80f32`

#### Scenario: A readable file name

- **WHEN** the fixture `fighters/aida_grassi.json` (named "Aida Grassi") is loaded
- **THEN** its id is `aida_grassi` and its name is still "Aida Grassi"

#### Scenario: Renamed in the editor

- **WHEN** a sheet is hurt to hp 6 in a fight, its `name` is changed from "Marco" to "Marco Rossi", and the fight is
  resumed
- **THEN** Marco Rossi has hp 6

#### Scenario: Same stem twice

- **WHEN** `a/aida_grassi.json` and `b/aida_grassi.json` (named differently) are given to one `act`
- **THEN** it exits 1 naming both files and `fights-uuid-names`

### Requirement: Name-keyed states migrate on read

The system SHALL write `"version": 2` in every `fight.state`, and SHALL read a `fight.state` without `version` as
keyed by names: `R.open_fight(folder, grid=None, sheets=())` SHALL translate each status key and, inside each status,
each `range` key, `pinned_by`, `submission_by`, `submission_hold.by`, `compelled.by` and `compelled.target` to ids
through `R.name_index(folder, sheets)`: first the sheets given and those the folder's `fight.settings` lists, then
the sheets in the folder itself and in a `participants/` folder beside it, then `R.FIGHTERS_PATH` by name (two
matches there resolve nothing). A key nothing resolves SHALL be dropped with a line on stderr naming it, and
references to it SHALL be dropped. The file SHALL be rewritten, as version 2, only by the next save. A sheet's
leftover `current_status` in a folder from before fight states SHALL be translated the same way.

#### Scenario: An old CLI fight

- **WHEN** `data/logs/cli/fight.state` has no `version` and records `"Aida Grassi": {"hp": 6, "range": {"Zoie Ross":
  "clinch"}, ...}`, and `act "Aida Grassi" jab "Zoie Ross"` is run
- **THEN** Aida starts the action at hp 6 in a clinch with Zoie, and the saved file has `"version": 2` and both
  fighters under their sheets' ids

#### Scenario: Someone who fled

- **WHEN** an old fight state records Lucia, who fled, and the fight's `fight.settings` still lists her sheet
- **THEN** after the next save her entry is kept under her sheet's id

#### Scenario: Nobody by that name

- **WHEN** an old fight state records "Ghost" and no sheet anywhere is named Ghost
- **THEN** opening the fight prints "fight.state: no sheet named 'Ghost'; their state is dropped" on stderr, and
  another fighter's `range` entry for Ghost is gone

#### Scenario: A dry run migrates nothing on disk

- **WHEN** an old fight state is opened by `act ... --dry-run`
- **THEN** the file is byte for byte what it was

### Requirement: A fight is a value

The engine SHALL hold everything that changes during a fight in a `FightState` value (`src/fights/engine/state.py`):
each fighter's status by id (the keys `current_status` had), who is present, the objects on the ground, the traps'
state, the sides, the scene tags and the AI's-view switch, the turn order (`turns`: the order by id with each fighter's
initiative key, whose turn it is, the number of turns taken, whether the order wrapped, whether the fighter whose turn
it is has played) and the fight screen's scenario progress (`scenario`: a scenario state's JSON, the round included),
pointing to read-only definitions (the sheets by id, the common library, the map) shared by every state of the fight.
`turns` and `scenario` SHALL be None in a fight that has no turn order (the CLI's, the rating's, the AI's playouts); the
rules SHALL NOT read either. No engine function SHALL change a `FightState` it is given; the engine SHALL keep no fight
state in module globals: no fight, pool, trap or placement dictionary, and no view switch, lives at module level.

#### Scenario: Two states of one fight

- **WHEN** a jab is resolved on a state where B has hp 20 and the jab deals 4
- **THEN** the returned state gives B hp 16, the given state still gives B hp 20, and both share B's sheet

#### Scenario: Two fights at once

- **WHEN** a bottle is dropped in one state and another state of another fight is resolved in the same process
- **THEN** the other state's ground has no bottle

#### Scenario: The rules don't read the turn order

- **WHEN** the same jab is resolved on two states that differ only in `turns.at`
- **THEN** both outcomes are equal

### Requirement: Sessions keep a fight folder

`R.open_fight(folder)` SHALL return a `Session`: the fight's current state and its folder. Every change to the
session's state SHALL go through one of its methods (act, upkeep, place, range, join, leave, status, ground, sides,
env, reset, map, turn, say), each of which computes the new state with the engine's pure functions, appends one entry to
the command log and rewrites `fight.state`. Two sessions SHALL never share state.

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
spec, value]`, and SHALL leave the state's `turns` marked as acted when it has any. A `turn` entry SHALL record the
turn order bookkeeping that changed (`order`, `keys`, `at`, `no`, `due`, `scenario`, only the fields that differ from the
state's) and `begin: true` when it starts a turn a fighter can play, and SHALL clear `acted`; a `say` entry SHALL hold
a narrator line (`text`) and change nothing in the state. Dry runs, AI suggestions, the initiative rolls themselves
(their result is the order of a `turn` entry) and app settings SHALL not be logged. A folder without the file SHALL
start one at its first change, whose opening is the state as it was then. `R.replay()` of a log with `turn` and `say`
entries SHALL equal the folder's `fight.state`.

#### Scenario: The dice are kept

- **WHEN** a jab is acted with an attack of 7, a defense of 6 and a damage of 3
- **THEN** its entry's `dice` is `[["attack", "a", "1d10", 7], ["defense", "b", "1d10", 6], ["damage", "b", "1d4", 3]]`

#### Scenario: A dry run leaves no trace

- **WHEN** a dry run is made on the fight screen
- **THEN** `fight.commands` is unchanged

#### Scenario: Only what changed

- **WHEN** a fight of Zoya Mitchell, Aida Grassi and a wolf logs turn 2 after turn 1 with the same order
- **THEN** the second `begin` entry is `{"n": 9, "op": "turn", "begin": true, "at": 1, "no": 2}` with no `order` or `keys`

#### Scenario: A narrator line

- **WHEN** Aida Grassi's jab produces the narrator line "Aida Grassi jabs Zoya Mitchell."
- **THEN** the log has `{"op": "say", "text": "Aida Grassi jabs Zoya Mitchell."}` after the `act` entry, and the state
  is the same before and after it

#### Scenario: Acted

- **WHEN** Zoya Mitchell's act is committed in a state whose `turns.at` is 0
- **THEN** the state's `turns.acted` is true, and the next `turn` entry makes it false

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

### Requirement: Undoing a turn

`Session.undo_turn()` SHALL take back the last played turn: with `a` the last `act` entry and `b` the last `turn` entry
with `begin: true` before it, it SHALL keep the entries up to and including `b`, drop the rest from `fight.commands`,
make the state the one after `b` (the in-memory history, else a replay of the kept entries), rewrite `fight.state` and
return the dropped entries with the turn's number and actor. It SHALL be repeatable down to the first `begin` entry.
With no `act` entry, or none with a `begin` entry before it (a turn played before this existed, or by the CLI), it
SHALL change nothing and report "nothing to undo". A kept state that cannot be rebuilt (`ReplayError`) SHALL change
nothing and report the entry. `Session.undo()` (one entry, the CLI's) SHALL be unchanged.

#### Scenario: Taking a turn back

- **WHEN** turn 12 is Aida Grassi's jab on Zoya Mitchell (hp 20 to 16), a skipped turn follows, turn 13 begins with
  Zoya up, and the session undoes a turn
- **THEN** Zoya has hp 20, `turns.at` is Aida Grassi's index and `turns.no` is 12, the log ends with the `begin` entry
  of turn 12, and `fight.state` says the same

#### Scenario: Twice

- **WHEN** turns 11 and 12 were played and the session undoes twice
- **THEN** the state is the start of turn 11, and a third undo reports "nothing to undo" when turn 11 was the first

#### Scenario: A wave and the scenario progress

- **WHEN** round 4's `begin` entry has `scenario.waves_done` `[]`, Guard dog 4 joins by a wave after that turn's act and
  `waves_done` becomes `[0]`, and the turn is undone
- **THEN** Guard dog 4 is not present, `waves_done` is `[]`, and the round is 4

#### Scenario: A fight from before turn entries

- **WHEN** a log has ten `act` entries and no `turn` entry
- **THEN** `undo_turn()` reports "nothing to undo" and both files are unchanged

#### Scenario: A sheet edited since

- **WHEN** the session was opened from disk, Aida Grassi's jab was edited to roll 1d6 after it logged a 1d4, and the
  last turn is undone
- **THEN** it reports the entry that no longer replays and changes nothing

### Requirement: Grapples in the fight state file

The system SHALL save the fight state's `grapples` in `fight.state` (a list of `{kind, holder, held, ...}` relations by
fighter id, see grappling) and SHALL restore them when the fight is opened. A fighter's saved status SHALL carry no
`range`, `pinned_by`, `submission_by`, `submission_progress`, `submission_hold` or `let_go`.

#### Scenario: A pin survives a resume

- **WHEN** A pins B in a fight on `data/logs/x/` and the fight is reopened
- **THEN** the reopened state's `grapples` hold the clinch and the pin between A and B, and B is pinned

### Requirement: Older range maps and grapple keys migrate on read

The system SHALL migrate, on read, a fight state, a tournament's statuses or a sheet's `starting_status` that still
has `range`, `pinned_by`, `submission_by`, `submission_progress`, `submission_hold` or `let_go`: a clinch for each pair
either status records as clinch when both are alive, placed and at reach distance 1 on the fight's map; a pin for a
`pinned_by` inside such a clinch; a hold for a `submission_by` with progress 1 or more inside such a clinch (its lock
from `submission_hold`); a fighter whose `let_go` was true in the `while_out` of the clinches they are in. The old keys
and a stored `pinned` condition SHALL be dropped, and the first save SHALL write the new shape. A starting status
SHALL never yield a grapple.

#### Scenario: An old clinch with a pin

- **WHEN** an old `fight.state` records A at 3,4 and B at 4,4, both with range clinch to the other, and B with
  `pinned_by` A and the `pinned` condition
- **THEN** the opened state has a clinch and a pin between A and B, and neither status has `range` or `pinned_by`

#### Scenario: A clinch the cells deny

- **WHEN** an old `fight.state` records A and B in a clinch, A at 3,4 and B at 7,4
- **THEN** the opened state has no grapple between them

#### Scenario: An old sheet

- **WHEN** a sheet's `starting_status` has `"range": {}`, `"pinned_by": null` and `"submission_progress": 0`
- **THEN** it loads, and the fighter's status has none of the three keys

### Requirement: The pack in the fight state

Each fighter's status in `fight.state` SHALL hold its `pack` (a list of objects) and the file SHALL be written as
version 6. A version-5 `fight.state` SHALL open with an empty `pack` for every fighter and be written as version 6 at
its next change. A command SHALL carry `item` (an index into the actor's pack, or none) into the command log, and
replay and undo SHALL resolve it against the state the command is resolved on.

#### Scenario: A version-5 fight resumed

- **WHEN** a folder's version-5 `fight.state` has Marco with hp 6 and no `pack`, and the fight is resumed
- **THEN** Marco has hp 6 and an empty pack, and the next write has `"version": 6`

#### Scenario: A draw replayed

- **WHEN** A draws pack item 1 in a fight, and the fight is replayed from its log
- **THEN** the replayed state holds the same object in A's hand and the same pack as the original

### Requirement: Worn gear in the fight state

Each fighter's status in `fight.state` SHALL hold its `worn` list, and the file SHALL be written one version above
`character-inventory`'s (7). A version-6 `fight.state` SHALL open with an empty `worn` for every fighter and be
written as version 7 at its next change.

#### Scenario: A version-6 fight resumed

- **WHEN** a folder's version-6 `fight.state` has Marco with a pack and no `worn`, and the fight is resumed
- **THEN** Marco keeps the pack and wears nothing, and the next write has `"version": 7`

