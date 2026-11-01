## ADDED Requirements

### Requirement: An area is worth everyone it catches

The system SHALL list an area action's moves per candidate aim (a burst at the cells within its `aim_range` that
catch a foe, a line or a cone toward each foe and the eight directions, an around once) and value each as the sum over
the fighters caught of the action's one-target worth against that fighter, a foe's counting for the AI's side and an
ally's against it, each computed as for an opponent action with that one defender.

#### Scenario: Into the crowd

- **WHEN** an AI fighter holding a molotov sees two foes standing together 4 cells away and no ally near them
- **THEN** its move is `lob_firebomb` aimed so that both are caught

#### Scenario: Not on a friend

- **WHEN** the only aims that catch a foe also catch an ally who is worth more to its side than the foe's harm
- **THEN** it doesn't lob the firebomb

#### Scenario: Two for one

- **WHEN** an AI fighter with `sweep` and `jab` has two foes next to it
- **THEN** the sweep is worth about what the jab is worth against each, added, less the cost difference
