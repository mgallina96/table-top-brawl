## MODIFIED Requirements

### Requirement: One action is one turn

The system SHALL treat resolving one action, with the move before it, as the actor's whole turn. At the start it
SHALL clear the actor's `guarding` and `bracing`, give +1 stamina (capped at the maximum, and not while `winded`),
then subtract the action's `cost`. It SHALL then move the actor to the requested cell, if any (an action with `move`
carries the movement itself), and resolve the action from there. At the end it SHALL apply bleeding and tick the
actor's condition timers.

#### Scenario: Stamina at the start of a turn

- **WHEN** an actor with 5 of 10 stamina, not winded, uses an action costing 2
- **THEN** they end with 4 stamina (5 + 1 − 2)

#### Scenario: Winded actors don't recover

- **WHEN** a winded actor with 5 stamina uses an action costing 2
- **THEN** they end with 3 stamina

#### Scenario: Moving is free

- **WHEN** an actor with 5 of 10 stamina moves 3 cells and uses an action costing 2
- **THEN** they end with 4 stamina

### Requirement: Distance between characters

Distance between two characters SHALL be `apart`, `striking` or `clinch`, derived from their positions on the map
(see grid-movement) and stored on both sheets keyed by the other's name as a cache equal to the derived value.
Characters who are dead, fled or not in the scene SHALL be `apart`. An action's `range` SHALL list the distances it
can be used from (default: all), checked from the actor's cell after the move. Its `set_range` SHALL change the
clinch relation on a hit, and SHALL move fighters only as closing and slipping away describe. Leaving a clinch SHALL
release a pin or submission between the two.

#### Scenario: Symmetric

- **WHEN** A and B become clinched
- **THEN** both sheets record clinch with the other

#### Scenario: Wrong range

- **WHEN** an action with `range: ["clinch"]` is tried from striking distance
- **THEN** it is not legal ("wrong range")

#### Scenario: The dead are out of reach

- **WHEN** A, clinched with B, dies
- **THEN** B is apart from A, no longer clinched, and A has no position
