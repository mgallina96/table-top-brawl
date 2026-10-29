# strength-rating Specification

## Purpose

The strength rating (`rating.py`) says how strong a character is as the stat level of a reference opponent they beat
half the time. It plays fixed-seed duels against a ladder of baseline humanoids (every stat at N, only the common
pool), both sides played by the fight AI's heuristic. It runs from the command line and in the editor.
## Requirements
### Requirement: A ladder of baseline opponents

The system SHALL rate against baselines with every stat at N, for N from 1 to 20 (the engine's stat range above
0), humanoids with no own actions and only the common pool.

#### Scenario: A monster gets a number

- **WHEN** the cyclops is rated
- **THEN** its level is above 10 and not marked beyond the ladder

### Requirement: Duels per rung with fixed seeds

The system SHALL play a fixed number of duels per rung (60 by default, overridable), each with a seed derived from
the rung's level and the duel's index, so the same character and pool always get the same rating, whatever the number
of parallel jobs.

#### Scenario: Repeatable ratings

- **WHEN** the same sheet is rated twice with the same number of duels
- **THEN** the level and every rung's score are identical

### Requirement: Walking the ladder from level 5

The system SHALL start at level 5 and walk up when the character wins at least half there, down otherwise, until
the win share crosses 50%. It SHALL jump three rungs at a time while a rung is one-sided (90% or more, or 10% or
less), then fill in the rungs it jumped over once the score crosses, and stop at the ends of the ladder.

#### Scenario: A strong fighter skips ahead

- **WHEN** a fighter wins 100% at level 5
- **THEN** the next rung played is level 8

### Requirement: An interpolated level with an uncertainty range

The system SHALL report the level where the score crosses 50%, linearly interpolated between the two rungs around
it and rounded to one decimal, with low and high bounds from the binomial error of the duels, and `beyond` set to
`above` or `below` when every rung played is won or lost and the ladder's end was reached.

#### Scenario: Between two rungs

- **WHEN** the scores are 75% at level 5 and 25% at level 6
- **THEN** the level is 5.5, with low <= 5.5 <= high

#### Scenario: Beyond the top

- **WHEN** every rung up to 20 is won
- **THEN** `beyond` is `above`

### Requirement: Stat sum and tier

The system SHALL report the stat sum as 6 times the level and the closest builder tier (frail 24, average 30, fit
33, trained 36, elite 40), or "above elite" / "below frail" when more than 3 outside the budgets.

#### Scenario: Tier names

- **WHEN** the stat sum is 30, 54 or 12
- **THEN** the tier is average, above elite or below frail

### Requirement: A breakdown against level 5

The system SHALL report, from the duels at level 5: the share won, lost and drawn, the average turns, damage dealt
and taken per own turn, how fights were won and lost (down, dead, out cold, fled), and the share of each action the
character used.

#### Scenario: What it uses most

- **WHEN** any sheet is rated
- **THEN** the breakdown lists the actions it used, most used first

### Requirement: How a duel ends

The system SHALL play each duel on the default arena between fresh copies of both fighters, placed 4 cells apart on
the centre row with the starting sides swapped every other duel, in initiative order, skipping a fighter's turn
through upkeep when they can't act or are compelled with no way to comply, and cleaning up after every turn. Someone
down, dead or out cold SHALL be a win for the other; the fighter who flees SHALL lose; 120 turns without an end SHALL
be a draw (half a win).

#### Scenario: Baselines finish their fights

- **WHEN** a level-5 baseline is rated
- **THEN** fewer than 20% of its level-5 duels are draws

#### Scenario: Fair sides

- **WHEN** a character is rated with an even number of duels per rung
- **THEN** it starts on the west side in half of them

### Requirement: Both fighters are enemies whatever their sheets say

The system SHALL give the two duellists different sides for the AI regardless of the `side` on their sheets.

#### Scenario: Same sheet side

- **WHEN** a sheet with `side: "bar"` is rated
- **THEN** the AI still treats the opponent as an enemy

### Requirement: Only legal moves, pool restored

The system SHALL resolve only moves the engine's legality check accepts, never `help` or `flee` unless a compulsion
leaves nothing else, and SHALL play each duel on a state of its own (an empty ground, no trap spent), leaving any
other fight untouched.

#### Scenario: Legal moves and an untouched fight

- **WHEN** duels are played while a session has a stone on its ground
- **THEN** every resolved move passes the legality check and the session's ground still holds just the stone
  afterwards

### Requirement: A given action pool counts

The system SHALL rate with the action pool it is given (default: the common pool), so the editor's unsaved common
edits take part, for both duellists.

#### Scenario: A boosted jab gets used

- **WHEN** the pool given has a jab with 4d12 damage and no cost
- **THEN** the rated baseline uses jab more than with the shipped pool

### Requirement: Stoppable with progress

The system SHALL call a progress callback with the rung scores after every rung, and SHALL stop and return nothing
when a stop callback returns true.

#### Scenario: Stop aborts

- **WHEN** the stop callback always returns true
- **THEN** the rating returns nothing

### Requirement: Calibration

The system SHALL rate a baseline with every stat at N at about N (within 0.6 for 5 and 6), and a stronger baseline
higher, with duels played on the arena. The roster's levels SHALL NOT be required to follow their builder tiers:
`uv run fights-rating --report` SHALL print each sheet's level, tier and stat sum, so a sheet whose level differs from its tier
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

- **WHEN** `uv run fights-rating --level 5 -n 6` runs
- **THEN** it prints a line for "baseline 5" and exits 0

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

The system SHALL be able to play a rung's duels in parallel processes (`rate(..., jobs=N)`, `uv run fights-rating -j N`, default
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

- **WHEN** `uv run fights-rating --creature crossbow_turret --creature wolf` runs
- **THEN** it prints the reason for the turret and a level for the wolf, and exits 0

