## ADDED Requirements

### Requirement: Terrain effects in words

The system SHALL say each terrain effect that applied in a turn after the action's sentences: "<name> <text>." when
the effect has a `text`, else the conditions' sentences as for a hit and, for damage, "<name> is hurt by <feature>"
with the severity word used for any damage. A move that crossed a crossable cell SHALL be told as "climbs over
<feature>" when no earlier row of the movement table applies. Avoided effects (a check met) SHALL say nothing.

#### Scenario: A trip

- **WHEN** A moved through the chairs, jabbed B and failed the chair's check (text "trips over a chair")
- **THEN** the summary has the jab's sentence followed by "Aida trips over a chair."

#### Scenario: Over the bar

- **WHEN** A's free move crossed the bar to reach the far side, with nobody to close in on
- **THEN** the summary opens with "Aida climbs over the bar."

## MODIFIED Requirements

### Requirement: Places in words

The system SHALL describe a cell's place (`place_of(cell, grid)`) as `open` on every cell when the map has no
feature, else by the first that applies, considering only the feature instances the cell can see (an instance is seen
when one of its cells is the cell itself, a neighbour of it, or in line of sight of it): `by` the nearest feature
at distance 0 or 1; `near` the nearest feature within 3; `middle` when no feature is within 3 and the cell is within
`max(1, min(w, h) // 10)` of a centre cell (x in `{(w-1)//2, w//2}`, y likewise); `across` the room from the nearest
seen feature not tagged `wall`, else the nearest seen feature; `open` when the cell sees no feature. A feature SHALL be
a cell whose legend name is not the floor's (the `.` entry, "the floor" by default); an instance SHALL be the
8-connected cells of one name. Distance SHALL be `cell_dist`; ties SHALL go to a feature not tagged `wall`, then
legend order, then reading order. The words SHALL be "by X", "near X", "in the middle of the room", "across the room
from X" and "in the open".

#### Scenario: The arena

- **WHEN** places on `maps/arena.json` are asked for 1,1, 2,2, 4,8 and 4,4
- **THEN** they are "by the wall", "near the wall", "by the door" and "in the middle of the room"

#### Scenario: Not through the wall

- **WHEN** a cell's nearest feature by distance is a crate on the other side of a wall, and a pillar in the same room
  is farther
- **THEN** the place names the pillar (or the wall), never the crate
