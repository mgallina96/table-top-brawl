## MODIFIED Requirements

### Requirement: The ground pool

Objects on the ground SHALL be the fight state's `ground` (a tuple of entries in each state), saved as the `ground`
of the fight's `fight.state`, available to anyone, each entry lying on a cell (`at: [x, y]`). Whenever a character
loses a held object (knocked down, made prone, disarmed, knocked out, killed), it SHALL join the ground of the
resulting state on that character's cell. A broken object SHALL be destroyed instead. Entries loaded without `at`
SHALL be put on the free cells nearest the map's centre. Resetting the fight SHALL empty the ground. Objects SHALL
never block movement.

#### Scenario: Dropped on a knockdown

- **WHEN** a character at 4,4 holding a bottle goes down
- **THEN** the returned state's ground has the bottle at 4,4 and they hold nothing

#### Scenario: Each fight its own ground

- **WHEN** a bottle is dropped in a fight in `data/logs/a/` and a fight in `data/logs/b/` is opened
- **THEN** the ground of `data/logs/b/` has no bottle

### Requirement: Picking up

A pick-up action SHALL take an object: it is held by the actor (a copy), and if the command names it by its index in
the ground (not a new object, not just the same name) it SHALL be removed from the ground. A ground entry SHALL be on
the actor's cell or next to it after the turn's move, or the pick-up SHALL be refused ("bottle is out of reach"). A
new scene object SHALL leave the ground alone. Every stat in the object's `requires` SHALL be met, or the pick-up
SHALL be refused, naming the missing stats. The common `pick_up` SHALL need empty hands and no clinch.

#### Scenario: Too heavy

- **WHEN** a character with STR 3 tries to pick up a big stone requiring STR 5
- **THEN** it is refused ("can't handle big stone: needs STR 5 (has 3)")

#### Scenario: Equal objects stay separate

- **WHEN** two stones are on the ground and the one of index 1 is picked up
- **THEN** the stone of index 0 is still on the ground

#### Scenario: Walk to the bottle

- **WHEN** a bottle lies 3 cells away and the actor moves next to it and picks it up
- **THEN** they hold the bottle
