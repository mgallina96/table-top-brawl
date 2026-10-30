## MODIFIED Requirements

### Requirement: Suggestions play the best moves out

The system SHALL rank every legal move by the heuristic, then play the profile's `top` best moves `runs` times each (both profiles: the
3 best, 10 runs; `SIM_TOP` 5 and `SIM_RUNS` 100 when the profile leaves them unset) through the
engine on the scene's state as the actor sees it (a state value, which resolving never changes), run i using the
same seed for every move, and score each by the average change of an evaluation of the scene. In every profile a move SHALL stop
being played once, after at least `RACE_RUNS` (20) runs, it is apart from the best by more than the noise the ranking
already uses; with both profiles at 10 runs no move reaches that point today, so every played-out move gets all its runs.
The evaluation SHALL count the potentials of the fighters within the actor's neighbourhood, cached by the
neighbourhood's state. The played-out moves SHALL come first, ordered by that score plus their later-turn parts,
followed by the rest by heuristic. The given state SHALL be unchanged.

#### Scenario: Played out first

- **WHEN** suggestions are listed with the `DUEL` profile
- **THEN** the first three are marked `simulated` and keep their heuristic score aside; the rest keep heuristic order

#### Scenario: Lookahead leaves the scene alone

- **WHEN** suggestions are computed with an object on the ground
- **THEN** both fighters' sheets and the given state (statuses, ground, traps) are exactly as before

#### Scenario: Repeatable suggestions

- **WHEN** the same scene is asked twice
- **THEN** the ranking and scores are identical

#### Scenario: A clearly worse move stops early

- **WHEN** a profile plays more than 20 runs and a move trails the best by far more than the noise after 20, in a
  two-fighter scene or a crowd
- **THEN** it is not played further, and the best moves keep all their runs

#### Scenario: No early stop at 10 runs

- **WHEN** suggestions are listed with the `DUEL` or `FIGHT` profile (10 runs)
- **THEN** every played-out move is played all 10 runs
