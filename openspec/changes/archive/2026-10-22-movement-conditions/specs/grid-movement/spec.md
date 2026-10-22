## MODIFIED Requirements

### Requirement: Speed

A fighter's speed SHALL be their sheet's `speed` when present, else 2 + AGI // 3, multiplied by the product of the
speed factors of the conditions they have (a condition without a factor counts as 1), and rounded half up. While every
factor is above 0, the result SHALL be at least 1. Every rule that uses a fighter's speed (the free move, dash and
disengage distances, reach, the AI's threat cells and marches, and the fight screen's reachable cells) SHALL use this
effective speed.

#### Scenario: Default speed

- **WHEN** a fighter with AGI 6 and no `speed` moves
- **THEN** they can cover up to 4 cells

#### Scenario: Slowed

- **WHEN** a fighter with speed 5 is slowed (×0.5)
- **THEN** they can cover up to 3 cells

#### Scenario: Hastened

- **WHEN** a fighter with speed 3 is hastened (×1.5)
- **THEN** they can cover up to 5 cells

#### Scenario: Both

- **WHEN** a fighter with speed 4 is slowed and hastened
- **THEN** they can cover up to 3 cells (4 × 0.75)

#### Scenario: Never below one

- **WHEN** a fighter with speed 1 is slowed
- **THEN** they can still cover 1 cell

## ADDED Requirements

### Requirement: Rooted fighters don't move themselves

A fighter with a condition whose speed factor is 0 (`rooted`) SHALL make no movement of their own:
- no free move, dash or disengage;
- no closing in from 2 cells (`tackle`, a charge, any action that steps in);
- no slipping away after a hit;
- no move after the action;
- no fleeing to an exit.

Such an action or move SHALL be refused with the reason "rooted". Movement forced on them SHALL still happen: being
shoved, dragged, thrown or knocked back. A rooted fighter SHALL still act from where they stand.

#### Scenario: A rooted fighter tries to walk

- **WHEN** a rooted fighter asks to move one cell with `--to`
- **THEN** it is refused ("can't move: rooted")

#### Scenario: No tackle from two cells

- **WHEN** a rooted fighter tries `tackle` on someone 2 cells away
- **THEN** it is refused ("rooted")

#### Scenario: Shoved anyway

- **WHEN** a rooted fighter is hit by `shove`
- **THEN** they are pushed one cell, as usual

#### Scenario: Still swinging

- **WHEN** a rooted fighter is at striking distance and uses `jab`
- **THEN** it resolves as usual
