## ADDED Requirements

### Requirement: Duel choice is the best move

The system SHALL, in `choose()`, return the best-valued option (ties by the order of the options), without any random
pick and without playouts.

#### Scenario: Repeatable duels

- **WHEN** the same duel is played twice with the same seed
- **THEN** the same moves are chosen

#### Scenario: No second-best

- **WHEN** `choose()` is called with options whose best is jab, for any rng state
- **THEN** it returns jab

### Requirement: Repeat avoidance is part of the AI

The system SHALL provide the repeat avoidance as `ai.Repeats`: a history of (fighter, action, situation) counts, the
situation's fingerprint (the names, HP, range map, cells and condition names of the fighter and their neighbourhood,
ignoring timers, `guarding` and `bracing`), and a re-ranking that subtracts `0.5 * n * (n + 1) / 2` from each
played-out move already played `n` times in that situation by that fighter, keeping `tied` moves at the best's score.
The fight screen SHALL use one per fight; rating duels SHALL NOT use it.

#### Scenario: Three plays

- **WHEN** a fighter has played cover up three times in one situation in the fight screen
- **THEN** cover up loses 3.0 in that fighter's ranking

### Requirement: AI changes are judged by strength and speed

The system SHALL judge a change to the AI's decisions by mirror self-play against the behaviour before it, kept
reachable through a parameter while measured: at least 400 duels with the same sheet on both sides, sides swapped,
the new behaviour's win share 95% interval reaching 50% or above (mirror fights for behaviour that only matters in
crowds); and by the timing targets of `tests/bench_grid.py` and of the rating. Agreement with an earlier AI and
unchanged ratings SHALL NOT be requirements; duels between different sheets SHALL be reported, not required.

#### Scenario: A different but stronger pick

- **WHEN** a change makes the AI pick a move the earlier AI ranked third, and the new behaviour wins 56% [51, 61] of
  400 mirror duels within the timing targets
- **THEN** the change passes the gate

#### Scenario: Weaker is refused

- **WHEN** the new behaviour wins 44% [39, 49] of the mirror duels
- **THEN** the change does not pass

## MODIFIED Requirements

### Requirement: Suggestions play the best moves out

The system SHALL rank every legal move by the heuristic, then play the best five up to 100 times each through the
engine on copies of the scene (only the fight state copied), run i using the same seed for every move, restoring the
ground pool, and score each by the average change of an evaluation of the scene. In every profile a move SHALL stop
being played once, after at least 20 runs, it is apart from the best by more than the noise the ranking already uses.
The evaluation SHALL count the potentials of the fighters within the actor's neighbourhood, cached by the
neighbourhood's state. The played-out moves SHALL come first, ordered by that score plus their later-turn parts,
followed by the rest by heuristic. The original scene and pool SHALL be unchanged.

#### Scenario: Played out first

- **WHEN** suggestions are listed
- **THEN** the first five are marked `simulated` and keep their heuristic score aside; the rest keep heuristic order

#### Scenario: Lookahead leaves the scene alone

- **WHEN** suggestions are computed with an object on the ground
- **THEN** both fighters' sheets and the ground pool are exactly as before

#### Scenario: Repeatable suggestions

- **WHEN** the same scene is asked twice
- **THEN** the ranking and scores are identical

#### Scenario: A clearly worse move stops early

- **WHEN** a move trails the best by far more than the noise after 20 runs, in a two-fighter scene or a crowd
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

**Reason**: Ratings should measure a sheet played well. The 15% random pick among the next-best moves added noise
and hid nothing worth keeping. Replaced by "Duel choice is the best move".

**Migration**: `choose()` always returns the best-valued option. Variety of play belongs to `add-ai-personalities`.
