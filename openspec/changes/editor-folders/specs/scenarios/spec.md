## ADDED Requirements

### Requirement: Links follow a moved file

The system SHALL follow a moved file: when a scenario's `map`, a scenario preset's or wave's `sheet`, or a tournament
participant's or team member's `sheet` names a file that is not there, and that file's name is a uuid name
(`<uuid4>.json`), it SHALL find the file of that name anywhere under the kind's folder (`data/maps/` for a map, `data/fighters/` for a sheet,
subfolders included, hidden ones skipped) and use it. The same SHALL hold for the absolute sheet and map paths a saved
fight (`fight.settings`) or a saved tournament (`tournament.json`) keeps, so they resume after the file moved. A file
whose name is not a uuid name SHALL not be searched for (two such files may share a name).

#### Scenario: A map moved by hand

- **WHEN** a scenario says `"map": "<uuid>.json"` and that file was moved by hand into `data/maps/city/`
- **THEN** the scenario loads with the map at `data/maps/city/<uuid>.json`, and its lint is clean

#### Scenario: A saved fight after a move

- **WHEN** a fight saved with a sheet at `data/fighters/<uuid>.json` is resumed after the sheet moved into
  `data/fighters/act_one/`
- **THEN** the fight resumes with that fighter, read from its new place

#### Scenario: A readable name is not searched

- **WHEN** a scenario says `"map": "alley.json"` and no `data/maps/alley.json` exists, but `data/maps/old/alley.json` does
- **THEN** the map is not found, and the lint says so
