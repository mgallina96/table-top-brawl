## ADDED Requirements

### Requirement: The march heads for a goal

A fighter with a goal (goal-zones) who is not in its zone SHALL march on the goal instead of the nearest enemy:
when no enemy is within its horizon, and while every enemy in its view is only within its far reach (shot at from
afar, no lookahead), its advancing move SHALL go to the reachable cell with the fewest path steps to the zone, worth
at least `ADVANCE_FLOOR` as a march is. In its zone with no enemy near, it SHALL wait there.

#### Scenario: Wading for the far bank

- **WHEN** a rifleman with a goal 40 cells east has no enemy within his horizon
- **THEN** his suggestion is a move towards the goal, computed without a lookahead

#### Scenario: Shooting on the way

- **WHEN** a rifleman with a goal 40 cells east sees an enemy within his far reach and none within a walk
- **THEN** his pick ends nearer the goal than where he stands
