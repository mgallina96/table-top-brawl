## MODIFIED Requirements

### Requirement: The ground pool

Objects on the ground SHALL be a shared list (`POOL`), saved in `objects.json` (path overridable), available to anyone,
each entry lying on a cell (`at: [x, y]`). Whenever a character loses a held object (knocked down, made prone,
disarmed, knocked out, killed), it SHALL join the pool on that character's cell. A broken object SHALL be destroyed
instead. Entries loaded without `at` SHALL be put on the free cells nearest the map's centre. Resetting the sheets
SHALL empty the pool. Objects SHALL never block movement.

#### Scenario: Dropped on a knockdown

- **WHEN** a character at 4,4 holding a bottle goes down
- **THEN** the bottle is in the pool at 4,4 and they hold nothing

### Requirement: Picking up

A pick-up action SHALL take an object: it is held by the actor (a copy), and if the object is a pool entry (the same
entry, not just the same name) it SHALL be removed from the pool. A pool entry SHALL be on the actor's cell or next to
it after the turn's move, or the pick-up SHALL be refused ("bottle is out of reach"). A new scene object SHALL leave
the pool alone. Every stat in the object's `requires` SHALL be met, or the pick-up SHALL be refused, naming the
missing stats. The common `pick_up` SHALL need empty hands and no clinch.

#### Scenario: Too heavy

- **WHEN** a character with STR 3 tries to pick up a big stone requiring STR 5
- **THEN** it is refused ("can't handle big stone: needs STR 5 (has 3)")

#### Scenario: Equal objects stay separate

- **WHEN** two stones are on the ground and one is picked up
- **THEN** one stone is still on the ground

#### Scenario: Walk to the bottle

- **WHEN** a bottle lies 3 cells away and the actor moves next to it and picks it up
- **THEN** they hold the bottle

### Requirement: Thrown objects

An action with `held_after: "drop"` SHALL throw the object: it leaves the hand whether the throw hits or misses, and
joins the pool on the target's cell. A throw SHALL reach at most 6 cells. A thrown object SHALL do one die step less
on the ladder d4, d6, d8, d10, d12 when it has its own damage. Without its own damage it SHALL do 1d4 / 1d6 / 1d8 by
requirement (≤1 / ≤5 / more), or 1d8 heavy / 1d6 otherwise.

#### Scenario: Thrown knife

- **WHEN** an object with damage 1d8 is thrown
- **THEN** it does 1d6

#### Scenario: Too far to throw

- **WHEN** a bottle is thrown at a target 7 cells away
- **THEN** it is refused ("too far to throw")

### Requirement: Ranged objects

An object tagged `ranged` SHALL be fired with the common `shoot` action (TEC vs AGI, cost 1, from any distance,
unlimited ammunition). Its `range_mod` for the current distance SHALL be added to the attack and reported in the
outcome, the key `far` applying from 6 cells and taking precedence over `apart`. Ranged objects SHALL never daze.

#### Scenario: Bow in a clinch

- **WHEN** a bow with `range_mod: {"clinch": -5}` is shot in a clinch
- **THEN** the attack is 5 lower

#### Scenario: Far shot

- **WHEN** a sling with `range_mod: {"far": -2}` is shot at a target 7 cells away
- **THEN** the attack is 2 lower
