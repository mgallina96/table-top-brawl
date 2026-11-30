## MODIFIED Requirements

### Requirement: Scenario checks

`balance.lint_scenario()` SHALL return `(errors, warnings)`: errors for every schema message, a map that doesn't load
or has lint errors, a sheet that doesn't load, an unknown creature id or object name, a cell off the map or on a
blocking cell, two fighters or slots on one cell, a zone off the map or with fewer free standable cells than its slots,
slots of one side with two zones, a zone on a slot with no side, two presets with one name, a `finish` objective
without a zone or whose zone has no standable cell, and fewer than two fighters who aren't fixed unless the scenario
has a `finish` objective (then one is enough); warnings for no slots and the map's own warnings. It SHALL take hooks
for maps, sheets, creatures and objects so a caller can lint records held in memory.

#### Scenario: A preset on the wall

- **WHEN** a guard dog's `at` is `[0, 0]` on the alley, a wall cell
- **THEN** the lint has an error naming the cell and the wall

#### Scenario: Two zones for one side

- **WHEN** two `players` slots use `[1, 3, 4, 6]` and `[27, 3, 30, 6]`
- **THEN** the lint has the error "slots of players use two zones"

#### Scenario: Only traps and one slot

- **WHEN** a scenario has two blade traps and one slot, and no `finish` objective
- **THEN** the lint has the error "a scenario needs at least two fighters who aren't fixed"

#### Scenario: Traps, one slot and a finish line

- **WHEN** a scenario has two blade traps, one `players` slot and a `finish` objective for `players`
- **THEN** the lint has no error about the number of fighters

#### Scenario: Shipped scenarios are clean

- **WHEN** the lint runs on every file in `data/scenarios/`
- **THEN** it reports no errors and no warnings

### Requirement: Objectives

A scenario SHALL accept `objectives`, each with a `type` (`last_side`, `defeat`, `survive`, `escape`, `reach`, `take`,
`protect`, `finish`), a `side` (optional for `finish` only), an optional `text` and the fields its type needs (`who`,
`rounds`, `count`, `zone`, `object`); without objectives a scenario SHALL behave as `last_side` for every side of its
presets and slots. The fight screen SHALL check the objectives after every played or skipped turn (after finishing
the runner whose turn it was, obstacle-courses) and at the start of every round, and the first met, in list order,
SHALL end the fight with its outcome: logged, notified, saved, Act and Dry run disabled. `protect` SHALL be a loss for
its side; `finish` a win or a loss as obstacle-courses says; every other type a win.

#### Scenario: The team wins

- **WHEN** in Dogs in the Alley the last guard dog able to act goes down and both players can still act
- **THEN** the fight stops with "Players win" and the outcome is saved in `fight.settings`

#### Scenario: Escape

- **WHEN** one player flees by the avenue in Dogs in the Alley (`escape`, `count` 1)
- **THEN** the fight stops with the players' win, even with the dogs still standing

#### Scenario: Survive

- **WHEN** round 9 begins in Wolves in the Park with one player able to act (`survive`, `rounds` 8)
- **THEN** the fight stops with the players' win

#### Scenario: Protect

- **WHEN** the preset with id `witness` goes down and an objective `protect` for `players` names it
- **THEN** the fight stops with "Players lose: <name> is down"

#### Scenario: Finish

- **WHEN** in Rooftop Run the only runner ends a turn in the finish zone in round 7
- **THEN** the fight stops with the players' win, its text listing the runner in round 7

#### Scenario: Keep going

- **WHEN** `K` is pressed after an outcome
- **THEN** the fight goes on and no objective is checked again

### Requirement: Rounds

The fight screen SHALL count rounds in a scenario fight, starting at 1 and adding one each time the turn order wraps,
show the round and the first objective with a count or a round in the sub-title (for a `finish`, the runners finished
out of all runners: "Finished 1/3"), and keep the round in the fight state's `scenario` (fight-state), so that taking a
turn back restores the round it was played in.

#### Scenario: The second round

- **WHEN** the last fighter in the order ends their turn
- **THEN** the sub-title says "Round 2"

#### Scenario: Back into the previous round

- **WHEN** round 2 has just begun with Zoya Mitchell up and the turn before it, Aida Grassi's last turn of round 1, is
  taken back
- **THEN** the sub-title says "Round 1" and Aida Grassi is up

#### Scenario: Runners home

- **WHEN** in a course with three runners the first has finished
- **THEN** the sub-title says "Finished 1/3"

### Requirement: Goals of presets and wave fighters

A scenario preset and a wave fighter SHALL accept an optional `goal`: a zone written like `zone` (`[x1, y1, x2, y2]`,
an optional fifth number for the level). Scenario setup SHALL put each fighter's goal (its entry's, else the zone of
its side's first `reach` or `finish` objective, else for a fighter who isn't fixed the zone of the first `finish`
objective with no side) in the fight's goal overrides by fighter id; a wave fighter's SHALL be added when it arrives.
The scenario lint SHALL report as an error a goal off the map, of the wrong shape, or with no cell a fighter can stand
on.

#### Scenario: A platoon sent across

- **WHEN** a scenario's preset rifleman with `"count": 8` has `"goal": [43, 2, 47, 21]`
- **THEN** once the fight starts each of the eight riflemen has that goal

#### Scenario: Reinforcements keep the goal

- **WHEN** a wave fighter with `"goal": [43, 2, 47, 21]` arrives
- **THEN** from its arrival its goal is that zone

#### Scenario: A goal in the river

- **WHEN** a preset's `goal` covers only blocking cells
- **THEN** the scenario lint reports an error for it

#### Scenario: A goal off the map

- **WHEN** a preset's `goal` is `[60, 0, 62, 2]` on a 48-cell-wide map
- **THEN** the scenario lint reports an error for it

#### Scenario: Runners head for the finish

- **WHEN** a `players` slot has no `goal` and the scenario's only objective is `finish` for `players` with zone
  `[30, 2, 31, 4, 1]`
- **THEN** the slot's fighter has that goal
