## MODIFIED Requirements

### Requirement: Calibration

The system SHALL rate a baseline with every stat at N at about N (within 0.6 for 5 and 6), and a stronger baseline
higher, with duels played on the arena. The roster's levels SHALL NOT be required to follow their builder tiers:
`python -m engine.rating --report` SHALL print each sheet's level, tier and stat sum, so a sheet whose level differs from its tier
can be looked at.

#### Scenario: The ladder rates itself

- **WHEN** baselines 5 and 6 are rated with 40 duels a rung
- **THEN** they rate within 0.6 of 5 and 6, and 6 rates higher than 5

#### Scenario: A frail sheet that fights well

- **WHEN** a sheet built as frail rates 6.5
- **THEN** the rating reports 6.5 and the report shows it next to its tier, frail

### Requirement: Command line

The system SHALL rate sheet files, common creatures (`--creature ID`) and baselines (`--level N`) with `-n` duels
per rung, printing per character the level, range, beyond note, stat sum and tier, and a line with the level-5
breakdown (won/lost/drawn, damage per turn, top five actions).

#### Scenario: Rating a baseline from the CLI

- **WHEN** `python -m engine.rating --level 5 -n 6` runs
- **THEN** it prints a line for "baseline 5" and exits 0

### Requirement: Duels in parallel give the same rating

The system SHALL be able to play a rung's duels in parallel processes (`rate(..., jobs=N)`, `python -m engine.rating -j N`, default
the CPU count) and SHALL give the same level, rung scores and breakdown for any number of jobs. A stop SHALL cancel the
duels not yet started and return nothing.

#### Scenario: One job or four

- **WHEN** the same sheet is rated with `jobs=1` and `jobs=4`
- **THEN** both results are identical

#### Scenario: Stopping a parallel rating

- **WHEN** the stop callback turns true while a rung's duels are running in 4 processes
- **THEN** the rating returns nothing and no worker keeps running after the duels already started finish

### Requirement: Fixed creatures aren't rated

The system SHALL refuse to rate a fixed creature, returning the reason "fixed creatures aren't rated: they don't duel"
instead of a level; the command line SHALL print that reason for it and go on with the others, and the editor's
strength panel SHALL show it.

#### Scenario: Rating the turret

- **WHEN** `python -m engine.rating --creature crossbow_turret --creature wolf` runs
- **THEN** it prints the reason for the turret and a level for the wolf, and exits 0
