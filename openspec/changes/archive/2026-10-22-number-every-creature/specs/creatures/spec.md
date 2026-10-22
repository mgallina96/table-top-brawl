## MODIFIED Requirements

### Requirement: Unique instance names

Spawned instances SHALL be numbered from 1 ("Wolf 1", "Wolf 2", ...), even when only one is spawned, and SHALL get
names unique against the names already in the fight and the sheets already in the output folder, because names
identify characters everywhere (distances, pins, holds, compulsions). When the template's bare name is already taken
(a fight from before numbering), numbering SHALL continue from 2, so a bare name and its "1" never meet. Each instance
SHALL be written as its own sheet file in the output folder.

#### Scenario: Two wolves

- **WHEN** two wolves are spawned into an empty folder
- **THEN** they are named Wolf 1 and Wolf 2, in wolf_1.json and wolf_2.json

#### Scenario: A lone wolf

- **WHEN** one wolf is spawned into an empty folder
- **THEN** it is named Wolf 1

#### Scenario: More wolves later

- **WHEN** a wolf is spawned and "Wolf 1" is already fighting
- **THEN** the new one is Wolf 2

#### Scenario: An old fight with a bare name

- **WHEN** a wolf is spawned and "Wolf" (from a fight started before numbering) is already fighting
- **THEN** the new one is Wolf 2
