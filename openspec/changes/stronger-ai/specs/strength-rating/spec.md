## ADDED Requirements

### Requirement: Duels are played by the lookahead AI

The system SHALL play every rating duel with the `RATE` profile: each turn the actor plays the first move of
`suggest()` with the `RATE` lookahead, after the duel's repeat penalty, with no random pick. `rate(..., quick=True)`
(`rating.py --quick`) SHALL instead pick the heuristic's best move through `choose()`, and SHALL be reported as quick.

#### Scenario: The best move

- **WHEN** a duel turn's suggestion ranks "jab" first after the repeat penalty
- **THEN** the actor plays jab

#### Scenario: A loop in a duel breaks

- **WHEN** a duellist has played the same move in the same situation several times and the second move trails it by
  less than the penalty
- **THEN** the duellist plays the second move

#### Scenario: Quick rating

- **WHEN** `rating.py --level 5 -n 6 --quick` runs
- **THEN** it prints a level for "baseline 5" marked quick, without any playout

### Requirement: Duels in parallel give the same rating

The system SHALL be able to play a rung's duels in parallel processes (`rate(..., jobs=N)`, `rating.py -j N`, default
the CPU count) and SHALL give the same level, rung scores and breakdown for any number of jobs. A stop SHALL cancel the
duels not yet played and return nothing.

#### Scenario: One job or four

- **WHEN** the same sheet is rated with `jobs=1` and `jobs=4`
- **THEN** both results are identical

#### Scenario: Stopping a parallel rating

- **WHEN** the stop callback turns true while a rung's duels are running in 4 processes
- **THEN** the rating returns nothing and no worker keeps running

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
