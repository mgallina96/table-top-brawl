# fight-state Specification

## Purpose

Where a fight's state lives (`resolve.py`): each fight folder's `fight.state` holds every fighter's
`current_status` by name and the objects on the ground, so sheet files stay definitions. Covers how a loaded sheet
gets its status, saving, the CLI's and the fight screen's fights, and folders from before fight states.
## Requirements
### Requirement: Sheets hold no fight state

The system SHALL never write a character's `current_status` to a sheet file. `R.load(path)` SHALL give the character
in memory a `current_status`: the open fight's entry for the sheet's id when there is one, else a deep copy of
`starting_status` without `position` and `died_at`. A `current_status` left in a sheet file SHALL be ignored, except
when resuming a fight from before fight states (see Older fight folders). With no fight open, `R.load()` SHALL always
give the starting status.

#### Scenario: Fresh in a new fight

- **WHEN** Marco's sheet is loaded with a fight open whose state has no entry for Marco's id
- **THEN** Marco's `current_status` equals his `starting_status` and has no `position`

#### Scenario: The fight's state wins

- **WHEN** the open fight's state records Marco's id with hp 6 at 3,4 and his sheet is loaded
- **THEN** Marco's `current_status` has hp 6 and position [3, 4]

#### Scenario: A leftover is ignored

- **WHEN** a sheet file still has a `current_status` with hp 2 and is loaded in a new fight
- **THEN** the character's hp is its starting hp

#### Scenario: Saving leaves the sheet alone

- **WHEN** a character is loaded, hurt and `R.save()` is called
- **THEN** the sheet file is byte-for-byte what it was

### Requirement: The fight state file

The system SHALL keep a fight's state in `fight.state` in the fight's folder: a JSON object `{"version": 2, "status":
{id: current_status}, "ground": [objects on the ground], "terrain": {"spent": [[x, y, i]], "revealed": [[x, y]]}}`
(`terrain`: the traps' state, `R.TRAPS`; absent in an older file = nothing spent or revealed; `version` absent = a
name-keyed file, see Name-keyed states migrate on read). Every reference to a fighter inside a status (`range` keys,
`pinned_by`, `submission_by`, `submission_hold.by`, `compelled.by`, `compelled.target`) SHALL be an id.
`R.open_fight(folder)` SHALL read it when it exists, load its ground into `POOL` and its terrain into `R.TRAPS`; a
missing file or folder SHALL be an empty fight, created on the first save. `R.save(c)` SHALL store `c`'s status under
its id and write the file, `R.save_all(chars)` SHALL store them all and write it once, `R.save_pool()` SHALL store
the ground and write it, and `R.forget_status(ids)` SHALL drop those entries. Every write SHALL be atomic (temporary
file in the folder, then replace). Entries for characters not in the scene SHALL be kept. An invalid file SHALL stop
with a message naming it.

#### Scenario: Two fighters, one file

- **WHEN** Marco and Dario are saved with `save_all()` in a fight opened on `data/logs/x/`
- **THEN** `data/logs/x/fight.state` has `"version": 2`, both under their ids in `status`, the ground under `ground`
  and the traps' state under `terrain`

#### Scenario: A fighter who left

- **WHEN** Lucia fled, is no longer in the scene, and Marco is saved
- **THEN** the state still has Lucia's entry

#### Scenario: Broken state

- **WHEN** `fight.state` holds `[1, 2]`
- **THEN** opening the fight stops with a message naming the file

### Requirement: Nothing is saved without a fight

The system SHALL refuse `R.save()`, `R.save_all()` and `R.save_pool()` with "no fight open" while no fight is open,
writing nothing. `R.close_fight()` SHALL close the open fight and empty `POOL`.

#### Scenario: Rating never saves

- **WHEN** no fight is open and `R.save(c)` is called
- **THEN** it raises "no fight open" and no file changes

### Requirement: Older fight folders

The system SHALL treat a folder with a `fight.settings` and no `fight.state` as a fight from before fight states:
while it is open, a sheet with no entry SHALL be loaded with its own leftover `current_status` when it has one (else
its starting status), its references to other fighters translated from names to ids. Its first save SHALL write
`fight.state`, after which it is an ordinary fight.

#### Scenario: Resuming an old fight

- **WHEN** a folder with only `fight.settings` is resumed and Marco's sheet still records hp 6 and `"range":
  {"Dario": "striking"}`
- **THEN** Marco starts with hp 6 at striking range of Dario's id, and after the first turn the folder has a
  `fight.state`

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

