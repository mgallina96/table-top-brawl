## MODIFIED Requirements

### Requirement: The key

In the fight and in the replay viewer, ctrl+i SHALL turn the side overlay on and off in the browser, with no message, and the map's border SHALL say when
it is on by the key ("sides"). The state SHALL not be saved with the fight.

#### Scenario: Toggled

- **WHEN** the player presses ctrl+i in a fight, and again
- **THEN** the overlay shows, then doesn't, and the map's border says so in between

#### Scenario: In the replay

- **WHEN** the replay viewer's user presses ctrl+i
- **THEN** the overlay shows on its map
