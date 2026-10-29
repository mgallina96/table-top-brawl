## MODIFIED Requirements

### Requirement: Distance is derived from positions

The distance between two placed fighters SHALL be the Chebyshev distance of their cells (the two ends of a stair are
1 apart). They SHALL be `striking` at distance 1 and `apart` at 2 or more, unless a clinch relation joins them, which
requires distance 1: then they are `clinch`. A fighter who is unplaced, dead or fled SHALL be `apart` from everyone.
The range band SHALL be computed from the fight state each time it is asked for and SHALL NOT be stored anywhere; every
fight SHALL measure it on a map (the fight's own, else the default arena).

#### Scenario: Diagonal is adjacent

- **WHEN** A stands at 2,2 and B at 3,3
- **THEN** their distance is striking

#### Scenario: Three fighters stay consistent

- **WHEN** A and B are clinched at 2,2 and 3,2 and C stands at 5,2
- **THEN** C is apart from both A and B

#### Scenario: Not placed yet

- **WHEN** A stands at 3,4 and B, who just joined, has no cell
- **THEN** A and B are apart, and no grapple can join them

#### Scenario: Nothing to keep in step

- **WHEN** A at 3,4 and B at 4,4 are striking and B is pushed to 6,4
- **THEN** they are apart, and neither status has a `range` key before or after
