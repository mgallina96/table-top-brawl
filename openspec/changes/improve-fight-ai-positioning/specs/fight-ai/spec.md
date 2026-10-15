## MODIFIED Requirements

### Requirement: The evaluation counts trouble on both sides

The system SHALL evaluate a scene from the actor's side as the enemies' trouble minus the trouble of the actor and
their allies, where trouble is HP lost, the `HARM` of their conditions (bleeding per stack), 6 for being pinned, 8
for being caught in a hold, 5 per point of submission progress against them, minus stamina (spare stamina not
counted when held) and a held weapon's worth. An enemy the actor is done with SHALL count as just done, however much
more they took, and a kill beyond the actor's lethality SHALL cost the large penalty. A move after which the actor
fled SHALL score -20. The evaluation SHALL also add the position term: `POSITION_WEIGHT` times the potential of the
actor's side minus the potential of their enemies, where a fighter's potential is zero if they can't act, else the
best value (a shallow value, as for compulsions) of any of their moves at their current range that targets an
opponent and doesn't set the range, or zero if they have none. The evaluation SHALL be computed with the scene's
tags, since the legal moves depend on them.

#### Scenario: Choke beats a jab when played out

- **WHEN** the actor pins an enemy and has both a choke and a jab available
- **THEN** the choke ranks above the jab

#### Scenario: Closing in is worth it for the stronger fighter

- **WHEN** a fighter who hits hard at striking range (the stronger there) and one who hits weakly are apart
- **THEN** the stronger one's suggestions rank closing in above taunting and covering up, and the weaker one's do not

#### Scenario: Position doesn't change duels

- **WHEN** `choose()` picks for a duel
- **THEN** the pick and every rating are what they were before the position term existed

#### Scenario: A fighter who can't act has no potential

- **WHEN** an enemy is unconscious or down
- **THEN** they add nothing to the position term
