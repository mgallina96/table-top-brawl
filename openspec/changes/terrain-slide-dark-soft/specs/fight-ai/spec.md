## ADDED Requirements

### Requirement: Slide, darkness and soft ground in the AI's judgement

The AI SHALL see a push's slide through the same cells the engine would move the target (so a slide into a hazard is
worth that hazard); SHALL count a dark map's unlit cells like cover in a cell's exposure to an enemy's ranged threat
and in the defense it expects against its own ranged actions; and SHALL lower the damage it expects from a hit that
lands, pushes or knocks the target down onto a soft cell by the cell's `soft`.

#### Scenario: A slide into the ropes

- **WHEN** a shove's slide would end with the target slammed into ropes with a `shoved` effect
- **THEN** the shove's terrain part names the ropes and is greater than zero

#### Scenario: Out of the light

- **WHEN** on a dark map an enemy has a ranged object, and two cells are equal except that one is unlit
- **THEN** the unlit cell's exposure is lower

#### Scenario: Not onto the mat

- **WHEN** a fighter can throw an enemy onto a mat (`soft: 2`) or onto plain floor
- **THEN** the throw onto the plain floor scores higher
