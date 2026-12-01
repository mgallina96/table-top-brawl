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

The system SHALL build the action form from field specs, one row per action-level and `requires` field with its help
as tooltip and in the help line on focus, plus the step lists, and SHALL write a field or a step list back only when
the user changed it; loading an action SHALL write nothing. A field emptied, unchecked or set back to its default
SHALL be removed, pruning parents left empty; a step list left empty SHALL be removed.

#### Scenario: Browsing changes nothing

- **WHEN** every action is selected in turn without edits
- **THEN** no file is marked unsaved

#### Scenario: Every schema field has a row

- **WHEN** the form is built
- **THEN** every action field, `roll` and `requires` key the schema knows has a row with help text, and every param
  of every step type has a row with help text in that type's block

### Requirement: Toggle sections keep their values

The system SHALL show `roll` as a section switched on and off (off: the action has no roll), and SHALL stash a step's
params when it is removed from a list, restoring them when a step of the same type is added back to that list in the
same session, as for the `roll` section switched off and on again.

#### Scenario: Off and on again

- **WHEN** a compel step is removed from an action's `on_hit` and a compel step is added back
- **THEN** its previous values are back

### Requirement: Condition rows

The system SHALL show the margin box (`min_margin`) of a step only where a roll decides (`on_hit` and `on_crit` of an
action with a `roll`), except when a margin is already filled in, and SHALL edit a `submission` step's hold
conditions as rows of condition and turns.

#### Scenario: No margin on a miss

- **WHEN** a haymaker's `on_miss` condition step is shown
- **THEN** it has no margin box, while its `on_hit` condition step does

### Requirement: JSON tab

The system SHALL show the open action as JSON and replace it in place when applied; for a character it SHALL show
everything but `actions` and a leftover `current_status`, and keep those two when applied.

#### Scenario: A sheet in JSON

- **WHEN** a sheet is opened in the JSON tab
- **THEN** the JSON has its stats and starting status, and no actions and no current status

### Requirement: Lint blocks saving

The system SHALL show errors and warnings for the open action, character, object, map, scenario or tileset. ctrl+s
SHALL refuse to save while any changed file has a record with errors, listing the first ones.

#### Scenario: Duplicate id refused

- **WHEN** an action's id is changed to an id that already exists in the pool and ctrl+s is pressed
- **THEN** the error "duplicate id" is shown and the file is not written

#### Scenario: Ragged map refused

- **WHEN** a map's JSON is applied with rows of length 10 and 9 and ctrl+s is pressed
- **THEN** the error "rows must all have the same length" is shown and the file is not written

#### Scenario: A taken object name refused

- **WHEN** an object is renamed "Brick" while another object is named "brick" and ctrl+s is pressed
- **THEN** the error "two objects are named 'Brick'" is shown and the file is not written

### Requirement: New, copy and delete

The system SHALL decide what New (button or ctrl+n), Copy and Delete act on from the highlighted tree node, else from
the open form: an action or a category; a fighter, a creature or their group; an object or the Objects group; a map, a
scenario, a tournament or a tileset, their group or one of its folders; a tile in the tileset form. For actions it
SHALL add a new action to the highlighted owner (with the category of the highlighted category node, or of the action
being edited), copy the open action with a unique id, and delete it after confirmation. A new fighter, map, scenario,
tournament or tileset SHALL be created in the highlighted folder (the kind's root on its group node, the record's
folder on a record), and a copy SHALL be created in the original's folder. Every delete SHALL say it happens on save.

#### Scenario: New in a category

- **WHEN** the "grapple" node of the common pool is highlighted and ctrl+n is pressed
- **THEN** a new action with category grapple is added to that file

#### Scenario: New with the Fighters group highlighted

- **WHEN** the Fighters group is highlighted and ctrl+n is pressed
- **THEN** the new-fighter dialog opens

#### Scenario: Copy on a creature

- **WHEN** the wolf is open in the creature form and Copy is pressed
- **THEN** a creature `wolf_copy` is added, and no action is copied

#### Scenario: New in a folder

- **WHEN** the Maps folder "harbour" is highlighted, ctrl+n is pressed and the editor saves
- **THEN** the new map's file is in `data/maps/harbour/`

#### Scenario: Copy next to the original

- **WHEN** a scenario in `data/scenarios/act_one/` is copied and the editor saves
- **THEN** the copy's file is in `data/scenarios/act_one/`

### Requirement: Common files are mirrored

The system SHALL also write each saved common actions file of the base setting's own folder into the mirror folder
(the skill's `references/common_actions/`) and each saved common objects file of it into its sibling
`references/common_objects/`, unless mirroring is off; a common file saved into another setting's own folder SHALL not
be mirrored. It SHALL make the engine reread the common folders after saving, and SHALL remove a mirrored file whose
base source was deleted.

#### Scenario: Mirror on save

- **WHEN** a common actions file is saved with the base setting active
- **THEN** the same text is written to the mirror folder

#### Scenario: Objects mirrored

- **WHEN** base's objects file is saved after an edit
- **THEN** the same text is written to `references/common_objects/objects.json`

#### Scenario: Not from another setting

- **WHEN** an action is saved with modern-city active
- **THEN** nothing is written to the mirror folder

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

The action form SHALL offer the `dash` step in `before`, the `disengage` and `push` steps (`cells`) in `on_hit`, and
the sheet and creature forms a `speed` field (int, empty = the AGI formula, whose value is shown in the help).
Clearing `speed` or removing the step SHALL remove the key. Lint SHALL report the data-validation errors for them.

#### Scenario: Speed left to the formula

- **WHEN** a sheet with AGI 7 has its speed field cleared
- **THEN** the saved sheet has no `speed` key and the help says the speed is 4

### Requirement: Positional fields in the action form

The action form SHALL have `requires.self_near` and `requires.target_near` (csv of tags, warned when no map the editor
holds, saved or not, has a feature with the tag), `roll.charge` (bool) and offer the `drag` step (`cells`). Clearing
them SHALL remove the key.

#### Scenario: Typo in a feature tag

- **WHEN** `target_near` is set to "wal"
- **THEN** lint warns that no map has a feature tagged wal

#### Scenario: A tag from an unsaved map

- **WHEN** a legend entry tagged `tree` is added to a map and not saved, and an action's `self_near` is set to "tree"
- **THEN** the action lint has no warning about the tag

### Requirement: Maps in the tree

The editor SHALL load every `.json` file under the maps folder (`--maps DIR`, default `data/maps/`), subfolders included,
in the order and with the skipping of hidden files and folders of `R.map_catalog()`, as raw JSON, and SHALL show them
under a "Maps" group in the tree, one node per file labelled with the map's `name`, inside its folder's node when it is
in a subfolder (see "Folders in the tree"). A map SHALL be identified by its path. Highlighting a map node SHALL switch the middle panel to the
map form (`#form-map`) and hide the attacker / defender selectors. A file the engine rejects SHALL still be opened when
it is a JSON object, with its errors in the lint; a file that is not a JSON object SHALL be skipped with a notification
naming it.

#### Scenario: Shipped maps listed

- **WHEN** the editor starts with a maps folder holding `arena.json` and `warehouse.json`
- **THEN** the Maps group has the nodes "Arena" and "Warehouse"

#### Scenario: A map in a subfolder

- **WHEN** the maps folder holds `bars/dive.json` and `.drafts/old.json`
- **THEN** the Maps group shows a folder "bars" holding the dive bar's node, and nothing for the hidden folder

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
from. Through the entry panel it SHALL edit the highlighted entry's glyph, name, tags, blocks, cost (empty = 1,
removed) and opaque (unset = as blocks, true, false), and it SHALL add and remove entries. The panel's effects control
(labelled with the entry's number of effects) SHALL open a dialog for its `effects`, `spent_name`, `light` and
`light_color`:
- each effect: `when`, an optional check (stat and DC), conditions, damage, text, once and avoid text;
- the schema's messages shown in the dialog, which can't be applied while any shows.

The summary SHALL list the effects, one line per entry.

A glyph SHALL be one printable non-space character no other entry uses. Changing an entry's glyph SHALL rewrite its
cells; removing an entry whose glyph appears in the rows SHALL ask first and turn those cells into `.`. Untouched legend
fields SHALL be written back as they were loaded; unchecking blocks SHALL remove the key.

#### Scenario: Renaming a glyph

- **WHEN** the arena's door glyph `D` is highlighted and changed to `E` in the panel
- **THEN** the cell 4,9 reads `E`, the legend has `E` with the name "the door" and no `D`, and the panel still shows
  the door

#### Scenario: Taken glyph refused

- **WHEN** a new legend entry is given the glyph `#` on the arena
- **THEN** the form refuses it and says `#` is already "the wall"

#### Scenario: Removing a used entry

- **WHEN** the warehouse's `C` entry is removed and the confirmation accepted
- **THEN** every former `C` cell is `.`, the legend has no `C` and the palette highlights `.`

#### Scenario: A slow crowd

- **WHEN** a new entry "a crowd" is given cost 2 and opaque true
- **THEN** the legend entry is `{"name": "a crowd", "tags": [], "cost": 2, "opaque": true}` and the summary counts its
  cells as walkable

#### Scenario: Broken glass

- **WHEN** a new entry "broken glass" gets the effect `when` enter, damage `1d4`, text "steps on broken glass", and is
  applied
- **THEN** the legend entry has `"effects": [{"when": "enter", "damage": "1d4", "text": "steps on broken glass"}]`
  and ctrl+z removes it again

#### Scenario: Light without a radius

- **WHEN** a `light_color` is set in the dialog with no `light`
- **THEN** the dialog shows "light_color needs a light" and Apply is refused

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

The map editor's painter SHALL draw with the app's tileset (`--tiles`). The legend entry panel SHALL offer a tile
picker listing "(default: <tile>)" and every tile of the tileset; choosing a tile SHALL write the entry's `tile`, and
choosing the default SHALL remove it. The map summary SHALL say which tile each entry resolves to.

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

The scenario form SHALL draw the scenario's map with the editor's tileset:
- presets as fighter labels, slots as `S1`, `S2`…, and objects by the tileset's object rules;
- slot zones and presets' zones shaded;
- the selected wave's fighters, and the zone of the selected objective or trigger.

It SHALL draw the whole map whenever its 2 x width by height cells fit the placer, and the overview only when they
don't.

On the placer:
- `f`, `s` and `o` SHALL add a preset (to the selected wave when one is selected), a slot or an object on the cursor
  cell, and `w` SHALL add a wave;
- Enter or a click SHALL move the selected entry there, except a preset with a `count` above 1, which SHALL be refused
  with a notice to mark a zone;
- `z` SHALL mark the zone of the selected slot (for every slot of its side), objective, trigger, wave fighter or preset
  (which loses its `at`);
- `c` SHALL clear a slot's cell and zone;
- Delete SHALL remove the selected entry.

A blocking or taken cell SHALL be refused. Each edit SHALL be one undo step.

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

#### Scenario: Night Alley whole at 200x50

- **WHEN** Dogs in the Alley is opened in an editor sized 200x50
- **THEN** the placer draws all 32x12 cells of Night Alley, none cut off

#### Scenario: A zone for a preset

- **WHEN** a guard dog preset at 22,4 is selected and `z` marks 20,3 and 23,5
- **THEN** the preset has `"zone": [20, 3, 23, 5]` and no `at`, and the placer shades that zone

#### Scenario: Moving a counted preset

- **WHEN** a preset with `"count": 6` in a zone is selected and Enter is pressed on a free cell
- **THEN** the preset keeps its zone and a notice says to mark a zone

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

- **WHEN** `uv run editor` starts on Windows with `RATING_JOBS` 2 or more
- **THEN** the editor opens, and selecting the Wolf shows its strength rating, played in worker processes

#### Scenario: Linux

- **WHEN** the editor starts on Linux with `RATING_JOBS` 2 or more
- **THEN** the resource tracker is started once, before the app runs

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

### Requirement: Create a creature

The editor SHALL create a creature template from an id, a name, a creature type and a file of the common creatures
folder (an existing one, or a new file name created as `{"creatures": [...]}`). The template SHALL have every stat at 5
and no actions. The editor SHALL refuse an id that isn't snake_case or that another creature uses. The template SHALL be
written on save.

#### Scenario: New creature in a new file

- **WHEN** the user creates `rat_king` in a new file `vermin.json` and saves
- **THEN** the file holds `{"creatures": [<the template>]}`, `R.check_creature` passes and `R.spawn_creature("rat_king")`
  works

#### Scenario: Taken id

- **WHEN** the user creates a creature with the id `wolf`
- **THEN** the dialog refuses it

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

### Requirement: Delete a record

Delete SHALL remove the open or highlighted fighter, creature, object, map, scenario, tileset or tile after a
confirmation. The record SHALL disappear from the tree and from every list (matchups, pickers, palettes) at once. Its
file SHALL be removed, or its entry removed from its file, only on save. Cancelling, or quitting without saving, SHALL
change nothing on disk.

The confirmation SHALL name what still uses the record:
- the scenarios the editor holds that name the sheet, creature, object or map;
- for a map, the saved fights in the logs folder whose settings name it;
- for a tile, the maps whose legend names it.

These SHALL be refused, saying why:
- deleting the shipped tilesets `dark`, `light` and `ascii`;
- deleting a tileset's floor tile;
- deleting a tile a default rule names.

Deleting the last entry of a creatures or objects file SHALL keep the file, with an empty list.

#### Scenario: A sheet deleted on save

- **WHEN** the user deletes a sheet and saves
- **THEN** its file is gone, and it was still there before the save

#### Scenario: Cancelled

- **WHEN** the user deletes a creature but answers no
- **THEN** the creature is still in the tree and in its file

#### Scenario: A map a scenario uses

- **WHEN** the alley is deleted
- **THEN** the confirmation names "Dogs in the Alley", and once confirmed that scenario's lint shows "map 'alley.json'
  not found"

#### Scenario: A shipped tileset

- **WHEN** Delete is pressed on the dark tileset
- **THEN** nothing is deleted and the editor says the shipped tilesets can't be deleted

### Requirement: Matchup lists follow the characters

The attacker and defender lists SHALL be rebuilt when a fighter or creature is added, renamed or deleted. They SHALL
identify characters by a stable key (`sheet:<path>`, `creature:<file>#<id>`) so that a selection keeps pointing to the
same character. A deleted selection SHALL fall back to the every-stat-5 opponent.

#### Scenario: Delete keeps the other selection

- **WHEN** Pete is the selected defender and another sheet listed before him is deleted
- **THEN** Pete is still the selected defender

#### Scenario: Selected one deleted

- **WHEN** the selected defender's sheet is deleted
- **THEN** the defender becomes "every stat 5"

### Requirement: Objects in the editor

The editor SHALL list every object of the common objects folder under an "Objects" group after Fighters, one node per
object (with its file when the folder has more than one). Highlighting one SHALL show an object form with help on every
field:
- name;
- tags, comma separated;
- `requires` (a minimum per stat, empty = removed);
- `damage` (dice);
- `damage_stat`;
- `bleeds` (default false);
- `inflicts` (condition rows with `min_margin` and `turns`, empty = removed);
- `range_mod` (rows of distance and to-hit modifier, empty = removed);
- `uses` (an integer, empty = removed);
- `use`, as five rows: `heal` (dice), `stamina` (an integer, negative takes), `remove` (conditions), `gives` (condition
  rows with `turns` and an optional check: a stat and a dc) and `hurt` (HP, with an optional check), each empty one
  left out of `use` and `use` removed when all are empty.

Every `schema.GameObject` field but `at` SHALL have a row, and only touched fields SHALL be written. New SHALL ask for a
name and a file, and refuse a name another object has, in any case.

The right panel SHALL show `balance.lint_object()`; ctrl+s SHALL refuse while a changed object has errors. Saving an
objects file SHALL write it in its own format, mirror it into the skill's `references/common_objects/` (unless
mirroring is off) and make the engine reread the common objects.

The scenario lint SHALL use the editor's in-memory objects, so a renamed or deleted object shows the scenarios'
"objects: unknown object" errors before saving.

#### Scenario: A torch

- **WHEN** the user creates "lantern" with tags `light, swingable`, damage `1d4` and the `inflicts` row burning with
  min_margin 2, and saves
- **THEN** the file's object has `"inflicts": [{"cond": "burning", "min_margin": 2}]`

#### Scenario: A new throwable

- **WHEN** the user creates "glass ashtray" with tags `light, throwable, breakable` and damage `1d4`, and saves
- **THEN** `data/common/objects/objects.json` and the mirror's copy both hold it, and `R.common_objects()` lists it

#### Scenario: Round trip

- **WHEN** every object is opened in turn without edits and ctrl+s is pressed
- **THEN** no file is marked unsaved and the objects file is byte for byte what it was

#### Scenario: Renaming an object a scenario uses

- **WHEN** the iron pipe is renamed "lead pipe"
- **THEN** "Dogs in the Alley"'s lint shows "objects: unknown object 'iron pipe'"

#### Scenario: A first-aid kit

- **WHEN** the user creates "first-aid kit" with tags `consumable`, uses `3`, use heal `1d6` and use remove `bleeding`,
  and saves
- **THEN** the file's object has `"uses": 3, "use": {"heal": "1d6", "remove": ["bleeding"]}`

#### Scenario: A downside with a check

- **WHEN** the user creates "moonshine" with tags `consumable`, use stamina `6` and a `gives` row poisoned with check
  stat END and dc 9, and saves
- **THEN** the file's object has `"use": {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc":
  9}}]}`

#### Scenario: A use without the tag

- **WHEN** the user gives an object with tags `light` a use stamina of `2`
- **THEN** the lint shows the error that a `use` needs the tag `consumable`, and ctrl+s refuses

### Requirement: Objectives in the scenario form

The scenario form SHALL edit the scenario's `objectives` as an ordered list of rows. Each row SHALL have:
- `type` (last_side, defeat, survive, escape, reach, take, protect, finish);
- `side`, chosen from the sides of the scenario's presets, slots and waves, or typed (a `finish` row MAY leave it
  empty: every fighter who isn't fixed races);
- `text`;
- only the fields the type takes:
  - `who`: a choice among the presets' ids;
  - `rounds` and `count`: integers of at least 1;
  - `zone`: marked on the placer with `z`;
  - `object`: a choice among the common objects.

Changing a row's type SHALL drop the fields the new type doesn't take. Rows SHALL be added, removed and moved up and
down; each edit is one undo step. With no rows the form SHALL say that every side wins by being the last one standing.
The scenario lint SHALL show the objective errors `lint_scenario()` gives.

#### Scenario: Survive eight rounds

- **WHEN** on Wolves in the Park the first objective's rounds is set from 8 to 10 and saved
- **THEN** the file's objective is `{"type": "survive", "side": "players", "rounds": 10, "text": "they held out until the
  wardens came"}`, on one line as before

#### Scenario: Type change drops a field

- **WHEN** a `survive` objective's type is changed to `defeat`
- **THEN** it has no `rounds`, and ctrl+z brings back the survive objective with its rounds

#### Scenario: Protect needs an id

- **WHEN** a `protect` objective is added for `players` and no preset has an id
- **THEN** the lint shows "objectives: protect needs 'who'" and ctrl+s refuses

#### Scenario: A finish line

- **WHEN** a `finish` objective is added for `players`, its zone marked with `z` from 30,2 to 31,4 on level 1, and
  saved
- **THEN** the file's objective is `{"type": "finish", "side": "players", "zone": [30, 2, 31, 4, 1]}`

#### Scenario: A race for everyone

- **WHEN** a `finish` row's side is emptied and `count` set to 1
- **THEN** the saved objective has no `side` and `"count": 1`, and the lint shows no error for it

### Requirement: Preset ids

The selected preset's fields SHALL include `id`: snake_case, unique in the scenario, and removed when emptied. It
SHALL be what objectives' `who` lists offer. Renaming an id SHALL update the `who` lists that name it, in the same undo
step.

#### Scenario: Naming the alpha

- **WHEN** the wolf alpha preset of Wolves in the Park is given the id `alpha` and a `defeat` objective picks it
- **THEN** the saved preset has `"id": "alpha"` and the objective `"who": ["alpha"]`

### Requirement: Waves in the scenario form

The scenario form SHALL edit `waves` as an ordered list:
- each wave's trigger: `round`; or `entered` with a zone marked on the placer and a `side`; or `down` with a side and a
  `count`;
- its `message`;
- how often it comes: `times` (empty: once) and `every` (the rounds between arrivals);
- its fighters.

Wave fighters SHALL appear in the placer's entry list ("Wave 1: Wolf (pack) 38,11"), and the placer SHALL draw the
selected wave's fighters. Each fighter SHALL be edited like a preset: side, AI, lethality, and a cell, a zone or neither
(by an exit).

On the placer:
- `w` SHALL add a wave;
- with a wave selected, `f` SHALL add a fighter to it on the cursor cell;
- `z` SHALL mark the zone of the selected slot, objective, trigger or wave fighter.

Each edit SHALL be one undo step, and the scenario lint SHALL show the wave errors `lint_scenario()` gives.

#### Scenario: A wave at round three

- **WHEN** on Death Match the wave's trigger round is set from 5 to 3 and saved
- **THEN** the file's wave has `"when": {"round": 3}` and the rest of the wave is unchanged

#### Scenario: Adding a reinforcement

- **WHEN** a wave is selected, the cursor is on 38,13 of the park and `f` picks the creature `wolf`
- **THEN** the wave's fighters gain `{"creature": "wolf", "at": [38, 13]}` and the placer draws it there

#### Scenario: A repeating wave

- **WHEN** on Death Match the wave's `times` is set to 4 and `every` to 2 and saved
- **THEN** the file's wave has `"times": 4, "every": 2` and the rest of the wave is unchanged

#### Scenario: A digit in the message

- **WHEN** a wave's message is "2 more dogs"
- **THEN** the lint shows the error that the message has a digit

### Requirement: Tilesets in the editor

The editor SHALL list every tileset file of `--tilesets DIR` (default `data/tiles/`) under a "Tilesets" group after
Scenarios, and show a tileset form when one is highlighted. The form SHALL have:
- its tiles, each drawn in its own glyph and colours, and the selected tile's fields: glyph, fg, bg, variants,
  checker, join, lines, light, light_color;
- the floor tile, the default rules and the object rules, the last of each kept catch-all;
- the side colours, `side_sample`, `braille` and the overview colours;
- a preview strip that redraws as the tileset changes.

New tile SHALL ask for a snake_case name no tile of the tileset has, and SHALL add it to every tileset when "add to
every tileset" is ticked (the default). Renaming a tile SHALL rename it in every tileset that has it, in their floor
and default rules, and in the legends of the maps the editor holds, after one confirmation listing them. New tileset
SHALL copy the highlighted one under a new name.

The right panel SHALL show `balance.lint_tileset()` against the other tilesets the editor holds (ascii aside); ctrl+s
SHALL refuse while a changed tileset has errors. When the editor holds the tileset it draws with (`--tiles`), the map
painter, the placer and the tile pickers SHALL draw with the in-memory record. After a save the engine and the map
drawing SHALL load the saved file. Each edit SHALL be one undo step, and an untouched tileset SHALL save byte for byte.

#### Scenario: A pool table in both tilesets

- **WHEN** the user adds the tile `pool_table` with "add to every tileset" ticked, gives it the glyph `▦▦` in dark, and
  saves
- **THEN** `data/tiles/dark.json` and `data/tiles/light.json` both have `pool_table`, and the bar's legend picker
  lists it

#### Scenario: Live preview in the painter

- **WHEN** the editor draws with dark and dark's `wood_table` fg is changed, unsaved
- **THEN** the bar's painter draws its tables in the new colour

#### Scenario: Renaming a tile maps use

- **WHEN** `wood_table` is renamed `table` and the confirmation accepted
- **THEN** dark and light have `table` and no `wood_table`, and the bar's table legend entry says `"tile": "table"`,
  all unsaved

#### Scenario: A bad colour

- **WHEN** a tile's fg is set to `#12345`
- **THEN** the lint shows the schema's colour message and ctrl+s refuses

### Requirement: The legend entry panel fits the map form

The map form SHALL edit the legend through one entry panel under the palette, for the glyph the palette has
highlighted (the painting glyph). Every field of the panel SHALL be visible and usable without horizontal clipping,
whenever the editor is 80x24 or larger. The panel SHALL follow the palette, the eyedropper `e` and `+ add feature`.
Showing another entry SHALL write nothing. With the floor `.` highlighted and no `.` entry in the legend, the panel
SHALL say it is plain floor. The palette SHALL take the rest of the box's height and show, after each glyph's name,
what the entry does in words (`terrain_words()`), cut to the width.

#### Scenario: Every field visible

- **WHEN** the bar map is opened in an editor sized 200x50 and the table glyph `T` is highlighted in the palette
- **THEN** the panel shows its glyph, its whole name "a table", tags, cost, sight, cover, blocks, hidden, tile, the
  effects button and remove, each inside the box

#### Scenario: Small terminal

- **WHEN** the same is done at 80x24
- **THEN** every one of those widgets is still inside the box and can be focused

#### Scenario: The eyedropper

- **WHEN** the cursor is on a bar table, `e` is pressed
- **THEN** the palette highlights `T` and the panel shows the table's entry

#### Scenario: Browsing the legend changes nothing

- **WHEN** every glyph of every shipped map is highlighted in turn without edits
- **THEN** no map is marked unsaved

#### Scenario: Plain floor

- **WHEN** `.` is highlighted on a map whose legend has no `.` entry
- **THEN** the panel says it is plain floor and shows no fields

### Requirement: Tournaments in the editor

The editor SHALL list the tournaments of `--tournaments DIR` (default `data/tournaments/`) in a Tournaments section and
SHALL edit one in a form: its name, seed, round limit, format (knockout or round robin), full recovery, the entrants
and the rounds. The entrants SHALL be participants (added from the fighters folder and the common creatures, removed,
reordered, each with whether the AI controls them when the tournament starts; a fighter already in the tournament
SHALL be shown dimmed and not pickable, while a creature MAY be added any number of times) or teams (added, renamed, removed; each
team's members added, removed and reordered like participants); switching between participants and teams with
entrants present SHALL ask first, then drop them. A round robin SHALL also offer a playoff size (none, 2, 4 or 8) and,
with one, its playoff rounds. Each round and playoff round SHALL be a scenario picked from the scenarios folder, with
an "extra turns" number field (0 to 10, 0 by default; disabled on a row with no scenario): saved, a round with N of 1
or more SHALL be written `{"scenario": ..., "high_risk": N}` and one with 0 as the plain scenario reference; a round
read from the file SHALL show its number (`true` as 1), and picking another scenario SHALL keep it; a value that is
not a whole number from 0 to 10 SHALL not be written (the field keeps showing it, marked invalid). The
form SHALL show how many rounds (or matchdays) the entrants need and how many playoff rounds the playoff needs, and the
scenario picker SHALL list the eligible scenarios for the tournament's team size first and every ineligible one with
its first problem, not pickable. Saving SHALL run the tournament lint, whose errors block the save. New, Copy and
Delete SHALL work on tournaments as on the other records.

#### Scenario: A sixth participant

- **WHEN** the author adds a fifth and a sixth participant to a four-participant knockout and saves
- **THEN** the save is refused with "participants: 6 is not a power of 2 (2, 4, 8, 16 or 32)"

#### Scenario: An ineligible scenario

- **WHEN** the author opens the scenario picker for a round
- **THEN** Dogs in the Alley is listed as not pickable with "needs exactly two slots on two different sides"

#### Scenario: Rounds follow the participants

- **WHEN** the author goes from four participants to eight in a knockout
- **THEN** the form says three rounds are needed and offers a third round to fill

#### Scenario: Matchdays follow the format

- **WHEN** the author switches a five-participant tournament to a round robin
- **THEN** the form says five matchdays are needed

#### Scenario: Teams pick team-sized scenarios

- **WHEN** the author edits a tournament of teams of two and opens the scenario picker
- **THEN** the duel scenarios are listed as not pickable with "needs 2 slots on each of two sides"

#### Scenario: A high-risk final in the form

- **WHEN** the author types 2 in the "extra turns" field of a knockout's second round and saves
- **THEN** the file's `rounds` holds the first round as a string and the second as `{"scenario": "<its stem>", "high_risk": 2}`

#### Scenario: Back to zero

- **WHEN** the author sets that round's field to 0 and saves
- **THEN** the round is written back as the plain scenario reference

#### Scenario: An old switch in the form

- **WHEN** the author opens a tournament whose round is `{"scenario": ..., "high_risk": true}`
- **THEN** that round's field shows 1, and saving writes `"high_risk": 1`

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

### Requirement: Folders in the tree

The editor SHALL load fighters, maps, scenarios, tournaments and tilesets from their folder and every subfolder
(hidden ones skipped), and SHALL show each subfolder as a folder node under its kind's group, nested as on disk,
folders first (by name, any case) and then the records (the scenarios by name, any case, as in the scenario pickers
of the campaign, tournament and world forms). A folder node SHALL show its name and how many records it
holds, its subfolders included. An empty folder on disk SHALL be shown. Common actions, objects and creatures (files
holding lists) SHALL keep their tree as it is.

#### Scenario: A sheet in a subfolder

- **WHEN** `data/fighters/act_one/<uuid>.json` holds Aida Grassi
- **THEN** the Fighters group has a folder "act_one" with Aida Grassi in it, and her form edits and saves that file

#### Scenario: Scenarios by name

- **WHEN** the scenarios folder holds "zoo run", "Alley" and "Market" in files whose order on disk is different
- **THEN** the Scenarios group lists Alley, Market and zoo run, in that order

#### Scenario: Nested folders

- **WHEN** `data/maps/city/harbour/` holds two maps and `data/maps/city/` one more
- **THEN** the Maps group shows "city (3)" holding "harbour (2)" and then the third map

### Requirement: Creating, renaming and deleting folders

The tree SHALL offer New folder, Rename and Delete on folders of the one-file kinds. New folder SHALL ask for a name
and create it in the highlighted folder (the kind's root on its group node or on a record at the root). Rename SHALL
ask for a new name for the highlighted folder. A folder name SHALL be refused, saying why, when it is empty, holds a
path separator or starts with a dot, or when a folder or file of that name is already there. Delete on a folder SHALL
ask first, naming how many records it holds, then move every record and subfolder it holds into its parent and remove
it; no record SHALL be deleted. A subfolder that meets a folder of the same name in the parent SHALL be merged into it;
a record whose file name is already taken in the parent SHALL make the delete refused, naming it. Like every edit,
folder changes SHALL reach the disk only on save, and cancelling or quitting without saving SHALL change nothing; a
new empty folder SHALL be created on save.

#### Scenario: A new folder

- **WHEN** the Scenarios group is highlighted, New folder is pressed, "act_one" is typed and the editor saves
- **THEN** `data/scenarios/act_one/` exists and the tree shows "act_one (0)"

#### Scenario: Renaming a folder

- **WHEN** the Maps folder "harbor" holding the map a scenario uses is renamed "harbour" and the editor saves
- **THEN** the map is in `data/maps/harbour/`, the scenario's `map` names it there, and the scenario still loads

#### Scenario: Deleting a folder keeps its records

- **WHEN** the Fighters folder "act_one" holding two sheets and a subfolder "extras" is deleted and the editor saves
- **THEN** the two sheets are in `data/fighters/`, "extras" is `data/fighters/extras/`, and `act_one/` is gone

#### Scenario: A bad name

- **WHEN** a folder is named "../up"
- **THEN** the name is refused and no folder is made

### Requirement: Marking and moving records

In the tree a key SHALL mark or unmark the highlighted fighter, map, scenario, tournament or tileset (a mark shown
beside its name), and Escape in the tree SHALL clear every mark; marks SHALL only hold records of one kind (marking a
record of another kind clears the others first). Move SHALL ask for a target folder of the same kind (a list of the
kind's root and every folder, by path) and move every marked record there, or the highlighted record when none is
marked; marks SHALL be cleared after a move. A move SHALL be refused, naming the record, when a file of the same name
is already in the target. A moved record SHALL keep its file name and its content, and show in its new folder at once.
On save the moved files SHALL be moved on disk, and every link the editor holds to a moved file SHALL be rewritten to
its new place: a scenario's `map`, a scenario preset's and wave's `sheet`, a tournament participant's and team
member's `sheet`; the records whose links changed SHALL be saved with them, each in its own format. Tournament rounds
(scenario stems) SHALL need no rewrite.

#### Scenario: Moving a map a scenario uses

- **WHEN** the alley is moved into the Maps folder "city" and the editor saves
- **THEN** `data/maps/city/<its uuid>.json` exists, "Dogs in the Alley" says `"map": "city/<its uuid>.json"`, and the
  scenario's lint is clean

#### Scenario: Moving several sheets at once

- **WHEN** three fighters are marked and moved into "act_one" and the editor saves
- **THEN** the three sheet files are in `data/fighters/act_one/`, every scenario and tournament naming one of them
  names it there, and no mark is left

#### Scenario: Marks stay one kind

- **WHEN** a fighter is marked and then a map is marked
- **THEN** only the map is marked

#### Scenario: Nothing marked

- **WHEN** no record is marked, a tournament is highlighted and Move is used with "finals" as the target
- **THEN** that tournament moves into "finals"

#### Scenario: Unsaved

- **WHEN** a map is moved and the editor quits without saving
- **THEN** the map's file and every scenario are as they were

### Requirement: Slide, soft and dark in the map form

The map form SHALL offer a "dark" switch for the map, and the legend entry panel SHALL offer a "slide" switch and a
"soft" choice (none, 1, 2) for each entry, each with its help as tooltip; a field left at its default SHALL not be
written. The map lint SHALL warn about `slide` on a blocking cell, `soft` on a blocking cell that has no `shoved`
effect, and a dark map with no light.

#### Scenario: A dark attic

- **WHEN** the author ticks "dark" on a map and saves
- **THEN** the map file has `"dark": true`, and unticking it and saving removes the key

#### Scenario: A sliding floor

- **WHEN** the author ticks "slide" on the floor's legend entry and saves
- **THEN** that entry has `"slide": true`

#### Scenario: Dark with no lights

- **WHEN** a dark map's legend has no light
- **THEN** the lint warns that nothing is lit

### Requirement: Levels in the map form

The map form SHALL show a level bar above the painter, one entry per level (the ground first, named by the map's
`ground_name`, then each level above in order, from left to right), and SHALL paint the level selected. The bar SHALL add
a level on top (all open air, using the legend's open-air entry, added as "open air" with a free glyph when there is
none), rename a level (the ground's rename writes `ground_name`), remove a level (after a confirmation; never the
ground) and move a level up or down (never below the ground). `<` / `>` in the painter SHALL change the level painted to
the previous / next entry of the bar, so `<` paints the level on the left and `>` the one on the right. Renaming a
glyph, removing a legend entry and resizing the map SHALL apply to every level. Undo and redo SHALL cover level changes,
`ground_name` and `dark`. The level painted SHALL show the level below faintly through its open-air cells (onion skin).

#### Scenario: A new level

- **WHEN** the author adds a level to a map with no open-air entry and saves
- **THEN** the file has `levels` with one level the map's size, all of a new "open air" entry with `open: true`

#### Scenario: Keys follow the bar

- **WHEN** a map has the levels "the bar floor", "the mezzanine" and "the roof", the mezzanine is painted and the
  author presses `<` on the painter, then `>` twice
- **THEN** the painter shows the bar floor, then the mezzanine, then the roof, and each time the highlighted button of
  the bar is the one to the left, then to the right, of the one before

#### Scenario: Resizing a leveled map

- **WHEN** the author makes a two-level map one column wider
- **THEN** both levels' rows are one column wider

#### Scenario: Undo a removed level

- **WHEN** the author removes the mezzanine and presses undo
- **THEN** the mezzanine is back with its rows

#### Scenario: Onion skin

- **WHEN** the author paints the mezzanine
- **THEN** its open-air cells show the ground level's tiles faintly

### Requirement: Open air and stairs in the legend panel

The legend entry panel SHALL offer a "between levels" choice (none, open air, stair up) without adding a line to the
panel; it SHALL refuse what the map file refuses (open air with blocks, cost, effects, cover, slide, soft or hidden;
a stair up on the top level's cells), saying why.

#### Scenario: A stair

- **WHEN** the author sets the stair entry's "between levels" to "stair up" and saves
- **THEN** that entry has `"up": true`

#### Scenario: Open air with cover

- **WHEN** the author sets "open air" on an entry that has cover
- **THEN** the change is refused, saying open air can't give cover

### Requirement: Levels in the scenario placer

The scenario placer SHALL show one level at a time with `<` / `>` (`<` the level on the left, `>` the one on the
right, ground first); an entry, slot or object placed on a level above the ground SHALL be written with its level
(`[x, y, z]`), a zone drawn there with its 5th number, and entries already on a level SHALL show on that level.

#### Scenario: A slot upstairs

- **WHEN** the author switches the placer to the mezzanine with `>` and places the Red slot
- **THEN** the slot's `at` is `[x, y, 1]`

#### Scenario: Read back

- **WHEN** a scenario has an object at `[3, 2, 1]`
- **THEN** the placer shows it on the mezzanine, not on the ground

### Requirement: Step lists in the action form

The action form SHALL edit each step list the action may have (`before`, `always`, `on_hit`, `on_crit`, `on_miss`)
as a list of blocks, one per step: its type, its description as the block's title, a remove button and its params as
field rows generated from the step type's model (nested objects by dotted path, such as `hold.stamina` or
`resist.dc`), with the help text of each param. Adding a step SHALL offer only the types allowed in that list, on
that action's target, and not already present when the type may appear once; the new step SHALL be inserted at its
place in the order steps apply.

#### Scenario: Adding a push

- **WHEN** a push is added to the common jab's `on_hit` with 1 cell and the file is saved
- **THEN** the jab's `on_hit` ends with `{"step": "push", "cells": 1}` and nothing else in the file changed

#### Scenario: Only what fits

- **WHEN** a step is added to the `on_miss` list of the haymaker
- **THEN** the type picker offers only `condition` (on the actor), not `damage` or `push`

### Requirement: A step's title folds its fields

A step block's title line SHALL read as a fold switch, in Textual and in the browser: `▼` while the block is open or
`▶` while it is folded (a section title's marks), then the step's type in bold and what it does muted, on a faint
band over the fields. A click on the title (anywhere but its `x`), or Enter or Space while it has the focus, SHALL
fold the block (only its title line shown) or open it again; the `x` SHALL still remove the step and fold nothing.
Every step SHALL start open when an action is opened. The fold SHALL be the editor's view state only: never written to
the action, never marking it unsaved; it SHALL be kept through a redraw and an edit of another step, and SHALL stay
with its step when a step is added or removed before it. The title SHALL follow the step's fields as they change.

#### Scenario: Folding a step and opening it again

- **WHEN** the haymaker is open and its On success damage step's title is clicked
- **THEN** the title starts with `▶` and the step's fields are hidden, the condition step after it still open, and
  nothing is unsaved
- **WHEN** the title is clicked again
- **THEN** it starts with `▼` and the fields are shown

#### Scenario: Enter on the title

- **WHEN** the damage step's title has the focus and Enter is pressed (Space in the browser and the harness too)
- **THEN** the block folds, and a second press opens it

#### Scenario: The x still removes

- **WHEN** the `x` on the damage step's title line is pressed
- **THEN** the step is removed and the condition step after it is open

#### Scenario: The fold kept through edits

- **WHEN** the damage step's dice are set to `2d6`, the step folded, and the condition step's margin set to 4
- **THEN** the folded title says `2d6` and the damage step is still folded

#### Scenario: The fold follows its step

- **WHEN** the haymaker's condition step is folded, the damage step before it removed and a damage step added back
- **THEN** the condition step, now second again, is still folded and the new damage step is open

### Requirement: Old-format files open migrated

The system SHALL open a file holding old-format actions (common actions, creatures, sheets) with its actions
converted to the step format, mark it unsaved and say so ("old action format: save to rewrite it"); saving SHALL
write the new format in the file's own indent and newline style.

#### Scenario: An old sheet

- **WHEN** a sheet whose own action has `"set_range": "clinch"` is opened and saved
- **THEN** the saved action has `{"step": "clinch"}` in `on_hit` and no `set_range`

### Requirement: Every panel of the editor has a focus key

The editor SHALL let the user focus every panel from the keyboard with a plain key that works whenever no text field has
the focus, and SHALL write the key at the end of the panel's border title, or on its tab for the form and JSON areas.
The keys SHALL be: `t` the records tree ("Records (t)"), `F` the form (the Form tab, "Form (F)": it opens the tab and
focuses the open record's form, for a map, scenario or tileset its first field), `n` the JSON ("JSON (n)": it opens the
tab and focuses the text), `i` the figures ("Figures (i)"), `M` the map being painted or the scenario's placer ("Map
(M)"), `g` the glyph palette ("Glyphs (g)"), `e` the scenario's entries ("Entries (e)"), `d` the selected entry's
fields ("Entry (d)"), `b` the briefing ("Briefing (b)"), `p` a tournament's people ("People (p)"), `T` a tileset's tiles
("Tiles (T)") and `R` the selected tile's rules ("Rules (R)"). No key SHALL collide with a binding that is active when
no text field has the focus (the tree's `m`, the painter's `r o e -`, the placer's `f s o w z c v`, the map's `h j k l H
J K L c z`). A key whose panel isn't shown for the open record SHALL not move the focus and SHALL say so in a toast.
Esc SHALL leave a text field (an input, a choice or a text area of the centre or right column, or the JSON text) by
moving the focus to the panel that holds it, or to the tree when no panel does, and SHALL not edit or cancel anything;
the next Esc or panel key then acts as it does outside a field. The tree, the painter and the placer SHALL keep their
own Esc (clear the marks, drop the anchor, cancel the zone). An open choice list closes on the first Esc.

#### Scenario: From a field to the tree

- **WHEN** an action is open, its `name` field has the focus and the user presses Esc, then `t`
- **THEN** after Esc the action form has the focus, after `t` the tree has it, the field's text is unchanged and the
  tree's border reads "Records (t)"

#### Scenario: Typing is not stolen

- **WHEN** the `name` field has the focus and the user types "bite", which contains `t` and `i`
- **THEN** the field holds "bite" and no panel took the focus

#### Scenario: The JSON tab

- **WHEN** the Form tab is showing, nothing is being typed, and the user presses `n`
- **THEN** the JSON tab is showing, its text has the focus, and the tab reads "JSON (n)"

#### Scenario: Leaving the JSON text

- **WHEN** the JSON text has the focus and the user presses Esc, then `F`
- **THEN** after Esc the tree has the focus (the text holds no panel), after `F` the Form tab is showing with the form focused

#### Scenario: The painter

- **WHEN** a map is open with its name field focused and the user presses Esc, then `M`
- **THEN** the painter has the focus and its border reads "Map (M)"

#### Scenario: A panel that isn't there

- **WHEN** an action is open and the user presses `M`
- **THEN** the focus does not move and a toast says there is no map

#### Scenario: The painter keeps Esc

- **WHEN** the painter has the focus with an anchor set and the user presses Esc
- **THEN** the anchor is dropped and the painter keeps the focus

#### Scenario: A list open in a choice

- **WHEN** the attacker choice is open in the figures and the user presses Esc twice
- **THEN** the first closes the list and the second moves the focus to the figures panel

### Requirement: The tree's buttons line up

The buttons under the tree (New, Copy, Export, Delete, Folder, Rename, Move) SHALL have their labels left-aligned in
their cells, so that the labels in a column start at the same offset whatever their length.

#### Scenario: Two rows

- **WHEN** the editor starts at 160x50
- **THEN** the labels "New" and "Folder" start at the same cell offset in their buttons, and so do "Copy" and "Rename"
  and "Export" and "Move"

### Requirement: The pack and weight in the editor

The sheet form SHALL edit a fighter's starting `pack` as a list of objects, each chosen from the common objects or
kept as the sheet's own object as for the held object, with the load against capacity in the field's help line; an
empty list SHALL remove the key. The object form SHALL have a `weight` row (an integer of at least 1; empty removes it,
and the derived weight shows as the placeholder). The tags' help SHALL explain `bulky`. The sheet lint SHALL show the
pack's errors (over capacity, a bulky item).

#### Scenario: Packing a sheet

- **WHEN** the user adds a bandage and a pocket knife to Aida Grassi's starting pack and saves
- **THEN** the sheet's starting status has `"pack"` with the two common records, and nothing else in the file changed

#### Scenario: A weight of its own

- **WHEN** the user sets the iron pipe's weight to 4 and saves
- **THEN** the file's iron pipe has `"weight": 4`; emptying the field and saving removes it, and the placeholder shows 5

#### Scenario: Too much to carry

- **WHEN** a sheet with STR 2 gets a dumbbell in its starting pack
- **THEN** the lint shows the pack's error and ctrl+s refuses

### Requirement: Campaigns in the editor

The editor SHALL list the campaigns of `--campaigns DIR` (default `data/campaigns/`) in a Campaigns section and SHALL
edit one in a form: its name, briefing, party size and roster (entries added from the fighters folder and the common
creatures, removed and reordered), its start step, its steps as an ordered list (each with its id, a scenario picked
from the scenarios folder, side, briefing, win and lose texts, `sets` rows of a flag and a `when`, `joins` rows and
`next` rows of a result, flags, not_flags and a `go` chosen among the steps and endings) and its endings (id, result,
text). Saving SHALL run the campaign lint, whose errors block the save, and show its warnings. New, Copy and Delete
SHALL work on campaigns as on the other records.

#### Scenario: Branching on a flag

- **WHEN** the author adds to a step a `sets` row `boss_spared` when `alive: boss` and a first `next` row of result win,
  flags `boss_spared`, go `rooftop`, and saves
- **THEN** the file's step has `"sets": [{"flag": "boss_spared", "when": {"alive": "boss"}}]` and `next` starts with
  `{"result": "win", "flags": ["boss_spared"], "go": "rooftop"}`

#### Scenario: A dead end refused

- **WHEN** the author removes a step's only option for a loss and saves
- **THEN** the save is refused with "steps: alley: nothing to go to after a loss"

### Requirement: Size in the editor

The sheet and creature forms SHALL have a `size` field (a choice of small, medium, large and huge; medium removes the
key). The action form's requirements SHALL edit `self_size` and `target_size` (a min and a max, each optional) and
`target_vs_self` (a choice, empty removes it), with help on each. The scenario placer SHALL draw a big preset or wave
fighter on its whole footprint and refuse a cell where it doesn't fit, with the reason.

#### Scenario: Making a giant

- **WHEN** the user sets a creature's size to huge and saves
- **THEN** the file's creature has `"size": "huge"` and nothing else changed; setting it back to medium removes the key

#### Scenario: A stomp for the big

- **WHEN** the user sets an action's `self_size` min to large and `target_vs_self` to smaller, and saves
- **THEN** the action's `requires` has `"self_size": {"min": "large"}, "target_vs_self": "smaller"`

### Requirement: Gear in the editor

The object form SHALL have a "Wear" section: `slot` (a choice, empty removes `wear`), `stats` (a bonus per stat),
`resistant` (damage types), `mods` (attack and defense rows of a key and a value), `immune` (conditions and damage
types) and `resist`
(condition rows with a check stat and dc), with help on each and only touched fields written. The sheet form SHALL edit
a fighter's starting `worn` as a list of equipment chosen from the common objects or kept as the sheet's own object,
and the sheet lint SHALL show `worn`'s errors.

#### Scenario: A new vest

- **WHEN** the user creates "riot vest" with tags `equipment`, slot body, resistant blunt and AGI −1, and saves
- **THEN** the file's object has `"wear": {"slot": "body", "resistant": ["blunt"], "stats": {"AGI": -1}}`

#### Scenario: Two hats on a sheet

- **WHEN** the user puts a motorcycle helmet and a gas mask in a sheet's starting `worn`
- **THEN** the lint shows the error for two pieces on the head and ctrl+s refuses

### Requirement: Area fields in the action form

The action form's `target` SHALL offer `area`; for an area action an "Area" section SHALL edit `shape` (burst,
around, line, cone), `size` and, for a burst, `aim_range`, with help on each, and hide `range`. The lint SHALL show the
steps and requirements an area action refuses.

#### Scenario: A new sweep

- **WHEN** the user sets an action's target to area, shape around and size 1, and saves
- **THEN** the action has `"target": "area", "area": {"shape": "around", "size": 1}` and no `range`

#### Scenario: A grab in an area

- **WHEN** an area action gets a `clinch` step in the form
- **THEN** the lint shows the error naming the step, and ctrl+s refuses

### Requirement: Editing attitudes

The editor's sheet and creature forms SHALL have an `attitude` select (blank for none, then the five attitudes) next to
lethality, and the scenario editor's preset and wave fighter rows SHALL have one too; a blank select SHALL remove the
key on save.

#### Scenario: Making a creature avoid

- **WHEN** the woman's attitude is set to `avoiding` in the creature form and saved
- **THEN** the template in `people.json` has `attitude: avoiding`

#### Scenario: Clearing it

- **WHEN** a preset's attitude select is set to blank and the scenario is saved
- **THEN** the preset has no `attitude` key

### Requirement: The editor works in a setting

`uv run editor` SHALL open the active setting (`--setting NAME`, else as every program chooses it), and its header
SHALL name it. Every list SHALL show the setting's merged library; a record that comes from an ancestor SHALL be dimmed
and say which setting it comes from ("from base"), and an own record that replaces an inherited one SHALL say
"overrides base". A new record SHALL be saved into the active setting's own folder.

#### Scenario: Inherited actions

- **WHEN** the editor opens modern-city and the actions list shows `jab`, which only base defines
- **THEN** `jab` is dimmed and marked "from base"

#### Scenario: A new sheet

- **WHEN** a new sheet is created and saved with modern-city active
- **THEN** its file is in `data/settings/modern-city/fighters/`, and base is unchanged

### Requirement: Saving an inherited record overrides it

Saving an inherited record SHALL write it into the active setting's own folder and leave the ancestor's file as it
was: a one-file record with the same file name in the same relative subfolder; a common pool entry into the setting's
own pool file of that kind (`common/actions/actions.json`, `common/objects/objects.json` or
`common/creatures/creatures.json`, created when missing). The record SHALL then be marked as overriding.

#### Scenario: Changing a base action in a child

- **WHEN** with modern-city active, `jab`'s cost is changed and saved
- **THEN** `data/settings/modern-city/common/actions/actions.json` holds the new `jab`, base's `jab` is unchanged, and
  `jab` is marked "overrides base"

#### Scenario: Changing a base map in a child

- **WHEN** with the child active, a map inherited from `base/maps/<uuid>.json` is edited and saved
- **THEN** the child has `maps/<uuid>.json` with the edit, and base's file is unchanged

### Requirement: Deleting an inherited record hides it

Deleting an own record that overrides an inherited one SHALL remove the own copy, and the inherited record SHALL show
again. Deleting an inherited record SHALL ask "Hide <name> in this setting?" and, when confirmed, add its
`<kind>/<key>` to the active setting's `hide` in `setting.json` (keeping the file's indent and newline); the record
SHALL then be gone from the lists.

#### Scenario: Dropping an override

- **WHEN** with modern-city active, the overriding `jab` is deleted
- **THEN** modern-city's `jab` entry is removed, and base's `jab` shows again, marked "from base"

#### Scenario: Hiding a base creature

- **WHEN** with modern-city active, the inherited creature `siege_mech` is deleted and the question confirmed
- **THEN** modern-city's `setting.json` has `"creatures/siege_mech"` in `hide`, and base's creatures file is unchanged

### Requirement: Scenario difficulty panel

The system SHALL show, in the right panel of an open scenario without errors, its level ("level L for N", its range,
the rungs) rated in a background worker 0.6 s after the last edit, with progress per rung, cached by scenario content
and pool, aborting stale runs, as the strength panel does; a scenario with no party side SHALL show "no party side".
The scenario form SHALL have a "Rate for" field (fighters' names, comma separated, not saved in the scenario): when it
names fighters, the panel SHALL also show the scenario's difficulty for them (score, band and range, deaths, down share,
knockdowns, HP left, rounds, and a line per fighter), updated after every batch of runs, a name that matches no sheet
shown as an error in the panel.

#### Scenario: The level appears

- **WHEN** Wolves in the Park is opened and left alone
- **THEN** the panel shows its level for 3 with a range, filling in rung by rung

#### Scenario: Rated for a party

- **WHEN** "Aida Grassi, Zoie Ross" is typed in Dogs in the Alley's "Rate for" field
- **THEN** the panel shows a band and a line for Aida, Zoie and each guard dog, a first answer after the first batch

#### Scenario: Nobody by that name

- **WHEN** "Nobody Atall" is typed in the "Rate for" field
- **THEN** the panel shows "Rate for: no fighter named Nobody Atall" and no difficulty

### Requirement: More in the strength panel

The strength panel SHALL show, after the level: the own actions the reference opponent can never be the target of and
their share (at once, no duels); for a sheet, its roster line ("beats 7 of 12, 61% of duels") against the fighters
folder's sheets as loaded (unsaved edits count); for a creature, its pack figure. The roster line and the pack figure
SHALL be computed after the level in the same worker, with progress, cancelled by a new edit.

#### Scenario: A creature's pack

- **WHEN** the rat is opened and left alone
- **THEN** after its level the panel shows its pack figure

#### Scenario: A sheet's roster line

- **WHEN** Aida Grassi is opened and left alone
- **THEN** after her level the panel shows how many of the other fixture fighters she beats, out of their number

### Requirement: Worlds in the editor

The editor SHALL list the worlds of `--worlds DIR` (default the setting's `worlds/`) in a Worlds section and SHALL edit
one in a form: its name, briefing, party size and roster (as a campaign's), its start (a map chosen among its maps and
a cell typed `x,y`, or put on the placer with `s`), its maps as an ordered list (each with its id, a map file picked
from the maps folder, `turn`, `sight` and night sight) with the world placer of the map shown, on which its entries,
places, roads and groups are made, selected and edited (see the `world-placer` capability), then its people and its
stories. The form SHALL have no separate places section, roads section or entry rows. Saving SHALL run the world lint,
whose errors block the save, and show its warnings. New, Copy and Delete SHALL work on worlds as on the other records.

#### Scenario: A new place in the town

- **WHEN** the author makes a place on `town` with `p` at 3,3 from Dogs in the Alley, types `cellar` as the place's
  id and `cellar_door` as the entry's, and saves
- **THEN** the file's `places` ends with the `cellar` place and the `town` map's `entries` end with
  `{"id": "cellar_door", "name": ..., "zone": [3, 3, 3, 3], "to": {"place": "cellar"}}`

#### Scenario: A second way into the town refused

- **WHEN** the author gives `region` a second entry `east_road` going to the map `town` in the JSON tab, applies it,
  and saves
- **THEN** the save is refused with "maps: town: reached by two entries (to_town, east_road)"

### Requirement: Risk and area layers in the map form

For an overworld map, the map form SHALL offer three layers to paint: the cells (as today), `risk` and `areas`. On the
risk layer, the digits `0` to `9` SHALL paint that risk on the cell (and the rectangle and line strokes SHALL paint the
digit last pressed), the painter SHALL draw the risk as a heat overlay over the cells, and the cursor's cell SHALL show
its chance. On the area layer, the palette SHALL list the area legend (each glyph with its name) to paint with, and the
legend panel SHALL edit an area's name and encounter table (entries' scenario, weight and when). The map's default
table SHALL be edited in the map form. Undo and redo SHALL cover both layers. A layer never painted SHALL not be
written to the file.

#### Scenario: Painting risk

- **WHEN** the risk layer is on and `4` is pressed on cell 3,2 of a city map with no `risk`, and the map is saved
- **THEN** the file has a `risk` whose row 2 has `4` at x 3 and `.` elsewhere

#### Scenario: An area table

- **WHEN** an area `d` named "the docks" is added with the entry Dock Gang, weight 2, and painted on 5,5
- **THEN** the saved map's `areas.legend.d` is `{"name": "the docks", "encounters": [{"scenario": "<Dock Gang's
  file>", "weight": 2}]}` and `areas.rows` row 5 has `d` at x 5

### Requirement: The party zone in the scenario form

The scenario form SHALL show the `party_zone` and set it in the scenario placer like a slot's zone (anchor, then the
opposite corner); clearing it SHALL remove the key.

#### Scenario: Marking the camp

- **WHEN** the party zone is set from 2,2 to 4,3 in the placer and the scenario saved
- **THEN** the file has `"party_zone": [2, 2, 4, 3]`

### Requirement: Roads in the world form

The world form SHALL edit a road from either of its ends on the placer: made with `r`, selected by its end's zone, its
details holding its id, name, `turn`, `risk`, its encounter table (edited like an area's) and both ends (a map chosen
among the world's maps, a zone typed `x1,y1,x2,y2`, an `arrive` typed `x,y`); Delete removes it. Saving SHALL run the
world lint, whose road errors block the save.

#### Scenario: A road along the coast

- **WHEN** the author makes a road `coast_road` with ends `harbor` 19,4,19,6 arriving 18,5 and `cove` 0,2,0,4 arriving
  1,3, and saves
- **THEN** the file's `roads` is `[{"id": "coast_road", "name": ..., "ends": [{"map": "harbor", "zone": [19, 4, 19, 6],
  "arrive": [18, 5]}, {"map": "cove", "zone": [0, 2, 0, 4], "arrive": [1, 3]}]}]`

#### Scenario: A road over a door refused

- **WHEN** a road end's zone overlaps an entry's zone on the same map and the author saves
- **THEN** the save is refused with the lint's error

### Requirement: Picking cells and zones on the world's maps

The world form SHALL have a pick button beside every cell and zone input (the start cell; in the placer's details an
entry's zone and `arrive`, a road end's zone and `arrive`, a group's home and `at`) that opens the map in a picker: the
start map for the start cell, the entry's own map for its zone and its target map for its `arrive`, the end's map for
a road end, the group's map for its home and `at`. The picker SHALL shade and label the world's entries, road ends
and group homes on that map. For a cell, Enter or a click SHALL pick the cursor's cell; for a zone, Enter on two
opposite corners SHALL pick it (corners sorted); Esc SHALL cancel and leave the input as it was. The picked value
SHALL be written into the input, which stays editable.

#### Scenario: The door picked on the map

- **WHEN** with `bar_door` selected the author opens the picker for its zone, presses Enter at 3,2 and at 4,3
- **THEN** the zone input reads `3,2,4,3`, and the saved entry has `"zone": [3, 2, 4, 3]`

#### Scenario: Arriving where the cursor is

- **WHEN** with `to_town` selected the author opens the picker for its `arrive` and presses Enter at 1,8
- **THEN** the picker showed the map `town`, and the input reads `1,8`

#### Scenario: Changed their mind

- **WHEN** the author opens a picker, presses Enter on one corner and then Esc
- **THEN** the input is unchanged

### Requirement: Dragging a zone with the mouse

A mouse drag SHALL pick a zone wherever a zone is picked by two corners (the world form's picker, the scenario
placer's `z`, `y` and `x`): pressing the mouse on one cell and releasing it on another picks the zone between them,
exactly as Enter on the two corners does; releasing it on the same cell is a click. In the picker's zone mode a drag SHALL work at once; in the
placer, while a zone is being marked.

#### Scenario: Dragging the party zone

- **WHEN** the author presses `y` in the scenario placer, presses the mouse at 2,2 and releases it at 4,3, and saves
- **THEN** the file has `"party_zone": [2, 2, 4, 3]`

#### Scenario: Dragging a door

- **WHEN** the author drags from 4,3 to 3,2 in the picker for an entry's zone
- **THEN** the zone input reads `3,2,4,3`

### Requirement: Groups in the world form

The editor's world form SHALL show each map's groups on its placer and edit a selected group's `id`, `name`,
`scenario` (chosen among the setting's scenarios), `home` (typed `x1,y1,x2,y2`, picked, or re-marked with `z`), `at`
(typed `x,y`, empty removes it), `count`, `pace`, `sight`, `chase`, `when` and `respawn` in the placer's details, with
the world lint live; `g` on the placer adds a group to the map shown, Delete removes the selected one.

#### Scenario: A pack for the woods

- **WHEN** the user makes a group on `county` with `g` over `10,2,14,5` from Wolves in the Park, names it "the wolves",
  and saves
- **THEN** the world file's `county` map has that group, and the world lint has no error about it

### Requirement: NPCs in the world form

The world form SHALL list the world's NPCs and edit one in a form: id, name, sheet or creature, home (place, then a
preset of its scenario, or a cell and a side), attitude, and a shop block (markup, discount, money, haggle dc, and the
stock as one line of text, `painkillers x2; hip flask x3 daily`). The dialogue SHALL be edited in the JSON tab, with a
read-only outline beside it (each node, the start of its line, its choices and where they go) and the world lint's
messages live.

#### Scenario: Stocking up

- **WHEN** the stock line `painkillers x2; hip flask x3 daily` is typed for Vince and saved
- **THEN** his shop's stock is painkillers ×2 and hip flask ×3 daily

#### Scenario: The outline

- **WHEN** Vince's dialogue has the nodes `start` and `rumor`, and `start`'s second choice goes to `rumor`
- **THEN** the outline lists both nodes and shows that choice pointing to `rumor`

### Requirement: Arcs in the world form

The editor's world form SHALL list the world's arcs and edit each one's `id`, `campaign` (chosen among the setting's
campaigns), `start` (talk, begin, a flag or a place) and `places` (one row per step of the campaign, each with a place
chosen among the world's places), with the world lint live. The campaign form SHALL edit a step's `deadline` and offer
`late` as a `next` option's result.

#### Scenario: Placing the story

- **WHEN** the creator adds an arc on the Night Shift campaign and picks a place for each of its three steps
- **THEN** saving writes the arc with its `places`, and the lint shows no error

#### Scenario: A step left out

- **WHEN** the creator leaves `mezzanine` without a place
- **THEN** the form shows "arcs: night_shift: step 'mezzanine' has no place" and refuses to save

### Requirement: Opening the editor on a world record

`uv run editor --open world:<world>[/<id>]` SHALL open the editor on that world's form; with a place or an entry id
it SHALL show the map holding that entry's zone (for a place, the entry leading to it) with the entry selected on the
placer and the details scrolled to and highlighted, an unplaced place selected among the unplaced; with an NPC id the
NPC shown. An unknown world or id SHALL open the editor as usual with a warning naming it.

#### Scenario: Straight to the bar

- **WHEN** the editor is started with `--open world:Ashford/anchor`
- **THEN** the world form of Ashford shows the map `town` with `bar_door` selected and the place `anchor` in the
  details, highlighted

#### Scenario: Nothing by that name

- **WHEN** the editor is started with `--open world:Ashford/nowhere`
- **THEN** the editor opens as usual and warns "Ashford has no place, entry or NPC 'nowhere'"

### Requirement: The editor runs on presenters, as before

The Textual editor SHALL run the editor presenter of `fights.present.editor` through the Textual adapter, every form
drawn from the presenter's view: its shell and its record half (the tree and its buttons, the action, sheet, creature
and object forms with their step lists, the JSON tab, the help line, the checks, the figures and the strength, the
dialogs, saving and quitting), the map form (the painter, the palette, the legend panel, the layer and level bars,
the legend dialog and the New map dialog), the tileset form, the scenario form with the placer and the difficulty,
the tournament, campaign and world forms with the world placer, the groups, the people and the stories, the New
scenario dialog, the pickers and the map picker, with every key, message, field, dialog and file of this capability's
requirements unchanged and `EditorApp`'s constructor, command line and `app.ready` as before. No form SHALL be a
native widget outside the presenter's view, and the app SHALL have no hooks through which a form reaches the shared
state. The manual's editor screenshots, shot again, SHALL be the same as before the change (their generated ids
aside).

#### Scenario: The same pictures

- **WHEN** `docs/manual/screenshots.py --only editor-action editor-strength editor-object editor-folders map-painter
  map-levels scenario-placer legend-effects scenario-objectives scenario-difficulty tileset-editor editor-tournament
  editor-campaign editor-world` runs after the change
- **THEN** every SVG equals the committed one once its generated ids are normalised

#### Scenario: A map's form in the shell

- **WHEN** the Textual editor opens Night Alley from the tree
- **THEN** the Form tab shows the map form with its painter drawn from the presenter's view, the right column shows
  the map's checks and summary, and the tree's cursor is on Night Alley

#### Scenario: A map edit marks the tree

- **WHEN** a cell of Night Alley is painted in the Textual editor
- **THEN** Night Alley's node shows `*` and the title counts one unsaved file

#### Scenario: The highlight follows the presenter

- **WHEN** the Textual editor starts and `down` is pressed in the tree
- **THEN** the Textual tree's cursor is on the presenter's cursor node and the form shows that node's action

#### Scenario: A tileset from the presenter

- **WHEN** the Textual editor opens the tileset `dark` and selects `wood_table` in its tile list
- **THEN** every widget of the tileset form was mounted by the adapter from the presenter's view, and the scenario
  form, opened next on Dogs in the Alley, is drawn from the presenter's view too

#### Scenario: A drag on the placer in Textual

- **WHEN** the Textual editor has Dogs in the Alley open with "First in" selected, `z` is pressed, and the mouse goes
  down on the placer's cell (4, 1) and up on (6, 3)
- **THEN** both slots of side `players` have the zone `[4, 1, 6, 3]`, as before the change

#### Scenario: No native form left

- **WHEN** the Textual editor is running with Ashford's world form open
- **THEN** every widget under `#forms` was mounted by the adapter from the presenter's view, and `EditorApp` has no
  `show_problems`, `show_side`, `show_help`, `set_subtitle`, `tree_added`, `tree_removed`, `tree_cursor`, `opened` or
  `cleared` attribute

### Requirement: Fog in the map and scenario forms

The map form SHALL offer a "fog" field:
- its density, from 0 (no fog) to 1, in steps of 0.05;
- its colour (`#rrggbb`, empty for the default).

A density of 0 SHALL remove the map's `fog` key, and an empty colour SHALL leave `color` out.

The scenario form SHALL offer the same field, plus a choice between "as the map", "fog" and "no fog". "As the map"
leaves the key out, and "no fog" writes `"fog": false`.

Each field SHALL have its help as a tooltip.

#### Scenario: A foggy alley

- **WHEN** the author sets the alley map's fog density to 0.4 and saves
- **THEN** the map file has `"fog": {"density": 0.4}`, and setting it back to 0 and saving removes the key

#### Scenario: A clear night

- **WHEN** the author picks "no fog" on a scenario whose map has fog, and saves
- **THEN** the scenario file has `"fog": false`

### Requirement: The tree hidden for more room

The editor SHALL hide its left column (the tree and its buttons) on ctrl+b and show it on ctrl+b again, the forms taking
the room. The focus SHALL leave a hidden column for the form, and the tree's panel key SHALL show it and focus it.

#### Scenario: Hiding the tree

- **WHEN** the tree has the focus and ctrl+b is pressed
- **THEN** the left column is hidden, the focus is elsewhere, and ctrl+b shows it again

#### Scenario: Back by its panel key

- **WHEN** the left column is hidden and the tree's panel key is pressed
- **THEN** it is shown, the tree focused

### Requirement: The scenario form gives its room to the map

The scenario form's Figures column SHALL be 44 wide and its entry column 40. A body at least 108 wide SHALL put the
scenario's fields and its briefing on one row; a narrower one SHALL keep them one above the other.

#### Scenario: The fields beside the briefing

- **WHEN** the scenario form's body is 108 wide, then 107
- **THEN** the fields and the briefing share a row, then stand one above the other

### Requirement: Switching a creature in the scenario form

The scenario form SHALL show a `creature` choice for a preset or a wave fighter that is a creature, and not for a sheet,
a slot or an object. Picking another creature SHALL change only the entry's `creature`, as one undo step. A creature with
a larger footprint that can't stand on the entry's cell SHALL be refused with the reason, leaving the entry as it was. An
id the editor doesn't hold SHALL stay shown as its own choice.

#### Scenario: A dog becomes a wolf

- **WHEN** a guard dog preset with a cell and a side is selected and `wolf` is picked in its `creature` field
- **THEN** the entry's `creature` is `wolf`, its cell and side are unchanged, and one ctrl+z brings the guard dog back

#### Scenario: Too big for the cell

- **WHEN** a preset stands where a large creature's footprint would hit a blocking cell or another entry, and a large
  creature is picked
- **THEN** the form says why and the entry keeps its creature

#### Scenario: Not for a sheet or a slot

- **WHEN** a preset with a `sheet`, or a slot, is selected
- **THEN** the `creature` field is hidden

#### Scenario: An unknown creature

- **WHEN** a preset names a creature id the editor doesn't hold
- **THEN** the `creature` field shows that id as "(unknown)"

### Requirement: A count in the scenario form

The scenario form SHALL show a `count` field for a preset or a wave fighter that is a creature, and not for a sheet, a
slot or an object. A whole number above 1 SHALL be written as the entry's `count`, empty or 1 SHALL remove the key, each
change SHALL be one undo step, and a value the schema refuses SHALL show as a problem. The entry list SHALL show a
counted entry as its creature's name with "×" and the count, and later entries' labels SHALL be numbered as the fight
will number them.

#### Scenario: Six guard dogs

- **WHEN** a guard dog preset in a zone is selected and 6 is typed in its `count` field
- **THEN** the entry has `"count": 6` and the entry list shows "Guard dog ×6" with its zone

#### Scenario: Back to one

- **WHEN** the `count` field of that entry is emptied
- **THEN** the entry has no `count` key

#### Scenario: Not for a sheet

- **WHEN** a preset with a `sheet` is selected
- **THEN** the `count` field is hidden

#### Scenario: The next label

- **WHEN** a guard dog preset has `"count": 3` and another guard dog preset follows it
- **THEN** the second entry's label is "Guard dog 4"

#### Scenario: A count needs a zone

- **WHEN** a preset at 22,4 is given a count of 2
- **THEN** the form shows the schema's problem for that entry, and it clears when `z` marks a zone

### Requirement: Damage types in the editor

The step form of a `damage` step SHALL edit `type` and `also`; the object form, a hold and a map legend's effect SHALL
edit `damage_type` and `damage_also`; the sheet form and the creature form SHALL edit `resistant` and `immune`. Each
SHALL offer only accepted values and write only touched fields.

#### Scenario: A burning blade

- **WHEN** the user sets a damage step's type to slashing, adds an extra part of 1d4 fire, and saves
- **THEN** the step has `"type": "slashing", "also": [{"dice": "1d4", "type": "fire"}]`

#### Scenario: A resistant creature

- **WHEN** the user ticks `fire` under `immune` in the creature form and saves
- **THEN** the creature's entry has `"immune": ["fire"]`

### Requirement: A goal in the scenario form

The scenario form SHALL show a selected preset's or wave fighter's `goal` and set it in the placer like a zone: `a`
marks it (anchor, then the opposite corner) for the selected preset or wave fighter, and `A` clears it, removing the
key. The placer SHALL draw the selected entry's goal with its own mark, apart from its zone. Each edit SHALL be one
undo step. (`g` is the Glyphs panel's key.)

#### Scenario: Sending the platoon east

- **WHEN** a rifleman preset is selected and `a` marks 43,2 and 47,21 and the scenario is saved
- **THEN** the file's preset has `"goal": [43, 2, 47, 21]` and its `zone` is unchanged

#### Scenario: Clearing a goal

- **WHEN** a preset with a goal is selected and `A` is pressed
- **THEN** the preset has no `goal` key

### Requirement: Precision in the action and object forms

The object form SHALL edit `precision` as an integer from −5 to 5, and the action form SHALL for a burst (beside its
`aim_range`) or an action that already has one; 0 SHALL remove the key.

#### Scenario: A precise rifle

- **WHEN** the author sets precision 2 on the sniper rifle object and saves
- **THEN** the file has `"precision": 2` on it

#### Scenario: Back to zero

- **WHEN** the author sets an action's precision to 0 and saves
- **THEN** the action has no `precision` key

### Requirement: A loadout in the scenario form

The scenario form SHALL show `holding`, `pack` and `worn` fields for a preset or a wave fighter, and not for a slot or an
object. `holding` SHALL be a choice of the common objects with a blank that means the sheet's or creature's own; `pack`
and `worn` SHALL take common objects by name, comma separated, and empty SHALL mean the sheet's or creature's own. A
field's value SHALL be written as the entry's key as the object records, blank or empty SHALL remove the key, each change
SHALL be one undo step, a name that isn't an object SHALL write nothing, and a personal object already in the file SHALL
be kept by its name.

#### Scenario: Arming a wave

- **WHEN** a wave fighter is selected and "kitchen knife" is chosen in its `holding` field
- **THEN** the entry's `holding` is the common kitchen knife's record

#### Scenario: A pack by names

- **WHEN** a preset is selected and "bandage, painkillers" is typed in its `pack` field
- **THEN** the entry's `pack` is those two common objects' records

#### Scenario: Back to their own

- **WHEN** the `pack` field of that entry is emptied
- **THEN** the entry has no `pack` key

#### Scenario: Not an object yet

- **WHEN** "bandag" is typed in an entry's `worn` field
- **THEN** the entry's `worn` doesn't change

#### Scenario: One undo

- **WHEN** a `holding` is chosen and undo is pressed
- **THEN** the entry has no `holding` key

#### Scenario: A personal object kept

- **WHEN** a preset whose file gives it a `holding` that isn't a common object is opened, and saved with no change
- **THEN** the file's `holding` is unchanged, and the field shows the object's name

#### Scenario: Not for a slot

- **WHEN** a slot is selected
- **THEN** the `holding`, `pack` and `worn` fields are hidden

### Requirement: A push in the effects dialog

The legend entry's effects dialog SHALL edit each effect's `push`: a number of cells (empty for no push) and a
direction chosen among `n`, `ne`, `e`, `se`, `s`, `sw`, `w`, `nw`. The schema's messages (a push on a `shoved` effect,
an effect with nothing to do) SHALL show in the dialog and block applying it, as the dialog's other messages do. The
summary's line for the entry SHALL mention the push.

#### Scenario: A spring plate

- **WHEN** an `enter` effect is given a check of AGI against 7, push cells 2 and direction `s`, and the map is saved
- **THEN** the legend entry has `"effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 7}, "push": {"cells": 2,
  "dir": "s"}}]`

#### Scenario: Not on shoved

- **WHEN** an effect's `when` is `shoved` and push cells is set to 1
- **THEN** the dialog shows the schema's message and can't be applied

