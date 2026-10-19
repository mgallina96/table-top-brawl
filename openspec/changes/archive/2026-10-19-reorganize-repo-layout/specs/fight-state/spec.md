## MODIFIED Requirements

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
