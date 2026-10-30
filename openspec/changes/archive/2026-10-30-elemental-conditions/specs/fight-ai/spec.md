## MODIFIED Requirements

### Requirement: The evaluation counts trouble on both sides

The system SHALL evaluate a scene from the actor's side as the enemies' trouble minus the trouble of the actor and
their allies, where trouble is HP lost, the `HARM` of their conditions (bleeding, burning and poison per stack), 6 for being pinned, 8
for being caught in a hold, 5 per point of submission progress against them, minus stamina (spare stamina not
counted when held) and a held weapon's worth. An enemy the actor is done with SHALL count as just done, however much
more they took, and a kill beyond the actor's lethality SHALL cost the large penalty. A move after which the actor
fled SHALL score -20. The evaluation SHALL also add the position term: `POSITION_WEIGHT` times the potential of the
actor's side minus the potential of their enemies, where a fighter's potential is zero if they can't act, else the
best value (a shallow value, as for compulsions) of their moves with one free move (from up to `POTENTIAL_CELLS`, 2,
candidate cells; no dash and no pure moves) that target an opponent and don't set the range, or zero if they have
none. The evaluation SHALL be computed with the scene's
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

## ADDED Requirements

### Requirement: Fire and water in the AI's judgement

The system SHALL price the new conditions in `HARM` per instance (`burning` 3.5, `poisoned` 2.0) and `wet` 0.5, count the
instances of every stacking kind in the trouble of a fighter, and count the removal of a stacking kind at the worth of
all its instances. The expectations of a condition (a `condition` step, a cell effect, a held object's conditions) SHALL
follow the cancel rule: giving `wet` to a burning fighter also expects the removal of their burning; giving `burning` to
a wet fighter expects the removal of `wet` and no burning. A held object's conditions (`inflicts`, and the bleeding of a
sharp object) SHALL be part of a held-damage step's expectation. Fire cells SHALL be hazards like any cell effect.

#### Scenario: Putting itself out

- **WHEN** a fighter with two burning instances and enough stamina has no attack that downs an enemy
- **THEN** `put_out` ranks above waiting and above a 1d4 jab, and with one instance it does not outrank an attack

#### Scenario: A bucket for a friend

- **WHEN** an ally burns and the actor holds a `water bucket` beside them
- **THEN** throwing the bucket at the ally is worth more than throwing it at a dry ally, and at an enemy not burning it
  is worth little

#### Scenario: A torch on a wet enemy

- **WHEN** the actor swings a `torch` at a wet enemy
- **THEN** its expected facts are the damage and the dried-off removal of `wet`, no burning

#### Scenario: Around the oil

- **WHEN** two paths to an enemy are equally long and one crosses a burning-oil cell
- **THEN** the AI takes the other
