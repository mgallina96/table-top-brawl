## MODIFIED Requirements

### Requirement: Positions

Each fighter in a scene SHALL have `current_status.position` `[x, y]`, a cell that doesn't block. Two living fighters
SHALL never share a cell. Dead and fled fighters SHALL have no position and occupy no cell. A fighter who dies while
on a cell SHALL keep that cell as `current_status.died_at` `[x, y]`, recorded once when they are buried and never
read by the rules: it blocks nobody, isn't occupied, and counts for no distance, zone of control, flanking or AI
choice. Fled fighters SHALL record no `died_at`. Resetting a sheet SHALL clear its position and its `died_at`.

#### Scenario: Occupied

- **WHEN** a fighter is placed on the cell another living fighter stands on
- **THEN** it is refused ("cell 3,4 is taken by Dario")

#### Scenario: Where they fell

- **WHEN** B, standing at 4,4, falls below −(max HP / 2) and `cleanup()` runs
- **THEN** B has no `position` and `died_at` is `[4, 4]`

#### Scenario: Buried twice

- **WHEN** `cleanup()` runs again on the same scene
- **THEN** B's `died_at` is still `[4, 4]`

#### Scenario: A body is no obstacle

- **WHEN** B died at 4,4 and A, at 3,4, moves to 4,4
- **THEN** the move is legal and A stands on 4,4

#### Scenario: Fled leave no mark

- **WHEN** a fighter flees
- **THEN** they have no `position` and no `died_at`
