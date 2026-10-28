## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Folders in the tree

The editor SHALL load fighters, maps, scenarios, tournaments and tilesets from their folder and every subfolder
(hidden ones skipped), and SHALL show each subfolder as a folder node under its kind's group, nested as on disk,
folders first (by name, any case) and then the records. A folder node SHALL show its name and how many records it
holds, its subfolders included. An empty folder on disk SHALL be shown. Common actions, objects and creatures (files
holding lists) SHALL keep their tree as it is.

#### Scenario: A sheet in a subfolder

- **WHEN** `data/fighters/act_one/<uuid>.json` holds Aida Grassi
- **THEN** the Fighters group has a folder "act_one" with Aida Grassi in it, and her form edits and saves that file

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
