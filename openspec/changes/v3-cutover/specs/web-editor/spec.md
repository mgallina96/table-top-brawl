## MODIFIED Requirements

### Requirement: The editor in the browser

`uv run editor` SHALL serve the editor to a browser tab through the web host, with every flag of `editor` (the
folders, `--mirror`, `--no-mirror`, `--tiles`, `--open`, `--setting`) and `--port`, `--lan` and `--no-browser` (the
`web-app` capability), on a free port unless `--port` is given, and open the browser unless `--no-browser`. Its first
screen SHALL be: the header "Brawl editor" with the active setting, the tree focused with Common actions expanded and
the first action by category and id open in the form, the right column, the footer. `--open world:NAME[/ID]` SHALL
open that world's form, at its place, entry or NPC when an id is given, with a warning for a world or an id it
doesn't have. ctrl+q SHALL end the program (asking first when something is unsaved), the tab SHALL show that it
ended, and the process SHALL exit.

#### Scenario: The first action in a tab

- **WHEN** `editor --no-browser --port 8767` runs on the fixture data and a client connects at 200×50
- **THEN** the first screen shows the tree focused with "Records (t)" on its border, the action `brace` (the first of
  the common file by category and id) open in the Form tab, and the tabs reading "Form (F)" and "JSON (n)"

#### Scenario: Quitting with nothing unsaved

- **WHEN** nothing has been edited and ctrl+q is pressed in the tab
- **THEN** the program ends with no question, the client shows that it ended and the process exits with status 0

#### Scenario: A world opened from the command line

- **WHEN** `editor --no-browser --open world:Ashford/anchor` runs on the fixture data and a client connects
- **THEN** the Form tab shows Ashford's world form with the place `anchor` (The Anchor) selected in its details, and
  the tree's cursor is on Ashford

### Requirement: The record half drawn as Textual draws it

For an action, a sheet, a creature and an object open, at 200×50, 160×50 and 120×40, every component's rectangle SHALL
equal the region the Textual editor gave the widget of the same id, as frozen in `tests/__snapshots__/` before Textual
was removed. At 200×50 the renderer's cells SHALL equal the frozen cells of the Textual editor's screen for: the
haymaker (Basics, Roll and Area open, its On success list), Pete Rammer's sheet with a fixed rating, a creature, the
katana, the tree with folders as the `editor-folders` shot has it, the New fighter dialog, a delete's question, the
attacker choice open and a warning toast. On the JSON tab every cell but the text's SHALL be equal, and in the browser
each character of the text SHALL sit on its cell of the region.

#### Scenario: The haymaker cell for cell

- **WHEN** the haymaker is open at 200×50 with its figures done, drawn by the renderer
- **THEN** every cell equals the frozen one (character, colours, bold, italic, underline, strike)

#### Scenario: The JSON on the grid

- **WHEN** the jab's JSON is shown in Chromium at 200×50
- **THEN** the region's border, tab and Apply bar equal the frozen cells, and the first character of each of the
  text's first ten lines is at the left edge of the region's cell for that row

### Requirement: The map side drawn as Textual draws it

For the map form (Night Alley; the Two Level Loft on its mezzanine), the tileset form (`dark` with `wood_table`
selected), the scenario form (Dogs in the Alley with a slot selected; Wolves in the Park with an objective selected),
the tournament form (the Back Alley Cup), the campaign form (Fixture Night on its second step) and the world form
(Ashford on its region map), at 200×50, 160×50 and 120×40, every component's rectangle SHALL equal the region the
Textual editor gave the widget of the same id, as frozen in `tests/__snapshots__/` before Textual was removed. At
200×50 the renderer's cells SHALL equal the frozen cells of the Textual editor's screen for each of those forms, the
legend dialog of The Bar's pressure plate, the New map dialog, a picker with a dimmed option, the map picker in zone
mode with an anchor, and the scenario form with its difficulty fixed (the worker's result set); the briefing's text
aside, as the JSON tab's is.

#### Scenario: Night Alley cell for cell

- **WHEN** Night Alley is open at 200×50 with `#` selected and an outline's anchor on (2, 2) and the cursor on (4, 4),
  drawn by the renderer
- **THEN** every cell equals the frozen one (character, colours, bold, italic, underline, strike), the outline's
  preview included

#### Scenario: The tileset at three sizes

- **WHEN** `dark` is open with `wood_table` selected and is laid out at 200×50, 160×50 and 120×40
- **THEN** at each size the tile list's, the tile's fields' and the preview strip's rectangles equal the frozen
  regions of `ts-tiles`, its tile fields and its preview

#### Scenario: The scenario beside or above

- **WHEN** Dogs in the Alley is laid out at 200×50 and at 120×40
- **THEN** the placer's and the entry list's rectangles equal the frozen ones at each size: beside each other at
  200×50, and at 120×40 as Textual laid them out

## REMOVED Requirements

### Requirement: The editor's records at parity

**Reason**: Parity was the gate for leaving Textual; the cut-over closes it, and the Textual editor and the Textual
half of `tests/bench_ui.py --editor` are gone.

**Migration**: The cells are held by the frozen references (`The record half drawn as Textual draws it`), the browser
by the records' smoke test (`web-app`: A browser smoke test per screen), and the speed by `tests/bench_ui.py
--editor`'s web rows against the Textual figures kept in `docs/dev/web.md`.

### Requirement: Maps and tilesets at parity

**Reason**: As for the records: the gate `web-editor-maps` (wave 7a) set for the maps and tilesets closed at the
cut-over.

**Migration**: Their cells by the frozen references (`The map side drawn as Textual draws it`), the browser by the
painter's smoke test, the speed by `tests/bench_ui.py --editor`'s web rows.

### Requirement: The whole editor at parity

**Reason**: As for the records: the gate `web-editor-scenarios` (wave 7b) set for the rest of the map side closed at
the cut-over.

**Migration**: The map side's cells by the frozen references (`The map side drawn as Textual draws it`), the browser by
the placer's smoke test, the speed by `tests/bench_ui.py --editor`'s web rows.
