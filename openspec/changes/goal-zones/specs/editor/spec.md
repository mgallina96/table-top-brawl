## ADDED Requirements

### Requirement: A goal in the scenario form

The scenario form SHALL show a selected preset's or wave fighter's `goal` and set it in the placer like a zone: `g`
marks it (anchor, then the opposite corner) for the selected preset or wave fighter, and `G` clears it, removing the
key. The placer SHALL draw the selected entry's goal with its own mark, apart from its zone. Each edit SHALL be one
undo step. (`g` and `G` are the intended keys; if either is already bound in the placer, the implementer picks free
ones and the manual's key reference says which.)

#### Scenario: Sending the platoon east

- **WHEN** a rifleman preset is selected and `g` marks 43,2 and 47,21 and the scenario is saved
- **THEN** the file's preset has `"goal": [43, 2, 47, 21]` and its `zone` is unchanged

#### Scenario: Clearing a goal

- **WHEN** a preset with a goal is selected and `G` is pressed
- **THEN** the preset has no `goal` key
