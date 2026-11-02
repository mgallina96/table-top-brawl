## MODIFIED Requirements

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
