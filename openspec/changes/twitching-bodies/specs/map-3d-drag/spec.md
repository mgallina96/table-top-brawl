## ADDED Requirements

### Requirement: Taken as it lies

A body the hand takes for the first time SHALL start from the pose it is drawn in, as its spine and its last twitches left it (map-3d-ragdoll), with its garments and its blood; one taken while it still twitches SHALL
stop, and none that was taken SHALL twitch again.

#### Scenario: Taken after its twitches

- **WHEN** a body whose last twitches moved an arm and a thigh away from the fall's pose is taken
- **THEN** at the first step each of its joints is within 3 units (a 96th of the figure's height each) of where it was drawn

#### Scenario: Taken while it twitches

- **WHEN** a body is taken a second after it came to rest from a kill by a share of 1, and dropped
- **THEN** it moves by the hand and its own fall alone, and once at rest stays in that pose
