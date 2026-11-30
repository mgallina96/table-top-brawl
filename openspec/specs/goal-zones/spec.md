# goal-zones Specification

## Purpose
TBD - created by archiving change goal-zones. Update Purpose after archive.
## Requirements
### Requirement: A fighter's goal zone

The system SHALL give a fighter in a scenario fight an optional goal: a zone (a rectangle of cells, on one level).
Scenario setup SHALL take it from the fighter's preset or wave entry (`goal`), else from the first `reach` or `finish`
objective of the fighter's side (its `zone`), else, for a fighter who isn't fixed, from the first `finish` objective
with no side, else the fighter SHALL have none. The fight SHALL keep the goals by fighter id (the goal overrides), and
the AI SHALL read a fighter's goal only from them. A fighter outside a scenario (a duel, a rating, the balance tools)
SHALL have no goal. A goal SHALL only shape the AI's picks, never which moves the rules allow.

#### Scenario: The entry's own goal

- **WHEN** a scenario preset rifleman of side `west` has `"goal": [43, 2, 47, 21]` and the fight starts
- **THEN** the rifleman's goal is the zone 43,2 to 47,21

#### Scenario: The side's reach objective

- **WHEN** a preset of side `players` has no `goal` and the scenario has a `reach` objective for `players` with
  `"zone": [10, 0, 12, 2]`
- **THEN** the preset's goal is the zone 10,0 to 12,2

#### Scenario: The side's finish line

- **WHEN** a preset of side `players` has no `goal` and the scenario's first objective for `players` is a `finish`
  with `"zone": [30, 2, 31, 4, 1]`
- **THEN** the preset's goal is the zone 30,2 to 31,4 on level 1

#### Scenario: Everyone races

- **WHEN** a `finish` objective has no side and a slot fighter of side `red` has no `goal` and no objective of its own
- **THEN** the fighter's goal is that objective's zone, and a blade trap in the scenario has none

#### Scenario: No goal

- **WHEN** a preset has no `goal`, its side has no `reach` or `finish` objective, and there is no sideless `finish`
- **THEN** the fighter has no goal and the AI's ranked moves for it are the same as before this change

### Requirement: Progress towards the goal is worth a steady amount

The AI SHALL add to every move of a fighter with a goal it is not in a part "advancing on the goal": a steady worth
per path step the move's end cell gains towards the zone's nearest cell (path steps on the map, the fighter's
footprint for a big one), negative for steps lost. A move that ends in the zone SHALL get an arrival worth on top.
The part SHALL apply to a pure move and to a move followed by an action alike, so a fighter can advance and attack
in the same turn; like the march's advancing part, it SHALL not be scaled by the fighting style. A clearly better blow
(one worth more than a move's progress) SHALL still win.

#### Scenario: A step and a shot

- **WHEN** a rifleman with a goal 30 cells east can shoot an enemy both from where he stands and after a move east
- **THEN** the AI's pick is the move east then the shot

#### Scenario: A better blow wins

- **WHEN** a fighter with a far goal stands next to an enemy at 1 HP and can either finish him or step towards the
  goal
- **THEN** the AI finishes the enemy

### Requirement: A reached goal is held

A fighter in its goal zone SHALL hold it: a move that ends outside the zone SHALL cost a part "leaves the goal",
larger than any progress worth, so the AI keeps the fighter in the zone and fights from there unless a far better
move takes it out.

#### Scenario: Holding the trench

- **WHEN** a fighter stands in its goal zone and an enemy stands 3 cells outside it, beyond a blow's reach
- **THEN** the AI's pick keeps the fighter in the zone

### Requirement: Attitudes over goals

A goal SHALL steer only an `aggressive` or a `defensive` fighter. A `passive`, `avoiding` or `follow` fighter SHALL
play as their attitude says, their goal read as none. A `defensive` fighter with a goal SHALL march on the goal like
an aggressive one, instead of walking only towards whoever attacked them.

#### Scenario: A hostage ignores the goal

- **WHEN** a `follow` fighter has a goal and a leader to follow
- **THEN** the AI's moves for them are those of a follower with no goal

#### Scenario: A defensive squad still advances

- **WHEN** a `defensive` fighter nobody has attacked has a goal 20 cells away and no enemy near
- **THEN** the AI's pick moves them towards the goal

### Requirement: Playouts keep everyone's goal

The AI's playouts SHALL play every fighter with their own goal, read from the same goal overrides as the actor's.

#### Scenario: The squad in the rollout

- **WHEN** the AI plays out a move of a fighter whose ally has a goal
- **THEN** in the rollouts the ally's moves are scored with the ally's goal

