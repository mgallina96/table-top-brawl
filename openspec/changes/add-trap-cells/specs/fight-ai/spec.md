## ADDED Requirements

### Requirement: The AI doesn't know hidden traps

The AI SHALL leave unrevealed hidden cells out of its hazard scoring, and their effects SHALL NOT trigger inside the
AI's playouts and rollouts; revealed cells SHALL count like any terrain effect. The real turn SHALL still trigger
them.

#### Scenario: Walking into it

- **WHEN** the only path to a target crosses an unrevealed plate
- **THEN** the AI's suggestion and its scores are the same as on the map without the plate

#### Scenario: Once bitten

- **WHEN** the plate has been revealed and is not spent
- **THEN** a destination on it scores lower than an equal one off it
