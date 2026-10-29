## MODIFIED Requirements

### Requirement: The uuid migration
`uv run fights-uuid-names [--data DIR] [--logs DIR] [--dry-run]` SHALL give every file of `fighters/`, `maps/`, `scenarios/`, `tournaments/` and `tiles/` under `--data` (default `data/`) whose stem is not a uuid4 a new uuid4 name. It SHALL rewrite every link to a renamed file:
- a scenario's `map` and its presets' `sheet`;
- a tournament's participants' `sheet`, and its `rounds` entries that name a scenario by file stem;
- the sheet, map and scenario paths in each `fight.settings` and tournament state under `--logs` (default `data/logs/`), absolute or relative;
- a renamed sheet's fighter id (its old stem) in each `fight.state`, `fight.settings` and tournament state under `--logs` written with `"version": 2`: the status keys and the references inside statuses, `sides`, `lethal`, `auto` and `scenario_state`, and the tournament's fighter `id`s and the maps keyed by them. Files without `version` hold names and SHALL be left to the migration on read.

It SHALL keep each rewritten file's indent and newline (CRLF included), print each old name with its new one, and change nothing with `--dry-run`. A rerun with nothing left to rename SHALL change nothing. Rounds that name a scenario by its `name` and links outside the data folder SHALL be left as they are.

#### Scenario: A scenario's links follow the rename
- **WHEN** the migration runs on a copy of the fixtures where `dogs_in_the_alley.json` has `"map": "alley.json"` and a preset `"sheet": "fighters/aida_grassi.json"`
- **THEN** both files are renamed to uuid4 names, and the scenario's `map` and `sheet` name the new files, which `R.load_scenario` resolves

#### Scenario: Resuming a migrated fight
- **WHEN** a fight folder whose `fight.settings` lists `.../fighters/aida_grassi.json` is migrated
- **THEN** its `sheets` list the sheet's new path, and `uv run fight --resume` on it loads

#### Scenario: A fight state follows the rename
- **WHEN** a version-2 `fight.state` records `aida_grassi` with hp 6 and Zoie's `range` has `"aida_grassi": "clinch"`, and `fighters/aida_grassi.json` is renamed to a uuid4 name
- **THEN** the entry and Zoie's range key are that uuid, and resuming the fight gives Aida hp 6 in a clinch with Zoie

#### Scenario: Idempotent
- **WHEN** the migration runs twice
- **THEN** the second run renames nothing and every file is byte for byte what the first run left
