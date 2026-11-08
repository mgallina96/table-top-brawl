## MODIFIED Requirements

### Requirement: Scenario files

The system SHALL read scenarios from JSON files (`schema.Scenario`) with a required `name` and `map`, an optional
`briefing` and scene `tags`, and lists of `fighters` (each exactly one of `sheet` or `creature`, exactly one of an `at`
cell or a `zone`, optional `side`, `auto` (default true), `lethality` and `count`), `objects` (a common object `name`
and an `at` cell) and `slots` (a required `label`, optional `side`, `auto` (default false), `lethality`, and at most one
of `at` or `zone`). A scenario's `map` SHALL be found relative to `data/maps/`, then `data/`, then the project folder
(never the scenario's folder: maps live in the maps folder), and a preset's `sheet` relative to the scenario's folder,
then `data/`, then the project folder.

#### Scenario: A map by its file name

- **WHEN** `data/scenarios/dogs_in_the_alley.json` says `"map": "alley.json"`
- **THEN** `R.load_scenario()` resolves it to the absolute path of `data/maps/alley.json`

#### Scenario: A scenario named like its map

- **WHEN** `data/scenarios/alley.json` says `"map": "alley.json"`
- **THEN** the map resolves to `data/maps/alley.json`, never to the scenario file

#### Scenario: A preset with both a sheet and a creature

- **WHEN** a fighter entry has `"sheet": "fighters/aida_grassi.json"` and `"creature": "wolf"`
- **THEN** the schema rejects it with a message naming the entry

#### Scenario: A slot with a cell and a zone

- **WHEN** a slot has both `"at": [2, 4]` and `"zone": [1, 3, 4, 6]`
- **THEN** the schema rejects it

#### Scenario: A preset sheet under data

- **WHEN** a scenario in `data/scenarios/` says `"sheet": "fighters/aida_grassi.json"`
- **THEN** it resolves to `data/fighters/aida_grassi.json`

#### Scenario: A preset with a cell and a zone

- **WHEN** a preset has both `"at": [2, 4]` and `"zone": [1, 3, 4, 6]`
- **THEN** the schema rejects it

#### Scenario: A preset with neither a cell nor a zone

- **WHEN** a preset has `"creature": "wolf"` and no `at` or `zone`
- **THEN** the schema rejects it

## ADDED Requirements

### Requirement: A count of creatures

A preset and a wave fighter SHALL accept an optional `count` of at least 1: that many clones of the entry's creature.
`R.load_scenario()` SHALL replace such an entry by that many entries without the `count`, in its place in the list, so
a fight, a playout and a saved fight see plain entries. A `count` above 1 SHALL be refused by the schema with a `sheet`,
on a preset with an `id`, and on a preset with an `at`. A wave with `times` SHALL bring the whole count at every arrival.

#### Scenario: Six women in one entry

- **WHEN** a scenario has the preset `{"creature": "woman", "count": 6, "zone": [9, 19, 10, 21], "side": "raiders"}`
- **THEN** `R.load_scenario()` gives six entries with that creature, zone and side and no `count`, and the fight has
  Woman 1 to Woman 6 on side `raiders`

#### Scenario: A wave of six, twice

- **WHEN** a wave has `"when": {"round": 2}`, `"times": 2`, `"every": 3` and the fighter `{"creature": "woman", "count":
  6, "zone": [9, 19, 10, 22]}`
- **THEN** six women arrive at the start of round 2 and six more at the start of round 5

#### Scenario: A count of a sheet

- **WHEN** a preset or a wave fighter has `"sheet": "fighters/aida_grassi.json"` and `"count": 2`
- **THEN** the schema rejects it

#### Scenario: A count with an id

- **WHEN** a preset has `"id": "alpha"`, `"creature": "wolf"`, `"zone": [1, 1, 3, 3]` and `"count": 2`
- **THEN** the schema rejects it

#### Scenario: A count on one cell

- **WHEN** a preset has `"creature": "wolf"`, `"at": [2, 4]` and `"count": 2`
- **THEN** the schema rejects it

#### Scenario: A count of one

- **WHEN** a preset has `"creature": "wolf"`, `"at": [2, 4]` and `"count": 1`
- **THEN** the scenario loads with one wolf on 2,4

### Requirement: Presets in a zone

A preset with a `zone` SHALL be placed when the scenario is set up, after every entry with an `at`: on the free cell of
the zone nearest its centre, a big fighter on a top-left cell whose whole footprint is in the zone and free. The zone
SHALL NOT become the deploy zone of the preset's side, and SHALL NOT need a side. The difficulty playout SHALL place
them by the same rule. `balance.lint_scenario()` SHALL report an error when a preset's zone is off the map or has no
room left for a preset placed in it.

#### Scenario: Filling a zone

- **WHEN** a scenario has six wolves in the zone 9,19 to 10,21, whose six cells are free
- **THEN** each of those cells holds one wolf when the fight starts

#### Scenario: Big fighters in a zone

- **WHEN** a scenario has two devils (2×2) in the zone 1,1 to 6,2
- **THEN** one stands on 3,1 and the other on 5,1, each footprint inside the zone

#### Scenario: Not a deploy zone

- **WHEN** a preset on side `raiders` starts in a zone and a `raiders` wave fighter has no `at` or `zone`
- **THEN** the wave fighter comes in by an exit, not in the preset's zone

#### Scenario: A slot's zone is kept

- **WHEN** a preset and a slot are both on side `players`, the preset in the zone 1,1 to 2,2 and the slot in the zone
  8,8 to 9,9
- **THEN** the deploy zone of `players` is 8,8 to 9,9

#### Scenario: The playout agrees

- **WHEN** a scenario with six wolves in a zone is played out by `playout.play()`
- **THEN** the opening cells of the wolves are the ones the fight's setup gives them

#### Scenario: A zone too small

- **WHEN** a preset has `"count": 7` in a zone of six free cells
- **THEN** the lint has an error for that zone, and six in the same zone have none
