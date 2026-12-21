## MODIFIED Requirements

### Requirement: Tilesets in the editor

The editor SHALL list every tileset file of `--tilesets DIR` (default `data/tiles/`) under a "Tilesets" group after
Scenarios, and show a tileset form when one is highlighted. The form SHALL have:
- its tiles, each drawn in its own glyph and colours, and the selected tile's fields: glyph, fg, bg, variants,
  checker, join, lines, light, light_color, and its 3D shape: height, inset and face (a list);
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

#### Scenario: A taller counter

- **WHEN** the dark tileset is open, `bar_counter` is selected and its height is set to 0.6
- **THEN** `tiles.bar_counter.height` is 0.6, and the open fight's map in 3D draws the bar 0.6 tall after a save
