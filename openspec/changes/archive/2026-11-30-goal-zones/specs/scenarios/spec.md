## ADDED Requirements

### Requirement: Goals of presets and wave fighters

A scenario preset and a wave fighter SHALL accept an optional `goal`: a zone written like `zone` (`[x1, y1, x2, y2]`,
an optional fifth number for the level). Scenario setup SHALL put each fighter's goal (its entry's, else its side's
first `reach` objective's zone) in the fight's goal overrides by fighter id; a wave fighter's SHALL be added when it
arrives. The scenario lint SHALL report as an error a goal off the map, of the wrong shape, or with no cell a
fighter can stand on.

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

### Requirement: Goals survive a resume

`fight.settings` SHALL keep the fight's goal overrides as `goal` ({fighter id: zone}); `--resume` SHALL restore them
without reading the scenario file. A `fight.settings` without `goal` SHALL have none.

#### Scenario: Resuming the crossing

- **WHEN** a Battlefield fight is saved in round 3 and resumed
- **THEN** every west fighter has the same goal as before

#### Scenario: An old fight

- **WHEN** a fight folder whose `fight.settings` has no `goal` is resumed
- **THEN** it opens with no goals
