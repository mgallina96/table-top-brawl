## MODIFIED Requirements

### Requirement: A fight is a value

The engine SHALL hold everything that changes during a fight in a `FightState` value (`src/fights/engine/state.py`):
each fighter's status by id (the keys `current_status` had), who is present, the objects on the ground, the traps'
state, the sides, the scene tags and the AI's-view switch, the turn order (`turns`: the order by id with each fighter's
initiative key, whose turn it is, the number of turns taken, whether the order wrapped, whether the fighter whose turn
it is has played) and the fight screen's scenario progress (`scenario`: a scenario state's JSON, the round included),
pointing to read-only definitions (the sheets by id, the common library, the map) shared by every state of the fight.
`turns` and `scenario` SHALL be None in a fight that has no turn order (the CLI's, the rating's, the AI's playouts); the
rules SHALL NOT read either. No engine function SHALL change a `FightState` it is given; the engine SHALL keep no fight
state in module globals (no `FIGHT`, `POOL`, `TRAPS`, `_PLACED`, `_ACTIONS_MEMO`, `HIDE_UNREVEALED` or `_TRAPS_VIEW`).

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

### Requirement: The fight state file

The system SHALL keep a fight's current state in `fight.state` in the fight's folder: a JSON object `{"version": 4,
"seq": n, "fighters": {id: status}, "present": [ids], "ground": [objects on the ground], "terrain": {"spent": [[x, y,
i]], "revealed": [[x, y]]}, "sides": {id: side}, "env": [tags]}`, plus `"turns": {"order": [ids], "keys": {id: [total,
bonus, tiebreak]}, "at": i, "no": n, "due": bool, "acted": bool}` and `"scenario": {...}` when the state has them, and
`"map"` on a map with levels as before (`seq`: the last log entry it includes). `R.open_fight(folder)` SHALL read it
when it exists; a missing file or folder SHALL be an empty fight, created on the first change. Every change SHALL
rewrite the whole file atomically (temporary file in the folder, then replace). Entries for fighters not present SHALL
be kept. An invalid file SHALL stop with a message naming it, and a file with a newer `version` SHALL stop with
"fight.state: version 5 is newer than this program". When the log has an entry past `seq` (the state was not rewritten
after the entry was appended), the open SHALL apply it.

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

## ADDED Requirements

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
