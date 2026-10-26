## MODIFIED Requirements

### Requirement: Tournament files are validated

The system SHALL validate tournament files with the schema (`schema.Tournament`: unknown keys rejected, a participant
or team member with both or neither of `sheet` and `creature` rejected, both or neither of `participants` and `teams`
rejected, a team with fewer than 2 members rejected, `round_limit` at least 1, `format` one of `knockout` and
`round_robin`, `playoff` one of 2, 4 and 8 and only in a round robin) and with the tournament lint
(`balance.tournament_errors()`): a knockout's entrants a power of 2 from 2 to 32 with as many rounds as log2 of the
entrants; a round robin's entrants from 3 to 16 with one round per matchday; `playoff` at most the entrants and as
many playoff rounds as log2 of it; every team the same size; team names unique and different from every fighter's
name; every sheet found and valid, every creature a known common creature, every round's and playoff round's
scenario found and eligible for the team size (its first problem otherwise). The shipped tournaments SHALL load and
lint clean.

#### Scenario: Both sheet and creature

- **WHEN** a participant gives both a `sheet` and a `creature`
- **THEN** the file is rejected with "participants 2: give a sheet or a creature, not both"

#### Scenario: An unknown creature

- **WHEN** a participant names the creature "dragon", which isn't a common creature
- **THEN** the lint reports "participants 3: unknown creature 'dragon'"

#### Scenario: A team member's creature

- **WHEN** the second member of the first team names the creature "dragon"
- **THEN** the lint reports "teams 1: members 2: unknown creature 'dragon'"

#### Scenario: A playoff in a knockout

- **WHEN** a knockout gives `playoff` 2
- **THEN** the file is rejected with "playoff: only a round robin has a playoff"

#### Scenario: Too big a playoff

- **WHEN** a round robin of three gives `playoff` 4
- **THEN** the lint reports "playoff: 4 is more than the 3 entrants"
