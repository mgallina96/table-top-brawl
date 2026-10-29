## MODIFIED Requirements

### Requirement: Distance between characters

Distance between two characters SHALL be `apart`, `striking` or `clinch`, derived from their positions on the map
and the clinch relations in the fight state (see grid-movement and grappling), never stored. Characters who are
dead, fled, unplaced or not in the scene SHALL be `apart`. An action's `range` SHALL list the distances it can be used
from (default: all), checked from the actor's cell after the move. Its `set_range` SHALL add or end the clinch
relation on a hit, and SHALL move fighters only as closing and slipping away describe. Leaving a clinch SHALL release
a pin or submission between the two.

#### Scenario: Symmetric

- **WHEN** A and B become clinched
- **THEN** A's distance to B and B's distance to A are both clinch, from the one relation

#### Scenario: Keyed by id

- **WHEN** "Aida Grassi" (`aida_grassi.json`) and "Zoie Ross" (`zoie_ross.json`) become clinched
- **THEN** the state's `grapples` hold one clinch whose `holder` and `held` are `aida_grassi` and `zoie_ross` (the one that made it first)

#### Scenario: Wrong range

- **WHEN** an action with `range: ["clinch"]` is tried from striking distance
- **THEN** it is not legal ("wrong range")

#### Scenario: The dead are out of reach

- **WHEN** A, clinched with B, dies
- **THEN** B is apart from A, no longer clinched, and A has no position
