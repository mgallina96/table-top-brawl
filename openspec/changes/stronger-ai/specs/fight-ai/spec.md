## ADDED Requirements

### Requirement: Duel choice is the best move

The system SHALL, for quick duels, pick the best-valued option through `choose()` (ties by the order of the options),
without any random pick and without playouts; full rating duels SHALL pick the best suggestion of the `RATE` profile.

#### Scenario: Repeatable duels

- **WHEN** the same duel is played twice with the same seed
- **THEN** the same moves are chosen

#### Scenario: No second-best

- **WHEN** `choose()` is called with options whose best is jab, for any rng state
- **THEN** it returns jab

### Requirement: Repeat avoidance is part of the AI

The system SHALL provide the repeat avoidance as `ai.Repeats`: a history of (fighter, action, situation) counts,
the situation's fingerprint (the names, HP, range map, cells and condition names of the fighter and their
neighbourhood, ignoring timers, `guarding` and `bracing`), and a re-ranking that subtracts `0.5 * n * (n + 1) / 2` from
each played-out move already played `n` times in that situation by that fighter, keeping `tied` moves at the best's
score. The fight screen and the rating duels SHALL each use one per fight or duel, so that a repeated move loses score
in both the same way.

#### Scenario: The same penalty in both

- **WHEN** a fighter has played cover up three times in one situation, in a rating duel or in the fight screen
- **THEN** cover up loses 3.0 in that ranking, the same in both

### Requirement: AI changes are judged by strength and speed

The system SHALL judge a change to the AI's decisions by self-play against the behaviour before it, kept reachable
through a parameter while measured: at least 400 mirror duels or fights, the new behaviour's win share 95% interval
reaching 50% or above; and by the timing targets of `tests/bench_grid.py` and of the rating (`tests/bench_rating.py`).
Agreement with an earlier AI and unchanged ratings SHALL NOT be requirements.

#### Scenario: A different but stronger pick

- **WHEN** a change makes the AI pick a move the earlier AI ranked third, and the new behaviour wins 56% [51, 61] of
  400 mirror duels within the timing targets
- **THEN** the change passes the gate

#### Scenario: Weaker is refused

- **WHEN** the new behaviour wins 44% [39, 49]
- **THEN** the change does not pass

## MODIFIED Requirements

### Requirement: Budget profiles

The system SHALL take a budget profile for suggestions. The `DUEL` profile (duels outside ratings, the CLI, and scenes
with at most 6 fighters within the actor's horizon) SHALL use no pruning. The `RATE` profile (rating duels) SHALL use
no pruning and the lookahead size and racing chosen by the rating measurement (`RATE_TOP` moves, `RATE_RUNS` runs,
recorded in the change's design). The `FIGHT` profile, in a scene with more than 6 fighters within the horizon (twice
the actor's speed plus 1, plus the reach of their longest-range action), SHALL consider as targets only the actor's
neighbourhood: the 5 nearest enemies (by path steps, ties by threat), the 2 nearest allies, whoever holds or is held
by any of them, the lowest-HP enemy within the horizon and the holder of an ally; and SHALL score, play out and
evaluate that neighbourhood only. An actor with no enemy within the horizon SHALL take the advance move without moves
enumeration or lookahead.

#### Scenario: Small scenes are unpruned

- **WHEN** a suggestion is asked for a scene of 6 fighters in the `FIGHT` profile
- **THEN** it is identical to the `DUEL` profile's, move for move and score for score

#### Scenario: A crowd

- **WHEN** an actor has 24 fighters within the horizon
- **THEN** the moves list targets only the neighbourhood, and the cost of the suggestion no longer grows with the
  number of fighters beyond it

#### Scenario: A far fighter marches

- **WHEN** the nearest enemy is 30 cells away
- **THEN** the suggestion is the advance move, computed without a lookahead

#### Scenario: The holder of an ally stays a candidate

- **WHEN** a sixth-nearest enemy holds an ally down
- **THEN** that enemy is among the targets

### Requirement: Suggestions play the best moves out

The system SHALL rank every legal move by the heuristic, then play the profile's best moves (five in `DUEL` and
`FIGHT`, `RATE_TOP` in `RATE`) up to the profile's number of runs each (100, or `RATE_RUNS`) through the engine on
copies of the scene (only the fight state copied), run i using the same seed for every move, restoring the ground
pool, and score each by the average change of an evaluation of the scene. In a racing profile (`FIGHT` when it
prunes, `RATE` when the measurement chose racing, and every profile when the measurement found racing costs no
strength) a move SHALL stop being played once, after at least 20 runs, it is apart from the best by more than the
noise the ranking already uses; otherwise all runs SHALL be played. The evaluation SHALL count the potentials of the
fighters within the actor's neighbourhood, cached by the neighbourhood's state. The played-out moves SHALL come first,
ordered by that score plus their later-turn parts, followed by the rest by heuristic. The original scene and pool
SHALL be unchanged.

#### Scenario: Played out first

- **WHEN** suggestions are listed in the `DUEL` profile
- **THEN** the first five are marked `simulated` and keep their heuristic score aside; the rest keep heuristic order

#### Scenario: Lookahead leaves the scene alone

- **WHEN** suggestions are computed with an object on the ground
- **THEN** both fighters' sheets and the ground pool are exactly as before

#### Scenario: Repeatable suggestions

- **WHEN** the same scene is asked twice
- **THEN** the ranking and scores are identical

#### Scenario: A clearly worse move stops early

- **WHEN** a move trails the best by far more than the noise after 20 runs in a racing profile
- **THEN** it is not played further, and the best moves keep all their runs

### Requirement: Speed does not cost strength

The system SHALL keep the `FIGHT` profile not measurably weaker than the unpruned `DUEL` one: in at least 150 mirror
fights (6 a side, sides swapped, 20×20, draws adjudicated by remaining HP) the 95% interval of the `FIGHT` win share
SHALL reach 50% or above. Decision agreement and regret against `DUEL` SHALL be reported by the quality run as
information, not required. A suggestion that exceeds the work budget SHALL tighten the lossy limits before it reduces
playouts, and SHALL say so in its explanation (`budget cut`).

#### Scenario: Non-inferiority

- **WHEN** at least 150 mirror fights are played, `FIGHT` against `DUEL`
- **THEN** the 95% interval of the `FIGHT` win share reaches 50% or above

#### Scenario: Agreement is reported

- **WHEN** the quality run compares the profiles on the corpus
- **THEN** it prints top-1 agreement and regret, and passes or fails on self-play only

#### Scenario: A cut is visible

- **WHEN** a suggestion's estimated cost exceeds the work budget
- **THEN** its explanation contains `budget cut` and the same scene gives the same suggestion on every run

## REMOVED Requirements

### Requirement: Duel choice is seeded and mostly the best

**Reason**: Ratings should measure a sheet played well. The 15% random pick among the next-best moves hid loopholes
and added noise. Replaced by "Duel choice is the best move".

**Migration**: Quick ratings use `choose()` (always the best). Full ratings use the `RATE` profile. Variety of play
belongs to `add-ai-personalities`.
