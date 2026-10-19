# fight-state Specification

## Purpose

Where a fight's state lives (`resolve.py`): each fight folder's `fight.state` holds every fighter's
`current_status` by name and the objects on the ground, so sheet files stay definitions. Covers how a loaded sheet
gets its status, saving, the CLI's and the fight screen's fights, and folders from before fight states.
## Requirements
### Requirement: Sheets hold no fight state

The system SHALL never write a character's `current_status` to a sheet file. `R.load(path)` SHALL give the character
in memory a `current_status`: the open fight's entry for the sheet's `name` when there is one, else a deep copy of
`starting_status` without `position` and `died_at`. A `current_status` left in a sheet file SHALL be ignored, except
when resuming a fight from before fight states (see Older fight folders). With no fight open, `R.load()` SHALL always
give the starting status.

#### Scenario: Fresh in a new fight

- **WHEN** Marco's sheet is loaded with a fight open whose state has no entry for Marco
- **THEN** Marco's `current_status` equals his `starting_status` and has no `position`

#### Scenario: The fight's state wins

- **WHEN** the open fight's state records Marco with hp 6 at 3,4 and his sheet is loaded
- **THEN** Marco's `current_status` has hp 6 and position [3, 4]

#### Scenario: A leftover is ignored

- **WHEN** a sheet file still has a `current_status` with hp 2 and is loaded in a new fight
- **THEN** the character's hp is its starting hp

#### Scenario: Saving leaves the sheet alone

- **WHEN** a character is loaded, hurt and `R.save()` is called
- **THEN** the sheet file is byte-for-byte what it was

### Requirement: The fight state file

The system SHALL keep a fight's state in `fight.state` in the fight's folder: a JSON object `{"status": {name:
current_status}, "ground": [objects on the ground], "terrain": {"spent": [[x, y, i]], "revealed": [[x, y]]}}`
(`terrain`: the traps' state, `R.TRAPS`; absent in an older file = nothing spent or revealed).
`R.open_fight(folder)` SHALL read it when it exists, load its ground into `POOL` and its terrain into `R.TRAPS`; a missing file or folder SHALL be an empty fight, created on the first save. `R.save(c)` SHALL
store `c`'s status under its name and write the file, `R.save_all(chars)` SHALL store them all and write it once,
and `R.save_pool()` SHALL store the ground and write it. Every write SHALL be atomic (temporary file in the folder,
then replace). Entries for characters not in the scene SHALL be kept. An invalid file SHALL stop with a message
naming it.

#### Scenario: Two fighters, one file

- **WHEN** Marco and Dario are saved with `save_all()` in a fight opened on `data/logs/x/`
- **THEN** `data/logs/x/fight.state` has both under `status`, the ground under `ground` and the traps' state under `terrain`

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
its starting status). Its first save SHALL write `fight.state`, after which it is an ordinary fight.

#### Scenario: Resuming an old fight

- **WHEN** a folder with only `fight.settings` is resumed and Marco's sheet still records hp 6
- **THEN** Marco starts with hp 6, and after the first turn the folder has a `fight.state`

