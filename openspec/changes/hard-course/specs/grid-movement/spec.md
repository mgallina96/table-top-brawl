## ADDED Requirements

### Requirement: Traps that push

A cell effect SHALL accept `push`: `{"cells": N, "dir": D}`, with N at least 1 and D one of `n`, `ne`, `e`, `se`,
`s`, `sw`, `w`, `nw` (north is up the map, y decreasing). An effect SHALL be valid with `push` alone, and `push` SHALL
be refused on a `shoved` effect. When an effect with `push` applies (no check, or its check failed), its conditions
and damage SHALL apply first. Then the fighter SHALL be pushed up to N cells in direction D, as a shove pushes:
stopping before a blocking cell, another fighter or a diagonal corner, and ending on the first open-air cell, where
they fall. The cells pushed onto SHALL apply their `shoved` effects at the end of the turn. The outcome's `terrain`
record SHALL carry the push (cells covered and cells not covered).

A push from an `enter` effect SHALL end the fighter's movement as an incapacitating effect does ("A fall on the way
ends the turn"): the rest of that move is lost; on the move before the action, or a closing action's step-in, the
action is not taken (`result` "interrupted"); on a dash, a disengage, a slip-away or a drag the rest of the movement
is lost; on the move after the action, the rest of that move is lost. Either way, `interrupted` records the trap. A
push from a `stay` effect SHALL apply at the end of the turn, and in `upkeep()`.

#### Scenario: The spring plate

- **WHEN** A walks from 3,4 over 4,4 (a plate: enter, AGI against 7, push 2 south) towards 6,4, and the check die
  leaves A under 7
- **THEN** A ends on 4,6, does not reach 6,4, and `interrupted.during` is "move"

#### Scenario: Off the walkway

- **WHEN** on level 1, A fails a plate's check (push 2 south) on 10,5, and 10,6 is open air
- **THEN** A is pushed onto 10,6 and falls to level 0 below it, taking the fall's 1d6 and its prone check

#### Scenario: Against the wall

- **WHEN** a plate pushes A 2 east and 5,4, the cell east of the plate, is a wall
- **THEN** A stays on the plate, and the record says 2 cells were not covered

#### Scenario: Kept their feet

- **WHEN** A's check on the plate is met
- **THEN** A is not pushed, walks on, and the action is taken

#### Scenario: Push only

- **WHEN** a legend entry's effect is `{"when": "enter", "push": {"cells": 1, "dir": "w"}}`
- **THEN** the map loads

#### Scenario: No chained pushes

- **WHEN** an effect is `{"when": "shoved", "push": {"cells": 1, "dir": "w"}}`
- **THEN** the map is refused with the schema's message

#### Scenario: Spikes below

- **WHEN** a plate pushes A into open air above a ground cell with a `shoved` effect of 1d6 piercing
- **THEN** A falls onto that cell and takes the fall's damage and the spikes' 1d6
