## ADDED Requirements

### Requirement: Tournaments in the editor

The editor SHALL list the tournaments of `--tournaments DIR` (default `data/tournaments/`) in a Tournaments section and
SHALL edit one in a form: its name, seed, round limit, the participants (added from the fighters folder and the common
creatures, removed, reordered, each with whether the AI controls them when the tournament starts) and one scenario per round, picked from the scenarios folder.
The form SHALL show how many rounds the participants need, and the scenario picker SHALL list the eligible scenarios
first and every ineligible one with its first problem, not pickable. Saving SHALL run the tournament lint, whose errors
block the save. New, Copy and Delete SHALL work on tournaments as on the other records.

#### Scenario: A sixth participant

- **WHEN** the author adds a fifth and a sixth participant to a four-participant tournament and saves
- **THEN** the save is refused with "participants: 6 is not a power of 2 (2, 4, 8, 16 or 32)"

#### Scenario: An ineligible scenario

- **WHEN** the author opens the scenario picker for a round
- **THEN** Dogs in the Alley is listed as not pickable with "needs exactly two slots on two different sides"

#### Scenario: Rounds follow the participants

- **WHEN** the author goes from four participants to eight
- **THEN** the form says three rounds are needed and offers a third round to fill
