## ADDED Requirements

### Requirement: Terrain in the AI's judgement

The AI SHALL take terrain into account through the engine (movement costs and crossable cells in the cells it can
reach and in path distances, line of sight in legality); its exposure of a cell SHALL count an enemy's ranged threat
only when that enemy can see the cell; and the expected cost of a destination's `enter` and `stay` effects (each
condition's harm and the mean damage, times the chance of failing the check) SHALL lower that destination's score.

#### Scenario: Behind the crowd

- **WHEN** an enemy with a ranged object stands across a crowd that blocks sight from cell X and not from cell Y, both
  otherwise equal
- **THEN** X's exposure is lower than Y's

#### Scenario: Not through the glass

- **WHEN** two destinations next to the target are equal except that one is broken glass
- **THEN** the AI prefers the other

#### Scenario: Round the wall

- **WHEN** the AI's best target can only be shot through a wall
- **THEN** no shoot move is offered from the current cell, and a move to a cell that sees the target is among the
  suggestions
