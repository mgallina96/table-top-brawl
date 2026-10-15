## MODIFIED Requirements

### Requirement: Clinch

Two characters at `clinch` distance SHALL be clinched with each other, and SHALL stand on adjacent cells. A
character SHALL count as clinched when they are at clinch distance with anyone, and a clinched character SHALL not
move (no free move, dash or disengage) until the clinch ends. Leaving the clinch with someone (any change from clinch
to another distance, including being pushed apart) SHALL release a pin or end a submission between the two.

#### Scenario: Backing out of a clinch releases the pin

- **WHEN** B is pinned by A and their distance is set to striking
- **THEN** B is no longer pinned and has no submission progress from A

#### Scenario: Clinched fighters stay put

- **WHEN** A, clinched with B, asks to move one cell
- **THEN** it is refused ("can't move: clinched with Dario")

#### Scenario: Pushed out of the clinch

- **WHEN** A, clinched with B and pinning them, is shoved one cell away by C
- **THEN** A and B are apart and B is no longer pinned
