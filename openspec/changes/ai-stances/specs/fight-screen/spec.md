## ADDED Requirements

### Requirement: Attitude per fight

The system SHALL let the user set, per fight, each fighter's attitude in the sides screen (`g`, a column next to
lethality) and with `uv run fight --attitude NAME=ATTITUDE` (the name must be in the fight, the attitude one of
aggressive, defensive, passive, avoiding, follow; anything else is a usage error). The overrides SHALL be saved in
`fight.settings` as `attitude` (by fighter id), read back on resume, and overridden by `--attitude` given with
`--resume`. A `fight.settings` without `attitude` SHALL read as no override.

#### Scenario: Setting an attitude

- **WHEN** B's attitude is set to `passive` in the sides screen and the fight is resumed
- **THEN** the sides screen shows B as passive and the AI plays B as passive

#### Scenario: A bad attitude on the command line

- **WHEN** `uv run fight --attitude "B=timid"` is run
- **THEN** it stops with a usage error naming the five attitudes
