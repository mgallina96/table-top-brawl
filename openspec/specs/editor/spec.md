# editor Specification

## Purpose

The editor (`editor.py`, Textual) edits the common actions, creature templates and fighter sheets in one app: a
tree of every action by owner and category, a form generated from field specs (with help on every field), a JSON
tab, live lint, balance figures for the open action and a strength rating for the open character. It saves only
what was changed, keeps each file's formatting and never overwrites a running fight's state.
## Requirements
### Requirement: Files are loaded raw and saved in their own format

The system SHALL load every common actions file, creatures file and fighter sheet as raw JSON (not through the
engine's loaders), and SHALL save each file atomically with its own indent, newline style and final newline.

#### Scenario: Round trip

- **WHEN** a file is loaded and saved without changes to its data
- **THEN** its text is byte-for-byte what it was

### Requirement: A tree of actions by owner and category

The system SHALL show common files, creatures and fighters in a tree, each owner's actions grouped by category and
sorted by id, keeping opened categories open after a rebuild and moving an action when its id or category changes.

#### Scenario: Category change moves the action

- **WHEN** an action's category is changed in the form
- **THEN** it appears under its new category node

### Requirement: The form changes only what was touched

The system SHALL build the action form from field specs, one row per schema field with its help as tooltip and in
the help line on focus, and SHALL write a field back only when the user changed it; loading an action SHALL write
nothing. A field emptied, unchecked or set back to its default SHALL be removed, pruning parents left empty (an
emptied `submission` object becomes `true`).

#### Scenario: Browsing changes nothing

- **WHEN** every action is selected in turn without edits
- **THEN** no file is marked unsaved

#### Scenario: Every schema field has a row

- **WHEN** the form is built
- **THEN** every action field and nested key the schema knows has a row with help text

### Requirement: Toggle sections keep their values

The system SHALL show `submission`, `compel` and `interrupt` as sections switched on and off, stash a section's
value when switched off and restore it when switched back on.

#### Scenario: Off and on again

- **WHEN** a compel section is switched off and on
- **THEN** its previous values are back

### Requirement: Condition rows

The system SHALL edit condition lists as rows of condition, margin and turns, and SHALL hide the margin box where no
roll decides (on_miss_self, a hold's conditions, and self_conditions of a self action not rolled against clinchers),
except when a margin is already filled in.

#### Scenario: No margin on a miss

- **WHEN** a haymaker's on_miss_self row is shown
- **THEN** it has no margin box, while its on_hit rows do

### Requirement: JSON tab

The system SHALL show the open action as JSON and replace it in place when applied; for a character it SHALL show
everything but `actions` and a leftover `current_status`, and keep those two when applied.

#### Scenario: A sheet in JSON

- **WHEN** a sheet is opened in the JSON tab
- **THEN** the JSON has its stats and starting status, and no actions and no current status

### Requirement: Lint blocks saving

The system SHALL show errors and warnings for the open action, character or map, and ctrl+s SHALL refuse to save while
any changed file has an action, character or map with errors, listing the first ones.

#### Scenario: Duplicate id refused

- **WHEN** an action's id is changed to an id that already exists in the pool and ctrl+s is pressed
- **THEN** the error "duplicate id" is shown and the file is not written

#### Scenario: Ragged map refused

- **WHEN** a map's JSON is applied with rows of length 10 and 9 and ctrl+s is pressed
- **THEN** the error "rows must all have the same length" is shown and the file is not written

### Requirement: New, copy and delete

The system SHALL add a new action to the highlighted owner (with the category of the highlighted category node, or
of the action being edited), copy the open action with a unique id, and delete it after confirmation.

#### Scenario: New in a category

- **WHEN** the "grapple" node of the common pool is highlighted and ctrl+n is pressed
- **THEN** a new action with category grapple is added to that file

### Requirement: Common files are mirrored

The system SHALL also write each saved common actions file into the mirror folder (the skill's references) unless
mirroring is off, and SHALL make the engine reread the common folders after saving.

#### Scenario: Mirror on save

- **WHEN** a common actions file is saved
- **THEN** the same text is written to the mirror folder

### Requirement: Character forms

The system SHALL edit fighter sheets and creature templates in their own forms, with an explicit true/false field
that has a default when absent, a held object chosen from the common objects or kept as the sheet's own object, and
SHALL recompute a sheet's starting HP and stamina from END when they were the builder's formula. Renaming SHALL
rebuild the matchup lists, keeping their selection.

#### Scenario: END changes HP

- **WHEN** a sheet's END goes from 5 to 6 and its HP was 18 + 2×END
- **THEN** its starting max HP becomes 30

#### Scenario: Rename updates the lists

- **WHEN** a fighter is renamed
- **THEN** the defender list shows the new name and still selects that fighter

### Requirement: Balance figures in the background

The system SHALL compute the open action's figures (against the chosen attacker and defender) in a background
worker 0.3 s after the last edit, one simulation at a time, drop results of older edits, cache peer figures by peer
and matchup, and ignore results that arrive after the screen is gone.

#### Scenario: Results after shutdown

- **WHEN** a stats worker finishes while the app is closing
- **THEN** nothing fails

### Requirement: Strength panel

The system SHALL rate the open character in a background worker 0.6 s after the last edit, showing progress per
rung, caching results by character and pool, aborting stale runs, refusing while the character has errors, and
showing an error message when the duels fail.

#### Scenario: Rating a creature

- **WHEN** a creature is opened and left alone
- **THEN** its strength level, rungs and breakdown appear in the right panel

### Requirement: Quitting with unsaved changes asks

The system SHALL ask for confirmation before quitting with ctrl+q while files are unsaved.

#### Scenario: Unsaved quit

- **WHEN** ctrl+q is pressed with an unsaved file
- **THEN** a confirmation names the unsaved files

### Requirement: Movement fields in the forms

The action form SHALL have a `move` field (enum: none, dash, disengage) and a `push` field (int), and the sheet and
creature forms a `speed` field (int, empty = the AGI formula, whose value is shown in the help). Clearing them SHALL
remove the key. Lint SHALL report the data-validation errors for them.

#### Scenario: Speed left to the formula

- **WHEN** a sheet with AGI 7 has its speed field cleared
- **THEN** the saved sheet has no `speed` key and the help says the speed is 4

### Requirement: Positional fields in the action form

The action form SHALL have `requires.self_near` and `requires.target_near` (csv of tags, warned when no map the editor
holds, saved or not, has a feature with the tag), `drag` (int) and `charge` (bool). Clearing them SHALL remove the key.

#### Scenario: Typo in a feature tag

- **WHEN** `target_near` is set to "wal"
- **THEN** lint warns that no map has a feature tagged wal

#### Scenario: A tag from an unsaved map

- **WHEN** a legend entry tagged `tree` is added to a map and not saved, and an action's `self_near` is set to "tree"
- **THEN** the action lint has no warning about the tag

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
from, and SHALL edit each legend entry's glyph, name, tags, blocks, cost (empty = 1, removed) and opaque (unset = as
blocks, true, false), add entries and remove them; effects SHALL be edited in the JSON tab and listed in the summary,
one line per entry. A glyph SHALL be one printable non-space character no other entry uses. Changing an entry's glyph
SHALL rewrite its cells; removing an entry whose glyph appears in the rows SHALL ask first and turn those cells into
`.`. Untouched legend fields SHALL be written back as they were loaded; unchecking blocks SHALL remove the key.

#### Scenario: Renaming a glyph

- **WHEN** the arena's door glyph `D` is changed to `E`
- **THEN** the cell 4,9 reads `E` and the legend has `E` with the name "the door" and no `D`

#### Scenario: Taken glyph refused

- **WHEN** a new legend entry is given the glyph `#` on the arena
- **THEN** the form refuses it and says `#` is already "the wall"

#### Scenario: Removing a used entry

- **WHEN** the warehouse's `C` entry is removed and the confirmation accepted
- **THEN** every former `C` cell is `.` and the legend has no `C`

#### Scenario: A slow crowd

- **WHEN** a new entry "a crowd" is given cost 2 and opaque true
- **THEN** the legend entry is `{"name": "a crowd", "tags": [], "cost": 2, "opaque": true}` and the summary counts its
  cells as walkable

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
- **THEN** `data/maps/back_alley.json` exists, `R.load_map()` loads it, its border is wall, 6,7 is the door and the lint has no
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
shipped feature tags. The editor SHALL NOT change any `fight.state` or `fight.settings` because a map changed.

#### Scenario: Round trip

- **WHEN** `arena.json` and `warehouse.json` are opened and saved without changes
- **THEN** both files are byte-for-byte what they were

#### Scenario: The engine sees the save

- **WHEN** `R.load_map()` has loaded a map, a cell of it is painted `#` in the editor and saved
- **THEN** the next `R.load_map()` of that path reports the cell as blocking

### Requirement: Saving a sheet writes the sheet only

The system SHALL save a sheet as the editor holds it, without re-reading it for its status and without a "Reset
current status" control, and SHALL never open a fight or write a fight's state. A `current_status` left in the file
from before fight states SHALL be written back exactly as it was loaded.

#### Scenario: Changing STR

- **WHEN** a sheet's STR is changed and saved
- **THEN** the file has the new STR and still no `current_status`

#### Scenario: A leftover survives

- **WHEN** a sheet with a leftover `current_status` has its STR changed and is saved
- **THEN** the leftover is in the file as it was, and the lint panel shows the leftover warning

### Requirement: Hidden entries in the map editor

The map form SHALL offer a "hidden" checkbox per legend entry, refusing it with the schema's message while the entry
blocks, has a cost above 1 or is opaque; the painter SHALL draw hidden cells with their glyph, dimmed; the summary
SHALL count hidden cells.

#### Scenario: Hiding a wall

- **WHEN** "hidden" is checked on the arena's wall entry
- **THEN** the form refuses it and says a hidden entry must look like floor

#### Scenario: The author sees it

- **WHEN** the bar map is opened in the editor
- **THEN** the pressure plate's cell shows its glyph, dimmed

### Requirement: The painter draws tiles

The map editor's painter SHALL draw with the app's tileset (`--tiles`), and each legend row SHALL offer a tile picker
listing "(default: <tile>)" and every tile of the tileset; choosing a tile SHALL write the entry's `tile`, choosing
the default SHALL remove it, and the map summary SHALL say which tile each entry resolves to.

#### Scenario: A wooden table

- **WHEN** the warehouse's crate entry is given the tile `wood_table` and saved
- **THEN** the legend entry has `"tile": "wood_table"` and the painter draws its cells with that tile

#### Scenario: Back to the default

- **WHEN** the picker is set back to "(default: crate)"
- **THEN** the entry has no `tile` key

### Requirement: Scenarios in the editor

The editor SHALL list every scenario file of `--scenarios DIR` (default `data/scenarios/`) in a "Scenarios" group after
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
  `data/scenarios/rooftop.json`

### Requirement: Cover in the map editor

The editor's legend form SHALL offer `cover` (none, 1 low, 2 high) with a help text, save it in the map file's own
layout, and show "low cover" or "high cover" in the map pane's description of a cell with cover. The map lint SHALL warn
"cover on an opaque cell never applies" for an entry that is opaque (`opaque: true`, or blocking without
`opaque: false`) and has cover.

#### Scenario: Giving a bench cover

- **WHEN** the user sets cover 1 on the park's bench entry and saves
- **THEN** `data/maps/park.json`'s `n` entry has `"cover": 1`, and the rest of the file is unchanged

#### Scenario: Cover that can't apply

- **WHEN** a pillar entry (`blocks`, no `opaque`) is given cover 2
- **THEN** the lint shows the warning "cover on an opaque cell never applies"

### Requirement: The editor starts on every platform

The editor SHALL start, and rate characters in worker processes, on Linux, macOS and Windows: multiprocessing's
resource tracker SHALL be started before the app takes over stderr only where multiprocessing uses one (POSIX), and
SHALL NOT be started on Windows.

#### Scenario: Windows with several cores

- **WHEN** `uv run python editor.py` starts on Windows with `RATING_JOBS` 2 or more
- **THEN** the editor opens, and selecting the Wolf shows its strength rating, played in worker processes

#### Scenario: Linux

- **WHEN** the editor starts on Linux with `RATING_JOBS` 2 or more
- **THEN** the resource tracker is started once, before the app runs

