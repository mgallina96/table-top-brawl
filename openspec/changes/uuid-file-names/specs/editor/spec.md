## MODIFIED Requirements

### Requirement: New and duplicate map

With a map or the Maps group highlighted, New (button or ctrl+n) SHALL ask for a name, a width, a height and whether to
put walls around, and SHALL add a map whose file is `<maps>/<uuid4>.json`, in the top-level maps folder: walled, a `#` wall border tagged
`wall` and blocking, a `D` door tagged `exit` in the middle of the bottom row and `.` floor inside; not walled, all
floor. It SHALL refuse an empty name and a name another map has. Copy SHALL duplicate the open map as
"<name> copy" under a new `<uuid4>.json` in the top-level maps folder. The file SHALL be written on save only.

#### Scenario: New walled map

- **WHEN** "Back Alley" 12x8 with walls is created and saved
- **THEN** a `data/maps/<uuid4>.json` named "Back Alley" exists, `R.load_map()` loads it, its border is wall, 6,7 is the door and the lint has no
  errors

#### Scenario: Not saved, not written

- **WHEN** a map is created and the editor quit discarding changes
- **THEN** no file is written

#### Scenario: Duplicate

- **WHEN** the arena is open and Copy is pressed
- **THEN** a map "Arena copy" appears in the tree, marked unsaved, with the arena's rows and legend, and its file is a new `<uuid4>.json`

### Requirement: New, copy and save scenarios

New SHALL ask for a name and a map and refuse an empty or taken name; Copy SHALL make "<name> copy"
in a new `<uuid4>.json`; New SHALL also save to a new `<uuid4>.json`; ctrl+s SHALL write each changed scenario atomically (a shipped scenario saved untouched SHALL be
byte for byte what it was); the JSON tab SHALL show and replace the whole scenario as one undo step; quitting with
unsaved scenarios SHALL ask first.

#### Scenario: Round trip

- **WHEN** every shipped scenario is marked dirty and saved without changes
- **THEN** every file is byte for byte what it was

#### Scenario: A new scenario

- **WHEN** New is given "Rooftop" and the bar
- **THEN** an unsaved scenario "Rooftop" on the bar with no entries appears in the tree, and ctrl+s writes
  `data/scenarios/<uuid4>.json` named "Rooftop"

### Requirement: Create a fighter

The editor SHALL create a fighter sheet from a name, a tier and a style:
- stats at the tier's budget, and initiative, HP and stamina as the character builder computes them;
- a fresh status and no own actions.

It SHALL refuse:
- an empty name;
- a name another sheet uses, in any case.

The sheet SHALL appear in the tree, selected, at once. Its file SHALL be `<fighters>/<uuid4>.json`, written only on save.

#### Scenario: New fighter saved

- **WHEN** the user creates "Dock Worker" (tier fit, style brawler) and saves
- **THEN** a `data/fighters/<uuid4>.json` exists, `R.load()` loads it as "Dock Worker", its stats sum to 33 and `lint_sheet` reports
  no errors

#### Scenario: Not saved, not written

- **WHEN** the user creates a fighter and quits discarding changes
- **THEN** no file is written

#### Scenario: Taken name

- **WHEN** the user creates a fighter named "pete rammer"
- **THEN** the dialog refuses it and says Pete Rammer already has that name

### Requirement: Duplicate a record

Copy SHALL duplicate the open record under a free name, written on save:
- a fighter: "<name> copy" in a new `<uuid4>.json`, with the same stats and actions, and a fresh status;
- a creature: `<id>_copy` in the same file;
- an object: "<name> copy" in the same file;
- a tile: `<name>_copy` in the same tileset;
- a tileset: "<name> copy" in a new `<uuid4>.json`;
- a tournament: "<name> copy" in a new `<uuid4>.json`.

Maps and scenarios SHALL copy as their own requirements say. A taken name SHALL be numbered.

#### Scenario: Duplicate a creature

- **WHEN** the wolf is open, Copy is pressed and the editor saved
- **THEN** its file holds a template `wolf_copy` with the wolf's stats and actions

#### Scenario: Duplicate an object

- **WHEN** the brick is open and Copy is pressed
- **THEN** an unsaved object "brick copy" with the brick's tags and damage appears under Objects

#### Scenario: Duplicate a tournament

- **WHEN** the Back Alley Cup is open, Copy is pressed and the editor saved
- **THEN** a `data/tournaments/<uuid4>.json` named "Back Alley Cup copy" exists, and no `back_alley_cup_copy.json` is written

## ADDED Requirements

### Requirement: Export a record
With a fighter, map, scenario, tournament or tileset open or highlighted, Export (ctrl+e or the tree's `export` button) SHALL ask for a folder, prefilled with `data/exports/` (`paths.EXPORTS`), and SHALL write the record as it stands in the editor (unsaved edits included) to `<slug of its name>.json` in that folder, numbered `_2`, `_3`, ... when the file exists, in the item's own layout and newline, with the links inside unchanged. It SHALL create the folder when missing and SHALL name the written file in a notification. On any other record (creature, object, action, tile) it SHALL say that only files export and write nothing. Cancelling SHALL write nothing.

#### Scenario: Export a fighter
- **WHEN** Aida Grassi (file `data/fighters/<uuid4>.json`) is open and exported to the default folder
- **THEN** `data/exports/aida_grassi.json` exists and holds the same JSON as the sheet

#### Scenario: Taken export name
- **WHEN** Aida Grassi is exported twice to the same folder
- **THEN** the second file is `aida_grassi_2.json`

#### Scenario: A creature does not export
- **WHEN** the wolf is open and ctrl+e is pressed
- **THEN** a notification says only files export, and nothing is written
