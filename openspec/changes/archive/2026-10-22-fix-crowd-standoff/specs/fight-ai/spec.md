## MODIFIED Requirements

### Requirement: Fighters far from everyone advance

The system SHALL offer, for an actor who can move, a pure movement move towards the nearest enemy (by path steps):
the reachable cell with the fewest path steps to that enemy, ties broken towards the straight line, then fewest steps.
While no blow is possible this turn, that move SHALL score above waiting where the actor stands, so a fighter with no
enemy in reach approaches instead of guarding, resting or taunting. That SHALL hold after the march's own risk: its
advancing part plus its exposure to the other enemies and its terrain SHALL net at least `ADVANCE_FLOOR` (1.0), even
when the march walks towards a pack. A dash and a disengage SHALL choose their destination the same way (path steps,
then the straight line), not by lowest row.

#### Scenario: Far apart on an open map

- **WHEN** two enemy fighters stand 45 cells apart on an open 50×50 map and nothing else is in the scene
- **THEN** each one's best suggestion moves them towards the other, and they are within reach of each other in at most
  12 turns

#### Scenario: Dash along the line

- **WHEN** A at 2,25 dashes towards B at 47,25 on an open map
- **THEN** the destination is on row 25

#### Scenario: Walking towards a pack

- **WHEN** a wolf at full stamina stands 6 path steps from the nearest of six people, with the others behind them, and
  no blow is possible this turn
- **THEN** its march scores at least 1.0 net of exposure, and above `catch_breath`, `cover up` and waiting

#### Scenario: No standoff between packs

- **WHEN** six people and twenty wolves play 14 rounds on the big open map, for each seed from 1 to 8
- **THEN** at most 10% of the turns are idle (wait, catch breath, guard or brace, with no move and no one hurt), and
  blows land
