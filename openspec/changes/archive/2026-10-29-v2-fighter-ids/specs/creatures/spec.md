## MODIFIED Requirements

### Requirement: Unique instance names

Spawned instances SHALL be numbered from 1 ("Wolf 1", "Wolf 2", ...), even when only one is spawned, and SHALL get
names unique against the names already in the fight and the sheets already in the output folder, so the narrator, the
log and the roster can tell them apart (their identity is their id, fight-state's Fighter ids). When the template's
bare name is already taken (a fight from before numbering), numbering SHALL continue from 2, so a bare name and its
"1" never meet. Each instance SHALL be written as its own sheet file in the output folder, named `<uuid4>.json`, so
its id is a fresh uuid. Instance files from before (`wolf_1.json`) SHALL still load, with their stem as id.

#### Scenario: Two wolves

- **WHEN** two wolves are spawned into an empty folder
- **THEN** they are named Wolf 1 and Wolf 2, each in its own `<uuid4>.json`, with two different ids

#### Scenario: A lone wolf

- **WHEN** one wolf is spawned into an empty folder
- **THEN** it is named Wolf 1

#### Scenario: More wolves later

- **WHEN** a wolf is spawned and "Wolf 1" is already fighting
- **THEN** the new one is Wolf 2

#### Scenario: An old fight with a bare name

- **WHEN** a wolf is spawned and "Wolf" (from a fight started before numbering) is already fighting
- **THEN** the new one is Wolf 2

#### Scenario: An old instance file

- **WHEN** a fight folder from before has `wolf_1.json` and is resumed
- **THEN** Wolf 1 loads with id `wolf_1`
