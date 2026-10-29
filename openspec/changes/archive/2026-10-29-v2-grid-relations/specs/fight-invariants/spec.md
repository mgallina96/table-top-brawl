## MODIFIED Requirements

### Requirement: Positions are the truth

The engine SHALL keep, after every resolved action or skipped turn: every living fighter on a distinct, non-blocking
cell; no stored range anywhere (no status carries `range`); every clinch relation joining two living fighters on
cells at reach distance 1, at most one per pair; a dead fighter off the map with `died_at` on a non-blocking cell, and
a living one without `died_at`; every object on the ground on a non-blocking cell.

#### Scenario: A clinch from one relation

- **WHEN** an action sets the range between A and B to clinch
- **THEN** one clinch relation joins A and B, both read clinch to the other, and A and B stand on adjacent cells

#### Scenario: Killed

- **WHEN** a fighter dies
- **THEN** they have no cell and their `died_at` is the floor cell where they fell

### Requirement: Pins and holds live inside a clinch

The engine SHALL keep pins and holds inside a clinch: every pin and hold relation has a clinch relation between its
holder and held, a pinned character's pin holder can act after cleanup, at most one pin and one hold exist per held
character, a hold's `progress` is at least 1 and its `lock` is set only once `progress` has reached the action's
`lock_at` (and then its holder can act after cleanup, and its victim too unless the pair's clinch has them in
`while_out`), and no status stores `pinned` in `conditions` or any of `pinned_by`, `submission_by`, `submission_progress`,
`submission_hold`, `let_go`.

#### Scenario: The holder goes down

- **WHEN** a character holding someone down goes down or is knocked out
- **THEN** after cleanup the held character is no longer pinned by them and has no hold from them

#### Scenario: A bear hug on someone already down

- **WHEN** A bear-hugs B, who is down and already let go, and A can act
- **THEN** after cleanup the hold is locked, B is in the clinch's `while_out`, and when A goes down the next cleanup ends the pin, the hold and the clinch
