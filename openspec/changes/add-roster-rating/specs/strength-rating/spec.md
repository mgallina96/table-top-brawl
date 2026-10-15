## ADDED Requirements

### Requirement: Roster rating

The rating SHALL be able to measure a character against a roster of real sheets, leaving the character itself out:
a fixed number of fixed-seed duels against each roster member, with every fighter at a fresh status and playing
with their own actions and tags. It SHALL report how many members the character beats (a win share of at least
50%, draws counting half) out of the roster size, and the overall share of duels won.

#### Scenario: A strong fighter beats most of the roster

- **WHEN** the elite-tier sheet is rated against the shipped roster
- **THEN** it beats more roster members than either frail-tier sheet does

#### Scenario: The character is not its own opponent

- **WHEN** a sheet from the roster folder is rated against that folder
- **THEN** the roster size reported is the folder's sheet count minus one

#### Scenario: Own actions count on both sides

- **WHEN** a roster duel is played
- **THEN** both fighters can use their own actions, not only the common pool

### Requirement: Roster rating leaves the ladder unchanged

Adding the roster figure SHALL NOT change the ladder level of any character, and roster results SHALL be repeatable
for the same character, roster and settings.

#### Scenario: Ladder untouched

- **WHEN** the roster is rated on the ladder before and after this change
- **THEN** every ladder level is identical

#### Scenario: Repeatable

- **WHEN** the same character is rated twice against the same roster
- **THEN** both roster results are identical
