## ADDED Requirements

### Requirement: Maps in the tree

The editor SHALL load every `.json` file under the maps folder (`--maps DIR`, default `maps/`), subfolders included,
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

### Requirement: Painting the grid

The map form SHALL draw the map being edited with the fight screen's map drawing (2 characters per cell, floor `· `,
other glyphs doubled) through a window that scrolls on maps larger than the pane, with a cursor that moves one cell at
a time over every cell. Space, Enter or a click SHALL paint the selected glyph on the cell; `r` and `o` SHALL fill and
outline the rectangle between an anchor (first press) and the cursor (second press), `-` SHALL draw a straight line
between them, Esc SHALL drop the anchor, and `e` SHALL select the glyph under the cursor. Each stroke SHALL change only
the cells it covers, keep every row the same length and mark the file unsaved; ctrl+z and ctrl+y SHALL undo and redo
strokes, resizes and legend changes.

#### Scenario: One cell

- **WHEN** `#` is selected on the arena and the cell 4,4 is painted
- **THEN** row 4 reads `#...#....#` and only that row changes in the saved file

#### Scenario: Rectangle outline

- **WHEN** `C` is selected, `o` is pressed at 2,2, the cursor moved to 4,4 and `o` pressed again
- **THEN** the cells on the border of 2,2-4,4 are `C` and 3,3 is unchanged

#### Scenario: Scrolling a big map

- **WHEN** the cursor on the 50x50 warehouse moves past the window's right edge
- **THEN** the window scrolls so the cursor stays visible

#### Scenario: Undo

- **WHEN** a rectangle fill is applied and ctrl+z is pressed
- **THEN** the rows are what they were before the fill

### Requirement: Glyph palette and legend editing

The map form SHALL list the floor `.` and every legend glyph with its name as a palette to pick the painting glyph
from, and SHALL edit each legend entry's glyph, name, tags and blocks, add entries and remove them. A glyph SHALL be one
printable non-space character no other entry uses. Changing an entry's glyph SHALL rewrite its cells; removing an
entry whose glyph appears in the rows SHALL ask first and turn those cells into `.`. Untouched legend fields SHALL be
written back as they were loaded; unchecking blocks SHALL remove the key.

#### Scenario: Renaming a glyph

- **WHEN** the arena's door glyph `D` is changed to `E`
- **THEN** the cell 4,9 reads `E` and the legend has `E` with the name "the door" and no `D`

#### Scenario: Taken glyph refused

- **WHEN** a new legend entry is given the glyph `#` on the arena
- **THEN** the form refuses it and says `#` is already "the wall"

#### Scenario: Removing a used entry

- **WHEN** the warehouse's `C` entry is removed and the confirmation accepted
- **THEN** every former `C` cell is `.` and the legend has no `C`

### Requirement: Map name, scene tags and size

The map form SHALL edit the map's `name`, its scene `tags` (comma separated; empty removes the key) and its width and
height (1 to 120). Growing SHALL add floor cells on the right and rows of floor at the bottom; shrinking SHALL crop the
right columns and bottom rows, after a confirmation when a cropped cell isn't floor.

#### Scenario: Growing

- **WHEN** the arena's width is set to 12
- **THEN** every row has 12 cells and the two new columns are `.`

#### Scenario: Cropping walls asks

- **WHEN** the arena's height is set to 8
- **THEN** a confirmation says non-floor cells will be lost, and declining keeps 10 rows

### Requirement: New and duplicate map

With a map or the Maps group highlighted, New (button or ctrl+n) SHALL ask for a name, a width, a height and whether to
put walls around, and SHALL add a map whose file is `<maps>/<slug of the name>.json`, in the top-level maps folder: walled, a `#` wall border tagged
`wall` and blocking, a `D` door tagged `exit` in the middle of the bottom row and `.` floor inside; not walled, all
floor. It SHALL refuse an empty name, a name another map has and a file that exists. Copy SHALL duplicate the open map as
"<name> copy" under a free file name in the top-level maps folder. The file SHALL be written on save only.

#### Scenario: New walled map

- **WHEN** "Back Alley" 12x8 with walls is created and saved
- **THEN** `maps/back_alley.json` exists, `R.load_map()` loads it, its border is wall, 6,7 is the door and the lint has no
  errors

#### Scenario: Not saved, not written

- **WHEN** a map is created and the editor quit discarding changes
- **THEN** no file is written

#### Scenario: Duplicate

- **WHEN** the arena is open and Copy is pressed
- **THEN** a map "Arena copy" appears in the tree, marked unsaved, with the arena's rows and legend

### Requirement: Map lint in the editor

The editor SHALL show the open map's lint (`balance.lint_map()`) and a summary (size, standable and blocking cells,
exits, connected regions) in the right panel, using the tags the editor's in-memory actions ask for and the other
loaded maps' names. ctrl+s SHALL refuse to save while a changed map has errors, listing the first ones.

#### Scenario: Map with no floor refused

- **WHEN** every cell of a new map is painted `#` and ctrl+s is pressed
- **THEN** the error "the map has no cell to stand on" is shown and the file is not written

#### Scenario: Warnings don't block

- **WHEN** the arena's door is painted `#` and ctrl+s is pressed
- **THEN** the warning about no exit is shown (not an error) and the file is saved

### Requirement: Map files are saved in their own layout

The editor SHALL save a map atomically with its own indent, newline style and final newline, and in its own layout:
rows one per line and each legend entry on one line when the file was written that way (`arena.json`), else as
indented JSON (`warehouse.json`); new maps SHALL use the one-line-entry layout. After a save the engine SHALL load the
new file: the editor SHALL drop the map from the engine's map cache, from the map pane's layout cache and reset the
shipped feature tags. The editor SHALL NOT change fighter sheets' positions, `objects.json` or any `fight.settings`
because a map changed.

#### Scenario: Round trip

- **WHEN** `arena.json` and `warehouse.json` are opened and saved without changes
- **THEN** both files are byte-for-byte what they were

#### Scenario: The engine sees the save

- **WHEN** `R.load_map()` has loaded a map, a cell of it is painted `#` in the editor and saved
- **THEN** the next `R.load_map()` of that path reports the cell as blocking

## MODIFIED Requirements

### Requirement: Lint blocks saving

The system SHALL show errors and warnings for the open action, character or map, and ctrl+s SHALL refuse to save while
any changed file has an action, character or map with errors, listing the first ones.

#### Scenario: Duplicate id refused

- **WHEN** an action's id is changed to an id that already exists in the pool and ctrl+s is pressed
- **THEN** the error "duplicate id" is shown and the file is not written

#### Scenario: Ragged map refused

- **WHEN** a map's JSON is applied with rows of length 10 and 9 and ctrl+s is pressed
- **THEN** the error "rows must all have the same length" is shown and the file is not written

### Requirement: Positional fields in the action form

The action form SHALL have `requires.self_near` and `requires.target_near` (csv of tags, warned when no map the editor
holds, saved or not, has a feature with the tag), `drag` (int) and `charge` (bool). Clearing them SHALL remove the key.

#### Scenario: Typo in a feature tag

- **WHEN** `target_near` is set to "wal"
- **THEN** lint warns that no map has a feature tagged wal

#### Scenario: A tag from an unsaved map

- **WHEN** a legend entry tagged `tree` is added to a map and not saved, and an action's `self_near` is set to "tree"
- **THEN** the action lint has no warning about the tag
