## ADDED Requirements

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

## MODIFIED Requirements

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
