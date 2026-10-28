## ADDED Requirements

### Requirement: Levels in the AI's ranged judgement

On a map with levels the AI SHALL count an enemy's ranged threat to a cell on another level when the enemy can see it
and it is within throw range by the cross-level distance, with the high-ground modifier on the enemy's roll; SHALL
consider cells on another level from which it can see and reach a target as places to act from; and SHALL value high
ground for its own ranged actions (the "from above" bonus in its chance to hit, and a place-score part for a cell
above its target). Fall landings it foresees SHALL follow the engine's landing rule, obstacles included.

#### Scenario: Up to the mezzanine

- **WHEN** an AI fighter holding a bottle stands on the ground by the stairs, the enemy is on the ground in sight of the
  mezzanine's edge, and the mezzanine is within reach
- **THEN** a move to the mezzanine's edge and a throw down is among the suggestions, with a "from above" part in its
  chance to hit

#### Scenario: Exposed from above

- **WHEN** an enemy with a ranged object stands on the mezzanine, and two ground cells are equal except that one is in
  the enemy's sight through the open air
- **THEN** that cell's exposure is higher
