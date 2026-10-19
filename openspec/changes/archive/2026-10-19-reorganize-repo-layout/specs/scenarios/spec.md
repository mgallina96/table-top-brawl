## MODIFIED Requirements

### Requirement: Scenario files

The system SHALL read scenarios from JSON files (`schema.Scenario`) with a required `name` and `map`, an optional
`briefing` and scene `tags`, and lists of `fighters` (each exactly one of `sheet` or `creature`, a required `at` cell,
optional `side`, `auto` (default true) and `lethality`), `objects` (a common object `name` and an `at` cell) and
`slots` (a required `label`, optional `side`, `auto` (default false), `lethality`, and at most one of `at` or `zone`).
A scenario's `map` SHALL be found relative to the scenario's folder, then `data/maps/`, then `data/`, then the project folder, and a
preset's `sheet` relative to the scenario's folder, then `data/`, then the project folder.

#### Scenario: A map by its file name

- **WHEN** `data/scenarios/dogs_in_the_alley.json` says `"map": "alley.json"`
- **THEN** `R.load_scenario()` resolves it to the absolute path of `data/maps/alley.json`

#### Scenario: A preset with both a sheet and a creature

- **WHEN** a fighter entry has `"sheet": "fighters/aida_grassi.json"` and `"creature": "wolf"`
- **THEN** the schema rejects it with a message naming the entry

#### Scenario: A slot with a cell and a zone

- **WHEN** a slot has both `"at": [2, 4]` and `"zone": [1, 3, 4, 6]`
- **THEN** the schema rejects it

#### Scenario: A preset sheet under data

- **WHEN** a scenario in `data/scenarios/` says `"sheet": "fighters/aida_grassi.json"`
- **THEN** it resolves to `data/fighters/aida_grassi.json`

### Requirement: Scenario checks

`balance.lint_scenario()` SHALL return `(errors, warnings)`: errors for every schema message, a map that doesn't load
or has lint errors, a sheet that doesn't load, an unknown creature id or object name, a cell off the map or on a
blocking cell, two fighters or slots on one cell, a zone off the map or with fewer free standable cells than its slots,
slots of one side with two zones, a zone on a slot with no side, two presets with one name, and fewer than two fighters
who aren't fixed; warnings for no slots and the map's own warnings. It SHALL take hooks for maps, sheets, creatures and
objects so a caller can lint records held in memory.

#### Scenario: A preset on the wall

- **WHEN** a guard dog's `at` is `[0, 0]` on the alley, a wall cell
- **THEN** the lint has an error naming the cell and the wall

#### Scenario: Two zones for one side

- **WHEN** two `players` slots use `[1, 3, 4, 6]` and `[27, 3, 30, 6]`
- **THEN** the lint has the error "slots of players use two zones"

#### Scenario: Only traps and one slot

- **WHEN** a scenario has two blade traps and one slot
- **THEN** the lint has the error "a scenario needs at least two fighters who aren't fixed"

#### Scenario: Shipped scenarios are clean

- **WHEN** the lint runs on every file in `data/scenarios/`
- **THEN** it reports no errors and no warnings

### Requirement: Starting a scenario

`fight.py --scenario PATH|NAME` SHALL start the fight with every preset on its cell (creatures spawned into the fight's
folder in file order), every object on its cell, the slot sheets given on the command line filling the slots in order
(placed on their cell, in their zone, or by the placement screen), the presets' and slots' sides, AI and lethality set,
`--side`, `--auto`, `--lethality` and `--env` applied on top, and the log opening with "Scenario: <name>" and the
briefing. It SHALL refuse `--resume`, `--map`, `--place`, `--zone` and `--creature` with a scenario, more sheets than
slots, and a scenario with lint errors. The scenario's path SHALL be saved as `scenario` in `fight.settings`, and
`--resume` SHALL restore the fight without reading the scenario again.

#### Scenario: Dogs in the alley

- **WHEN** `fight.py --scenario dogs_in_the_alley data/fighters/a.json data/fighters/b.json` starts
- **THEN** Guard dog, Guard dog 2 and Guard dog 3 stand on their cells on side `dogs`, played by the AI, an iron pipe
  and a brick lie on their cells, A and B are on side `players` in the zone by the street, and the log's first line
  is "Scenario: Dogs in the Alley"

#### Scenario: Too many sheets

- **WHEN** three sheets are given for a scenario with two slots
- **THEN** it exits with "the scenario has 2 slots" and writes nothing

#### Scenario: A map with it

- **WHEN** `--scenario death_match --map data/maps/bar.json` is given
- **THEN** it exits with "--scenario sets the map, the cells and the creatures"

#### Scenario: Resume

- **WHEN** a scenario fight is resumed with `--resume DIR`
- **THEN** everyone, the creatures and the ground come back as they were, and the scenario file isn't read
