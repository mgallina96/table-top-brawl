## MODIFIED Requirements

### Requirement: Weight and capacity

An object's weight SHALL be its `weight` when set, else 1 when tagged `light`, 8 when tagged `heavy`, else 1 + its
STR requirement and at least 2. A fighter's capacity SHALL be 2 × STR + 2 (the STR with the worn gear's bonuses), and
the pack's load the sum of the weights of its items and of the equipment the fighter wears (equipment, Worn gear);
the held object SHALL not count. An object tagged `bulky` SHALL never go into a pack. Putting an object in
the pack SHALL be refused when it is bulky ("chair is too bulky to stow") or when it would take the load past the
capacity ("no room for baseball bat (5): pack 7/10"). A sheet whose starting pack and worn gear together are over
capacity or whose pack holds a bulky object SHALL be a lint error.

#### Scenario: Derived weights

- **WHEN** the weights of a pocket knife (light), a dumbbell (heavy), a baseball bat (STR 4), a katana (TEC 6 only)
  and an object with `"weight": 3` are asked
- **THEN** they are 1, 8, 5, 2 and 3

#### Scenario: Room for one more

- **WHEN** a fighter with STR 4 (capacity 10) has a pack of weight 7 and stows a kitchen knife (2), then tries to stow
  a pocket knife (1) and a baseball bat (5)
- **THEN** the kitchen knife and the pocket knife go in (10/10) and the bat is refused ("no room for baseball bat
  (5): pack 10/10")

#### Scenario: Too bulky

- **WHEN** a fighter with STR 9 holding a chair stows it
- **THEN** it is refused ("chair is too bulky to stow")

#### Scenario: An overloaded sheet

- **WHEN** a sheet with STR 2 (capacity 6) starts with a dumbbell in its pack
- **THEN** the sheet lint has an error naming the pack's load 8 of 6

#### Scenario: The jacket weighs too

- **WHEN** a fighter with STR 4 (capacity 10) wears a leather jacket (3), has a pack of weight 6 and stows a kitchen
  knife (2)
- **THEN** it is refused ("no room for kitchen knife (2): pack 9/10")
