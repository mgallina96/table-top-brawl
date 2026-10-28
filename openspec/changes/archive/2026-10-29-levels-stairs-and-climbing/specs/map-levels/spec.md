## MODIFIED Requirements

### Requirement: Rules stay within a level

Melee, range bands, flanking, zone of control, pushes, drags, slides and landings SHALL work within one level: a
fighter on another level SHALL be "apart" and never adjacent, and no forced movement SHALL carry anyone to another
level except by a fall. The one exception SHALL be the two ends of a stair (an `up` cell and its landing, the cell
directly above it): fighters standing on them SHALL be adjacent (striking range, or clinch when they grapple), see each
other and may use any action that needs adjacency on each other; flanking and zone of control SHALL not reach across a
stair, and a push, drag or throw from one end to the other SHALL not move the target (they brace on the stair; the
action's other effects apply). Actions that need sight SHALL reach another level only as "Sight and range across
levels" allows. Lights SHALL light only their own level, and the map in words SHALL name only features on the
fighter's level.

#### Scenario: Right above

- **WHEN** A on the mezzanine stands at the same x, y as B on the ground level, and neither cell is a stair end
- **THEN** A and B are apart, and A can't jab B

#### Scenario: No flanking from upstairs

- **WHEN** B's ally stands on the level above, on the cell opposite A
- **THEN** A gets no flanking bonus against B

#### Scenario: A lamp by the floor's edge

- **WHEN** a lamp on the ground level stands two cells from where the mezzanine's rows begin in the map's layout
- **THEN** no mezzanine cell is lit by it

#### Scenario: A fight on the stairs

- **WHEN** A stands on the landing of a one-wide stair and B on the stair below it
- **THEN** A and B are in striking range, and A can jab B

#### Scenario: Braced on the stair

- **WHEN** A on the landing shoves B, who stands on the stair below
- **THEN** B stays on the stair, and the shove's other effects (off balance) apply

#### Scenario: No deadlock

- **WHEN** two AI fighters meet on a one-wide stair, one on the landing and one at the foot
- **THEN** they fight each other, and the fight goes on to an outcome
