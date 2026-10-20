## ADDED Requirements

### Requirement: Create a fighter

The editor SHALL create a fighter sheet from a name, a tier and a style:
- stats at the tier's budget, and initiative, HP and stamina as the character builder computes them;
- a fresh status and no own actions.

It SHALL refuse:
- an empty name;
- a name another sheet uses, in any case;
- a name whose file (`<fighters>/<slug>.json`) already exists.

The sheet SHALL appear in the tree, selected, at once. Its file SHALL be written only on save.

#### Scenario: New fighter saved

- **WHEN** the user creates "Dock Worker" (tier fit, style brawler) and saves
- **THEN** `data/fighters/dock_worker.json` exists, `R.load()` loads it, its stats sum to 33 and `lint_sheet` reports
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
- a fighter: "<name> copy" with its own file, the same stats and actions, and a fresh status;
- a creature: `<id>_copy` in the same file;
- an object: "<name> copy" in the same file;
- a tile: `<name>_copy` in the same tileset;
- a tileset: "<name> copy" in `<slug>_copy.json`.

Maps and scenarios SHALL copy as they do today. A taken name or file SHALL be numbered.

#### Scenario: Duplicate a creature

- **WHEN** the wolf is open, Copy is pressed and the editor saved
- **THEN** its file holds a template `wolf_copy` with the wolf's stats and actions

#### Scenario: Duplicate an object

- **WHEN** the brick is open and Copy is pressed
- **THEN** an unsaved object "brick copy" with the brick's tags and damage appears under Objects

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
- `range_mod` (rows of distance and to-hit modifier, empty = removed).

Every `schema.GameObject` field but `at` SHALL have a row, and only touched fields SHALL be written. New SHALL ask for a
name and a file, and refuse a name another object has, in any case.

The right panel SHALL show `balance.lint_object()`; ctrl+s SHALL refuse while a changed object has errors. Saving an
objects file SHALL write it in its own format, mirror it into the skill's `references/common_objects/` (unless
mirroring is off) and make the engine reread the common objects.

The scenario lint SHALL use the editor's in-memory objects, so a renamed or deleted object shows the scenarios'
"objects: unknown object" errors before saving.

#### Scenario: A new throwable

- **WHEN** the user creates "glass ashtray" with tags `light, throwable, breakable` and damage `1d4`, and saves
- **THEN** `data/common/objects/objects.json` and the mirror's copy both hold it, and `R.common_objects()` lists it

#### Scenario: Round trip

- **WHEN** every object is opened in turn without edits and ctrl+s is pressed
- **THEN** no file is marked unsaved and the objects file is byte for byte what it was

#### Scenario: Renaming an object a scenario uses

- **WHEN** the iron pipe is renamed "lead pipe"
- **THEN** "Dogs in the Alley"'s lint shows "objects: unknown object 'iron pipe'"

### Requirement: Objectives in the scenario form

The scenario form SHALL edit the scenario's `objectives` as an ordered list of rows. Each row SHALL have:
- `type` (last_side, defeat, survive, escape, reach, take, protect);
- `side`, chosen from the sides of the scenario's presets, slots and waves, or typed;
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

## MODIFIED Requirements

### Requirement: New, copy and delete

The system SHALL decide what New (button or ctrl+n), Copy and Delete act on from the highlighted tree node, else from
the open form: an action or a category; a fighter, a creature or their group; an object or the Objects group; a map, a
scenario or a tileset or its group; a tile in the tileset form. For actions it SHALL add a new action to the
highlighted owner (with the category of the highlighted category node, or of the action being edited), copy the open
action with a unique id, and delete it after confirmation. Every delete SHALL say it happens on save.

#### Scenario: New in a category

- **WHEN** the "grapple" node of the common pool is highlighted and ctrl+n is pressed
- **THEN** a new action with category grapple is added to that file

#### Scenario: New with the Fighters group highlighted

- **WHEN** the Fighters group is highlighted and ctrl+n is pressed
- **THEN** the new-fighter dialog opens

#### Scenario: Copy on a creature

- **WHEN** the wolf is open in the creature form and Copy is pressed
- **THEN** a creature `wolf_copy` is added, and no action is copied

### Requirement: Glyph palette and legend editing

The map form SHALL list the floor `.` and every legend glyph with its name as a palette to pick the painting glyph
from. It SHALL edit each legend entry's glyph, name, tags, blocks, cost (empty = 1, removed) and opaque (unset = as
blocks, true, false), and add and remove entries. A "more…" control per entry (labelled with its number of effects)
SHALL open a dialog for its `effects`, `spent_name`, `light` and `light_color`:
- each effect: `when`, an optional check (stat and DC), conditions, damage, text, once and avoid text;
- the schema's messages shown in the dialog, which can't be applied while any shows.

The summary SHALL list the effects, one line per entry.

A glyph SHALL be one printable non-space character no other entry uses. Changing an entry's glyph SHALL rewrite its
cells; removing an entry whose glyph appears in the rows SHALL ask first and turn those cells into `.`. Untouched legend
fields SHALL be written back as they were loaded; unchecking blocks SHALL remove the key.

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

#### Scenario: Broken glass

- **WHEN** a new entry "broken glass" gets the effect `when` enter, damage `1d4`, text "steps on broken glass", and is
  applied
- **THEN** the legend entry has `"effects": [{"when": "enter", "damage": "1d4", "text": "steps on broken glass"}]`
  and ctrl+z removes it again

#### Scenario: Light without a radius

- **WHEN** a `light_color` is set in the dialog with no `light`
- **THEN** the dialog shows "light_color needs a light" and Apply is refused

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

### Requirement: Common files are mirrored

The system SHALL also write each saved common actions file into the mirror folder (the skill's
`references/common_actions/`) and each saved common objects file into its sibling `references/common_objects/`,
unless mirroring is off. It SHALL make the engine reread the common folders after saving, and SHALL remove a mirrored
file whose source was deleted.

#### Scenario: Mirror on save

- **WHEN** a common actions file is saved
- **THEN** the same text is written to the mirror folder

#### Scenario: Objects mirrored

- **WHEN** the objects file is saved after an edit
- **THEN** the same text is written to `references/common_objects/objects.json`

### Requirement: Placing a scenario's entries on its map

The scenario form SHALL draw the scenario's map with the editor's tileset:
- presets as fighter labels, slots as `S1`, `S2`…, and objects by the tileset's object rules;
- slot zones shaded;
- the selected wave's fighters, and the zone of the selected objective or trigger.

It SHALL draw the whole map whenever its 2 x width by height cells fit the placer, and the overview only when they
don't.

On the placer:
- `f`, `s` and `o` SHALL add a preset (to the selected wave when one is selected), a slot or an object on the cursor
  cell, and `w` SHALL add a wave;
- Enter or a click SHALL move the selected entry there;
- `z` SHALL mark the zone of the selected slot (for every slot of its side), objective, trigger or wave fighter;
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
