## MODIFIED Requirements

### Requirement: Maps in the tree

The editor SHALL load every `.json` file under the maps folder (`--maps DIR`, default `data/maps/`), subfolders included,
in the order and with the skipping of hidden files and folders of `R.map_catalog()`, as raw JSON, and SHALL show them
under a "Maps" group in the tree, one node per file labelled with the map's `name` (plus its relative path when it is
in a subfolder). A map SHALL be identified by its path. Highlighting a map node SHALL switch the middle panel to the
map form (`#form-map`) and hide the attacker / defender selectors. A file the engine rejects SHALL still be opened when
it is a JSON object, with its errors in the lint; a file that is not a JSON object SHALL be skipped with a notification
naming it.

#### Scenario: Shipped maps listed

- **WHEN** the editor starts with a maps folder holding `arena.json` and `warehouse.json`
- **THEN** the Maps group has the nodes "Arena" and "Warehouse"

#### Scenario: A map in a subfolder

- **WHEN** the maps folder holds `bars/dive.json` and `.drafts/old.json`
- **THEN** the Maps group shows the dive bar's node with `bars/dive.json` and nothing for the hidden folder

#### Scenario: Opening a map

- **WHEN** the "Arena" node is highlighted
- **THEN** the map form shows its 10x10 grid, its name and its legend, and the matchup selectors are hidden

### Requirement: New and duplicate map

With a map or the Maps group highlighted, New (button or ctrl+n) SHALL ask for a name, a width, a height and whether to
put walls around, and SHALL add a map whose file is `<maps>/<slug of the name>.json`, in the top-level maps folder: walled, a `#` wall border tagged
`wall` and blocking, a `D` door tagged `exit` in the middle of the bottom row and `.` floor inside; not walled, all
floor. It SHALL refuse an empty name, a name another map has and a file that exists. Copy SHALL duplicate the open map as
"<name> copy" under a free file name in the top-level maps folder. The file SHALL be written on save only.

#### Scenario: New walled map

- **WHEN** "Back Alley" 12x8 with walls is created and saved
- **THEN** `data/maps/back_alley.json` exists, `R.load_map()` loads it, its border is wall, 6,7 is the door and the lint has no
  errors

#### Scenario: Not saved, not written

- **WHEN** a map is created and the editor quit discarding changes
- **THEN** no file is written

#### Scenario: Duplicate

- **WHEN** the arena is open and Copy is pressed
- **THEN** a map "Arena copy" appears in the tree, marked unsaved, with the arena's rows and legend

### Requirement: Scenarios in the editor

The editor SHALL list every scenario file of `--scenarios DIR` (default `data/scenarios/`) in a "Scenarios" group after
Maps, open a file the schema rejects when it is a JSON object (its lint says why), skip anything else with a
notification, and show a scenario form when a scenario is highlighted.

#### Scenario: The shipped scenarios

- **WHEN** the editor starts on the project's folders
- **THEN** the Scenarios group lists "Death Match", "Dogs in the Alley" and "Wolves in the Park"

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
  `data/scenarios/rooftop.json`
