## ADDED Requirements

### Requirement: Scenarios in the editor

The editor SHALL list every scenario file of `--scenarios DIR` (default `scenarios/`) in a "Scenarios" group after
Maps, open a file the schema rejects when it is a JSON object (its lint says why), skip anything else with a
notification, and show a scenario form when a scenario is highlighted.

#### Scenario: The shipped scenarios

- **WHEN** the editor starts on the project's folders
- **THEN** the Scenarios group lists "Death Match", "Dogs in the Alley" and "Wolves in the Park"

### Requirement: Placing a scenario's entries on its map

The scenario form SHALL draw the scenario's map with the editor's tileset, with presets as fighter labels, slots as
`S1`, `S2`…, objects by the tileset's object rules and slot zones shaded; `f`, `s` and `o` SHALL add a preset, a slot
or an object on the cursor cell, Enter or a click SHALL move the selected entry there, `z` SHALL mark the selected
slot's zone for every slot of its side, `c` SHALL clear a slot's cell and zone, Delete SHALL remove the selected entry,
and a blocking or taken cell SHALL be refused. Each edit SHALL be one undo step.

#### Scenario: Adding a guard dog

- **WHEN** the cursor is on 22,4 of the alley and `f` picks the creature `guard_dog`
- **THEN** the scenario gains `{"creature": "guard_dog", "at": [22, 4]}` and the placer draws it there

#### Scenario: A zone for the players

- **WHEN** slot S1 (side `players`) is selected and `z` marks 1,3 and 4,6
- **THEN** S1 and every other `players` slot get `"zone": [1, 3, 4, 6]` and no `at`

#### Scenario: A wall cell

- **WHEN** Enter is pressed with a preset selected and the cursor on the alley's wall at 0,0
- **THEN** nothing moves and the reason is shown

#### Scenario: Undo

- **WHEN** an object is added and ctrl+z is pressed
- **THEN** the scenario is as it was and the file isn't dirty

### Requirement: Scenario lint in the editor

The editor SHALL lint the scenario being edited with `balance.lint_scenario()` using its in-memory maps, sheets,
creatures and common objects, debounced 0.2 s, show errors and warnings in the right panel with a summary (who is in it
by side, each zone's free cells against its slots, the objects), and refuse ctrl+s while any changed scenario has lint
errors.

#### Scenario: An unsaved map edit counts

- **WHEN** the alley's cell 22,4 is painted as a wall in the map form, unsaved, and a preset stands there
- **THEN** the scenario's lint shows the error for that cell

#### Scenario: Saving with an error

- **WHEN** ctrl+s is pressed while a scenario has a preset on a wall
- **THEN** nothing is written and the error is named

### Requirement: New, copy and save scenarios

New SHALL ask for a name and a map and refuse an empty or taken name or an existing file; Copy SHALL make "<name> copy"
in `<slug>_copy.json`; ctrl+s SHALL write each changed scenario atomically (a shipped scenario saved untouched SHALL be
byte for byte what it was); the JSON tab SHALL show and replace the whole scenario as one undo step; quitting with
unsaved scenarios SHALL ask first.

#### Scenario: Round trip

- **WHEN** every shipped scenario is marked dirty and saved without changes
- **THEN** every file is byte for byte what it was

#### Scenario: A new scenario

- **WHEN** New is given "Rooftop" and the bar
- **THEN** an unsaved scenario "Rooftop" on the bar with no entries appears in the tree, and ctrl+s writes
  `scenarios/rooftop.json`
