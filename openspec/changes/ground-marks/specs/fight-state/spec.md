## MODIFIED Requirements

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
