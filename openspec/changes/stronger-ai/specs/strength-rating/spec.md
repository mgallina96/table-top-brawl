## ADDED Requirements

### Requirement: Duels play the best move

The system SHALL play every rating duel by picking, each turn, the best-valued move through `choose()` (ties by the
order of the options), with no random pick, no lookahead and no repeat penalty; the duel's random generator SHALL only
roll dice and initiative.

#### Scenario: The best move

- **WHEN** a duel turn's options value jab highest
- **THEN** the actor plays jab, for any state of the duel's random generator

#### Scenario: A repeated situation

- **WHEN** a duellist missed with jab and the situation is the same as before
- **THEN** jab, still valued highest, is played again

### Requirement: Duels in parallel give the same rating

The system SHALL be able to play a rung's duels in parallel processes (`rate(..., jobs=N)`, `rating.py -j N`, default
the CPU count) and SHALL give the same level, rung scores and breakdown for any number of jobs. A stop SHALL cancel the
duels not yet started and return nothing.

#### Scenario: One job or four

- **WHEN** the same sheet is rated with `jobs=1` and `jobs=4`
- **THEN** both results are identical

#### Scenario: Stopping a parallel rating

- **WHEN** the stop callback turns true while a rung's duels are running in 4 processes
- **THEN** the rating returns nothing and no worker keeps running after the duels already started finish

## MODIFIED Requirements

### Requirement: Duels per rung with fixed seeds

The system SHALL play a fixed number of duels per rung (60 by default, overridable), each with a seed derived from
the rung's level and the duel's index, so the same character and pool always get the same rating, whatever the number
of parallel jobs.

#### Scenario: Repeatable ratings

- **WHEN** the same sheet is rated twice with the same number of duels
- **THEN** the level and every rung's score are identical

### Requirement: Calibration

The system SHALL rate a baseline with every stat at N at about N (within 0.6 for 5 and 6), and a stronger baseline
higher, with duels played on the arena. The roster's levels SHALL NOT be required to follow their builder tiers:
`rating.py --report` SHALL print each sheet's level, tier and stat sum, so a sheet whose level differs from its tier
can be looked at.

#### Scenario: The ladder rates itself

- **WHEN** baselines 5 and 6 are rated with 40 duels a rung
- **THEN** they rate within 0.6 of 5 and 6, and 6 rates higher than 5

#### Scenario: A frail sheet that fights well

- **WHEN** a sheet built as frail rates 6.5
- **THEN** the rating reports 6.5 and the report shows it next to its tier, frail
