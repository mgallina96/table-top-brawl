## ADDED Requirements

### Requirement: Flanking

An opposed attack on an opponent SHALL get +1 when an ally of the attacker who can act stands on the cell opposite
the attacker around the defender, or on one of its two neighbours on the defender's ring. The bonus SHALL not stack
and SHALL be reported as `flanked_by` with the ally's name.

#### Scenario: Pincer

- **WHEN** A at 2,3 jabs D at 3,3 and A's ally F stands at 4,3
- **THEN** the attack gets +1 and the outcome reports flanked_by F

#### Scenario: Side by side doesn't flank

- **WHEN** A at 2,3 jabs D at 3,3 and A's ally F stands at 2,4
- **THEN** there is no flanking bonus

### Requirement: Dragging

An action with `drag: N` SHALL need the actor clinched with the defender and, on a hit, SHALL move the actor up to N
cells to the chosen free cell, ignoring zone of control, with the defender ending on the last cell the actor left, the
two still clinched and any pin or hold kept. On a miss nobody SHALL move. The common `drag` (clinch, STR vs STR|AGI,
cost 2, `drag: 2`) SHALL be open to humanoids and beasts.

#### Scenario: Dragged to the wall

- **WHEN** A, clinched with B, lands drag toward a cell 2 steps away next to a wall
- **THEN** A is on that cell, B is adjacent to A on A's previous path, and they are still clinched

### Requirement: Charging

An action with `charge: true` SHALL get +1 attack and +1 damage when this turn's move covered 2 or more cells in one
straight direction and ended next to the defender, reported as `charged`.

#### Scenario: Running tackle

- **WHEN** A moves 3 cells straight east to the cell next to B and tackles
- **THEN** the attack and the damage are 1 higher and the outcome reports charged

#### Scenario: No run-up

- **WHEN** A starts next to B and tackles
- **THEN** there is no charge bonus

### Requirement: Driven against a wall

A push stopped by a blocking cell tagged `wall` SHALL leave the defender `cornered` and raise `<name>:driven_back`,
reporting the feature's name as `against`.

#### Scenario: Shoved into the bar

- **WHEN** A shoves B whose cell behind is "the bar" (tags wall, bar)
- **THEN** B is cornered and the outcome reports against "the bar"

### Requirement: Throw landing

When `throw` hits, the defender SHALL land on a free cell next to the thrower: the chosen one when valid, else the
first free one clockwise starting from the cell behind the thrower; with none free they SHALL stay where they were.

#### Scenario: Thrown over the hip

- **WHEN** A at 3,3, clinched with B at 4,3, lands throw with no landing given
- **THEN** B ends prone at 2,3 when it is free
