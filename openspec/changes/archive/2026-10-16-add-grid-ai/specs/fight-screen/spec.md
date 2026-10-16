## MODIFIED Requirements

### Requirement: The AI suggestion never acts

The system SHALL, on `i`, select the AI's best destination, away or landing cell, target, action, object and compel
target for the actor, show the destination on the map, focus Act, and show the top four suggestions in the details,
each naming its move, without resolving anything.

#### Scenario: Suggest then act

- **WHEN** `i` is pressed
- **THEN** the selection and the destination change and no turn is played until Act or Dry run

#### Scenario: Auto turns move

- **WHEN** an AI-played fighter's best move is to walk next to the target and jab
- **THEN** the auto turn saves the new position and logs the jab
