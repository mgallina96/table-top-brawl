## MODIFIED Requirements

### Requirement: Distance between characters

Distance between two characters SHALL be `apart`, `striking` or `clinch`, derived from their positions on the map
(see grid-movement) and stored on both sheets keyed by the other's id (fight-state, Fighter ids) as a cache equal to
the derived value. Characters who are dead, fled or not in the scene SHALL be `apart`. An action's `range` SHALL list
the distances it can be used from (default: all), checked from the actor's cell after the move. Its `set_range` SHALL
change the clinch relation on a hit, and SHALL move fighters only as closing and slipping away describe. Leaving a
clinch SHALL release a pin or submission between the two.

#### Scenario: Symmetric

- **WHEN** A and B become clinched
- **THEN** both sheets record clinch with the other

#### Scenario: Keyed by id

- **WHEN** "Aida Grassi" (`aida_grassi.json`) and "Zoie Ross" (`zoie_ross.json`) become clinched
- **THEN** Aida's `range` is `{"zoie_ross": "clinch"}` and Zoie's is `{"aida_grassi": "clinch"}`
