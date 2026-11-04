# web-editor Specification

## Purpose
TBD - created by archiving change web-editor-records. Update Purpose after archive.
## Requirements
### Requirement: The editor in the browser

`uv run editor --web` SHALL serve the editor to a browser tab through the web host, with every flag of `editor`
(the folders, `--mirror`, `--no-mirror`, `--tiles`, `--open`, `--setting`) and `--port`, `--lan` and `--no-browser`
as `fight --web` has them, on a free port unless `--port` is given, and open the browser unless `--no-browser`. Its
first screen SHALL be the Textual editor's: the header "Brawl editor" with the active setting, the tree focused with
Common actions expanded and the first action by category and id open in the form, the right column, the footer.
ctrl+q SHALL end the program (asking first when something is unsaved) and the tab SHALL show that it ended.

#### Scenario: The first action in a tab

- **WHEN** `editor --web --no-browser --port 8767` runs on the fixture data and a client connects at 200×50
- **THEN** the first screen shows the tree focused with "Records (t)" on its border, the action `brace` (the first of
  the common file by category and id) open in the Form tab, and the tabs reading "Form (F)" and "JSON (n)"

#### Scenario: Quitting with nothing unsaved

- **WHEN** nothing has been edited and ctrl+q is pressed in the tab
- **THEN** the program ends with no question and the client shows that it ended

### Requirement: The kinds not in the web version yet

The browser's tree SHALL show every group the Textual editor shows (Common actions, Creatures, Fighters, Objects,
Maps, Scenarios, Tournaments, Campaigns, Worlds, Tilesets) with their folders and counts. Highlighting a map,
scenario, tileset, tournament, campaign or world SHALL show, in the Form and JSON tabs, "<Kinds> aren't in the web
version yet: run `uv run editor` for them" (Maps, Scenarios, Tilesets, Tournaments, Campaigns, Worlds), leave the right
column empty and notify nothing. New, Copy, Delete and Export whose target is one of those kinds SHALL notify "<Verb>
<kind> isn't in the web version yet: run `uv run editor` for it" and change nothing. The tree's own operations
(Folder, Rename, Delete of a folder, `m`, Esc, Move) SHALL work on every kind. `--open` SHALL notify "--open isn't in
the web version yet: run `uv run editor` for it" and the editor SHALL start as without it.

#### Scenario: A map not here yet

- **WHEN** the tree's cursor moves onto Night Alley under Maps
- **THEN** the Form tab reads "Maps aren't in the web version yet: run `uv run editor` for them", the right column is
  empty and no notification was shown

#### Scenario: New map not here yet

- **WHEN** the Maps group is highlighted and ctrl+n is pressed
- **THEN** a notification says "New map isn't in the web version yet: run `uv run editor` for it" and the tree has
  the same maps as before

#### Scenario: A map moved in the browser

- **WHEN** a folder `city` is made with Folder on the Maps group, Night Alley is highlighted, Move is pressed, `city`
  is picked and ctrl+s is pressed
- **THEN** `maps/city/alley.json` exists, `maps/alley.json` doesn't, and every scenario that named `alley.json` names
  `city/alley.json`

### Requirement: The tree as Textual's

The browser's tree SHALL be the Textual editor's: the same nodes in the same order (each owner's actions by category,
then id; folders first, by name, with their counts; `*` on unsaved records, `●` on marked ones), the same keys as
Textual's `Tree` (`up`, `down`, `enter`, `space`, and the rest of `Tree.BINDINGS`), a click moving the cursor and a
click on a node's arrow opening or closing it. Moving the cursor SHALL open the record under it, a category or group
node SHALL keep the open form and tell New, Copy and Delete what they act on, and a rebuild after an edit (a renamed
action, a new record) SHALL keep the cursor and the open nodes.

#### Scenario: Down onto a fighter

- **WHEN** the Fighters group is open in the browser and the cursor moves down onto Pete Rammer
- **THEN** the Form tab shows the sheet form with its info line first, the sub-title reads "sheet: Pete Rammer" and
  the figures read "Strength: fighting the ladder..."

#### Scenario: A renamed action stays under the cursor

- **WHEN** the jab is open and its `id` field is changed to `quick_jab`
- **THEN** the tree shows `quick_jab` under the strike category with the cursor on it and the strike category still
  open

### Requirement: The forms generated from the fields

The browser's action, sheet, creature and object forms SHALL be built from the same field specs as the Textual
editor's (`SECTIONS`, `SHEET_SECTIONS`, `CREATURE_SECTIONS`, `OBJECT_SECTIONS`): a collapsible section per title in
order, open and closed as in Textual (an action's Basics, Roll and Area open; a character's every section but Reasons),
a row per field with its label and the components of its kind (a text or integer field, a tick, a choice, small boxes,
ticks in a grid, condition rows), its help in the help line when it has the focus and as a tooltip when hovered. An
edit SHALL change the record exactly as the same edit does in Textual, through the same code; loading a record SHALL
change nothing.

#### Scenario: A cost typed

- **WHEN** the haymaker is open and its `cost` field is set to "4"
- **THEN** the haymaker's `cost` is 4, the common file's node shows `*`, and the title reads "Brawl editor (1 unsaved
  file)" with the setting

#### Scenario: Browsing changes nothing

- **WHEN** every action, fighter, creature and object of the fixture data is opened in turn in the browser
- **THEN** no file is unsaved

#### Scenario: A field's help

- **WHEN** the `cost` field of the haymaker takes the focus
- **THEN** the help line reads "cost" in bold followed by the field's help text from its spec

### Requirement: Step lists in the browser

An action's five step lists (Before the roll, Always (hit or miss), On success (a hit), On a crit, On a miss) SHALL be
drawn as in Textual: a block per step titled with what it does, its `x`, a row per param, the margin row only where a
roll decides, and a "+ step" choice offering the step types that list and action allow. Adding a step SHALL put it
where the engine plays it, removing one SHALL keep its values for adding it back, and a list left empty SHALL be
removed from the action.

#### Scenario: A push for the jab

- **WHEN** the jab is open and push is picked in the On success list's "+ step"
- **THEN** the jab's `on_hit` ends with `{"step": "push", "cells": 1}` and a push block is the list's last

#### Scenario: No margin on a miss

- **WHEN** the haymaker is open
- **THEN** its On a miss condition block has no margin row and its On success condition block has one holding 3

### Requirement: The JSON tab in the browser

The JSON tab SHALL show the open record's JSON as the Textual editor's does (an action whole, a character without its
actions and a leftover `current_status`, an object) in a text the browser edits itself, and Apply JSON SHALL apply
the text the server holds, which the client's edits keep up to date. Esc in the text SHALL move the focus to the tree,
and ctrl+s, ctrl+e, ctrl+q and ctrl+n (with its second key) SHALL reach the server from inside it. An invalid text
SHALL notify "invalid JSON: <the parser's message>" and change nothing.

#### Scenario: A cost through the JSON

- **WHEN** the jab's JSON is edited in the browser so that `"cost": 1` reads `"cost": 2` and Apply JSON is pressed
- **THEN** the jab's `cost` is 2, its form shows 2, and the common file is unsaved

#### Scenario: Esc leaves the text

- **WHEN** the JSON text has the focus in the browser and Esc is pressed, then `F`
- **THEN** after Esc the tree has the focus and the text is unchanged; after `F` the Form tab shows with the form
  focused

### Requirement: The checks and the figures in the browser

The right column SHALL show, for an action, the attacker and defender choices, the checks (errors and warnings) and
the balance figures; for a sheet or a creature the checks and the strength rating; for an object the checks and its
summary; each as the Textual editor computes and draws it, the figures and the rating worked out on a worker after
the 0.2 s pause of an edit, a result for an older edit dropped, and the rating's progress shown as each rung finishes.

#### Scenario: The haymaker's figures

- **WHEN** the haymaker is opened and its figures' worker finishes
- **THEN** the right column shows the figures for the haymaker against the default defender, as `render_stats()`
  draws them

#### Scenario: The ladder's progress

- **WHEN** Pete Rammer is opened and the rating's worker posts its first rung as level 1 won 50% of the time
- **THEN** the figures read "Strength: fighting the ladder... level 1: 50%" before the rating's result arrives

#### Scenario: A stale result dropped

- **WHEN** the haymaker's figures' worker is still running and the `cost` field is changed
- **THEN** the first worker's result is never shown and the figures shown are those of the new cost

### Requirement: New, Copy, Delete and Export in the browser

New (the button, ctrl+n or its second key), Copy, Delete and Export SHALL act in the browser as in the Textual editor
on actions, fighters, creatures and objects, asking in the same dialogs (New fighter: a name, a tier and a style; New
creature: an id, a name, a creature type and a file; New object: a name and a file; Export: a name and a folder), a
refused value said in the dialog, and every delete confirmed first with "(Nothing is deleted until ctrl+s.)" or, for
an inherited record, "Hide <name> in this setting? (Nothing changes until ctrl+s.)".

#### Scenario: A new fighter

- **WHEN** the Fighters group is highlighted, ctrl+n is pressed, "Mara Voss" is typed as the name and Create is pressed
- **THEN** Mara Voss is in the tree marked unsaved with her sheet form open, and no file is written before ctrl+s

#### Scenario: A taken name

- **WHEN** the New fighter dialog is given the name "pete rammer"
- **THEN** the dialog says "Pete Rammer already has that name." and stays open

#### Scenario: A delete asks

- **WHEN** Pete Rammer is open and Delete is pressed
- **THEN** a question starting "Delete Pete Rammer (pete_rammer.json)?" and ending "(Nothing is deleted until
  ctrl+s.)" is shown with the buttons Delete and Cancel, and after Cancel he is still in the tree

### Requirement: Saving and quitting in the browser

ctrl+s in the browser SHALL save as the Textual editor saves: every changed file in its own format, the deleted
ones removed, the folders made and the moved files moved, the mirrors written, refused with the first errors listed
while any changed record has one, "Nothing to save" when nothing changed. ctrl+q with unsaved changes SHALL ask "Unsaved
changes in <files>. Quit anyway?" with "Discard and quit".

#### Scenario: A duplicate id refused

- **WHEN** the jab's `id` is changed to `haymaker` and ctrl+s is pressed
- **THEN** an error notification starting "Not saved, fix first:" names the duplicate id and the common file is not
  written

#### Scenario: Unsaved, then quit

- **WHEN** the haymaker's `cost` is changed and ctrl+q is pressed
- **THEN** the question names the common file, and after Cancel the editor is still open with the change

### Requirement: The editor's keys in the browser

The editor's keys SHALL work in the browser as in the terminal: the panel keys `t`, `F`, `n` and `i` whenever no text
field has the focus (a key whose panel the open record lacks toasting "No <panel> for this record"), Esc leaving a
text field for the panel that holds it or the tree, the tree's `m` and Esc, and ctrl+s, ctrl+n with its second key,
ctrl+e and ctrl+q. The client SHALL keep the browser from acting on ctrl+s, ctrl+e and ctrl+q while they are bound.

#### Scenario: From a field to the tree

- **WHEN** an action is open, its `name` field has the focus and Esc then `t` are pressed in the browser
- **THEN** after Esc the action form has the focus, after `t` the tree has it, and the field's text is unchanged

#### Scenario: Export stays in the page

- **WHEN** a fighter is open in Chromium and ctrl+e is pressed
- **THEN** the browser's address bar doesn't take the focus and the Export dialog opens

### Requirement: The record half drawn as Textual draws it

For an action, a sheet, a creature and an object open, at 200×50, 160×50 and 120×40, every component's rectangle SHALL
equal the region the Textual editor gives the widget of the same id. At 200×50 the renderer's cells SHALL equal the
Textual editor's screen cell for cell for: the haymaker (Basics, Roll and Area open, its On success list), Pete
Rammer's sheet with a fixed rating, a creature, the katana, the tree with folders as the `editor-folders` shot has
it, the New fighter dialog, a delete's question, the attacker choice open and a warning toast. On the JSON tab every
cell but the text's SHALL be equal, and in the browser each character of the text SHALL sit on its cell of the
region.

#### Scenario: The haymaker cell for cell

- **WHEN** the haymaker is open at 200×50 with its figures done, drawn by the renderer and by the Textual editor
- **THEN** every cell is equal (character, colours, bold, italic, underline, strike)

#### Scenario: The JSON on the grid

- **WHEN** the jab's JSON is shown in Chromium at 200×50
- **THEN** the region's border, tab and Apply bar equal Textual's cells, and the first character of each of the text's
  first ten lines is at the left edge of the region's cell for that row

### Requirement: The editor's records at parity

The editor's record half SHALL be at parity in the browser: its cells equal Textual's (the requirement above), its
behaviour that of its tests on the presenter harness (at least as many as its `tui_editor` tests before this change,
counted per file), a browser smoke test driving it with keys and the mouse, a side-by-side page of its screens signed
off by the user, and its speed within the roadmap's budget against the Textual editor. `tests/bench_ui.py --editor`
SHALL print, median and p95, for Textual and the web: start-up to the first form painted, the tree's cursor to the
next record's form, a character typed in a field, a section opened, the largest sheet opened, the Form tab to the
JSON tab. No test SHALL assert the timings.

#### Scenario: Keys and a click in Chromium

- **WHEN** the web editor is open in Chromium (Playwright), `down` is pressed in the tree, the Roll section's title is
  clicked and `t` is pressed
- **THEN** the next paints show the next action's form, its Roll section closed, and the tree focused

#### Scenario: The editor's rows

- **WHEN** `uv run python tests/bench_ui.py --editor` runs with Chromium available
- **THEN** it prints a row each for the start-up, the tree's cursor, a typed character, a section, the largest sheet
  and the tab switch, for Textual and for the web

### Requirement: No Textual in the web editor

The web editor SHALL load no `textual` module: importing the web host and `fights.present.editor`, loading the
fixture data's records and running an editor session leave `sys.modules` without one.

#### Scenario: A fresh interpreter edits a record

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.editor`, runs an editor session on the fixture
  data, sets the haymaker's `cost` to 4 and saves into a temporary copy
- **THEN** the saved common file has the haymaker's `cost` 4 and no module whose name starts with `textual` is in
  `sys.modules`

