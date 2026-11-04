## MODIFIED Requirements

### Requirement: The editor's keys in the browser

The editor's keys SHALL work in the browser as in the terminal: the panel keys `t`, `F`, `n` and `i`, and on a map or
a tileset `M` (the painter), `g` (the glyphs), `T` (the tiles) and `R` (the tile's rules) whenever no text field has
the focus (a key whose panel the open record lacks toasting "No <panel> for this record"), Esc leaving a text field
for the panel that holds it or the tree, the tree's `m` and Esc, ctrl+z and ctrl+y on a map or a tileset, the
painter's own keys, and ctrl+s, ctrl+n with its second key, ctrl+e and ctrl+q. The client SHALL keep the browser from
acting on ctrl+s, ctrl+e, ctrl+q, ctrl+z and ctrl+y while they are bound and the focus is not in a text the client
edits.

#### Scenario: From a field to the tree

- **WHEN** an action is open, its `name` field has the focus and Esc then `t` are pressed in the browser
- **THEN** after Esc the action form has the focus, after `t` the tree has it, and the field's text is unchanged

#### Scenario: Export stays in the page

- **WHEN** a fighter is open in Chromium and ctrl+e is pressed
- **THEN** the browser's address bar doesn't take the focus and the Export dialog opens

#### Scenario: The painter after a field

- **WHEN** Night Alley is open, its `name` field has the focus, and Esc, `M`, `right` are pressed in the browser
- **THEN** the painter has the focus with its cursor one cell east of where it was, and the map's name is unchanged

#### Scenario: Undo stays in the page

- **WHEN** a cell of Night Alley has been painted in Chromium and ctrl+z is pressed with the painter focused
- **THEN** the browser does nothing of its own, the cell is back as it was, and the map is no longer unsaved

### Requirement: The kinds not in the web version yet

The browser's tree SHALL show every group the Textual editor shows (Common actions, Creatures, Fighters, Objects,
Maps, Scenarios, Tournaments, Campaigns, Worlds, Tilesets) with their folders and counts. Maps and tilesets SHALL open
in the browser (the requirements below). Highlighting a scenario, tournament, campaign or world SHALL show, in the
Form and JSON tabs, "<Kinds> aren't in the web version yet: run `uv run editor` for them" (Scenarios, Tournaments,
Campaigns, Worlds), leave the right column empty and notify nothing. New, Copy, Delete and Export whose target is one
of those kinds SHALL notify "<Verb> <kind> isn't in the web version yet: run `uv run editor` for it" and change
nothing. The tree's own operations (Folder, Rename, Delete of a folder, `m`, Esc, Move) SHALL work on every kind.
`--open` SHALL notify "--open isn't in the web version yet: run `uv run editor` for it" and the editor SHALL start as
without it.

#### Scenario: A scenario not here yet

- **WHEN** the tree's cursor moves onto Dogs in the Alley under Scenarios
- **THEN** the Form tab reads "Scenarios aren't in the web version yet: run `uv run editor` for them", the right
  column is empty and no notification was shown

#### Scenario: New scenario not here yet

- **WHEN** the Scenarios group is highlighted and ctrl+n is pressed
- **THEN** a notification says "New scenario isn't in the web version yet: run `uv run editor` for it" and the tree
  has the same scenarios as before

#### Scenario: A map moved in the browser

- **WHEN** a folder `city` is made with Folder on the Maps group, Night Alley is highlighted, Move is pressed, `city`
  is picked and ctrl+s is pressed
- **THEN** `maps/city/alley.json` exists, `maps/alley.json` doesn't, and every scenario that named `alley.json` names
  `city/alley.json`

### Requirement: No Textual in the web editor

An editor session without Textual SHALL load no `textual` module: importing the web host and the editor's presenter
package (`fights.present.editor`), loading the fixture data's records and running a session that edits a record of
every kind the browser opens.

#### Scenario: A fresh interpreter edits a record

- **WHEN** a fresh Python imports `fights.web.host` and `fights.present.editor`, runs an editor session on the fixture
  data, sets the haymaker's `cost` to 4 and saves into a temporary copy
- **THEN** the saved common file has the haymaker's `cost` 4 and no module whose name starts with `textual` is in
  `sys.modules`

#### Scenario: A fresh interpreter paints a map

- **WHEN** a fresh Python runs an editor session on a temporary copy of the fixture data, opens Night Alley, selects
  `#` in the palette, paints it on (2, 2) with `space`, and saves
- **THEN** `maps/alley.json`'s row 2 has `#` at column 2, and no module whose name starts with `textual` is in
  `sys.modules`

## ADDED Requirements

### Requirement: Maps in the browser

Opening a map in the browser SHALL show the Textual editor's map form, built by the same code: the name, tags, width,
height and dark fields, the status line, the layer bar on an overworld map, the level bar, the painter, the palette
and the legend panel. The painter SHALL answer the keys it answers in Textual (`MapView`'s, and `space`, `enter`,
`escape`, `r`, `o`, `minus`, `e`, the digits on the risk layer, `<` and `>`), a click SHALL paint the clicked cell, a
drag SHALL paint nothing more than its click, and every stroke SHALL be one undo step of ctrl+z and ctrl+y. A width
or height SHALL apply on Enter, cropping or adding floor as in Textual.

#### Scenario: An outline on Night Alley

- **WHEN** Night Alley is open with `#` selected in the palette, the painter's cursor is put on (2, 2), `o` is
  pressed, the cursor is put on (4, 4) and `o` is pressed again
- **THEN** rows 2, 3 and 4 read `###`, `#.#` and `###` from column 2, Night Alley's node shows `*`, and between the two
  presses the status line read "outline from 2,2: o again to apply, Esc to drop"

#### Scenario: Undo and redo of a fill

- **WHEN** a fill (`r`, `r`) from (5, 6) to (7, 7) with `#` is applied on Night Alley, then ctrl+z, then ctrl+y
- **THEN** after ctrl+z the rows are as before the fill and the map isn't unsaved; after ctrl+y the six cells are `#`

#### Scenario: The eyedropper

- **WHEN** the painter's cursor is on (1, 1) of Night Alley and `e` is pressed
- **THEN** the selected glyph is `t`, the palette's highlight is on "the trash bags", and the legend panel shows its
  cost 2

#### Scenario: A click paints

- **WHEN** `#` is selected and the mouse clicks the painter's cell (6, 4) in the browser
- **THEN** row 4 of Night Alley has `#` at column 6 and the cursor is on (6, 4)

### Requirement: The palette and the legend in the browser

The palette SHALL list the open map's legend entries as Textual's does (glyph in its tile's look, name), highlighting
one SHALL select its glyph for the painter and show it in the legend panel (glyph, name, tags, cost, sight, cover,
blocks, hidden, slide, soft, tile, levels, `more…`, the note), and every field SHALL change the entry as the same
field does in Textual, through the same checks (a taken glyph, a hidden entry that doesn't look like floor, open
air refused where the engine refuses it). `more…` SHALL open the legend dialog of the entry's effects, spent name and
light, applied as one undo step. `+ add feature` SHALL add an entry on the first free glyph of `NEW_GLYPHS`.

#### Scenario: A cost changed

- **WHEN** the trash bags (`t`, cost 2) of Night Alley are selected in the palette and the legend panel's cost is set
  to "3", then emptied
- **THEN** after "3" the entry's `cost` is 3; after emptying it the entry has no `cost` key

#### Scenario: A taken glyph

- **WHEN** the trash bags' glyph is changed to `#` in the legend panel
- **THEN** an error says "`#` is already \"the wall\"", the glyph field reads `t` again and the rows are unchanged

#### Scenario: The pressure plate's effects

- **WHEN** The Bar is open, the pressure plate `p` is selected and `more…` is pressed
- **THEN** the legend dialog shows one effect row (when `enter`, once, an AGI check of dc 7, damage 1d6, the condition
  prone) and the spent name "a sprung trap", and Cancel leaves the map unsaved count as it was

### Requirement: Layers and levels in the browser

On an overworld map the layer bar SHALL switch the painter between the cells, the risk digits and the areas, each
painted, shown and checked as in Textual (the risk as a heat, the areas tinted with their legend and encounter
tables, the map's default encounter table). On a map with levels, the level bar SHALL show the ground and each level
by name, select the level the painter shows (as `<` and `>` do), and add, rename, move and remove levels as one undo
step each, the level below faint through open air as in Textual.

#### Scenario: A risk digit

- **WHEN** Ashford Region (16×10, no risk yet) is open, the risk layer is chosen, the cursor is put on (2, 2) and `3`
  is pressed
- **THEN** the map's `risk` is ten rows of sixteen characters, `.` but for `3` at column 2 of row 2, and the status
  line starts "risk 30%"

#### Scenario: A level added

- **WHEN** the Two Level Loft (the bar floor and the mezzanine) is open and the level bar's `+` is pressed
- **THEN** its `levels` ends with "Level 2", every cell of it open air, and the painter shows Level 2

### Requirement: Tilesets in the browser

Opening a tileset SHALL show the Textual editor's tileset form: the name, floor, legend sample and braille fields,
the preview strip, the tile list with New, Copy, Rename and Delete, the selected tile's fields with a swatch beside
each colour, and the default rules, object rules and colours in their collapsible sections; each edit SHALL change the
tileset as in Textual, through the same checks, as one undo step, and the preview and the open maps' tiles SHALL
follow.

#### Scenario: A table's colour

- **WHEN** the tileset `dark` is open, `wood_table` is selected in the tile list and its `fg` is set to "#aa5500"
- **THEN** `tiles.wood_table.fg` is "#aa5500", the swatch beside the field shows that colour, the preview strip draws
  the wooden table in it, and `dark`'s node shows `*`

#### Scenario: A tile's glyph is two characters

- **WHEN** the `wood_table` tile's glyph field holds two characters and a third is typed
- **THEN** the field still holds two characters, as Textual's `max_length=2` field does

### Requirement: New, Copy, Delete and Export of maps and tilesets in the browser

New, Copy, Delete and Export SHALL act in the browser as in the Textual editor on maps, tilesets and tiles, asking in
the same dialogs (New map: a name, a width, a height and walls around; New tileset and New tile: a name), a refused
value said in the dialog, and a delete confirmed first with the question naming what uses the record, as Textual's
does (the scenarios and saved fights on a map).

#### Scenario: A new map

- **WHEN** the Maps group is highlighted, ctrl+n is pressed, "Back Lot" is typed as the name with the width and height
  left at 20 and 15 and walls around ticked, and Create is pressed
- **THEN** Back Lot is in the tree marked unsaved with its form open, 20×15 with walls around, and no file is written
  before ctrl+s

#### Scenario: A map too small for walls

- **WHEN** the New map dialog is given the width 2 with walls around ticked
- **THEN** the dialog says "Walls around need at least 3x3." and stays open

#### Scenario: A map a scenario uses

- **WHEN** Night Alley is open and Delete is pressed
- **THEN** the question "Delete the map 'Night Alley' (alley.json)? Dogs in the Alley names it: its lint will show
  the error. (Nothing is deleted until ctrl+s.)" is shown with the buttons Delete and Cancel, and after Cancel Night Alley is still in the tree

### Requirement: The map side drawn as Textual draws it

Every component's rectangle SHALL equal the region the Textual editor gives the widget of the same id, for the map
form (Night Alley; the Two Level Loft on its mezzanine) and the tileset form (`dark` with `wood_table` selected), at
200×50, 160×50 and 120×40. At 200×50 the renderer's cells SHALL equal the Textual editor's screen cell for cell for
each of those forms, the legend dialog of The Bar's pressure plate and the New map dialog.

#### Scenario: Night Alley cell for cell

- **WHEN** Night Alley is open at 200×50 with `#` selected and an outline's anchor on (2, 2) and the cursor on (4, 4),
  drawn by the renderer and by the Textual editor
- **THEN** every cell is equal (character, colours, bold, italic, underline, strike), the outline's preview included

#### Scenario: The tileset at three sizes

- **WHEN** `dark` is open with `wood_table` selected and is laid out at 200×50, 160×50 and 120×40
- **THEN** at each size the tile list's, the tile's fields' and the preview strip's rectangles equal the regions the
  Textual editor gives `ts-tiles`, its tile fields and its preview

### Requirement: Maps and tilesets at parity

The editor's maps and tilesets SHALL be at parity in the browser, as wave 6's record half is: their cells equal
Textual's (the requirement above), their behaviour that of their tests on the presenter harness (at least as many as
their `tui_editor` tests before this change, counted per file: 76 of them move), a browser smoke test driving the
painter with keys and the mouse, a side-by-side page of the four shots `map-painter`, `map-levels`, `legend-effects`
and `tileset-editor` signed off by the user, and their speed within the roadmap's budget against the Textual editor.
`tests/bench_ui.py --editor` SHALL print, median and p95, for Textual and the web, beside wave 6's rows: the
painter's cursor, a stroke, an outline's second press, opening Night Alley and the tile list's cursor. No test SHALL
assert the timings.

#### Scenario: The painter in Chromium

- **WHEN** the web editor is open in Chromium (Playwright), Night Alley is opened from the tree, `M` is pressed, then
  `right` and `space`, then the painter's cell (6, 4) is clicked
- **THEN** the next paints show both painted cells and the alley's node marked unsaved

#### Scenario: The painter's rows

- **WHEN** `uv run python tests/bench_ui.py --editor` runs with Chromium available
- **THEN** it prints, beside the record half's rows, a row each for the painter's cursor, a stroke, an outline,
  opening Night Alley and the tile list's cursor, for Textual and for the web

#### Scenario: No map or tileset test left in Textual

- **WHEN** the `tui_editor` tests are collected after the change
- **THEN** none of the 76 map and tileset tests this change moves is among them, and each of their names is collected
  from the harness
