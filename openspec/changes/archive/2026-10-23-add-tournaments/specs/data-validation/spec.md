## ADDED Requirements

### Requirement: Tournament files are validated

The system SHALL validate tournament files with the schema (`schema.Tournament`: unknown keys rejected, a participant
with both or neither of `sheet` and `creature` rejected, `round_limit` at least 1) and with the tournament lint
(`balance.tournament_errors()`): participants a power of 2 from 2 to 32, as many rounds as log2 of the participants,
every sheet found and valid, every creature a known common creature, every round's scenario found and eligible (its
first problem otherwise). The shipped tournaments SHALL load and lint clean.

#### Scenario: Both sheet and creature

- **WHEN** a participant gives both a `sheet` and a `creature`
- **THEN** the file is rejected with "participants 2: give a sheet or a creature, not both"

#### Scenario: An unknown creature

- **WHEN** a participant names the creature "dragon", which isn't a common creature
- **THEN** the lint reports "participants 3: unknown creature 'dragon'"
