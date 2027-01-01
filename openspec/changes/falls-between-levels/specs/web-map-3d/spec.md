## MODIFIED Requirements

### Requirement: Moves and flights between levels in 3D

A card whose level changes between two frames of a motion SHALL slide from the one place to the other over the frame,
height included: speeding up as it goes when neither cell is a stair (a fall), evenly on a stair, and with no hop. A
fighter going to or coming from a level above the one shown SHALL turn into or out of a ghost at the level's height. A
shot's effect SHALL carry `to_level`, the level it ends on when it isn't its own, and the shot SHALL fly straight between
the two heights, drawn once and only when one of the two levels is drawn. One who
falls between levels, ends the turn lying and whose portrait has parts SHALL fall limp instead (map-3d-ragdoll, "A fall between levels"), a ghost in the same way while above the level shown. Where a floor's edge or a
standing cell hides part of such a body, in the air or at rest, that part SHALL show as its own picture at 0.75 opacity, not as a silhouette in their side's colour.

#### Scenario: Off the mezzanine

- **WHEN** a fighter shoved onto the open air at 4,2 falls to the bar floor in a frame of 200 ms, the mezzanine shown
- **THEN** 100 ms into it their card is between heights 0 and -0.8 over the cell 4,2, and at its end at -1.6

#### Scenario: Up the stairs

- **WHEN** a fighter goes from the stairs at 1,4 to the landing above in one frame, the mezzanine shown
- **THEN** half way through the frame their card is half way between the two heights

#### Scenario: A bottle thrown down

- **WHEN** a fighter on the mezzanine throws a bottle at one on the bar floor
- **THEN** the shot's effect carries `to_level` 0, and half way through its flight the bottle is 0.8 lower than where it
  started

#### Scenario: Limp from a ghost

- **WHEN** the ground level is shown in 3D and a fighter with parts is shoved off the mezzanine and ends prone
- **THEN** they fall limp from a ghost at the mezzanine's height to a whole body on the ground
