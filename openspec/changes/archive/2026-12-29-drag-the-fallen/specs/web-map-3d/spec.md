## MODIFIED Requirements

### Requirement: The mouse in 3D

In the 3D view the client SHALL find the cell under the pointer (a card where it has ink, else a standing cell's top
or side, else the floor) and SHALL send each press, release and move as that cell, as the flat map does; a pointer over no cell SHALL send `leave`.
While the grab mode is on (map-3d-drag) it SHALL send no press and no release, and no move while a body is held.

#### Scenario: A click on a cell

- **WHEN** the window's corner is (10, 0) and the player clicks the floor of the cell (12, 2) in 3D
- **THEN** the client sends a press and a release on the cell (12, 2), and the host gives it to the presenter

#### Scenario: A click on a fighter's card

- **WHEN** a fighter's card stands in front of the floor cell north of them and the player clicks the card's ink
- **THEN** the cell sent is the fighter's

#### Scenario: A click in the grab mode

- **WHEN** the grab mode is on and the player clicks a living fighter's card, then the bare floor
- **THEN** the client sends no press and no release
