## MODIFIED Requirements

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
