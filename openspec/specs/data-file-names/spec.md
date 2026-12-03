# data-file-names Specification

## Purpose
TBD - created by archiving change uuid-file-names. Update Purpose after archive.
## Requirements
### Requirement: One-file items are named by a uuid4
Fighter sheets, maps, scenarios, tournaments and tilesets created by the editor SHALL be saved as `<uuid4>.json` (lowercase, with dashes, from `uuid.uuid4()`) in the item's top-level folder of the active setting's own folder, and a file SHALL never be renamed afterwards. Loading SHALL NOT depend on the file name: a file with any name in those folders SHALL load as before.

#### Scenario: A new map gets a uuid name
- **WHEN** the editor, in the setting modern-city, creates the map "Back Alley" and saves
- **THEN** a file `data/settings/modern-city/maps/<uuid4>.json` exists whose stem matches `^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$` and whose `name` is "Back Alley"

#### Scenario: A readable name still loads
- **WHEN** a sheet `new_guy.json` is dropped by hand into a setting's `fighters/`
- **THEN** the editor and `uv run fight` in that setting load it

### Requirement: Finding an item by name
Wherever a command line takes a fighter sheet, a map, a scenario, a tournament or a tileset, it SHALL first try the argument as a path and otherwise SHALL use the file of the active setting's merged library of that kind (its own folder and its ancestors', an override counting once, a hidden item never) whose stem or `name` equals the argument, ignoring case. When two different files match by name, it SHALL fail and name both files. When none matches, it SHALL fail with the usual not-found error.

#### Scenario: A sheet by name
- **WHEN** `uv run fights-resolve initiative "aida grassi" "Zoya Mitchell"` runs
- **THEN** it uses the sheets whose `name` is "Aida Grassi" and "Zoya Mitchell"

#### Scenario: Ambiguous name
- **WHEN** two sheets with different stems in the active setting's chain are both named "Rex" and `uv run fight Rex "Zoya Mitchell"` runs
- **THEN** it exits with an error naming both files

#### Scenario: An override is not ambiguous
- **WHEN** base and its child both have `maps/<uuid>.json` named "Arena" and `uv run fight --setting child --map Arena` runs in the child
- **THEN** it uses the child's file, with no ambiguity error

### Requirement: The uuid migration
`uv run fights-uuid-names [--data DIR] [--logs DIR] [--dry-run]` SHALL give every file of `fighters/`, `maps/`, `scenarios/`, `tournaments/` and `tiles/` under `--data` (default `data/`) whose stem is not a uuid4 a new uuid4 name. It SHALL rewrite every link to a renamed file:
- a scenario's `map` and its presets' `sheet`;
- a tournament's participants' `sheet`, and its `rounds` entries that name a scenario by file stem;
- the sheet, map and scenario paths in each `fight.settings` and tournament state under `--logs` (default the saves root, `<saves>/`), absolute or relative;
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

