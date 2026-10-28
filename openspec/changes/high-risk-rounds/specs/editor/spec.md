## MODIFIED Requirements

### Requirement: Tournaments in the editor

The editor SHALL list the tournaments of `--tournaments DIR` (default `data/tournaments/`) in a Tournaments section and
SHALL edit one in a form: its name, seed, round limit, format (knockout or round robin), full recovery, the entrants
and the rounds. The entrants SHALL be participants (added from the fighters folder and the common creatures, removed,
reordered, each with whether the AI controls them when the tournament starts; a fighter already in the tournament
SHALL be shown dimmed and not pickable, while a creature MAY be added any number of times) or teams (added, renamed, removed; each
team's members added, removed and reordered like participants); switching between participants and teams with
entrants present SHALL ask first, then drop them. A round robin SHALL also offer a playoff size (none, 2, 4 or 8) and,
with one, its playoff rounds. Each round and playoff round SHALL be a scenario picked from the scenarios folder, with a "high risk" switch
(off by default): saved, a round with the switch on SHALL be written `{"scenario": ..., "high_risk": true}` and one
with it off as the plain scenario reference; a high-risk round read from the file SHALL show the switch on, and
picking another scenario SHALL keep the switch. The
form SHALL show how many rounds (or matchdays) the entrants need and how many playoff rounds the playoff needs, and the
scenario picker SHALL list the eligible scenarios for the tournament's team size first and every ineligible one with
its first problem, not pickable. Saving SHALL run the tournament lint, whose errors block the save. New, Copy and
Delete SHALL work on tournaments as on the other records.

#### Scenario: A sixth participant

- **WHEN** the author adds a fifth and a sixth participant to a four-participant knockout and saves
- **THEN** the save is refused with "participants: 6 is not a power of 2 (2, 4, 8, 16 or 32)"

#### Scenario: An ineligible scenario

- **WHEN** the author opens the scenario picker for a round
- **THEN** Dogs in the Alley is listed as not pickable with "needs exactly two slots on two different sides"

#### Scenario: Rounds follow the participants

- **WHEN** the author goes from four participants to eight in a knockout
- **THEN** the form says three rounds are needed and offers a third round to fill

#### Scenario: Matchdays follow the format

- **WHEN** the author switches a five-participant tournament to a round robin
- **THEN** the form says five matchdays are needed

#### Scenario: Teams pick team-sized scenarios

- **WHEN** the author edits a tournament of teams of two and opens the scenario picker
- **THEN** the duel scenarios are listed as not pickable with "needs 2 slots on each of two sides"

#### Scenario: A high-risk final in the form

- **WHEN** the author turns on "high risk" on a knockout's second round and saves
- **THEN** the file's `rounds` holds the first round as a string and the second as `{"scenario": "<its stem>", "high_risk": true}`

#### Scenario: Switched off again

- **WHEN** the author turns the switch off on that round and saves
- **THEN** the round is written back as the plain scenario reference
