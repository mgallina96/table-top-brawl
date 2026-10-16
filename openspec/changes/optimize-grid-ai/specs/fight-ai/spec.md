## ADDED Requirements

### Requirement: Fighters far from everyone advance

The system SHALL offer, for an actor who can move, a pure movement move towards the nearest enemy (by path steps):
the reachable cell with the fewest path steps to that enemy, ties broken towards the straight line, then fewest steps.
While no blow is possible this turn, that move SHALL score above waiting where the actor stands, so a fighter with no
enemy in reach approaches instead of guarding or taunting. A dash and a disengage SHALL choose their destination the
same way (path steps, then the straight line), not by lowest row.

#### Scenario: Far apart on an open map

- **WHEN** two enemy fighters stand 45 cells apart on an open 50×50 map and nothing else is in the scene
- **THEN** each one's best suggestion moves them towards the other, and they are within reach of each other in at most
  12 turns

#### Scenario: Dash along the line

- **WHEN** A at 2,25 dashes towards B at 47,25 on an open map
- **THEN** the destination is on row 25

### Requirement: Goals are measured in path steps

The system SHALL measure progress towards an exit, an object, a holder of an ally and an enemy to approach in path
steps (the engine's distance field, cells and corners as movement allows), not in straight-line distance, so a goal
behind an obstacle is approached through the gap. Reach, range, adjacency and zones of control SHALL stay geometric.

#### Scenario: Round the wall

- **WHEN** a wall crosses the whole map except a gap 37 rows away, and two enemies stand 10 cells apart on opposite
  sides
- **THEN** each approaches along the path to the gap and they meet within 40 turns

#### Scenario: The exit is behind a wall

- **WHEN** an actor who wants to yield has the exit 20 cells away with a wall between them in a straight line
- **THEN** the move towards the exit follows the path round the wall

### Requirement: Budget profiles

The system SHALL take a budget profile for suggestions. The `DUEL` profile (ratings, duels, and scenes with at most 6
fighters within the actor's horizon) SHALL behave exactly as the AI without profiles: the same moves, scores and
rankings for a seed. The `FIGHT` profile, in a scene with more than 6 fighters within the horizon (twice the actor's
speed plus 1, plus the reach of their longest-range action), SHALL consider as targets only the actor's neighbourhood:
the 5 nearest enemies (by path steps, ties by threat), the 2 nearest allies, whoever holds or is held by any of them,
the lowest-HP enemy within the horizon and the holder of an ally; and SHALL score, play out and evaluate that
neighbourhood only. An actor with no enemy within the horizon SHALL take the advance move without moves
enumeration or lookahead.

#### Scenario: Small scenes are unchanged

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

### Requirement: Speed does not cost strength

The system SHALL keep the `FIGHT` profile as strong as the `DUEL` one, measured against it: on a corpus of scenes of
6, 12, 24 and 48 fighters (mid-fight states from fixed-seed simulations) the profile's best move SHALL be
within 0.25 of the reference's best score in at least 90% of the actor turns, and the mean regret (the reference's score of its own best move minus
that of the profile's pick) SHALL be at most 5% of the mean absolute score of the reference's best moves; and in at
least 150 mirror fights (6 a side, sides swapped, 20×20, draws adjudicated by remaining HP) the 95% interval of the
profile's win share SHALL include 50%. A suggestion that exceeds the work budget SHALL tighten the lossy limits before it reduces
playouts, and SHALL say so in its explanation (`budget cut`).

#### Scenario: Agreement with the reference

- **WHEN** the quality run compares the `FIGHT` profile with the `DUEL` profile on the corpus
- **THEN** at least 90% of the picks are within 0.25 of the reference's best score and the mean regret is at most 5%

#### Scenario: Non-inferiority

- **WHEN** at least 150 mirror fights are played, `FIGHT` against `DUEL`
- **THEN** the 95% interval of the `FIGHT` win share includes 50%

#### Scenario: A cut is visible

- **WHEN** a suggestion's estimated cost exceeds the work budget
- **THEN** its explanation contains `budget cut` and the same scene gives the same suggestion on every run

## MODIFIED Requirements

### Requirement: Legal moves are listed per action, target, object and named character

The system SHALL list legal (destination, action, target, object, named character) moves for the actor using the
engine's legality check: self actions once per destination, a pick-up once per kind of object within reach of a
destination (by name), opponent actions once per living target other than the actor and destination, the targets being
the actor's neighbourhood in the `FIGHT` profile. For each
action and target it SHALL keep at most 3 destinations from which the action is legal, the best by a positional score
(flanking, fewest other enemies adjacent, a wall next to the target for wall moves, a straight run-up for charges,
fewest steps), and it SHALL add pure movement moves: stay, advance towards the nearest enemy, the safest cell, toward
the nearest exit, toward the best object, next to an ally who is held. The checks that do not depend on the actor's
cell SHALL be made once per action and those that do once per cell, giving the same answers as the single check. A
free mode SHALL ignore any compulsion the actor is under.

#### Scenario: One pick-up per kind

- **WHEN** two small stones and a brick lie within reach
- **THEN** the pick-up is offered twice: one small stone and the brick

#### Scenario: Every suggestion is legal

- **WHEN** suggestions are listed for any scene
- **THEN** the engine's legality check accepts each one as given, destination included

#### Scenario: Walk up and punch

- **WHEN** the only opponent stands 3 cells away and the actor has speed 4
- **THEN** jab is offered from cells next to the opponent

#### Scenario: The split check agrees

- **WHEN** every action is checked for every cell by the split check and by the single check, on random scenes
- **THEN** the answers are the same

### Requirement: Suggestions play the best moves out

The system SHALL rank every legal move by the heuristic, then play the best five up to 100 times each through the
engine on copies of the scene (only the fight state copied), run i using the same seed for every move, restoring the
ground pool, and score each by the average change of an evaluation of the scene. In the `FIGHT` profile a move SHALL
stop being played once, after at least 20 runs, it is apart from the best by more than the noise the ranking already
uses; in the `DUEL` profile all runs SHALL be played. The evaluation SHALL count the potentials of the fighters within
the actor's neighbourhood, cached by the neighbourhood's state. The played-out moves SHALL come first, ordered by that
score plus their later-turn parts, followed by the rest by heuristic. The original scene and pool SHALL be unchanged.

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

- **WHEN** a move trails the best by far more than the noise after 20 runs in the `FIGHT` profile
- **THEN** it is not played further, and the best moves keep all their runs
