## ADDED Requirements

### Requirement: Fire and water cells

The shipped maps SHALL use cell effects for fire and water. The Warehouse legend SHALL have `O` ("burning oil", tile
`fire`, light 3) with an `enter` and a `stay` effect that each give `burning` for 3 turns, with no check, on the cells
(32,31) (33,31) (32,32) (33,32) (19,18) (20,18) (19,19). The Pit's brazier and the Bar's fireplace SHALL keep their
`shoved` damage (1d6) and also give `burning` for 3 turns. The puddles of Night Alley, Alley Court and The Spike Bridge,
Rec Center Court's wet patch, the ponds of Park Square and City Park and the stream of The Spike Bridge SHALL give `wet`
for 3 turns on `enter` (the ponds also on `shoved`), after any slip. A tile `fire` SHALL exist in the dark and light
tilesets with a glyph of two single-width characters.

#### Scenario: Walking into the oil

- **WHEN** A walks onto a burning-oil cell of the Warehouse
- **THEN** A has one burning instance of 3 turns, and ending the turn there adds a second

#### Scenario: Shoved into the fireplace

- **WHEN** B is shoved against the Bar's fireplace and the damage die is 4
- **THEN** B loses 4 HP and has one burning instance

#### Scenario: Through the puddle

- **WHEN** A, with AGI 5, walks onto a puddle of Night Alley (slip check AGI against 5)
- **THEN** the slip check is met and A is wet for 3 turns

#### Scenario: Every tile is drawn

- **WHEN** the shipped maps are linted against the dark and light tilesets
- **THEN** every tile name they use exists in both
