## ADDED Requirements

### Requirement: Playouts roll the fight forward

The system SHALL, in each playout of a suggestion, resolve the actor's move and then play up to `depth` more turns in
turn order (the order the caller passes, else initiative order), every fighter picking with `choose()` through the
shared turn step `ai.play_turn()`, before evaluating the scene; a playout SHALL stop early once one side has nobody
able to act or the actor fled. Run i SHALL use one random generator seeded `SIM_SEED + i` for the whole playout.
`depth` SHALL come from the profile: both `DUEL` and `FIGHT` play depth 1 (the reply), 10 runs of the 3 best moves,
with today's evaluation (chosen by measurement, recorded in the change's design); `depth=0` SHALL be the one-move
playout. In a pruned scene only the neighbourhood's members SHALL take turns in a playout. The original scene
and ground pool SHALL be unchanged.

#### Scenario: The reply is seen

- **WHEN** A's best one-move option leaves A open to a counter that drops A, and the playout depth is 2
- **THEN** the counter is played in the playouts and that option scores below a safer one

#### Scenario: Depth zero is today's playout

- **WHEN** a suggestion is computed with depth 0
- **THEN** its scores equal the one-move playout's for the same seed

#### Scenario: A decided fight stops

- **WHEN** the actor's move takes the last enemy down in a run
- **THEN** that run plays no further turns

#### Scenario: Repeatable

- **WHEN** the same scene is asked twice with depth 4
- **THEN** the ranking and scores are identical

### Requirement: One turn step for duels and playouts

The system SHALL provide `ai.play_turn(actor, scene, rng, sides, lethal, env, grid)`: for a fighter who can't act or
is stuck by a compulsion, `upkeep()` then `cleanup()`; otherwise the move `choose()` picks among `moves()`, resolved,
then `cleanup()`; returning the outcome or nothing for a skipped turn. Rating duels SHALL play their turns through it
with unchanged results.

#### Scenario: Same duel as before

- **WHEN** a fixed-seed rating duel is played through `play_turn()`
- **THEN** every move, the winner and the turn count equal those of the duel loop it replaces
